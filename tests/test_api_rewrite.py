import hashlib
import json
import re
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from usso import UserData

from metafeed.api.app import create_app
from metafeed.config import load_settings
from metafeed.llm import FakeLLM, LLMError
from metafeed.projects import upsert_project, upsert_user

SOURCE_URL = "https://news.example/story"
REPRESENTATIVE = "متن کامل نماینده که هرگز نباید در پاسخ API دیده شود."
NOW = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)


def _seed(db) -> None:
    upsert_user(db, "alice", "alice", NOW)
    upsert_project(db, "p1", "alice", "پروژه یک", "هوش مصنوعی و مدل‌های زبانی", NOW)
    upsert_project(db, "p2", "alice", "پروژه دو", "اقتصاد ایران و بازار ارز", NOW)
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
            "links": [{"url": SOURCE_URL, "source_id": "news"}],
            "title": "خبر آزمایشی",
        }
    )


def _client(db, monkeypatch, llm: FakeLLM, **settings_overrides: str):
    monkeypatch.setattr("metafeed.api.rewrite.build_llm", lambda _settings: llm)

    def usso(request):
        uid = request.headers.get("x-user")
        return UserData(sub=uid, user_id=uid, user_name=uid) if uid else None

    client = TestClient(create_app(load_settings(settings_overrides), db, usso=usso))
    return client, {"x-user": "alice"}


def _rewrite(client, headers, format="short", take=None, project="p1", story="c1"):
    body = {"format": format}
    if take is not None:
        body["take"] = take
    return client.post(
        f"/api/v1/projects/{project}/stories/{story}/rewrite",
        json=body,
        headers=headers,
    )


@pytest.mark.parametrize(
    ("format", "model_text"),
    [
        ("short", "واژه " * 100),
        ("thread", "\n".join(f"خط {number} " + "واژه " * 100 for number in range(1, 9))),
        ("note", "واژه " * 200),
    ],
)
def test_each_format_is_trimmed_and_always_ends_with_source_link(
    db, monkeypatch, format, model_text
):
    _seed(db)
    llm = FakeLLM(responder=lambda _prompt: model_text)
    client, headers = _client(db, monkeypatch, llm)

    response = _rewrite(client, headers, format=format)

    assert response.status_code == 200
    text = response.json()["text"]
    assert text.endswith(SOURCE_URL)
    assert REPRESENTATIVE not in response.text
    if format == "short":
        assert len(text) <= 280
    elif format == "thread":
        lines = text.splitlines()
        assert 3 <= len(lines) <= 5
        assert all(re.match(rf"^{number}\. ", line) for number, line in enumerate(lines, 1))
        assert all(len(line) <= 280 for line in lines)
    else:
        assert "\n" not in text
        assert len(text.split()) <= 120


def test_prompt_contains_constraints_and_take_as_the_users_view(db, monkeypatch):
    _seed(db)
    take = "به‌نظر من اثر محلی این خبر مهم‌تر است."
    llm = FakeLLM(responder=lambda _prompt: "بازنویسی کوتاه")
    client, headers = _client(db, monkeypatch, llm)

    response = _rewrite(client, headers, format="note", take=take)

    assert response.status_code == 200
    prompt, payload_text = llm.prompts[0].split("INPUT_JSON: ", 1)
    payload = json.loads(payload_text)
    assert payload == {
        "task": "rewrite",
        "format": "note",
        "summary": "خلاصهٔ ذخیره‌شده",
        "text": (REPRESENTATIVE + "پ" * 7000)[:6000],
        "take": take,
    }
    assert "دیدگاه خود کاربر" in prompt
    assert "واقعیت تازه" in prompt
    assert "فارسی" in prompt
    assert "واژه‌های تازه" in prompt
    assert db.user_calls.find_one({"user_id": "alice"})["kind"] == "rewrite"


def test_cache_hit_makes_no_llm_call_or_user_call_charge_and_hashes_take(db, monkeypatch):
    _seed(db)
    take = "PRIVATE-TAKE-UNIQUE"
    llm = FakeLLM(responder=lambda _prompt: "بازنویسی کوتاه")
    client, headers = _client(db, monkeypatch, llm)

    first = _rewrite(client, headers, take=take)
    second = _rewrite(client, headers, take=take)

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert llm.calls == 1
    assert db.user_calls.count_documents({}) == 1
    cached = db.rewrites.find_one({})
    assert cached["take_hash"] == hashlib.sha256(take.encode()).hexdigest()
    assert take not in json.dumps(cached, ensure_ascii=False, default=str)


def test_story_must_be_in_a_feed_entry_of_this_project(db, monkeypatch):
    _seed(db)
    llm = FakeLLM(responder=lambda _prompt: "بازنویسی کوتاه")
    client, headers = _client(db, monkeypatch, llm)

    response = _rewrite(client, headers, project="p2")

    assert response.status_code == 404
    assert llm.calls == 0
    assert db.user_calls.count_documents({}) == 0


@pytest.mark.parametrize(("take", "status"), [("پ" * 300, 200), ("پ" * 301, 422)])
def test_take_is_at_most_300_characters(db, monkeypatch, take, status):
    _seed(db)
    llm = FakeLLM(responder=lambda _prompt: "بازنویسی کوتاه")
    client, headers = _client(db, monkeypatch, llm)

    assert _rewrite(client, headers, take=take).status_code == status


def test_daily_cap_is_shared_with_ask_calls(db, monkeypatch):
    _seed(db)
    db.user_calls.insert_one(
        {
            "user_id": "alice",
            "day": datetime.now(UTC).date().isoformat(),
            "kind": "ask",
            "cost": 0.0,
        }
    )
    llm = FakeLLM(responder=lambda _prompt: "بازنویسی کوتاه")
    client, headers = _client(db, monkeypatch, llm, METAFEED_USER_CALLS_PER_DAY="1")

    response = _rewrite(client, headers)

    assert response.status_code == 429
    assert response.json()["error"] == "daily_limit"
    assert llm.calls == 0


def test_budget_guard_refuses_before_call_and_cancels_reservation(db, monkeypatch):
    _seed(db)
    llm = FakeLLM(
        price_in_per_mtok=1000.0,
        price_out_per_mtok=1000.0,
        responder=lambda _prompt: "بازنویسی کوتاه",
    )
    client, headers = _client(db, monkeypatch, llm, METAFEED_USER_CALL_BUDGET_USD="0.000001")

    response = _rewrite(client, headers)

    assert response.status_code == 502
    assert response.json()["error"] == "llm_failed"
    assert llm.calls == 0
    assert db.user_calls.count_documents({}) == 0
    assert db.rewrites.count_documents({}) == 0


def test_llm_error_is_safe_and_does_not_cache_or_charge(db, monkeypatch):
    _seed(db)
    llm = FakeLLM()

    def fail(_prompt, _max_output_tokens=400):
        raise LLMError("private gateway detail")

    monkeypatch.setattr(llm, "complete", fail)
    client, headers = _client(db, monkeypatch, llm)

    response = _rewrite(client, headers)

    assert response.status_code == 502
    assert response.json()["error"] == "llm_failed"
    assert "private gateway detail" not in response.text
    assert db.user_calls.count_documents({}) == 0
    assert db.rewrites.count_documents({}) == 0
