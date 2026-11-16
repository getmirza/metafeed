from datetime import UTC, datetime, timedelta

from typer.testing import CliRunner

import metafeed.cli as cli

NOW = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)


class FrozenDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW


def test_status_prints_request_user_call_and_worker_counts(db, monkeypatch):
    db.run_requests.insert_many(
        [
            {"_id": "q1", "status": "queued"},
            {"_id": "q2", "status": "queued"},
            {"_id": "r1", "status": "running"},
            {"_id": "d1", "status": "done"},
        ]
    )
    db.user_calls.insert_many(
        [
            {"user_id": "u1", "day": "2026-11-16", "kind": "ask"},
            {"user_id": "u1", "day": "2026-11-16", "kind": "rewrite"},
            {"user_id": "u1", "day": "2026-11-15", "kind": "ask"},
        ]
    )
    db.heartbeat.insert_one({"_id": "worker", "at": NOW - timedelta(seconds=90)})
    monkeypatch.setattr(cli, "connect", lambda settings: db)
    monkeypatch.setattr(cli, "datetime", FrozenDateTime)

    result = CliRunner().invoke(cli.app, ["status"])

    assert result.exit_code == 0
    assert "RUN REQUESTS queued=2 running=1 done=1 failed=0" in result.stdout
    assert "USER CALLS total=3 today=2" in result.stdout
    assert "WORKER heartbeat_age_s=90.0" in result.stdout
