from helpers import NOW, add_project, add_source

from metafeed.api.feed import _entry_out
from metafeed.llm import Budget, BudgetedLLM, FakeLLM
from metafeed.stages import assemble_stage, summarize_stage

SOURCE_URL = "https://world.example/rss.xml"


def _seed(db, clusters):
    add_source(db, "world", "rss", SOURCE_URL)
    add_project(db, "p1", "خبرهای جهان", [SOURCE_URL])
    for cluster in clusters:
        doc = {
            "rep_source_id": "world",
            "source_ids": ["world"],
            "rep_text": "Story text for summarization.",
            "links": [],
            "fresh_at": NOW,
            "summary": None,
        }
        doc.update(cluster)
        db.clusters.insert_one(doc)
        db.judgments.insert_one(
            {
                "_id": f"p1:{doc['_id']}",
                "project_id": "p1",
                "cluster_id": doc["_id"],
                "relevant": True,
                "score": 0.9,
                "why_fa": "به موضوع پروژه مربوط است.",
                "model": "fake-judge",
            }
        )
    return db.projects.find_one({"_id": "p1"})


def test_foreign_cluster_stores_persian_title_and_summary_from_one_call(db):
    # Given
    project = _seed(db, [{"_id": "foreign", "title": "Original title", "lang": "en"}])
    reply = (
        "**TITLE:** «یک دو سه چهار پنج شش هفت هشت نه ده یازده دوازده سیزده چهارده پانزده»\n"
        "SUMMARY: **این خلاصهٔ فارسی است.**"
    )
    fake = FakeLLM(responder=lambda _prompt: reply)
    llm = BudgetedLLM(fake, Budget(1.0))

    # When
    summarize_stage(db, llm, project, NOW, 10, 48, 0)

    # Then
    cluster = db.clusters.find_one({"_id": "foreign"})
    assert fake.calls == 1
    assert cluster["title_fa"] == "یک دو سه چهار پنج شش هفت هشت نه ده یازده دوازده سیزده چهارده"
    assert cluster["summary"] == "این خلاصهٔ فارسی است."


def test_persian_cluster_keeps_title_and_uses_summary_only_prompt(db):
    # Given
    project = _seed(db, [{"_id": "persian", "title": "عنوان اصلی", "lang": "fa"}])
    fake = FakeLLM(responder=lambda _prompt: "خلاصهٔ فارسی")
    llm = BudgetedLLM(fake, Budget(1.0))

    # When
    summarize_stage(db, llm, project, NOW, 10, 48, 0)

    # Then
    cluster = db.clusters.find_one({"_id": "persian"})
    assert fake.calls == 1
    assert "TITLE:" not in fake.prompts[0]
    assert cluster["title"] == "عنوان اصلی"
    assert "title_fa" not in cluster


def test_feed_api_uses_persian_title_and_only_exposes_different_original(db):
    # Given
    project = _seed(
        db,
        [
            {
                "_id": "foreign",
                "title": "Original title",
                "title_fa": "عنوان فارسی",
                "lang": "en",
                "summary": "خلاصهٔ خارجی",
            },
            {
                "_id": "persian",
                "title": "عنوان اصلی",
                "lang": "fa",
                "summary": "خلاصهٔ فارسی",
            },
        ],
    )

    # When
    assemble_stage(db, project, NOW, 10, 48, 0)

    # Then
    foreign = db.feed_entries.find_one({"cluster_id": "foreign"})
    persian = db.feed_entries.find_one({"cluster_id": "persian"})
    assert foreign["title"] == "عنوان فارسی"
    assert foreign["original_title"] == "Original title"
    assert _entry_out(db, foreign)["original_title"] == "Original title"
    assert persian["title"] == "عنوان اصلی"
    assert persian.get("original_title") is None
    assert "original_title" not in _entry_out(db, persian)


def test_missing_title_line_falls_back_without_losing_summary(db):
    # Given
    original_title = "Original title"
    project = _seed(db, [{"_id": "foreign", "title": original_title, "lang": "en"}])
    reply = "این متن بدون خط عنوان است.\nاین هم ادامهٔ خلاصه است."
    fake = FakeLLM(responder=lambda _prompt: reply)
    llm = BudgetedLLM(fake, Budget(1.0))

    # When
    summarize_stage(db, llm, project, NOW, 10, 48, 0)
    assemble_stage(db, project, NOW, 10, 48, 0)

    # Then
    cluster = db.clusters.find_one({"_id": "foreign"})
    entry = db.feed_entries.find_one({"cluster_id": "foreign"})
    assert fake.calls == 1
    assert "title_fa" not in cluster
    assert cluster["summary"] == "این متن بدون خط عنوان است. این هم ادامهٔ خلاصه است."
    assert entry["title"] == original_title
    assert entry.get("original_title") is None
