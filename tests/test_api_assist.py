import json
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from usso import UserData

from metafeed.api.app import create_app
from metafeed.config import load_settings
from metafeed.llm import FakeLLM, LLMError
from metafeed.projects import upsert_project, upsert_user

REPRESENTATIVE = "متن کامل نماینده که هرگز نباید در پاسخ API دیده شود."
NOW = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)
TODAY = datetime.now(UTC).date().isoformat()
TEXT = "خط یک\nخط دو\nخط سه"


def _seed(db) -> None:
    upsert_user(db, "alice", "alice", NOW)
    upsert_user(db, "bob", "bob", NOW)
    upsert_project(db, "p1", "alice", "پروژه یک", "هوش مصنوعی", NOW)
    upsert_project(db, "p2", "alice", "پروژه دو", "اقتصاد", NOW)
    upsert_project(db, "pb", "bob", "پروژهٔ خصوصی", "ورزش", NOW, "private")
    for cid in ("c1", "c2"):
        db.clusters.insert_one(
            {"_id": cid, "summary": f"خلاصه {cid}", "rep_text": REPRESENTATIVE + "پ" * 7000}
        )
        db.feed_entries.insert_one(
            {
                "_id": f"p1:today:{cid}",
                "project_id": "p1",
                "cluster_id": cid,
                "day": "2026-11-16",
                "links": [],
                "title": f"عنوان {cid}",
                "why_fa": f"چون {cid} مهم است",
            }
        )


def _client(db, monkeypatch, llm: FakeLLM, **overrides: str):
    monkeypatch.setattr("metafeed.api.assist.build_llm", lambda _settings: llm)

    def usso(request):
        uid = request.headers.get("x-user")
        return UserData(sub=uid, user_id=uid, user_name=uid) if uid else None

    client = TestClient(create_app(load_settings(overrides), db, usso=usso))
    return client, {"x-user": "alice"}


def _assist(client, headers, action, project="p1", story="c1"):
    return client.post(
        f"/api/v1/projects/{project}/stories/{story}/assist",
        json={"action": action},
        headers=headers,
    )


@pytest.mark.parametrize("action", ["summary", "notes"])
def test_llm_actions_return_text_and_count_one_call(db, monkeypatch, action):
    _seed(db)
    llm = FakeLLM(responder=lambda _prompt: TEXT)
    client, headers = _client(db, monkeypatch, llm)

    response = _assist(client, headers, action)

    assert response.status_code == 200
    assert response.json() == {"action": action, "text": TEXT}
    assert REPRESENTATIVE not in response.text
    payload = json.loads(llm.prompts[0].split("INPUT_JSON: ", 1)[1])
    assert payload["task"] == action
    assert payload["summary"] == "خلاصه c1"
    assert len(payload["text"]) == 6000
    assert "در منبع نیامده است" in llm.prompts[0]
    call = db.user_calls.find_one({"user_id": "alice"})
    assert call["kind"] == "assist"
    assert db.user_calls.count_documents({}) == 1


def test_why_returns_stored_sentence_without_llm_or_usage(db, monkeypatch):
    _seed(db)
    llm = FakeLLM(responder=lambda _prompt: TEXT)
    client, headers = _client(db, monkeypatch, llm)

    response = _assist(client, headers, "why")

    assert response.json() == {"action": "why", "text": "چون c1 مهم است"}
    assert llm.calls == 0
    assert db.user_calls.count_documents({}) == 0


def test_cache_prevents_second_call_and_second_count(db, monkeypatch):
    _seed(db)
    llm = FakeLLM(responder=lambda _prompt: TEXT)
    client, headers = _client(db, monkeypatch, llm)

    first = _assist(client, headers, "summary")
    second = _assist(client, headers, "summary")

    assert first.json() == second.json()
    assert llm.calls == 1
    assert db.user_calls.count_documents({}) == 1
    cached = db.assist_cache.find_one({"cluster_id": "c1", "action": "summary"})
    assert cached["text"] == TEXT and cached["at"]
    # another action or another story is not served from that cache
    _assist(client, headers, "notes")
    _assist(client, headers, "summary", story="c2")
    assert llm.calls == 3


def test_cached_answer_is_served_even_when_cap_is_reached(db, monkeypatch):
    _seed(db)
    llm = FakeLLM(responder=lambda _prompt: TEXT)
    client, headers = _client(db, monkeypatch, llm, METAFEED_USER_CALLS_PER_DAY="1")
    assert _assist(client, headers, "summary").status_code == 200

    assert _assist(client, headers, "summary").status_code == 200
    assert _assist(client, headers, "notes").status_code == 429


def test_cap_stops_the_31st_call_of_the_day(db, monkeypatch):
    _seed(db)
    db.user_calls.insert_many(
        [{"user_id": "alice", "day": TODAY, "kind": "ask", "cost": 0.0} for _ in range(30)]
    )
    llm = FakeLLM(responder=lambda _prompt: TEXT)
    client, headers = _client(db, monkeypatch, llm)

    response = _assist(client, headers, "summary")

    assert response.status_code == 429
    assert response.json()["error"] == "daily_limit"
    assert llm.calls == 0
    assert db.user_calls.count_documents({}) == 30
    assert db.assist_cache.count_documents({}) == 0


def test_budget_guard_refuses_before_call(db, monkeypatch):
    _seed(db)
    llm = FakeLLM(price_in_per_mtok=1000.0, price_out_per_mtok=1000.0, responder=lambda _p: TEXT)
    client, headers = _client(db, monkeypatch, llm, METAFEED_USER_CALL_BUDGET_USD="0.000001")

    response = _assist(client, headers, "notes")

    assert response.status_code == 502
    assert response.json()["error"] == "llm_failed"
    assert llm.calls == 0
    assert db.user_calls.count_documents({}) == 0
    assert db.assist_cache.count_documents({}) == 0


def test_llm_error_cancels_the_reserved_call(db, monkeypatch):
    _seed(db)
    llm = FakeLLM()

    def fail(_prompt, _max_output_tokens=400):
        raise LLMError("private gateway detail")

    monkeypatch.setattr(llm, "complete", fail)
    client, headers = _client(db, monkeypatch, llm)

    response = _assist(client, headers, "summary")

    assert response.status_code == 502
    assert "private gateway detail" not in response.text
    assert db.user_calls.count_documents({}) == 0


def test_unknown_action_and_unknown_story_and_unreadable_project(db, monkeypatch):
    _seed(db)
    llm = FakeLLM(responder=lambda _prompt: TEXT)
    client, headers = _client(db, monkeypatch, llm)

    assert _assist(client, headers, "translate").status_code == 422
    assert _assist(client, headers, "summary", story="nope").status_code == 404
    assert _assist(client, headers, "summary", project="p2").status_code == 404
    assert _assist(client, headers, "summary", project="pb").status_code == 404
    assert _assist(client, {}, "summary").status_code == 401
    assert llm.calls == 0
