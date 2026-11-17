from datetime import UTC, datetime

from fastapi.testclient import TestClient
from usso import UserData

from metafeed.api.app import create_app
from metafeed.config import load_settings
from metafeed.projects import upsert_project, upsert_user

NOW = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)
TODAY = datetime.now(UTC).date().isoformat()


def _client(db, user="alice"):
    def usso(request):
        uid = request.headers.get("x-user")
        return UserData(sub=uid, user_id=uid, user_name=uid) if uid else None

    return TestClient(create_app(load_settings({}), db, usso=usso)), {"x-user": user}


def _story(db, project, cid, kind, minute, user="alice"):
    db.clusters.update_one({"_id": cid}, {"$set": {"summary": "s", "rep_text": "x"}}, upsert=True)
    db.feed_entries.insert_one(
        {
            "_id": f"{project}:today:{cid}",
            "project_id": project,
            "cluster_id": cid,
            "day": "2026-11-16",
            "links": [],
            "title": f"عنوان {cid}",
            "summary": "خلاصه",
            "why_fa": "چون",
            "outside": False,
            "origin": "project",
            "reaction": kind,
        }
    )
    db.reactions.insert_one(
        {
            "_id": f"{project}:{cid}",
            "user_id": user,
            "project_id": project,
            "cluster_id": cid,
            "kind": kind,
            "updated_at": datetime(2026, 11, 16, 10, minute, tzinfo=UTC),
        }
    )


def _seed(db):
    for u in ("alice", "bob"):
        upsert_user(db, u, u, NOW)
    upsert_project(db, "p1", "alice", "پروژه یک", "الف", NOW)
    upsert_project(db, "p2", "alice", "پروژه دو", "ب", NOW)
    upsert_project(db, "pb", "bob", "پروژهٔ بوب", "ج", NOW)
    _story(db, "p1", "c1", "add", 1)
    _story(db, "p2", "c2", "add", 3)
    _story(db, "p1", "c3", "reject", 5)
    _story(db, "p1", "c4", "add", 2)
    _story(db, "pb", "c5", "add", 4, user="bob")


def test_saved_lists_only_own_add_reactions_newest_first(db):
    _seed(db)
    client, headers = _client(db)

    body = client.get("/api/v1/saved", headers=headers).json()

    assert [e["story_id"] for e in body["entries"]] == ["c2", "c4", "c1"]
    first = body["entries"][0]
    assert first["project"] == {"id": "p2", "title": "پروژه دو"}
    assert first["saved_at"].startswith("2026-11-16T10:03")
    assert first["title"] == "عنوان c2"
    assert "rep_text" not in first


def test_saved_filters_by_project_and_ignores_foreign_project(db):
    _seed(db)
    client, headers = _client(db)

    ids = [
        e["story_id"]
        for e in client.get("/api/v1/saved?project_id=p1", headers=headers).json()["entries"]
    ]
    assert ids == ["c4", "c1"]
    assert client.get("/api/v1/saved?project_id=pb", headers=headers).json()["entries"] == []
    bob, bob_headers = _client(db, "bob")
    assert [
        e["story_id"] for e in bob.get("/api/v1/saved", headers=bob_headers).json()["entries"]
    ] == ["c5"]


def test_saved_paging_with_limit_and_before(db):
    _seed(db)
    client, headers = _client(db)

    page1 = client.get("/api/v1/saved?limit=2", headers=headers).json()["entries"]
    assert [e["story_id"] for e in page1] == ["c2", "c4"]
    before = page1[-1]["saved_at"]
    page2 = client.get("/api/v1/saved", params={"limit": 2, "before": before}, headers=headers)
    assert [e["story_id"] for e in page2.json()["entries"]] == ["c1"]
    assert client.get("/api/v1/saved?limit=0", headers=headers).status_code == 422
    assert client.get("/api/v1/saved?before=zzz", headers=headers).status_code == 422
    assert client.get("/api/v1/saved").status_code == 401


def test_usage_counts_ask_rewrite_and_assist_of_today_only(db):
    _seed(db)
    client, headers = _client(db)
    assert client.get("/api/v1/me/usage", headers=headers).json() == {"used": 0, "cap": 30}
    for kind in ("ask", "rewrite", "assist"):
        db.user_calls.insert_one({"user_id": "alice", "day": TODAY, "kind": kind, "cost": 0.0})
    db.user_calls.insert_one({"user_id": "alice", "day": "2020-01-01", "kind": "ask", "cost": 0})
    db.user_calls.insert_one({"user_id": "bob", "day": TODAY, "kind": "ask", "cost": 0.0})

    assert client.get("/api/v1/me/usage", headers=headers).json() == {"used": 3, "cap": 30}
    assert client.get("/api/v1/me/usage").status_code == 401
