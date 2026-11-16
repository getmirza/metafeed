"""Ask a short question about a story that appeared in a project's feed."""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, TypedDict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StringConstraints
from pymongo.database import Database

from metafeed.api.auth import CurrentUser
from metafeed.api.deps import get_db
from metafeed.api.feed import _links
from metafeed.api.projects import _readable
from metafeed.api.user_calls import DailyLimitReached, cancel_call, finish_call, reserve_call
from metafeed.config import Settings
from metafeed.llm import Budget, BudgetedLLM, LLMError
from metafeed.runner import build_llm, call_recorder

Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=300)]


class AskBody(BaseModel):
    question: Question


class SourceLink(TypedDict):
    title: str
    url: str
    source: str | None


class AskResponse(TypedDict):
    answer: str
    links: list[SourceLink]


def _prompt(summary: str, representative: str, question: str) -> str:
    payload = json.dumps(
        {
            "task": "ask",
            "summary": summary,
            "text": representative[:6000],
            "question": question,
        },
        ensure_ascii=False,
    )
    return (
        "به پرسش فقط بر پایهٔ متن داده‌شده، به فارسی و در حداکثر ۵ جمله پاسخ بده. "
        "اگر متن پاسخ را نمی‌دهد، دقیقاً بگو «در این مطلب جوابی برای این پرسش نیست.»\n"
        f"INPUT_JSON: {payload}"
    )


def build_ask_router(current_user: Callable[..., CurrentUser], settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/api/v1")
    User = Annotated[CurrentUser, Depends(current_user)]
    Db = Annotated[Database, Depends(get_db)]

    @router.post("/projects/{project_id}/stories/{story_id}/ask")
    def ask_story(project_id: str, story_id: str, body: AskBody, user: User, db: Db) -> AskResponse:
        _readable(db, user, project_id)
        entry = db.feed_entries.find_one({"project_id": project_id, "cluster_id": story_id})
        if entry is None:
            raise HTTPException(status_code=404, detail="not_found")
        cluster = db.clusters.find_one({"_id": story_id})
        if cluster is None:
            raise HTTPException(status_code=404, detail="not_found")

        try:
            call_id = reserve_call(
                db,
                user.id,
                datetime.now(UTC).date().isoformat(),
                "ask",
                settings.user_calls_per_day,
            )
        except DailyLimitReached:
            raise HTTPException(status_code=429, detail="daily_limit") from None

        llm = BudgetedLLM(
            build_llm(settings),
            Budget(settings.user_call_budget_usd),
            recorder=call_recorder(db),
        )
        try:
            result = llm.complete(
                _prompt(cluster.get("summary", ""), cluster.get("rep_text", ""), body.question),
                max_output_tokens=400,
                stage="ask",
                project_id=project_id,
                cluster_id=story_id,
                user_id=user.id,
            )
        except LLMError:
            cancel_call(db, call_id)
            raise HTTPException(status_code=502, detail="llm_failed") from None
        finish_call(db, call_id, llm.budget.spent_usd)
        return {"answer": result.text, "links": _links(db, entry)}

    return router
