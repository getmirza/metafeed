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
