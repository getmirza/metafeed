from datetime import timedelta

import httpx
from helpers import (
    NOW,
    UA,
    add_project,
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
from metafeed.projects import react
from metafeed.stages import run_pipeline
from metafeed.text import item_id

DOLLAR_TEXT = "نرخ دلار در بازار آزاد امروز با افزایش همراه شد و به بالای ۸۰ هزار تومان رسید."
GOLD_TEXT = "قیمت طلا و سکه در بازار تهران امروز پس از چند روز رشد کاهش یافت."
AI_TEXT = "شرکتی تازه‌ترین مدل زبانی خود را معرفی کرد که در کارهای استدلالی از نسخه قبل بهتر است."
MEMORY_TEXT = "پژوهشگران نشان دادند که تمرین کوتاه روزانه حافظهٔ کاری را در آزمودنی‌ها بهبود می‌دهد."
CATALOG_TEXT = "بانک مرکزی اعلام کرد عرضهٔ ارز در بازار متشکل ارزی از هفتهٔ آینده دو برابر می‌شود."
PRIVATE_TEXT = "گزارش تازه از معاملات دلار در بازار فردایی نشان می‌دهد تقاضا بالا رفته است."

ECON_URL = "https://econ.example/rss.xml"
TECH_URL = "https://tech.example/rss.xml"
SCI_URL = "https://sci.example/rss.xml"
BAD_URL = "https://broken.example/rss.xml"
CAT_URL = "https://catalog.example/rss.xml"
PRIV_URL = "https://private.example/rss.xml"
TG_URL = "https://t.me/s/testchannel"


def _seed(db):
    add_source(db, "econ", "rss", ECON_URL)
    add_source(db, "tech", "rss", TECH_URL)
    add_source(db, "sci", "rss", SCI_URL)
    add_source(db, "broken", "rss", BAD_URL)
    add_source(db, "cat", "rss", CAT_URL, catalog=True)
    add_source(db, "priv", "rss", PRIV_URL)
    add_project(db, "economy", "اقتصاد ایران و بازار ارز و دلار", [ECON_URL, BAD_URL])
    add_project(db, "ai", "هوش مصنوعی و مدل زبانی", [TECH_URL])
    add_project(db, "cognition", "پژوهش حافظه و علوم شناختی", [SCI_URL])
    add_project(db, "secret", "بازار دلار", [PRIV_URL], user_id="u2", visibility="private")


def _routes():
    return {
        ECON_URL: (
            200,
            rss(
                [
                    ("دلار امروز", "https://econ.example/dollar", DOLLAR_TEXT),
                    ("قیمت طلا و سکه امروز", "https://econ.example/gold", GOLD_TEXT),
                ]
            ),
        ),
        TECH_URL: (200, rss([("مدل جدید", "https://tech.example/ai", AI_TEXT)])),
        SCI_URL: (200, rss([("حافظهٔ کاری", "https://sci.example/memory", MEMORY_TEXT)])),
        CAT_URL: (200, rss([("عرضهٔ ارز", "https://catalog.example/fx", CATALOG_TEXT)])),
        PRIV_URL: (200, rss([("فردایی", "https://private.example/fx", PRIVATE_TEXT)])),
        BAD_URL: (500, b"boom"),
    }


def _run(db, routes, trace, now, llm=None):
    llm = llm or BudgetedLLM(FakeLLM(), Budget(1.0))
    return run_pipeline(db, settings(), fetcher_for(mock_client(routes)), llm, trace, now), llm


def _titles(db, project_id, day=None):
    query = {"project_id": project_id} if day is None else {"project_id": project_id, "day": day}
    return {e["title"] for e in db.feed_entries.find(query)}


def test_failing_source_is_recorded_and_does_not_stop_others(db):
    _seed(db)
    counts = fetch_stage(db, fetcher_for(mock_client(_routes())), NOW, 360, "t-1")
    assert counts["sources_ok"] == 5
    assert counts["sources_failed"] == 1
    broken = db.sources.find_one({"_id": "broken"})
    assert broken["fail_count"] == 1
    assert broken["last_error"] == "HTTP 500"
    assert db.items.count_documents({}) == 6


def test_only_feeds_used_by_projects_or_catalog_are_fetched(db):
    _seed(db)
    add_source(db, "unused", "rss", "https://unused.example/rss.xml")
    routes = _routes() | {"https://unused.example/rss.xml": (200, rss([("x", "https://u/x", "x")]))}
    job, _ = _run(db, routes, "run-fetch", NOW)
    assert job["stages"]["fetch"]["counts"]["sources_due"] == 6
    assert db.sources.find_one({"_id": "unused"})["last_attempt_at"] is None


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


def test_running_twice_same_day_is_idempotent(db):
    _seed(db)
    _run(db, _routes(), "run-a", NOW)
    items_1 = db.items.count_documents({})
    clusters_1 = db.clusters.count_documents({})
    entries_1 = sorted(e["_id"] for e in db.feed_entries.find({}, {"_id": 1}))
    assert entries_1, "first run should produce feed entries"

    later = NOW + timedelta(hours=7)  # same Tehran day, past the refresh interval: feeds re-fetched
    job, second_llm = _run(db, _routes(), "run-b", later)

    assert job["stages"]["fetch"]["counts"]["sources_due"] == 5  # the broken feed is backing off
    assert db.items.count_documents({}) == items_1
    assert db.clusters.count_documents({}) == clusters_1
    assert sorted(e["_id"] for e in db.feed_entries.find({}, {"_id": 1})) == entries_1
    assert second_llm.calls == 0, "terms, judgments and summaries are cached"


def test_each_project_gets_its_topic_with_why_and_summary(db):
    _seed(db)
    _run(db, _routes(), "run-c", NOW)
    assert "دلار امروز" in _titles(db, "economy")
    assert "مدل جدید" not in _titles(db, "economy")
    assert _titles(db, "ai") == {"مدل جدید"}
    assert _titles(db, "cognition") == {"حافظهٔ کاری"}
    assert db.feed_entries.count_documents({"day": {"$ne": "2026-11-12"}}) == 0
    entries = list(db.feed_entries.find({}))
    assert all(e["summary"] and e["links"] and e["why_fa"] for e in entries)
    assert all(e["summary_model"] == "fake-extractive" for e in entries)


def test_outside_suggestions_are_marked_and_private_feeds_stay_private(db):
    _seed(db)
    _run(db, _routes(), "run-o", NOW)
    economy = {e["title"]: e for e in db.feed_entries.find({"project_id": "economy"})}
    assert economy["دلار امروز"]["outside"] is False
    assert economy["دلار امروز"]["origin"] == "own"
    assert economy["عرضهٔ ارز"]["outside"] is True
    assert economy["عرضهٔ ارز"]["origin"] == "catalog"
    assert "فردایی" not in economy, "a private project's feed is not suggested to others"
    assert "فردایی" in _titles(db, "secret")


def test_outside_suggestions_are_capped(db):
    _seed(db)
    run_pipeline(
        db,
        settings(METAFEED_OUTSIDE_MAX=0),
        fetcher_for(mock_client(_routes())),
        BudgetedLLM(FakeLLM(), Budget(1.0)),
        "run-cap",
        NOW,
    )
    assert db.feed_entries.count_documents({"project_id": "economy", "outside": True}) == 0
    assert "دلار امروز" in _titles(db, "economy")


def test_reactions_shape_the_next_days_feed(db):
    _seed(db)
    routes = _routes()
    _run(db, routes, "day-1", NOW)
    day1 = {e["title"]: e for e in db.feed_entries.find({"project_id": "economy"})}
    assert {"دلار امروز", "قیمت طلا و سکه امروز"} <= set(day1)

    react(db, "economy", day1["دلار امروز"]["cluster_id"], "add", NOW)
    react(db, "economy", day1["قیمت طلا و سکه امروز"]["cluster_id"], "reject", NOW)
    added = db.project_sources.find_one({"project_id": "economy", "kind": "item"})
    assert added["url"] == "https://econ.example/dollar"
    assert added["added_from_item_id"] == item_id("https://econ.example/dollar")

    routes[ECON_URL] = (
        200,
        rss(
            [
                (
                    "طلا و سکه باز ارزان شد",
                    "https://econ.example/gold2",
                    "سکهٔ امامی در بازار امروز صبح هم ارزان‌تر از دیروز معامله شد.",
                ),
                (
                    "نرخ ارز در بازار متشکل",
                    "https://econ.example/fx2",
                    "نرخ ارز حواله در مرکز مبادله امروز ثابت ماند و دلار تغییری نکرد.",
                ),
            ]
        ),
    )
    inner = FakeLLM()
    _run(db, routes, "day-2", NOW + timedelta(days=1), BudgetedLLM(inner, Budget(1.0)))
    day2 = _titles(db, "economy", "2026-11-13")

    assert "نرخ ارز در بازار متشکل" in day2
    assert "طلا و سکه باز ارزان شد" not in day2, "looks like a rejected item"
    assert not (day2 & set(day1)), "nothing from an earlier day is shown again"
    judge_prompts = [p for p in inner.prompts if '"task": "judge"' in p and "اقتصاد" in p]
    assert judge_prompts and all("قیمت طلا و سکه امروز" in p for p in judge_prompts)
    assert all("دلار امروز" in p for p in judge_prompts)


def test_reacted_entry_stays_in_todays_feed_marked(db):
    _seed(db)
    _run(db, _routes(), "run-r1", NOW)
    entry = db.feed_entries.find_one({"project_id": "economy", "title": "دلار امروز"})
    react(db, "economy", entry["cluster_id"], "reject", NOW)
    _run(db, _routes(), "run-r2", NOW + timedelta(hours=1))
    again = db.feed_entries.find_one({"_id": entry["_id"]})
    assert again is not None and again["reaction"] == "reject"


def test_budget_stops_llm_calls_before_the_cap(db):
    _seed(db)
    inner = FakeLLM(price_in_per_mtok=1000.0, price_out_per_mtok=1000.0)  # every call costs a lot
    llm = BudgetedLLM(inner, Budget(0.0001))
    job, _ = _run(db, _routes(), "run-d", NOW, llm)
    assert inner.calls == 0
    assert llm.budget.spent_usd <= llm.budget.cap_usd
    assert job["status"] == "partial"
    assert job["stages"]["match"]["economy"]["status"] == "budget_stop"
    assert db.feed_entries.count_documents({}) == 0


def test_every_llm_call_is_recorded_without_prompt_text(db):
    _seed(db)
    records = []
    llm = BudgetedLLM(FakeLLM(0.1, 0.4), Budget(1.0), recorder=records.append)
    _run(db, _routes(), "run-rec", NOW, llm)
    assert len(records) == llm.calls > 0
    stages = {r["stage"] for r in records}
    assert {"expand", "judge", "summarize"} <= stages
    for r in records:
        assert r["trace_id"] == "run-rec" and r["model"] == "fake-extractive"
        assert {"prompt_tokens", "completion_tokens", "cost_usd", "latency_ms"} <= set(r)
        assert not any("INPUT_JSON" in str(v) for v in r.values())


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


def test_feed_entry_carries_the_lead_items_picture_and_kind(db):
    _seed(db)
    routes = _routes()
    pic = '&lt;img src="https://tech.example/pic.jpg"&gt;' + AI_TEXT
    routes[TECH_URL] = (200, rss([("مدل جدید", "https://tech.example/ai", pic)]))
    _run(db, routes, "run-pic", NOW)
    ai = db.feed_entries.find_one({"project_id": "ai"})
    assert ai["image_url"] == "https://tech.example/pic.jpg"
    assert ai["kind"] == "article"
    economy = db.feed_entries.find_one({"project_id": "economy"})
    assert economy["image_url"] is None
