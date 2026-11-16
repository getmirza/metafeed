from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pymongo.errors import ServerSelectionTimeoutError

import metafeed.cli as cli
from metafeed.api.app import create_app
from metafeed.config import load_settings


def client_for(db, **env):
    return TestClient(create_app(load_settings(env), db, usso=lambda request: None))


def test_health_is_503_when_mongo_is_down():
    class DownDatabase:
        def command(self, name):
            raise ServerSelectionTimeoutError("unreachable")

    response = client_for(DownDatabase()).get("/api/v1/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "unhealthy",
        "mongo": False,
        "last_job_finished_at": None,
        "worker_heartbeat_age_s": None,
    }


def test_health_is_503_when_worker_heartbeat_is_missing(db):
    response = client_for(db).get("/api/v1/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "unhealthy",
        "mongo": True,
        "last_job_finished_at": None,
        "worker_heartbeat_age_s": None,
    }


def test_health_is_503_when_worker_heartbeat_is_stale(db):
    now = datetime.now(UTC)
    db.heartbeat.insert_one({"_id": "worker", "at": now - timedelta(hours=2, seconds=1)})

    response = client_for(db, METAFEED_WORKER_INTERVAL_HOURS="1").get("/api/v1/health")

    assert response.status_code == 503
    assert response.json()["status"] == "unhealthy"
    assert response.json()["worker_heartbeat_age_s"] >= 7201


def test_health_is_200_with_fresh_heartbeat_and_latest_finished_job(db):
    now = datetime.now(UTC).replace(microsecond=0)
    earlier = now - timedelta(hours=2)
    latest = now - timedelta(minutes=5)
    db.heartbeat.insert_one({"_id": "worker", "at": now - timedelta(seconds=30)})
    db.jobs.insert_many(
        [
            {"_id": "older", "kind": "run", "status": "ok", "ended_at": earlier},
            {"_id": "latest", "kind": "run", "status": "partial", "ended_at": latest},
        ]
    )

    response = client_for(db).get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["mongo"] is True
    assert response.json()["last_job_finished_at"] == latest.isoformat()
    assert 30 <= response.json()["worker_heartbeat_age_s"] < 32


def test_worker_writes_heartbeat_on_each_request_check_cycle(monkeypatch):
    class HeartbeatCollection:
        def __init__(self):
            self.writes = []

        def update_one(self, query, update, *, upsert):
            self.writes.append((query, update, upsert))

    class WorkerDatabase:
        def __init__(self):
            self.heartbeat = HeartbeatCollection()

    class StopWorker(Exception):
        pass

    database = WorkerDatabase()
    sleeps = 0

    def stop_after_two_cycles(seconds):
        nonlocal sleeps
        sleeps += 1
        if sleeps == 2:
            raise StopWorker

    monkeypatch.setattr(cli, "_db", lambda settings: database)
    monkeypatch.setattr(cli, "build_llm", lambda settings: None)
    monkeypatch.setattr(cli, "_run_once", lambda settings, project_ids: 0)
    monkeypatch.setattr(cli, "process_run_requests", lambda db, settings, llm, now: None)
    monkeypatch.setattr(cli.time, "sleep", stop_after_two_cycles)

    with pytest.raises(StopWorker):
        cli.worker()

    assert len(database.heartbeat.writes) == 2
    for query, update, upsert in database.heartbeat.writes:
        assert query == {"_id": "worker"}
        assert isinstance(update["$set"]["at"], datetime)
        assert upsert is True
