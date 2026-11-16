import json
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from usso import UserData

from metafeed.api.app import create_app
from metafeed.config import load_settings


def client_for(db, usso=None, **env):
    settings = load_settings(env)
    return TestClient(create_app(settings, db, usso=usso))


def no_session(request):
    return None


def test_health_is_open(db):
    db.heartbeat.insert_one({"_id": "worker", "at": datetime.now(UTC)})
    r = client_for(db, usso=no_session).get("/api/v1/health")
    assert r.status_code == 200
    assert r.json() == {
        "status": "ok",
        "mongo": True,
        "last_job_finished_at": None,
        "worker_heartbeat_age_s": pytest.approx(0, abs=1),
    }


def test_me_without_session_is_401_json(db):
    r = client_for(db, usso=no_session).get("/api/v1/me")
    assert r.status_code == 401
    body = r.json()
    assert body["error"] == "unauthenticated"
    assert body["message"]


def test_me_with_fake_user_creates_user_once(db):
    c = client_for(db, usso=no_session, METAFEED_AUTH_FAKE_USER="dev-user")
    for _ in range(2):
        r = c.get("/api/v1/me")
        assert r.status_code == 200
        assert r.json() == {"id": "dev-user", "name": "dev-user"}
    assert db.users.count_documents({"_id": "dev-user"}) == 1


def test_me_with_usso_user_reads_id_and_name(db):
    user = UserData(sub="u-1", user_id="u-1", user_name="Ali")
    c = client_for(db, usso=lambda request: user)
    r = c.get("/api/v1/me")
    assert r.json() == {"id": "u-1", "name": "Ali"}
    assert db.users.find_one({"_id": "u-1"})["name"] == "Ali"


def test_usso_user_without_id_is_401(db):
    c = client_for(db, usso=lambda request: UserData())
    assert c.get("/api/v1/me").status_code == 401


def test_fake_user_refused_in_production(db):
    with pytest.raises(ValueError, match="METAFEED_AUTH_FAKE_USER"):
        client_for(db, METAFEED_AUTH_FAKE_USER="dev-user", METAFEED_ENV="production")


def test_errors_are_json(db):
    c = client_for(db, usso=no_session)
    r = c.get("/api/v1/nothing")
    assert r.status_code == 404
    assert set(r.json()) == {"error", "message"}
    assert c.post("/api/v1/health").status_code == 405


def test_request_log_has_trace_and_no_secrets(db, capsys):
    c = client_for(db, usso=no_session, METAFEED_AUTH_FAKE_USER="dev-user")
    r = c.get(
        "/api/v1/me",
        headers={"x-trace-id": "trace-123", "authorization": "Bearer SECRETTOKEN"},
        cookies={"usso-access-token": "SECRETCOOKIE"},
    )
    out = capsys.readouterr().out
    assert r.headers["x-trace-id"] == "trace-123"
    line = json.loads(out.strip().splitlines()[-1])
    assert line["trace_id"] == "trace-123"
    assert line["user_id"] == "dev-user"
    assert (line["method"], line["path"], line["status"]) == ("GET", "/api/v1/me", 200)
    assert "duration_ms" in line
    assert "SECRET" not in out


def test_new_trace_id_when_missing(db):
    r = client_for(db, usso=no_session).get("/api/v1/health")
    assert len(r.headers["x-trace-id"]) == 32
