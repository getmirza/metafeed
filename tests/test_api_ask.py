import json
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from usso import UserData

from metafeed.api.app import create_app
from metafeed.config import load_settings
from metafeed.llm import FakeLLM, LLMError
from metafeed.projects import upsert_project, upsert_user

QUESTION = "این خبر دربارهٔ چیست؟"
ANSWER = "این خبر دربارهٔ یک موضوع آزمایشی است."
REPRESENTATIVE = "متن کامل نماینده که هرگز نباید در پاسخ API دیده شود."
NOW = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)


def _seed(db) -> None:
    upsert_user(db, "alice", "alice", NOW)
    upsert_project(db, "p1", "alice", "پروژه یک", "هوش مصنوعی و مدل‌های زبانی", NOW)
    upsert_project(db, "p2", "alice", "پروژه دو", "اقتصاد ایران و بازار ارز", NOW)
    db.sources.insert_one(
        {
            "_id": "news",
            "kind": "rss",
            "url": "https://news.example/rss",
            "title": "خبرگزاری",
        }
    )
    db.items.insert_one(
        {
            "_id": "i1",
            "url": "https://news.example/story",
            "title": "خبر آزمایشی",
            "source_id": "news",
        }
    )
    db.clusters.insert_one(
        {
            "_id": "c1",
            "summary": "خلاصهٔ ذخیره‌شده",
            "rep_text": REPRESENTATIVE + "پ" * 7000,
        }
    )
    db.feed_entries.insert_one(
        {
            "_id": "p1:today:c1",
            "project_id": "p1",
            "cluster_id": "c1",
            "day": "2026-11-16",
            "links": [{"url": "https://news.example/story", "source_id": "news"}],
            "title": "خبر آزمایشی",
        }
    )


def _client(db, monkeypatch, llm: FakeLLM, **settings_overrides: str):
    monkeypatch.setattr("metafeed.api.ask.build_llm", lambda _settings: llm)

    def usso(request):
        uid = request.headers.get("x-user")
        return UserData(sub=uid, user_id=uid, user_name=uid) if uid else None

    settings = load_settings(settings_overrides)
    client = TestClient(create_app(settings, db, usso=usso))
    return client, {"x-user": "alice"}


def _ask(client, headers, question=QUESTION, project="p1", story="c1"):
    return client.post(
        f"/api/v1/projects/{project}/stories/{story}/ask",
        json={"question": question},
        headers=headers,
    )


def test_user_call_settings_have_defaults_and_environment_overrides():
    defaults = load_settings({})
    overridden = load_settings(
        {"METAFEED_USER_CALL_BUDGET_USD": "0.02", "METAFEED_USER_CALLS_PER_DAY": "7"}
    )

    assert defaults.user_call_budget_usd == 0.01
    assert defaults.user_calls_per_day == 30
    assert overridden.user_call_budget_usd == 0.02
    assert overridden.user_calls_per_day == 7


def test_ask_returns_answer_and_source_without_representative_text(db, monkeypatch):
    _seed(db)
    llm = FakeLLM(responder=lambda _prompt: ANSWER)
    client, headers = _client(db, monkeypatch, llm)

    response = _ask(client, headers)

    assert response.status_code == 200
    assert response.json() == {
        "answer": ANSWER,
        "links": [
            {
                "title": "خبر آزمایشی",
                "url": "https://news.example/story",
                "source": "خبرگزاری",
            }
        ],
    }
    assert REPRESENTATIVE not in response.text
    payload = json.loads(llm.prompts[0].split("INPUT_JSON: ", 1)[1])
    assert payload["task"] == "ask"
    assert payload["summary"] == "خلاصهٔ ذخیره‌شده"
    assert payload["question"] == QUESTION
    assert payload["text"].startswith(REPRESENTATIVE)
    assert len(payload["text"]) == 6000
    assert db.user_calls.find_one({"user_id": "alice"})["kind"] == "ask"


def test_story_must_be_in_a_feed_entry_of_this_project(db, monkeypatch):
    _seed(db)
    llm = FakeLLM(responder=lambda _prompt: ANSWER)
    client, headers = _client(db, monkeypatch, llm)

    response = _ask(client, headers, project="p2")

    assert response.status_code == 404
    assert llm.calls == 0


@pytest.mark.parametrize(
    ("question", "status"),
    [("پ" * 4, 422), ("پ" * 5, 200), ("پ" * 300, 200), ("پ" * 301, 422)],
)
def test_question_length_is_5_to_300(db, monkeypatch, question, status):
    _seed(db)
    llm = FakeLLM(responder=lambda _prompt: ANSWER)
    client, headers = _client(db, monkeypatch, llm)

    response = _ask(client, headers, question=question)

    assert response.status_code == status


def test_daily_cap_is_shared_across_user_call_kinds(db, monkeypatch):
    _seed(db)
    db.user_calls.insert_one(
        {
            "user_id": "alice",
            "day": datetime.now(UTC).date().isoformat(),
            "kind": "rewrite",
            "cost": 0.0,
        }
    )
    llm = FakeLLM(responder=lambda _prompt: ANSWER)
    client, headers = _client(db, monkeypatch, llm, METAFEED_USER_CALLS_PER_DAY="1")

    response = _ask(client, headers)

    assert response.status_code == 429
    assert response.json()["error"] == "daily_limit"
    assert response.json()["message"]
    assert llm.calls == 0


def test_budget_guard_refuses_before_call(db, monkeypatch):
    _seed(db)
    llm = FakeLLM(
        price_in_per_mtok=1000.0,
        price_out_per_mtok=1000.0,
        responder=lambda _prompt: ANSWER,
    )
    client, headers = _client(db, monkeypatch, llm, METAFEED_USER_CALL_BUDGET_USD="0.000001")

    response = _ask(client, headers)

    assert response.status_code == 502
    assert response.json()["error"] == "llm_failed"
    assert "Traceback" not in response.text
    assert llm.calls == 0
    assert db.user_calls.count_documents({}) == 0


def test_question_and_answer_are_never_stored(db, monkeypatch):
    _seed(db)
    question = "UNIQUE-PRIVATE-QUESTION"
    answer = "UNIQUE-PRIVATE-ANSWER"
    llm = FakeLLM(responder=lambda _prompt: answer)
    client, headers = _client(db, monkeypatch, llm)

    assert _ask(client, headers, question=question).status_code == 200

    stored = "\n".join(
        json.dumps(doc, ensure_ascii=False, default=str)
        for collection in db.list_collection_names()
        for doc in db[collection].find({})
    )
    assert question not in stored
    assert answer not in stored
    call = db.user_calls.find_one({})
    assert set(call) == {"_id", "user_id", "day", "kind", "cost"}


def test_llm_error_uses_safe_error_contract(db, monkeypatch):
    _seed(db)
    llm = FakeLLM()

    def fail(_prompt, _max_output_tokens=400):
        raise LLMError("private gateway detail")

    monkeypatch.setattr(llm, "complete", fail)
    client, headers = _client(db, monkeypatch, llm)

    response = _ask(client, headers)

    assert response.status_code == 502
    assert response.json()["error"] == "llm_failed"
    assert "private gateway detail" not in response.text
    assert "Traceback" not in response.text
    assert db.user_calls.count_documents({}) == 0
