"""A project is a Mirza library; keeping a story saves its link there (fake library server)."""

import json
import re

import httpx
import pytest
from fastapi.testclient import TestClient
from test_api_feed import react, setup
from test_api_projects import TOPIC
from usso import UserData

from metafeed.api.app import create_app
from metafeed.config import load_settings

BASE = "http://library.test/api/ai/v1"


class FakeLibrary:
    """The Mirza library API in memory. The token `T-<user>` belongs to that user."""

    def __init__(self):
        self.libraries: dict[str, dict] = {}
        self.sources: dict[str, dict] = {}
        self.calls: list[tuple[str, str, str]] = []  # method, path, user
        self.down = False
        self.refuse_with: int | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        auth = request.headers.get("authorization", "")
        user = auth.removeprefix("Bearer T-") if auth.startswith("Bearer T-") else None
        path = request.url.path.removeprefix("/api/ai/v1/library")
        self.calls.append((request.method, path, user))
        if self.down:
            raise httpx.ConnectTimeout("down")
        if user is None:
            return httpx.Response(401)
        if self.refuse_with:
            return httpx.Response(self.refuse_with)
        body = json.loads(request.content) if request.content else {}
        if request.method == "POST" and path == "/libraries":
            lid = f"lib-{len(self.libraries) + 1}"
            self.libraries[lid] = {"name": body["name"], "archived": False, "owner": user}
            return httpx.Response(201, json={"id": lid, **self.libraries[lid]})
        if m := re.fullmatch(r"/libraries/([^/]+)", path):
            lib = self.libraries.get(m[1])
            if lib is None or lib["owner"] != user:
                return httpx.Response(404)
            lib.update({k: v for k, v in body.items() if v is not None})
            return httpx.Response(200, json={"id": m[1], **lib})
        if m := re.fullmatch(r"/sources/by-ref/(.+)", path):
            lib = self.libraries.get(body["library_id"])
            if lib is None or lib["owner"] != user:
                return httpx.Response(404)
            existing = next((i for i, s in self.sources.items() if s["ref"] == m[1]), None)
            sid = existing or f"src-{len(self.sources) + 1}"
            self.sources[sid] = {"ref": m[1], "owner": user, **body}
            return httpx.Response(200, json={"id": sid})
        if m := re.fullmatch(r"/sources/([^/]+)", path):
            if request.method == "DELETE":
                src = self.sources.get(m[1])
                if src is None or src["owner"] != user:
                    return httpx.Response(404)
                del self.sources[m[1]]
                return httpx.Response(204)
        return httpx.Response(404)

    def kept(self) -> list[str]:
        return sorted(s["url"] for s in self.sources.values())


@pytest.fixture
def lib():
    return FakeLibrary()


def make_client(db, lib, base=BASE):
    def usso(request):
        uid = request.headers.get("x-user")
        return UserData(sub=uid, user_id=uid, user_name=uid) if uid else None

    settings = load_settings({"METAFEED_LIBRARY_BASE_URL": base})
    app = create_app(settings, db, usso=usso, library_transport=httpx.MockTransport(lib))
    return TestClient(app)


class As:
    def __init__(self, client, uid, token=True):
        self.client, self.headers = client, {"x-user": uid}
        if token:
            self.headers["authorization"] = f"Bearer T-{uid}"

    def __getattr__(self, name):
        def call(*a, **kw):
            return getattr(self.client, name)(*a, headers=self.headers, **kw)

        return call


@pytest.fixture
def alice(db, lib):
    return As(make_client(db, lib), "alice")


def new_project(a, title="پروژه آزمایشی"):
    r = a.post("/api/v1/projects", json={"title": title, "topic": TOPIC})
    assert r.status_code == 201
    return r.json()["id"]


def keep(a, kind="add", story="c1", pid="p1"):
    return react(a, kind, story, pid)


def test_create_makes_a_library_named_after_the_project(db, lib, alice):
    pid = new_project(alice)
    assert db.projects.find_one({"_id": pid})["library_id"] == "lib-1"
    assert lib.libraries["lib-1"]["name"] == "پروژه آزمایشی"
    assert lib.libraries["lib-1"]["owner"] == "alice"
    assert db.library_outbox.count_documents({}) == 0


def test_rename_renames_the_library(db, lib, alice):
    pid = new_project(alice)
    alice.patch(f"/api/v1/projects/{pid}", json={"title": "نام تازه"})
    assert lib.libraries["lib-1"]["name"] == "نام تازه"
    alice.patch(f"/api/v1/projects/{pid}", json={"topic": TOPIC + " بیشتر"})
    assert [c for c in lib.calls if c[0] == "PATCH"] == [("PATCH", "/libraries/lib-1", "alice")]


def test_delete_archives_the_library_and_keeps_its_links(db, lib, alice):
    setup(db)
    keep(alice)
    assert alice.delete("/api/v1/projects/p1").status_code == 204
    assert lib.libraries["lib-1"]["archived"] is True
    assert lib.kept() == ["https://news.example/c1"]  # user content stays
    assert not any(c[0] == "DELETE" for c in lib.calls)


def test_keep_saves_the_link_with_a_fixed_ref(db, lib, alice):
    setup(db)
    assert keep(alice).status_code == 200
    (src,) = lib.sources.values()
    assert src["ref"] == "metafeed-p1-c1"
    assert (src["kind"], src["origin"], src["state"]) == ("link", "metafeed", "synced")
    assert src["url"] == "https://news.example/c1" and src["title"] == "خبر آزمایشی"
    assert src["library_id"] == db.projects.find_one({"_id": "p1"})["library_id"]
    assert db.reactions.find_one({"_id": "p1:c1"})["library_source_id"] == "src-1"
    keep(alice)  # a repeat is safe
    assert len(lib.sources) == 1


def test_reject_after_keep_removes_the_link(db, lib, alice):
    setup(db)
    keep(alice)
    keep(alice, "reject")
    assert lib.sources == {}
    assert "library_source_id" not in db.reactions.find_one({"_id": "p1:c1"})
    keep(alice, "reject")  # nothing more to send
    assert [c[0] for c in lib.calls].count("DELETE") == 1


def test_unkeep_removes_the_link(db, lib, alice):
    setup(db)
    keep(alice)
    db.reactions.update_one({"_id": "p1:c1"}, {"$set": {"kind": "reject"}})  # the kept mark is gone
    app = alice.client.app.state.library
    app.story_changed("alice", "p1", "c1")
    app.flush("alice", {"Authorization": "Bearer T-alice"})
    assert lib.sources == {}


def test_old_project_gets_a_library_on_its_next_keep(db, lib, alice):
    setup(db)  # made without the sync: no library_id
    assert "library_id" not in db.projects.find_one({"_id": "p1"})
    keep(alice)
    assert db.projects.find_one({"_id": "p1"})["library_id"] == "lib-1"
    assert lib.libraries["lib-1"]["name"] == "p1" and len(lib.sources) == 1


def test_old_project_gets_a_library_on_rename(db, lib, alice):
    setup(db)
    alice.patch("/api/v1/projects/p1", json={"title": "عنوان تازه"})
    assert lib.libraries["lib-1"]["name"] == "عنوان تازه"


def test_failure_goes_to_the_outbox_and_the_user_still_succeeds(db, lib, alice):
    setup(db)
    lib.down = True
    assert keep(alice).status_code == 200
    assert db.reactions.find_one({"_id": "p1:c1"})["kind"] == "add"
    (row,) = db.library_outbox.find()
    assert (row["op"], row["status"], row["attempts"], row["last_error"]) == (
        "story",
        "pending",
        1,
        "ConnectTimeout",
    )
    assert "T-alice" not in json.dumps(row, default=str)


def test_outbox_is_retried_on_the_next_request_of_the_same_user(db, lib, alice):
    setup(db)
    lib.down = True
    keep(alice)
    lib.down = False
    assert alice.get("/api/v1/me").status_code == 200
    assert db.library_outbox.count_documents({}) == 0
    assert lib.kept() == ["https://news.example/c1"]


def test_outbox_waits_without_a_token_and_other_users_cannot_flush_it(db, lib, alice):
    setup(db)
    lib.down = True
    keep(alice)
    lib.down = False
    client = alice.client
    As(client, "bob").get("/api/v1/me")  # another user's request
    As(client, "alice", token=False).get("/api/v1/me")  # no token: nothing to send with
    assert db.library_outbox.count_documents({}) == 1 and lib.sources == {}
    As(client, "alice").get("/api/v1/me")
    assert db.library_outbox.count_documents({}) == 0 and len(lib.sources) == 1


def test_cookie_and_api_key_are_forwarded_as_the_user_sent_them(db, lib):
    c = make_client(db, lib)
    r = c.post(
        "/api/v1/projects",
        json={"title": "کوکی", "topic": TOPIC},
        headers={"x-user": "carol"},
        cookies={"usso-access-token": "T-carol"},
    )
    assert r.status_code == 201 and lib.libraries["lib-1"]["owner"] == "carol"


def test_no_token_keeps_the_entry_and_sends_nothing(db, lib, alice):
    setup(db)
    keep_no_token = As(alice.client, "alice", token=False)
    keep(keep_no_token)
    assert db.library_outbox.count_documents({"status": "pending"}) == 1
    assert lib.calls == []


def test_refusal_is_marked_failed_and_not_retried(db, lib, alice):
    setup(db)
    lib.refuse_with = 422
    keep(alice)
    assert db.library_outbox.find_one()["status"] == "failed"
    lib.refuse_with = None
    alice.get("/api/v1/me")
    assert lib.sources == {}  # a failed entry is not sent again until the story changes
    keep(alice)
    assert len(lib.sources) == 1 and db.library_outbox.count_documents({}) == 0


def test_sync_is_off_when_the_setting_is_empty(db, lib):
    a = As(make_client(db, lib, base=""), "alice")
    setup(db)
    pid = new_project(a)
    keep(a)
    a.patch(f"/api/v1/projects/{pid}", json={"title": "نام تازه"})
    a.delete(f"/api/v1/projects/{pid}")
    assert lib.calls == [] and db.library_outbox.count_documents({}) == 0
    assert "library_id" not in db.projects.find_one({"_id": "p1"})


def test_other_users_cannot_touch_it(db, lib, alice):
    setup(db)
    bob = As(alice.client, "bob")
    keep(alice)
    before = list(lib.calls)
    assert keep(bob, "reject").status_code == 404
    assert bob.patch("/api/v1/projects/p1", json={"title": "دزدی"}).status_code == 404
    assert bob.delete("/api/v1/projects/p1").status_code == 404
    assert lib.calls == before and db.library_outbox.count_documents({}) == 0
    assert lib.libraries["lib-1"]["name"] == "p1" and not lib.libraries["lib-1"]["archived"]


def test_an_outbox_entry_is_not_run_for_a_project_the_user_does_not_own(db, lib, alice):
    setup(db)  # alice's project
    sync = alice.client.app.state.library
    sync.story_changed("bob", "p1", "c1")
    sync.flush("bob", {"Authorization": "Bearer T-bob"})
    assert lib.calls == [] and db.library_outbox.count_documents({}) == 0


def test_every_sync_is_logged_without_the_token(db, lib, alice, capsys):
    setup(db)
    keep(alice)
    out = capsys.readouterr().out
    line = next(json.loads(x) for x in out.splitlines() if '"stage": "library"' in x)
    assert (line["user_id"], line["project_id"], line["op"], line["result"]) == (
        "alice",
        "p1",
        "story",
        "saved",
    )
    assert "T-alice" not in out
