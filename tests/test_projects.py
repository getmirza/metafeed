from pathlib import Path

import pytest
from helpers import NOW, add_project, add_source
from test_pipeline import _routes, _run, _seed

from metafeed.llm import Budget, BudgetedLLM, FakeLLM
from metafeed.projects import (
    ProjectError,
    delete_project,
    fetchable_source_ids,
    load_catalog,
    load_projects,
    migrate_profiles,
    remove_like,
    set_like,
    upsert_project,
    upsert_user,
)
from metafeed.projects import add_source as add_project_source
from metafeed.stages import project_taste

SEEDS = Path(__file__).resolve().parents[1] / "seeds"


def test_project_needs_a_known_user_a_topic_and_a_valid_visibility(db):
    with pytest.raises(ProjectError):
        upsert_project(db, "p", "nobody", "t", "topic", NOW)
    upsert_user(db, "u", "U", NOW)
    with pytest.raises(ProjectError):
        upsert_project(db, "p", "u", "t", "  ", NOW)
    with pytest.raises(ProjectError):
        upsert_project(db, "p", "u", "t", "topic", NOW, visibility="friends")
    upsert_project(db, "p", "u", "t", "topic", NOW)
    assert db.projects.find_one({"_id": "p"})["visibility"] == "public"


def test_sources_are_per_project_but_a_feed_is_registered_once(db):
    upsert_user(db, "u", "U", NOW)
    upsert_project(db, "a", "u", "a", "topic a", NOW)
    upsert_project(db, "b", "u", "b", "topic b", NOW)
    url = "https://feed.example/rss.xml?utm_source=x"
    add_project_source(db, "a", "rss", url, NOW)
    add_project_source(db, "a", "rss", url, NOW)  # idempotent
    add_project_source(db, "b", "rss", "https://feed.example/rss.xml", NOW)
    add_project_source(db, "a", "item", "https://site.example/article-1", NOW)
    assert db.project_sources.count_documents({"project_id": "a"}) == 2
    assert db.sources.count_documents({}) == 1
    assert fetchable_source_ids(db, include_catalog=False) == [db.sources.find_one()["_id"]]
    with pytest.raises(ProjectError):
        add_project_source(db, "a", "telegram", "https://t.me/s/x", NOW)
    with pytest.raises(ProjectError):
        add_project_source(db, "missing", "rss", url, NOW)


def test_catalog_is_fetched_only_when_asked(db):
    add_source(db, "cat", "rss", "https://cat.example/rss", catalog=True)
    assert fetchable_source_ids(db, include_catalog=True) == ["cat"]
    assert fetchable_source_ids(db, include_catalog=False) == []


def test_seed_catalog_is_rss_only_and_sample_projects_load(db):
    assert load_catalog(db, SEEDS / "catalog.yaml") >= 10
    assert db.sources.count_documents({"kind": {"$ne": "rss"}}) == 0
    assert load_projects(db, SEEDS / "projects.yaml", NOW) == 3
    for pid in ("ai-language-models", "iran-economy-fx", "cognitive-science"):
        assert db.projects.find_one({"_id": pid})["user_id"] == "sample-user"
        assert db.project_sources.count_documents({"project_id": pid, "kind": "rss"}) >= 2
    load_projects(db, SEEDS / "projects.yaml", NOW)  # re-load is idempotent
    assert db.project_sources.count_documents({}) == 7


def test_catalog_rejects_non_rss(db, tmp_path):
    bad = tmp_path / "c.yaml"
    bad.write_text("sources:\n  - {id: x, kind: telegram_public, url: 'https://t.me/s/x'}\n")
    with pytest.raises(ProjectError):
        load_catalog(db, bad)


def test_step1_profiles_migrate_to_projects_once(db):
    db.profiles.insert_many(
        [
            {"_id": "ai-language-models", "interests": "هوش مصنوعی و مدل‌های زبانی"},
            {"_id": "iran-economy-fx", "interests": "اقتصاد ایران و بازار ارز"},
        ]
    )
    db.judgments.create_index([("profile_id", 1), ("cluster_id", 1)], unique=True)
    db.judgments.insert_one({"_id": "old", "profile_id": "ai-language-models", "cluster_id": "c"})
    assert migrate_profiles(db, "sample-user", NOW) == 2
    assert migrate_profiles(db, "sample-user", NOW) == 0
    assert db.projects.find_one({"_id": "iran-economy-fx"})["topic"] == "اقتصاد ایران و بازار ارز"
    assert db.judgments.count_documents({}) == 0
    assert not any("profile_id" in name for name in db.judgments.index_information())
    db.judgments.insert_many(
        [{"project_id": "a", "cluster_id": "c"}, {"project_id": "b", "cluster_id": "c"}]
    )


def _liked_project(db):
    add_project(db, "p", "topic about money")
    db.clusters.insert_one({"_id": "c1", "title": "Liked story"})
    return db.projects.find_one({"_id": "p"})


def test_liked_titles_join_the_taste_and_change_its_version(db):
    project = _liked_project(db)
    before = project_taste(db, project)
    set_like(db, "u1", "p", "c1", "Liked story", NOW)
    set_like(db, "u1", "p", "c1", "Liked story", NOW)  # idempotent
    after = project_taste(db, project)
    assert after.added_titles == ["Liked story"]
    assert after.version != before.version
    assert db.project_sources.count_documents({}) == 0
    assert after.reacted_cluster_ids == set()
    remove_like(db, "u1", "p", "c1")
    assert project_taste(db, project).version == before.version


def test_a_title_both_added_and_liked_is_listed_once(db):
    project = _liked_project(db)
    db.reactions.insert_one(
        {
            "project_id": "p",
            "cluster_id": "c1",
            "item_id": "i",
            "title": "Liked story",
            "kind": "add",
            "updated_at": NOW,
        }
    )
    set_like(db, "u1", "p", "c1", "Liked story", NOW)
    assert project_taste(db, project).added_titles == ["Liked story"]


def test_deleting_a_project_deletes_its_likes(db):
    _liked_project(db)
    set_like(db, "u1", "p", "c1", "Liked story", NOW)
    delete_project(db, "p")
    assert db.likes.count_documents({}) == 0


def test_liked_titles_reach_the_judge_prompt_and_rejudge(db):
    _seed(db)
    _run(db, _routes(), "day-1", NOW)
    story = db.feed_entries.find_one({"project_id": "economy", "title": "دلار امروز"})
    judged = db.judgments.count_documents({"project_id": "economy"})
    old = {j["taste_version"] for j in db.judgments.find({"project_id": "economy"})}
    set_like(db, "u1", "economy", story["cluster_id"], "دلار امروز", NOW)
    inner = FakeLLM()
    _run(db, _routes(), "day-1b", NOW, BudgetedLLM(inner, Budget(1.0)))
    prompts = [p for p in inner.prompts if '"task": "judge"' in p and "اقتصاد" in p]
    assert prompts and all("دلار امروز" in p for p in prompts)
    versions = {j["taste_version"] for j in db.judgments.find({"project_id": "economy"})}
    assert len(versions) == 1 and not versions & old  # every story was judged again
    assert db.judgments.count_documents({"project_id": "economy"}) == judged
