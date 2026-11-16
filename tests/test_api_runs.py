from datetime import UTC, datetime, timedelta

import pytest
from helpers import NOW, add_project, add_source, fetcher_for, mock_client, rss, settings
from test_api_projects import api, as_user, fake_dns  # noqa: F401  (autouse DNS fixture)

from metafeed.db import acquire_lock, release_lock
from metafeed.llm import FakeLLM
from metafeed.runner import STALE_AFTER, process_run_requests

FEED = "https://econ.example/rss.xml"
TEXT = "نرخ دلار در بازار آزاد امروز با افزایش همراه شد و به بالای ۸۰ هزار تومان رسید."


@pytest.fixture
def setup(db):
    add_source(db, "econ", "rss", FEED)
    add_project(db, "p1", "اقتصاد ایران و بازار ارز و دلار", [FEED], user_id="alice")
    c = api(db)
    return db, as_user(c, "alice"), as_user(c, "bob")


def _fetcher():
    return fetcher_for(
        mock_client({FEED: (200, rss([("دلار امروز", "https://econ.example/d", TEXT)]))})
    )


def _process(db, now=NOW, fetcher=None, llm=None):
    return process_run_requests(db, settings(), llm or FakeLLM(), now, fetcher or _fetcher())


def test_queue_and_get(setup):
    db, a, _ = setup
    r = a.post("/api/v1/projects/p1/run")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "queued" and body["request_id"]
    doc = db.run_requests.find_one({"_id": body["request_id"]})
    assert doc["project_id"] == "p1" and doc["user_id"] == "alice"
    got = a.get("/api/v1/projects/p1/run").json()
    assert got["request_id"] == body["request_id"]
    assert got["status"] == "queued" and got["error"] is None and got["finished"] is None


def test_get_without_request_is_404(setup):
    _, a, _ = setup
    assert a.get("/api/v1/projects/p1/run").status_code == 404


def test_owner_only(setup):
    _, a, b = setup
    for call in (b.post, b.get):
        assert call("/api/v1/projects/p1/run").status_code == 404
    assert b.post("/api/v1/projects/nope/run").status_code == 404
    a.post("/api/v1/projects/p1/run")
    assert b.get("/api/v1/projects/p1/run").status_code == 404
    assert api(setup[0]).post("/api/v1/projects/p1/run").status_code == 401


def test_open_request_is_returned_again(setup):
    db, a, _ = setup
    first = a.post("/api/v1/projects/p1/run").json()
    second = a.post("/api/v1/projects/p1/run").json()
    assert second["request_id"] == first["request_id"]
    assert db.run_requests.count_documents({}) == 1


def test_daily_limit(setup):
    db, a, _ = setup
    for _ in range(3):
        rid = a.post("/api/v1/projects/p1/run").json()["request_id"]
        db.run_requests.update_one(
            {"_id": rid}, {"$set": {"status": "done"}, "$unset": {"open": ""}}
        )
    r = a.post("/api/v1/projects/p1/run")
    assert r.status_code == 429
    assert r.json()["error"] == "run_limit" and "۳" in r.json()["message"]
    # yesterday's requests do not count
    db.run_requests.update_many({}, {"$set": {"created": datetime.now(UTC) - timedelta(days=1)}})
    assert a.post("/api/v1/projects/p1/run").status_code == 200


def test_worker_runs_request_and_marks_done(setup):
    db, a, _ = setup
    rid = a.post("/api/v1/projects/p1/run").json()["request_id"]
    assert _process(db) == rid
    got = a.get("/api/v1/projects/p1/run").json()
    assert got["status"] == "done" and got["error"] is None and got["finished"]
    assert db.feed_entries.count_documents({"project_id": "p1"}) >= 1
    assert db.locks.count_documents({}) == 0
    assert _process(db) is None  # nothing left


def test_only_the_requested_project_runs(setup):
    db, a, _ = setup
    add_project(db, "p2", "اقتصاد ایران و بازار ارز و دلار", [FEED], user_id="alice")
    a.post("/api/v1/projects/p1/run")
    _process(db)
    assert db.feed_entries.count_documents({"project_id": "p2"}) == 0


def test_claim_is_atomic_and_leaves_request_when_locked(setup):
    db, a, _ = setup
    rid = a.post("/api/v1/projects/p1/run").json()["request_id"]
    assert acquire_lock(db, "other", NOW, timedelta(hours=1))
    assert _process(db) is None
    assert db.run_requests.find_one({"_id": rid})["status"] == "queued"
    release_lock(db, "other")
    assert _process(db) == rid
    assert db.run_requests.find_one({"_id": rid})["status"] == "done"


def test_stale_running_becomes_failed(setup):
    db, a, _ = setup
    rid = a.post("/api/v1/projects/p1/run").json()["request_id"]
    db.run_requests.update_one(
        {"_id": rid},
        {"$set": {"status": "running", "started": NOW - STALE_AFTER - timedelta(seconds=1)}},
    )
    assert _process(db) is None
    got = a.get("/api/v1/projects/p1/run").json()
    assert got["status"] == "failed" and got["finished"]
    assert got["error"] and "Traceback" not in got["error"]
    # the project can queue again
    assert a.post("/api/v1/projects/p1/run").json()["status"] == "queued"


def test_fresh_running_is_left_alone(setup):
    db, a, _ = setup
    rid = a.post("/api/v1/projects/p1/run").json()["request_id"]
    db.run_requests.update_one({"_id": rid}, {"$set": {"status": "running", "started": NOW}})
    assert _process(db, NOW + timedelta(minutes=5)) is None
    assert db.run_requests.find_one({"_id": rid})["status"] == "running"


def test_pipeline_error_becomes_failed_with_persian_message(setup, monkeypatch):
    db, a, _ = setup
    rid = a.post("/api/v1/projects/p1/run").json()["request_id"]

    def boom(*args, **kwargs):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr("metafeed.runner.run_pipeline", boom)
    assert _process(db) == rid
    r = a.get("/api/v1/projects/p1/run")
    got = r.json()
    assert got["status"] == "failed" and got["finished"]
    assert "secret internal detail" not in r.text and "RuntimeError" not in r.text
    assert any("؀" <= ch <= "ۿ" for ch in got["error"])
    assert db.locks.count_documents({}) == 0
    assert db.run_requests.find_one({"_id": rid}).get("open") is None
