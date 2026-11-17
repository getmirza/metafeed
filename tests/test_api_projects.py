import pytest
from fastapi.testclient import TestClient
from helpers import NOW, add_project, add_source
from usso import UserData

from metafeed import fetch
from metafeed.api.app import create_app
from metafeed.config import load_settings

TOPIC = "مدل‌های زبانی و هوش مصنوعی"
PUBLIC_IP = "93.184.216.34"


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch):
    """No real DNS: names resolve from a table; unknown names do not resolve."""
    table = {
        "example.com": [PUBLIC_IP],
        "localhost": ["127.0.0.1"],
        "internal.test": ["10.0.0.5"],
        "mixed.test": [PUBLIC_IP, "192.168.1.1"],
    }

    def resolve(host):
        if host in table:
            return table[host]
        if host[0].isdigit() or ":" in host:
            return [host]
        raise OSError("no such host")

    monkeypatch.setattr(fetch, "_resolve", resolve)


def api(db):
    """A client per user: the signed-in user is read from the `x-user` header."""

    def usso(request):
        uid = request.headers.get("x-user")
        return UserData(sub=uid, user_id=uid, user_name=uid) if uid else None

    return TestClient(create_app(load_settings({}), db, usso=usso))


def as_user(client, uid):
    class Wrapped:
        def __getattr__(self, name):
            def call(*a, **kw):
                kw["headers"] = {"x-user": uid}
                return getattr(client, name)(*a, **kw)

            return call

    return Wrapped()


@pytest.fixture
def two(db):
    c = api(db)
    return as_user(c, "alice"), as_user(c, "bob")


def make(client, **over):
    body = {"title": "پروژه آزمایشی", "topic": TOPIC, **over}
    return client.post("/api/v1/projects", json=body)


def test_requires_sign_in(db):
    assert api(db).get("/api/v1/projects").status_code == 401
    assert api(db).get("/api/v1/catalog").status_code == 401


def test_create_list_get(db, two):
    a, _ = two
    r = make(a)
    assert r.status_code == 201
    p = r.json()
    assert p["visibility"] == "public" and p["sources"] == [] and p["source_count"] == 0
    assert db.projects.find_one({"_id": p["id"]})["user_id"] == "alice"
    assert a.get("/api/v1/projects").json() == [
        {**{k: p[k] for k in ("id", "title", "topic", "visibility", "source_count")}, "unread": 0}
    ]
    assert a.get(f"/api/v1/projects/{p['id']}").json()["title"] == "پروژه آزمایشی"


def test_ids_are_unique_and_url_safe(two):
    a, _ = two
    ids = {make(a).json()["id"] for _ in range(10)}
    assert len(ids) == 10
    assert all(i.isalnum() for i in ids)


@pytest.mark.parametrize(
    "over",
    [
        {"title": "ab"},
        {"title": "x" * 81},
        {"topic": "کوتاه"},
        {"topic": "y" * 501},
        {"visibility": "secret"},
        {"title": "   a   "},
    ],
)
def test_create_validation_is_422_persian(two, over):
    r = make(two[0], **over)
    assert r.status_code == 422
    assert r.json()["error"] == "invalid_request" and r.json()["message"]


def test_project_limit(two):
    a, b = two
    for _ in range(10):
        assert make(a).status_code == 201
    r = make(a)
    assert r.status_code == 409 and r.json()["error"] == "too_many_projects"
    assert make(b).status_code == 201


def test_patch_owner_and_topic_clears_terms_cache(db, two):
    a, _ = two
    pid = make(a).json()["id"]
    db.projects.update_one({"_id": pid}, {"$set": {"terms_cache": {"x": 1}}})
    r = a.patch(f"/api/v1/projects/{pid}", json={"visibility": "private"})
    assert r.status_code == 200 and r.json()["visibility"] == "private"
    assert "terms_cache" in db.projects.find_one({"_id": pid})  # topic unchanged: cache stays
    r = a.patch(f"/api/v1/projects/{pid}", json={"topic": "موضوع تازه برای آزمایش"})
    assert r.json()["topic"] == "موضوع تازه برای آزمایش"
    assert "terms_cache" not in db.projects.find_one({"_id": pid})
    assert a.patch(f"/api/v1/projects/{pid}", json={"title": "a"}).status_code == 422


def test_other_users_cannot_write(db, two):
    a, b = two
    pid = make(a).json()["id"]
    assert b.patch(f"/api/v1/projects/{pid}", json={"title": "هک شده"}).status_code == 404
    assert b.delete(f"/api/v1/projects/{pid}").status_code == 404
    r = b.post(
        f"/api/v1/projects/{pid}/sources", json={"kind": "rss", "url": "https://example.com/f"}
    )
    assert r.status_code == 404
    assert b.delete(f"/api/v1/projects/{pid}/sources/anything").status_code == 404
    project = db.projects.find_one({"_id": pid})
    assert project["title"] == "پروژه آزمایشی"
    assert db.project_sources.count_documents({}) == 0


def test_public_readable_private_hidden_and_not_in_list(two):
    a, b = two
    pub = make(a).json()["id"]
    priv = make(a, visibility="private").json()["id"]
    assert b.get(f"/api/v1/projects/{pub}").status_code == 200
    r = b.get(f"/api/v1/projects/{priv}")
    assert r.status_code == 404 and r.json()["error"] == "not_found"
    assert b.get("/api/v1/projects").json() == []
    assert b.get("/api/v1/projects/nope").status_code == 404


def test_add_and_remove_sources(db, two):
    a, _ = two
    pid = make(a).json()["id"]
    r = a.post(
        f"/api/v1/projects/{pid}/sources",
        json={"kind": "rss", "url": "https://example.com/feed.xml"},
    )
    assert r.status_code == 201
    src = r.json()
    assert src["kind"] == "rss" and src["url"] == "https://example.com/feed.xml"
    # same URL again: no duplicate
    a.post(
        f"/api/v1/projects/{pid}/sources",
        json={"kind": "rss", "url": "https://EXAMPLE.com/feed.xml/"},
    )
    r = a.post(
        f"/api/v1/projects/{pid}/sources", json={"kind": "item", "url": "https://example.com/a1"}
    )
    assert r.status_code == 201
    detail = a.get(f"/api/v1/projects/{pid}").json()
    assert detail["source_count"] == 2 and len(detail["sources"]) == 2
    assert a.get("/api/v1/projects").json()[0]["source_count"] == 2
    assert a.delete(f"/api/v1/projects/{pid}/sources/{src['id']}").status_code == 204
    assert a.delete(f"/api/v1/projects/{pid}/sources/{src['id']}").status_code == 404
    assert a.get(f"/api/v1/projects/{pid}").json()["source_count"] == 1
    assert db.sources.count_documents({}) == 1  # the shared feed record stays


def test_cannot_delete_a_source_of_another_project(two):
    a, _ = two
    p1, p2 = make(a).json()["id"], make(a).json()["id"]
    ref = a.post(
        f"/api/v1/projects/{p1}/sources", json={"kind": "rss", "url": "https://example.com/f"}
    ).json()["id"]
    assert a.delete(f"/api/v1/projects/{p2}/sources/{ref}").status_code == 404
    assert a.get(f"/api/v1/projects/{p1}").json()["source_count"] == 1


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/f",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "https://",
        "not a url",
        "http://localhost/feed",
        "http://127.0.0.1/feed",
        "http://[::1]/feed",
        "http://[::ffff:127.0.0.1]/feed",
        "http://169.254.169.254/latest",
        "http://10.1.2.3/feed",
        "http://internal.test/feed",
        "http://mixed.test/feed",
        "http://224.0.0.1/feed",
        "http://unknown.invalid/feed",
    ],
)
def test_unsafe_urls_refused(db, two, url):
    a, _ = two
    pid = make(a).json()["id"]
    r = a.post(f"/api/v1/projects/{pid}/sources", json={"kind": "rss", "url": url})
    assert r.status_code == 422 and r.json()["error"] == "url_not_allowed"
    assert db.project_sources.count_documents({}) == 0


def test_source_limit(two):
    a, _ = two
    pid = make(a).json()["id"]
    for i in range(30):
        r = a.post(
            f"/api/v1/projects/{pid}/sources",
            json={"kind": "item", "url": f"https://example.com/a{i}"},
        )
        assert r.status_code == 201
    r = a.post(
        f"/api/v1/projects/{pid}/sources", json={"kind": "item", "url": "https://example.com/extra"}
    )
    assert r.status_code == 409 and r.json()["error"] == "too_many_sources"
    # an existing URL is still accepted (idempotent)
    r = a.post(
        f"/api/v1/projects/{pid}/sources", json={"kind": "item", "url": "https://example.com/a1"}
    )
    assert r.status_code == 201


def test_delete_removes_only_that_projects_records(db, two):
    a, b = two
    keep = make(a).json()["id"]
    gone = make(a).json()["id"]
    for pid in (keep, gone):
        a.post(
            f"/api/v1/projects/{pid}/sources",
            json={"kind": "rss", "url": "https://example.com/shared"},
        )
        db.reactions.insert_one(
            {"_id": f"{pid}:c1", "project_id": pid, "cluster_id": "c1", "kind": "add"}
        )
        db.judgments.insert_one({"_id": f"{pid}:c1", "project_id": pid, "cluster_id": "c1"})
        db.feed_entries.insert_one(
            {"_id": f"{pid}:d:c1", "project_id": pid, "day": "d", "cluster_id": "c1"}
        )
        db.shown.insert_one({"_id": f"{pid}:c1", "project_id": pid, "cluster_id": "c1"})
        db.judge_usage.insert_one({"_id": f"{pid}:d", "project_id": pid, "day": "d"})
    db.items.insert_one({"_id": "i1", "url": "https://example.com/x"})
    db.clusters.insert_one({"_id": "c1"})
    assert a.delete(f"/api/v1/projects/{gone}").status_code == 204
    for coll in (
        "project_sources",
        "reactions",
        "judgments",
        "feed_entries",
        "shown",
        "judge_usage",
    ):
        assert db[coll].count_documents({"project_id": gone}) == 0, coll
        assert db[coll].count_documents({"project_id": keep}) == 1, coll
    assert db.projects.count_documents({"_id": gone}) == 0
    assert db.projects.count_documents({"_id": keep}) == 1
    assert db.items.count_documents({}) == 1 and db.clusters.count_documents({}) == 1
    assert db.sources.count_documents({}) == 1  # shared feed stays
    assert a.get(f"/api/v1/projects/{gone}").status_code == 404


def test_catalog_lists_enabled_feeds_only(db, two):
    add_source(db, "cat-on", "rss", "https://example.com/on", catalog=True)
    add_source(db, "cat-off", "rss", "https://example.com/off", enabled=False, catalog=True)
    add_source(db, "user-feed", "rss", "https://example.com/mine")
    add_project(db, "p0", TOPIC, ["https://example.com/mine"], user_id="alice")
    r = two[1].get("/api/v1/catalog")
    assert r.status_code == 200
    assert r.json() == [
        {"id": "cat-on", "title": "cat-on", "url": "https://example.com/on", "lang": "fa"}
    ]
    assert NOW  # helpers imported for fixtures


@pytest.mark.parametrize(
    "ip,ok",
    [
        (PUBLIC_IP, True),
        ("127.0.0.1", False),
        ("10.0.0.1", False),
        ("172.16.0.1", False),
        ("192.168.0.1", False),
        ("169.254.1.1", False),
        ("100.64.0.1", False),
        ("0.0.0.0", False),  # noqa: S104
        ("240.0.0.1", False),
        ("224.0.0.1", False),
        ("::1", False),
        ("fe80::1", False),
        ("fc00::1", False),
        ("ff02::1", False),
        ("::ffff:10.0.0.1", False),
        ("2606:4700:4700::1111", True),
    ],
)
def test_is_public_url_addresses(monkeypatch, ip, ok):
    monkeypatch.setattr(fetch, "_resolve", lambda host: [ip])
    assert fetch.is_public_url("https://host.test/x") is ok


# ---------- V04: settings, week numbers, catalog by topic ----------

DEFAULTS = {"outside_enabled": True, "feed_cap": 15, "in_all_feed": True}


def test_settings_defaults_are_filled(two):
    a, _ = two
    created = make(a).json()
    assert created["settings"] == DEFAULTS
    assert a.get(f"/api/v1/projects/{created['id']}").json()["settings"] == DEFAULTS


def test_settings_on_create_and_patch_round_trip(db, two):
    a, _ = two
    pid = make(a, settings={"feed_cap": 5}).json()["id"]
    got = a.get(f"/api/v1/projects/{pid}").json()["settings"]
    assert got == {**DEFAULTS, "feed_cap": 5}
    r = a.patch(f"/api/v1/projects/{pid}", json={"settings": {"outside_enabled": False}})
    assert r.status_code == 200
    assert r.json()["settings"] == {"outside_enabled": False, "feed_cap": 5, "in_all_feed": True}
    # a patch without settings leaves them; only the given keys are stored
    a.patch(f"/api/v1/projects/{pid}", json={"title": "عنوان تازه"})
    assert db.projects.find_one({"_id": pid})["settings"] == {
        "feed_cap": 5,
        "outside_enabled": False,
    }
    a.patch(f"/api/v1/projects/{pid}", json={"settings": {"in_all_feed": False, "feed_cap": 15}})
    assert a.get(f"/api/v1/projects/{pid}").json()["settings"] == {
        "outside_enabled": False,
        "feed_cap": 15,
        "in_all_feed": False,
    }


@pytest.mark.parametrize("cap", [2, 16, 0, -1])
def test_feed_cap_out_of_range_is_422(two, cap):
    a, _ = two
    assert make(a, settings={"feed_cap": cap}).status_code == 422
    pid = make(a).json()["id"]
    assert (
        a.patch(f"/api/v1/projects/{pid}", json={"settings": {"feed_cap": cap}}).status_code == 422
    )


def test_settings_write_is_owner_only(two):
    a, b = two
    pid = make(a).json()["id"]
    r = b.patch(f"/api/v1/projects/{pid}", json={"settings": {"feed_cap": 4}})
    assert r.status_code == 404
    assert a.get(f"/api/v1/projects/{pid}").json()["settings"] == DEFAULTS


def test_week_numbers(db, two):
    from datetime import UTC, datetime, timedelta

    a, _ = two
    pid = make(a).json()["id"]
    now = datetime.now(UTC)
    for sid in ("feed-a", "feed-b"):
        add_source(db, sid, "rss", f"https://example.com/{sid}")
        a.post(
            f"/api/v1/projects/{pid}/sources",
            json={"kind": "rss", "url": f"https://example.com/{sid}"},
        )

    def item(n, sid, days):
        db.items.insert_one(
            {
                "_id": n,
                "url": f"https://example.com/{n}",
                "source_id": sid,
                "fetched_at": now - timedelta(days=days),
            }
        )

    item("i1", "feed-a", 1)
    item("i2", "feed-a", 6)
    item("i3", "feed-a", 9)  # older than a week
    item("i4", "feed-b", 2)
    db.clusters.insert_many(
        [
            {"_id": "c1", "rep_source_id": "feed-a"},
            {"_id": "c2", "rep_source_id": "feed-a"},
            {"_id": "c3", "rep_source_id": "feed-b"},
            {"_id": "c4", "rep_source_id": "feed-a"},
        ]
    )

    def entry(cid, days, project=pid):
        db.feed_entries.insert_one(
            {
                "_id": f"{project}:{cid}:{days}",
                "project_id": project,
                "cluster_id": cid,
                "created_at": now - timedelta(days=days),
            }
        )

    entry("c1", 1)
    entry("c2", 3)
    entry("c3", 2)
    entry("c4", 10)  # older than a week
    entry("c1", 1, project="other")
    for cid, kind, days in (("c1", "add", 1), ("c2", "add", 8), ("c3", "reject", 1)):
        db.reactions.insert_one(
            {
                "_id": f"{pid}:{cid}",
                "project_id": pid,
                "cluster_id": cid,
                "kind": kind,
                "updated_at": now - timedelta(days=days),
            }
        )
    detail = a.get(f"/api/v1/projects/{pid}").json()
    by_url = {s["url"]: s for s in detail["sources"]}
    assert (
        by_url["https://example.com/feed-a"]["week_items"],
        by_url["https://example.com/feed-a"]["week_picked"],
    ) == (2, 2)
    assert (
        by_url["https://example.com/feed-b"]["week_items"],
        by_url["https://example.com/feed-b"]["week_picked"],
    ) == (1, 1)
    assert detail["week"] == {"items": 3, "picked": 3, "saved": 1}


def test_week_numbers_are_zero_for_an_empty_project(two):
    a, _ = two
    d = make(a).json()
    assert d["week"] == {"items": 0, "picked": 0, "saved": 0}


def _catalog_fixture(db):
    for sid, title, kw in (
        ("c-news", "اخبار عمومی", ["خبر", "سیاست"]),
        ("c-ai", "هوش مصنوعی", ["مدل", "زبانی", "AI"]),
        ("c-ai2", "مقالات زبان", ["مدل", "زبانی", "هوش"]),
        ("c-none", "ورزش", ["فوتبال"]),
    ):
        add_source(db, sid, "rss", f"https://example.com/{sid}", catalog=True)
        db.sources.update_one({"_id": sid}, {"$set": {"title": title, "keywords": kw}})


def test_catalog_without_topic_is_unchanged(db, two):
    _catalog_fixture(db)
    rows = two[0].get("/api/v1/catalog").json()
    assert [r["id"] for r in rows] == ["c-ai", "c-ai2", "c-news", "c-none"]
    assert all("match" not in r for r in rows)


def test_catalog_ranked_by_topic(db, two):
    _catalog_fixture(db)
    rows = two[0].get("/api/v1/catalog", params={"topic": "مدل‌های زبانی و هوش مصنوعی"}).json()
    # words: مدلهای(no) زبانی هوش مصنوعی; c-ai: title هوش مصنوعی + زبانی = 3; c-ai2: زبانی, هوش = 2
    assert [(r["id"], r["match"]) for r in rows] == [
        ("c-ai", 3),
        ("c-ai2", 2),
        ("c-news", 0),
        ("c-none", 0),
    ]


def test_catalog_topic_length_is_validated(db, two):
    assert two[0].get("/api/v1/catalog", params={"topic": "کوتاه"}).status_code == 422
    assert two[0].get("/api/v1/catalog", params={"topic": "x" * 501}).status_code == 422


def test_seed_catalog_feeds_have_keywords():
    from pathlib import Path

    import yaml

    data = yaml.safe_load(
        (Path(__file__).parent.parent / "seeds" / "catalog.yaml").read_text("utf-8")
    )
    for feed in data["sources"]:
        assert 5 <= len(feed["keywords"]) <= 10, feed["id"]
