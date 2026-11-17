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
    "liked",
    "seen",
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


def like(client, story="c1", pid="p1", method="put"):
    return getattr(client, method)(f"/api/v1/projects/{pid}/stories/{story}/like")


def seen_call(client, story="c1", pid="p1"):
    return client.post(f"/api/v1/projects/{pid}/stories/{story}/seen")


def flags(client, pid="p1"):
    entries = client.get(f"/api/v1/projects/{pid}/feed").json()["entries"]
    return {e["story_id"]: (e["liked"], e["seen"]) for e in entries}


def test_like_and_unlike_are_idempotent_and_return_the_entry(db, two):
    a, _ = two
    setup(db)
    r = like(a)
    assert r.status_code == 200 and set(r.json()) == ENTRY_KEYS
    assert r.json()["liked"] is True
    assert like(a).json() == r.json()
    assert db.likes.count_documents({"project_id": "p1", "cluster_id": "c1"}) == 1
    assert flags(a) == {"c1": (True, True), "c2": (False, False)}
    gone = like(a, method="delete")
    assert gone.status_code == 200 and gone.json()["liked"] is False
    assert like(a, method="delete").json()["liked"] is False
    assert db.likes.count_documents({}) == 0
    assert flags(a)["c1"] == (False, True)  # seen stays


def test_like_is_owner_only_and_story_must_be_shown(db, two):
    a, b = two
    setup(db)
    assert like(b).status_code == 404  # public project, not the owner
    assert like(b, method="delete").status_code == 404
    assert db.likes.count_documents({}) == 0
    assert like(a, "missing").status_code == 404
    seed_story(db, "c9")  # real story, never shown to this project
    assert like(a, "c9").status_code == 404
    assert like(a, pid="nope").status_code == 404
    assert api(db).put("/api/v1/projects/p1/stories/c1/like").status_code == 401


def test_a_like_never_adds_a_source_and_is_private(db, two):
    a, b = two
    setup(db)
    like(a)
    assert db.project_sources.count_documents({}) == 0
    assert db.reactions.count_documents({}) == 0
    assert flags(b)["c1"] == (False, False)  # bob reads the public feed: no trace of alice's like
    assert "like" not in b.get("/api/v1/projects/p1/feed").text.replace('"liked"', "")


def test_seen_is_idempotent_per_caller_and_a_reader_may_mark_it(db, two):
    a, b = two
    setup(db)
    assert seen_call(a).status_code == 204
    assert seen_call(a).status_code == 204
    assert db.seen.count_documents({"user_id": "alice", "cluster_id": "c1"}) == 1
    assert flags(a) == {"c1": (False, True), "c2": (False, False)}
    assert flags(b)["c1"] == (False, False)
    assert seen_call(b, "c2").status_code == 204  # public project: readable is enough
    assert seen_call(a, "missing").status_code == 404
    db.projects.update_one({"_id": "p1"}, {"$set": {"visibility": "private"}})
    assert seen_call(b).status_code == 404


def test_reactions_mark_seen(db, two):
    a, _ = two
    setup(db)
    assert react(a, "add", "c1").json()["seen"] is True
    assert react(a, "reject", "c2").json()["seen"] is True
    assert db.seen.count_documents({"user_id": "alice"}) == 2


def test_unread_counts_todays_entries_not_seen(db, two):
    a, b = two
    setup(db)
    add_project(db, "p2", "اقتصاد و بازار ارز", user_id="alice")
    seed_entry(db, "p1", "c1", day="2026-01-01")  # an old day never counts
    unread = lambda c: {p["id"]: p["unread"] for p in c.get("/api/v1/projects").json()}  # noqa: E731
    assert unread(a) == {"p1": 2, "p2": 0}
    seen_call(a, "c1")
    assert unread(a) == {"p1": 1, "p2": 0}
    seen_call(a, "c1")
    assert unread(a)["p1"] == 1
    like(a, "c2")
    assert unread(a)["p1"] == 0
    assert b.get("/api/v1/projects").json() == []


def combined_setup(db):
    add_project(db, "p1", "هوش مصنوعی و مدل زبانی", user_id="alice")
    add_project(db, "p2", "اقتصاد و بازار ارز", user_id="alice")
    for cid in ("c1", "c2", "c3"):
        seed_story(db, cid)
    seed_entry(db, "p1", "c1", score=0.4)
    seed_entry(db, "p1", "c2", score=0.9)
    seed_entry(db, "p2", "c1", score=0.7)  # the same story as in p1, scored higher here
    seed_entry(db, "p2", "c3", score=0.7)


def test_combined_feed_merges_projects_and_removes_duplicate(db, two):
    a, _ = two
    combined_setup(db)
    r = a.get("/api/v1/feed")
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"day", "status", "entries"}
    assert body["day"] == today() and body["status"] == "ready"
    entries = body["entries"]
    assert [e["story_id"] for e in entries] == ["c2", "c1", "c3"]  # score, then story id
    assert all(set(e) == ENTRY_KEYS | {"projects"} for e in entries)
    by_story = {e["story_id"]: e for e in entries}
    # the project whose entry is shown comes first, so a like goes where its flag is read
    assert [p["id"] for p in by_story["c1"]["projects"]] == ["p2", "p1"]
    assert set(by_story["c1"]["projects"][0]) == {"id", "title"}
    assert [p["id"] for p in by_story["c2"]["projects"]] == ["p1"]
    assert BODY not in r.text and "secret-internal" not in r.text


def test_combined_feed_skips_projects_left_out_and_other_users(db, two):
    a, b = two
    combined_setup(db)
    add_project(db, "p3", "ورزش", user_id="bob")
    seed_entry(db, "p3", "c2", score=1.0)
    seed_entry(db, "p3", "c3", score=1.0)
    db.projects.update_one({"_id": "p2"}, {"$set": {"settings": {"in_all_feed": False}}})
    db.projects.update_one({"_id": "p1"}, {"$set": {"settings": {}}})  # missing key: included
    entries = a.get("/api/v1/feed").json()["entries"]
    assert [e["story_id"] for e in entries] == ["c2", "c1"]
    assert all([p["id"] for p in e["projects"]] == ["p1"] for e in entries)
    mine = b.get("/api/v1/feed").json()["entries"]
    assert [e["story_id"] for e in mine] == ["c2", "c3"]
    assert all([p["id"] for p in e["projects"]] == ["p3"] for e in mine)


def test_combined_feed_status_day_and_validation(db, two):
    a, b = two
    add_project(db, "p1", "هوش مصنوعی و مدل زبانی", user_id="alice")
    assert a.get("/api/v1/feed").json()["status"] == "not_run"
    assert b.get("/api/v1/feed").json() == {"day": today(), "status": "not_run", "entries": []}
    seed_job(db, ["p1"])
    assert a.get("/api/v1/feed").json()["status"] == "empty"
    seed_story(db, "c1")
    seed_entry(db, "p1", "c1", day="2026-01-01")
    r = a.get("/api/v1/feed?day=2026-01-01").json()
    assert r["status"] == "ready" and len(r["entries"]) == 1
    assert a.get("/api/v1/feed?day=nope").status_code == 422
    assert a.get("/api/v1/feed?day=2026-13-40").status_code == 422


def test_combined_feed_liked_and_seen_are_the_callers(db, two):
    a, b = two
    combined_setup(db)
    like(a, "c2")
    flags_of = lambda c: {  # noqa: E731
        e["story_id"]: (e["liked"], e["seen"]) for e in c.get("/api/v1/feed").json()["entries"]
    }
    assert flags_of(a)["c2"] == (True, True)
    assert flags_of(b) == {}


def test_story_route(db, two):
    a, b = two
    setup(db)
    seed_entry(db, "p1", "c1", day="2026-01-01", title="خبر قدیمی")
    r = a.get("/api/v1/projects/p1/stories/c1")
    assert r.status_code == 200
    assert set(r.json()) == ENTRY_KEYS
    assert r.json()["story_id"] == "c1" and r.json()["title"] == "خبر آزمایشی"  # newest day
    assert BODY not in r.text and "secret-internal" not in r.text
    assert a.get("/api/v1/projects/p1/stories/nope").status_code == 404
    assert a.get("/api/v1/projects/zzz/stories/c1").status_code == 404
    assert b.get("/api/v1/projects/p1/stories/c1").status_code == 200  # public: readable
    db.projects.update_one({"_id": "p1"}, {"$set": {"visibility": "private"}})
    assert b.get("/api/v1/projects/p1/stories/c1").status_code == 404


ITEM_KEYS = {"title", "url", "published_at", "image", "kind", "story_id", "picked"}


def seed_items(db, n=3):
    source_id = db.project_sources.find_one({"project_id": "p1"})["source_id"]
    for i in range(n):
        db.items.insert_one(
            {
                "_id": f"it{i}",
                "url": f"https://news.example/it{i}",
                "title": f"مورد {i}",
                "text": BODY,
                "source_id": source_id,
                "published_at": NOW + timedelta(minutes=i),
                "fetched_at": NOW,
                "image_url": f"https://news.example/{i}.jpg" if i == 2 else None,
                "kind": "video" if i == 1 else None,
                "cluster_id": f"c{i}" if i < 2 else None,
            }
        )


def test_source_items(db, two):
    a, b = two
    add_project(db, "p1", "هوش مصنوعی و مدل زبانی", ["https://feeds.example/rss"], user_id="alice")
    ref = db.project_sources.find_one({"project_id": "p1"})["_id"]
    seed_items(db)
    seed_story(db, "c0")
    seed_entry(db, "p1", "c0")
    seed_entry(db, "p2", "c1")  # another project's entry does not make c1 picked here
    r = a.get(f"/api/v1/projects/p1/sources/{ref}/items")
    assert r.status_code == 200
    rows = r.json()
    assert [x["title"] for x in rows] == ["مورد 2", "مورد 1", "مورد 0"]  # newest first
    assert all(set(x) == ITEM_KEYS for x in rows)
    assert rows[0]["image"] == "https://news.example/2.jpg" and rows[0]["kind"] == "article"
    assert rows[1]["kind"] == "video" and rows[1]["story_id"] == "c1"
    assert rows[0]["story_id"] is None
    assert [x["picked"] for x in rows] == [False, False, True]
    assert rows[0]["published_at"].startswith("2026-11-12T06:02:00")
    assert BODY not in r.text and '"text"' not in r.text
    assert b.get(f"/api/v1/projects/p1/sources/{ref}/items").status_code == 200  # public
    db.projects.update_one({"_id": "p1"}, {"$set": {"visibility": "private"}})
    assert b.get(f"/api/v1/projects/p1/sources/{ref}/items").status_code == 404


def test_source_items_limit_and_foreign_source(db, two):
    a, _ = two
    add_project(db, "p1", "هوش مصنوعی و مدل زبانی", ["https://feeds.example/rss"], user_id="alice")
    add_project(db, "p2", "اقتصاد و بازار ارز", ["https://feeds.example/rss"], user_id="alice")
    ref = db.project_sources.find_one({"project_id": "p1"})["_id"]
    other = db.project_sources.find_one({"project_id": "p2"})["_id"]
    seed_items(db)
    base = f"/api/v1/projects/p1/sources/{ref}/items"
    assert len(a.get(base).json()) == 3
    assert len(a.get(base + "?limit=2").json()) == 2
    assert a.get(base + "?limit=1").status_code == 200
    assert a.get(base + "?limit=50").status_code == 200
    for bad in ("0", "51", "x"):
        assert a.get(base + f"?limit={bad}").status_code == 422
    assert a.get(f"/api/v1/projects/p1/sources/{other}/items").status_code == 404  # p2's source
    assert a.get("/api/v1/projects/p1/sources/nope/items").status_code == 404
    db.project_sources.insert_one(
        {"_id": "p1:art", "project_id": "p1", "kind": "item", "url": "https://x.example/a"}
    )
    assert a.get("/api/v1/projects/p1/sources/p1:art/items").status_code == 404  # not an rss source
