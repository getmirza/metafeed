from datetime import UTC, datetime, timedelta

import pytest
from helpers import NOW, add_project
from test_api_projects import api, as_user

from metafeed.stages import day_key

ENTRY_KEYS = {
    "story_id",
    "title",
    "summary",
    "why",
    "links",
    "outside",
    "origin",
    "reaction",
    "published_at",
    "image",
    "kind",
}
BODY = "FULL ARTICLE BODY MUST NOT LEAK"


@pytest.fixture
def two(db):
    c = api(db)
    return as_user(c, "alice"), as_user(c, "bob")


def today():
    return day_key(datetime.now(UTC))


def seed_story(db, cid, title="خبر آزمایشی", url=None):
    url = url or f"https://news.example/{cid}"
    db.sources.update_one(
        {"_id": "news"},
        {"$setOnInsert": {"kind": "rss", "url": "https://news.example/rss", "title": "خبرگزاری"}},
        upsert=True,
    )
    db.items.insert_one(
        {"_id": f"i-{cid}", "url": url, "title": title, "text": BODY, "source_id": "news"}
    )
    db.clusters.insert_one(
        {
            "_id": cid,
            "title": title,
            "rep_item_id": f"i-{cid}",
            "rep_text": BODY,
            "rep_text_norm": BODY,
            "summary": "خلاصهٔ فارسی",
            "links": [{"url": url, "source_id": "news"}],
            "fresh_at": NOW,
        }
    )


def seed_entry(db, pid, cid, day=None, score=0.5, **over):
    day = day or today()
    doc = {
        "_id": f"{pid}:{day}:{cid}",
        "project_id": pid,
        "day": day,
        "cluster_id": cid,
        "title": "خبر آزمایشی",
        "score": score,
        "why_fa": "چون به موضوع مربوط است",
        "origin": "own",
        "outside": False,
        "summary": "خلاصهٔ فارسی",
        "links": [{"url": f"https://news.example/{cid}", "source_id": "news"}],
        "fresh_at": NOW,
        "reaction": None,
        "text": BODY,
        "rep_text": BODY,
        "judge_model": "secret-internal",
    }
    doc.update(over)
    db.feed_entries.insert_one(doc)


def seed_job(db, project_ids=None, status="ok", ended=None):
    db.jobs.insert_one(
        {
            "_id": f"job-{db.jobs.count_documents({})}",
            "kind": "run",
            "status": status,
            "project_ids": project_ids,
            "started_at": ended or datetime.now(UTC),
            "ended_at": ended or datetime.now(UTC),
        }
    )


def setup(db, client_user="alice"):
    add_project(db, "p1", "هوش مصنوعی و مدل زبانی", user_id=client_user)
    seed_story(db, "c1")
    seed_story(db, "c2", title="خبر دوم")
    seed_entry(db, "p1", "c1", score=0.4)
    seed_entry(db, "p1", "c2", score=0.9, title="خبر دوم")
    seed_job(db, ["p1"])


def test_requires_sign_in(db):
    assert api(db).get("/api/v1/projects/p1/feed").status_code == 401
    assert api(db).post("/api/v1/projects/p1/stories/c1/reaction", json={}).status_code == 401


def test_feed_shape_order_and_no_body(db, two):
    a, _ = two
    setup(db)
    r = a.get("/api/v1/projects/p1/feed")
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"day", "status", "entries"}
    assert body["day"] == today() and body["status"] == "ready"
    assert [e["story_id"] for e in body["entries"]] == ["c2", "c1"]  # score, high first
    for e in body["entries"]:
        assert set(e) == ENTRY_KEYS
        assert set(e["links"][0]) == {"title", "url", "source"}
    first = body["entries"][0]
    assert first["why"] == "چون به موضوع مربوط است" and first["reaction"] is None
    assert first["links"] == [
        {"title": "خبر دوم", "url": "https://news.example/c2", "source": "خبرگزاری"}
    ]
    assert first["published_at"].startswith("2026-11-12T06:00:00")
    assert BODY not in r.text and "secret-internal" not in r.text


def test_status_not_run_empty_ready(db, two):
    a, _ = two
    add_project(db, "p1", "هوش مصنوعی و مدل زبانی", user_id="alice")
    url = "/api/v1/projects/p1/feed"
    assert a.get(url).json()["status"] == "not_run"  # no job at all
    seed_job(db, ["other"])  # a job for another project does not count
    seed_job(db, None, status="running")
    seed_job(db, None, status="failed")
    assert a.get(url).json()["status"] == "not_run"
    seed_job(db, None, ended=datetime.now(UTC) - timedelta(days=3))  # not today
    assert a.get(url).json()["status"] == "not_run"
    seed_job(db, ["p1"], status="partial")
    r = a.get(url).json()
    assert r["status"] == "empty" and r["entries"] == []
    seed_story(db, "c1")
    seed_entry(db, "p1", "c1")
    assert a.get(url).json()["status"] == "ready"


def test_status_all_projects_job_counts(db, two):
    a, _ = two
    add_project(db, "p1", "هوش مصنوعی و مدل زبانی", user_id="alice")
    seed_job(db, None)  # `run --all`
    assert a.get("/api/v1/projects/p1/feed").json()["status"] == "empty"


def test_other_day_and_days(db, two):
    a, _ = two
    setup(db)
    old = (datetime.now(UTC) - timedelta(days=2)).date().isoformat()
    seed_entry(db, "p1", "c1", day=old)
    for n in range(10, 30):  # 20 more days: only the 14 most recent days are listed
        seed_entry(db, "p1", "c2", day=(datetime.now(UTC) - timedelta(days=n)).date().isoformat())
    r = a.get(f"/api/v1/projects/p1/feed?day={old}").json()
    assert r["day"] == old and r["status"] == "ready" and len(r["entries"]) == 1
    days = a.get("/api/v1/projects/p1/feed/days").json()
    assert set(days) == {"days"}
    assert len(days["days"]) == 14 and days["days"][:2] == [today(), old]
    assert days["days"] == sorted(days["days"], reverse=True)
    assert a.get("/api/v1/projects/p1/feed?day=not-a-day").status_code == 422
    assert a.get("/api/v1/projects/p1/feed?day=2026-13-40").status_code == 422


def test_feed_ownership(db, two):
    a, b = two
    setup(db)
    assert b.get("/api/v1/projects/p1/feed").status_code == 200  # public: readable
    assert b.get("/api/v1/projects/p1/feed/days").status_code == 200
    db.projects.update_one({"_id": "p1"}, {"$set": {"visibility": "private"}})
    assert b.get("/api/v1/projects/p1/feed").status_code == 404
    assert b.get("/api/v1/projects/p1/feed/days").status_code == 404
    assert a.get("/api/v1/projects/p1/feed").status_code == 200
    assert a.get("/api/v1/projects/nope/feed").status_code == 404


def react(client, kind, story="c1", pid="p1"):
    return client.post(f"/api/v1/projects/{pid}/stories/{story}/reaction", json={"kind": kind})


def test_reaction_returns_entry_and_is_idempotent(db, two):
    a, _ = two
    setup(db)
    r = react(a, "reject")
    assert r.status_code == 200
    assert set(r.json()) == ENTRY_KEYS and r.json()["reaction"] == "reject"
    assert react(a, "reject").json() == r.json()
    assert db.reactions.count_documents({"project_id": "p1", "cluster_id": "c1"}) == 1
    feed = a.get("/api/v1/projects/p1/feed").json()["entries"]
    assert {e["story_id"]: e["reaction"] for e in feed} == {"c1": "reject", "c2": None}
    added = react(a, "add", "c2")
    assert added.json()["reaction"] == "add"
    react(a, "add", "c2")
    assert db.project_sources.count_documents({"project_id": "p1", "kind": "item"}) == 1
    assert react(a, "reject", "c2").json()["reaction"] == "reject"  # the user may change their mind


def test_reaction_bad_input(db, two):
    a, _ = two
    setup(db)
    assert react(a, "like").status_code == 422
    assert a.post("/api/v1/projects/p1/stories/c1/reaction", json={}).status_code == 422
    assert react(a, "add", "missing").status_code == 404
    seed_story(db, "c9")  # a real story, but never in this project's feed
    assert react(a, "add", "c9").status_code == 404
    assert react(a, "add", pid="nope").status_code == 404


def test_reaction_owner_only(db, two):
    a, b = two
    setup(db)
    assert react(b, "add").status_code == 404  # public project, not the owner
    assert db.reactions.count_documents({}) == 0
    assert db.project_sources.count_documents({"kind": "item"}) == 0
    db.projects.update_one({"_id": "p1"}, {"$set": {"visibility": "private"}})
    assert react(b, "add").status_code == 404


def test_feed_returns_image_and_kind_and_old_entries_default(db, two):
    a, _ = two
    setup(db)
    db.feed_entries.update_one(
        {"cluster_id": "c2"},
        {"$set": {"image_url": "https://news.example/p.jpg", "kind": "video"}},
    )
    entries = {e["story_id"]: e for e in a.get("/api/v1/projects/p1/feed").json()["entries"]}
    assert entries["c2"]["image"] == "https://news.example/p.jpg"
    assert entries["c2"]["kind"] == "video"
    assert entries["c1"]["image"] is None  # old entry without the fields
    assert entries["c1"]["kind"] == "article"
