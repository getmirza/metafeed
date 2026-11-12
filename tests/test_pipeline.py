from datetime import timedelta

import httpx
from helpers import (
    NOW,
    UA,
    add_profile,
    add_source,
    fetcher_for,
    mock_client,
    rss,
    settings,
    telegram_page,
)

from metafeed.db import acquire_lock, release_lock
from metafeed.fetch import Fetcher, fetch_stage, is_due
from metafeed.llm import Budget, BudgetedLLM, FakeLLM
from metafeed.stages import run_pipeline
from metafeed.text import item_id

DOLLAR_TEXT = "نرخ دلار در بازار آزاد امروز با افزایش همراه شد و به بالای ۸۰ هزار تومان رسید."
AI_TEXT = "شرکتی تازه‌ترین مدل زبانی خود را معرفی کرد که در کارهای استدلالی از نسخه قبل بهتر است."
MEMORY_TEXT = "پژوهشگران نشان دادند که تمرین کوتاه روزانه حافظهٔ کاری را در آزمودنی‌ها بهبود می‌دهد."

RSS_URL = "https://news.example/rss.xml"
BAD_URL = "https://broken.example/rss.xml"
TG_URL = "https://t.me/s/testchannel"


def _seed(db):
    add_source(db, "good-rss", "rss", RSS_URL)
    add_source(db, "broken", "rss", BAD_URL)
    add_source(db, "tg", "telegram_public", TG_URL)
    add_profile(db, "economy", "اقتصاد ایران و بازار ارز", ["دلار", "بازار"])
    add_profile(db, "ai", "هوش مصنوعی و مدل‌های زبانی", ["مدل زبانی", "هوش مصنوعی"])
    add_profile(db, "cognition", "پژوهش‌های علوم شناختی", ["حافظه", "علوم شناختی"])


def _routes():
    return {
        RSS_URL: (
            200,
            rss(
                [
                    ("دلار امروز", "https://news.example/dollar", DOLLAR_TEXT),
                    ("مدل جدید", "https://news.example/ai", AI_TEXT),
                ]
            ),
        ),
        BAD_URL: (500, b"boom"),
        TG_URL: (200, telegram_page("testchannel", [(1, MEMORY_TEXT)])),
    }


def test_failing_source_is_recorded_and_does_not_stop_others(db):
    _seed(db)
    client = mock_client(_routes())
    counts = fetch_stage(db, fetcher_for(client), NOW, 360, "t-1")
    assert counts["sources_ok"] == 2
    assert counts["sources_failed"] == 1
    broken = db.sources.find_one({"_id": "broken"})
    assert broken["fail_count"] == 1
    assert broken["last_error"] == "HTTP 500"
    assert db.items.count_documents({}) == 3


def test_robots_disallow_is_a_source_failure(db):
    add_source(db, "tg", "telegram_public", TG_URL)
    client = mock_client(
        {TG_URL: (200, telegram_page("testchannel", [(1, MEMORY_TEXT)]))},
        robots="User-agent: *\nDisallow: /s/",
    )
    fetch_stage(db, fetcher_for(client), NOW, 360, "t-2")
    src = db.sources.find_one({"_id": "tg"})
    assert src["fail_count"] == 1
    assert "robots.txt" in src["last_error"]
    assert db.items.count_documents({}) == 0


def test_running_twice_same_day_creates_no_duplicates(db):
    _seed(db)
    client = mock_client(_routes())
    fetcher = fetcher_for(client)
    llm = BudgetedLLM(FakeLLM(), Budget(1.0))
    run_pipeline(db, settings(), fetcher, llm, "run-a", NOW)
    items_1 = db.items.count_documents({})
    clusters_1 = db.clusters.count_documents({})
    entries_1 = sorted(e["_id"] for e in db.feed_entries.find({}, {"_id": 1}))
    assert entries_1, "first run should produce feed entries"

    second_llm = BudgetedLLM(FakeLLM(), Budget(1.0))
    later = NOW + timedelta(hours=7)  # past the refresh interval, so sources are fetched again
    run_pipeline(db, settings(), fetcher, second_llm, "run-b", later)

    assert db.items.count_documents({}) == items_1
    assert db.clusters.count_documents({}) == clusters_1
    assert sorted(e["_id"] for e in db.feed_entries.find({}, {"_id": 1})) == entries_1
    assert second_llm.calls == 0, "judgments and summaries are cached, so no LLM call is repeated"


def test_match_selects_profile_relevant_stories_with_why(db):
    _seed(db)
    run_pipeline(
        db,
        settings(),
        fetcher_for(mock_client(_routes())),
        BudgetedLLM(FakeLLM(), Budget(1.0)),
        "run-c",
        NOW,
    )
    day = "2026-11-12"  # Asia/Tehran date for 06:00 UTC
    dollar_entry = db.feed_entries.find_one({"profile_id": "economy", "title": "دلار امروز"})
    assert dollar_entry is not None and dollar_entry["why_fa"]
    assert db.feed_entries.find_one({"profile_id": "economy", "title": "مدل جدید"}) is None
    ai_titles = {e["title"] for e in db.feed_entries.find({"profile_id": "ai"})}
    assert ai_titles == {"مدل جدید"}
    assert {e["title"] for e in db.feed_entries.find({"profile_id": "cognition"})} == {MEMORY_TEXT}
    assert db.feed_entries.count_documents({"day": {"$ne": day}}) == 0
    assert all(e["summary"] and e["links"] for e in db.feed_entries.find({}))
    assert all(e["summary_model"] == "fake-extractive" for e in db.feed_entries.find({}))


def test_budget_stops_llm_calls_before_the_cap(db):
    _seed(db)
    inner = FakeLLM(price_in_per_mtok=1000.0, price_out_per_mtok=1000.0)  # every call costs a lot
    llm = BudgetedLLM(inner, Budget(0.0001))
    job = run_pipeline(db, settings(), fetcher_for(mock_client(_routes())), llm, "run-d", NOW)
    assert inner.calls == 0
    assert llm.budget.spent_usd <= llm.budget.cap_usd
    assert job["status"] == "partial"
    assert any(
        s.get("status") == "budget_stop"
        for per in job["stages"].values()
        if isinstance(per, dict)
        for s in per.values()
        if isinstance(s, dict)
    )


def test_run_lock_excludes_second_run_and_expires(db):
    assert acquire_lock(db, "a", NOW, timedelta(hours=1)) is True
    assert acquire_lock(db, "b", NOW + timedelta(minutes=10), timedelta(hours=1)) is False
    assert acquire_lock(db, "c", NOW + timedelta(hours=2), timedelta(hours=1)) is True
    release_lock(db, "c")
    assert db.locks.count_documents({}) == 0


def test_item_ids_are_stable_across_tracking_parameters():
    assert item_id("https://a.example/x?utm_source=1") == item_id("https://a.example/x")


def test_source_backoff_grows_with_failures():
    src = {"last_attempt_at": NOW, "fail_count": 0}
    assert not is_due(src, NOW + timedelta(minutes=359), 360)
    assert is_due(src, NOW + timedelta(minutes=360), 360)
    src["fail_count"] = 2
    assert not is_due(src, NOW + timedelta(minutes=360 * 3), 360)
    assert is_due(src, NOW + timedelta(minutes=360 * 4), 360)


def test_robots_4xx_means_no_restrictions_and_5xx_blocks_fetch(db):
    add_source(db, "tg", "telegram_public", TG_URL)
    client = mock_client(
        {TG_URL: (200, telegram_page("testchannel", [(1, MEMORY_TEXT)]))}, robots=None
    )
    fetch_stage(db, fetcher_for(client), NOW, 360, "t-4xx")
    assert db.sources.find_one({"_id": "tg"})["fail_count"] == 0  # robots 404 -> allowed

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(503)
        return httpx.Response(200, content=telegram_page("testchannel", [(1, MEMORY_TEXT)]))

    db.sources.update_one({"_id": "tg"}, {"$set": {"last_attempt_at": None}})
    fetch_stage(
        db,
        Fetcher(httpx.Client(transport=httpx.MockTransport(handler)), UA, sleep=lambda _s: None),
        NOW,
        360,
        "t-5xx",
    )
    assert "robots.txt HTTP 503" in db.sources.find_one({"_id": "tg"})["last_error"]


def test_crawl_delay_from_robots_is_honoured():
    sleeps = []
    clock = {"t": 0.0}

    def fake_sleep(seconds):
        sleeps.append(seconds)
        clock["t"] += seconds

    client = mock_client(
        {"https://delay.example/feed": (200, rss([("t", "https://delay.example/a", "x")]))},
        robots="User-agent: *\nCrawl-delay: 5\n",
    )
    fetcher = Fetcher(client, UA, sleep=fake_sleep, clock=lambda: clock["t"])
    fetcher.get("https://delay.example/feed")
    fetcher.get("https://delay.example/feed")
    assert sleeps and max(sleeps) == 5.0


def test_reachable_source_with_no_items_is_counted_as_empty(db):
    add_source(db, "quiet", "rss", "https://quiet.example/rss.xml")
    client = mock_client({"https://quiet.example/rss.xml": (200, rss([]))})
    counts = fetch_stage(db, fetcher_for(client), NOW, 360, "t-empty")
    assert counts["sources_ok"] == 1
    assert counts["sources_empty"] == 1
    assert db.sources.find_one({"_id": "quiet"})["fail_count"] == 0
