from pathlib import Path

import pytest
from helpers import NOW, add_source

from metafeed.projects import (
    ProjectError,
    fetchable_source_ids,
    load_catalog,
    load_projects,
    migrate_profiles,
    upsert_project,
    upsert_user,
)
from metafeed.projects import add_source as add_project_source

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
