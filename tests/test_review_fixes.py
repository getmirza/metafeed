"""Regression tests for defects found in review: privacy, re-run cost, budget, silent failures."""

from datetime import timedelta

import pytest
from helpers import NOW, add_project, add_source, fetcher_for, mock_client, rss, settings

from metafeed.db import ensure_indexes
from metafeed.fetch import fetch_single_items
from metafeed.llm import (
    Budget,
    BudgetedLLM,
    BudgetExceeded,
    FakeLLM,
    LLMError,
    _default_fake_responder,
)
from metafeed.projects import add_source as add_project_source
from metafeed.projects import react
from metafeed.stages import run_pipeline

PUB = "https://pub.example/rss.xml"
PRIV = "https://priv.example/rss.xml"
STORY = "بانک مرکزی نرخ ارز در بازار متشکل را برای هفتهٔ آینده ثابت نگه داشت و دلار تغییری نکرد."


def _run(db, routes, trace, now=NOW, llm=None, **env):
    llm = llm or BudgetedLLM(FakeLLM(), Budget(1.0))
    job = run_pipeline(db, settings(**env), fetcher_for(mock_client(routes)), llm, trace, now)
    return job, llm


def _two_users(db):
    add_source(db, "pub", "rss", PUB, catalog=True)
    add_source(db, "priv", "rss", PRIV)
    add_project(db, "reader", "بازار ارز و دلار و بانک مرکزی", [])
    add_project(db, "secret", "بازار ارز و دلار", [PRIV], user_id="u2", visibility="private")


def test_private_item_that_leads_a_mixed_story_is_not_suggested(db):
    _two_users(db)
    routes = {
        PRIV: (
            200,
            rss([("خبر خصوصی", "https://priv.example/a", STORY)], NOW - timedelta(hours=2)),
        ),
        PUB: (200, rss([("خبر عمومی", "https://pub.example/a", STORY)], NOW)),
    }
    _run(db, routes, "mix-1")
    cluster = db.clusters.find_one({"title": "خبر خصوصی"})
    assert cluster and len(cluster["member_ids"]) == 2, "both items are one story"
    assert db.feed_entries.count_documents({"project_id": "reader"}) == 0
    assert db.feed_entries.count_documents({"project_id": "secret"}) == 1


def test_private_link_is_removed_from_a_public_story(db):
    _two_users(db)
    routes = {
        PUB: (200, rss([("خبر عمومی", "https://pub.example/a", STORY)], NOW - timedelta(hours=2))),
        PRIV: (200, rss([("خبر خصوصی", "https://priv.example/a", STORY)], NOW)),
    }
    _run(db, routes, "mix-2")
    entry = db.feed_entries.find_one({"project_id": "reader"})
    assert entry is not None and entry["outside"] is True
    assert [link["source_id"] for link in entry["links"]] == ["pub"]


def test_feed_that_turns_private_stops_reaching_others_the_same_day(db):
    add_source(db, "b-feed", "rss", PUB)
    add_project(db, "a", "بازار ارز و دلار و بانک مرکزی", [])
    add_project(db, "b", "بازار ارز و دلار", [PUB], user_id="u2")
    routes = {PUB: (200, rss([("خبر", "https://pub.example/a", STORY)]))}
    _run(db, routes, "vis-1")
    assert db.feed_entries.find_one({"project_id": "a"})["origin"] == "public_project"
    db.projects.update_one({"_id": "b"}, {"$set": {"visibility": "private"}})
    _run(db, routes, "vis-2", NOW + timedelta(hours=1))
    assert db.feed_entries.count_documents({"project_id": "a"}) == 0


def test_reactions_cannot_make_same_day_reruns_pay_again_and_again(db):
    """Each reaction changes the taste, so remaining stories are judged again; the daily
    allowance (METAFEED_JUDGE_TOP_N calls per project per day) must still hold."""
    add_source(db, "econ", "rss", PUB)
    add_project(db, "e", "بازار ارز و دلار", [PUB])
    texts = [
        "صادرکنندگان فولاد از کمبود دلار در بازار ارز گلایه کردند و خواهان تخصیص سریع شدند.",
        "واردکنندگان دارو می‌گویند صف دریافت دلار در بازار ارز طولانی شده است.",
        "نرخ تورم ماهانه در مهر کاهش یافت و انتظارات از دلار در بازار ارز آرام شد.",
        "صرافان بازار ارز تهران از کاهش معاملات نقدی دلار در هفتهٔ گذشته خبر دادند.",
        "مجلس طرح تازه‌ای برای ساماندهی بازار ارز و کنترل قاچاق دلار به دولت فرستاد.",
        "گزارش بانک جهانی رشد اقتصادی منطقه را با نوسان دلار و بازار ارز پیوند زد.",
        "خریداران خودرو برای پیش‌بینی قیمت‌ها به نرخ دلار در بازار ارز چشم دوخته‌اند.",
        "بورس کالا معاملهٔ گواهی سپردهٔ ارزی را برای کاهش فشار بر دلار در بازار ارز آغاز کرد.",
    ]
    items = [(f"گزارش {n}", f"https://pub.example/{n}", t) for n, t in enumerate(texts)]
    routes = {PUB: (200, rss(items))}
    records = []
    llm = BudgetedLLM(FakeLLM(), Budget(1.0), recorder=records.append)
    _run(db, routes, "re-1", llm=llm, METAFEED_JUDGE_TOP_N=10)
    for n in range(3):
        entry = db.feed_entries.find_one({"project_id": "e", "reaction": None})
        react(db, "e", entry["cluster_id"], "reject", NOW)
        later = NOW + timedelta(minutes=10 * (n + 1))
        _run(db, routes, f"re-{n + 2}", later, llm, METAFEED_JUDGE_TOP_N=10)
    judge_calls = sum(1 for r in records if r["stage"] == "judge")
    assert 8 < judge_calls <= 10, "re-judged after reactions, but within the daily allowance"


def test_failed_non_transient_call_counts_its_estimate():
    class Broken:
        model, price_in_per_mtok, price_out_per_mtok = "m", 1.0, 1.0

        def complete(self, prompt, max_output_tokens=400):
            raise LLMError("unexpected LLM response shape")

    llm = BudgetedLLM(Broken(), Budget(1.0))
    with pytest.raises(LLMError):
        llm.complete("x" * 100, max_output_tokens=100)
    assert llm.budget.spent_usd == pytest.approx((100 + 100) / 1_000_000)


def test_persian_estimate_is_an_upper_bound_in_bytes():
    llm = BudgetedLLM(FakeLLM(1.0, 1.0), Budget((20 + 5) / 1_000_000))
    with pytest.raises(BudgetExceeded):
        llm.complete("سلام" * 3, max_output_tokens=5)  # 12 characters but 24 bytes


def test_summaries_that_keep_failing_make_the_run_partial(db):
    add_source(db, "econ", "rss", PUB)
    add_project(db, "e", "بازار ارز و دلار", [PUB])

    def no_summaries(prompt):
        return "" if '"task": "summarize"' in prompt else _default_fake_responder(prompt)

    items = [
        (f"دلار {n}", f"https://pub.example/{n}", f"خبر {n} دربارهٔ دلار و بازار ارز {n * 9}")
        for n in range(4)
    ]
    job, _ = _run(
        db,
        {PUB: (200, rss(items))},
        "sum-1",
        llm=BudgetedLLM(FakeLLM(responder=no_summaries), Budget(1.0)),
    )
    assert job["status"] == "partial"
    assert job["stages"]["summarize"]["e"]["status"] == "failed"


def test_a_story_shown_once_never_returns_even_if_the_entry_was_dropped(db):
    add_source(db, "econ", "rss", PUB)
    add_project(db, "e", "بازار ارز و دلار", [PUB])
    routes = {PUB: (200, rss([("دلار", "https://pub.example/a", STORY)]))}
    _run(db, routes, "sh-1")
    db.feed_entries.delete_many({})  # e.g. displaced by a later run the same day
    _run(db, routes, "sh-2", NOW + timedelta(hours=20))
    assert db.feed_entries.count_documents({}) == 0


def test_dead_single_article_is_given_up_after_three_attempts(db):
    add_project(db, "e", "x", [])
    add_project_source(db, "e", "item", "https://gone.example/a", NOW)
    fetcher = fetcher_for(mock_client({}))
    results = [fetch_single_items(db, fetcher, NOW, "t") for _ in range(4)]
    assert [r["items_failed"] for r in results] == [1, 1, 1, 0]
    assert results[-1]["items_given_up"] == 1
    assert db.project_sources.find_one({"kind": "item"})["fail_count"] == 3


def test_step1_documents_do_not_break_the_new_unique_indexes(db):
    db.judgments.insert_many(
        [{"profile_id": "p1", "cluster_id": "c"}, {"profile_id": "p2", "cluster_id": "c"}]
    )
    ensure_indexes(db)
    db.judgments.insert_many(
        [{"project_id": "a", "cluster_id": "c"}, {"project_id": "b", "cluster_id": "c"}]
    )
