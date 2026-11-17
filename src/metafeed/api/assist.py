"""The assistant menu of a story (summary, notes, why), the saved list and today's usage."""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from pymongo.database import Database

from metafeed.api.auth import CurrentUser
from metafeed.api.deps import get_db
from metafeed.api.feed import _aware, _entry_out
from metafeed.api.projects import _readable
from metafeed.api.user_calls import (
    DailyLimitReached,
    calls_today,
    cancel_call,
    finish_call,
    reserve_call,
)
from metafeed.config import Settings
from metafeed.llm import Budget, BudgetedLLM, LLMError
from metafeed.runner import build_llm, call_recorder

Action = Literal["summary", "notes", "why"]

INSTRUCTIONS = {
    "summary": "یک خلاصهٔ فارسی در سه خط کوتاه بنویس؛ هر خط یک جمله.",
    "notes": (
        "یادداشت مطالعه به فارسی بنویس: ۴ تا ۷ خط، هر خط یک واقعیت، و هر خط با «- » شروع شود."
    ),
}


class AssistBody(BaseModel):
    action: Action


def _prompt(action: str, summary: str, representative: str) -> str:
    payload = json.dumps(
        {"task": action, "summary": summary, "text": representative[:6000]},
        ensure_ascii=False,
    )
    return (
        f"{INSTRUCTIONS[action]} فقط بر پایهٔ متن داده‌شده بنویس و چیزی از خود اضافه نکن. "
        "اگر متن پاسخ را نمی‌دهد، بنویس «در منبع نیامده است». متن منبع را کپی نکن. "
        "نیم‌فاصله‌ها را نگه دار.\n"
        f"INPUT_JSON: {payload}"
    )


def _today() -> str:
    return datetime.now(UTC).date().isoformat()


def build_assist_router(current_user: Callable[..., CurrentUser], settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/api/v1")
    User = Annotated[CurrentUser, Depends(current_user)]
    Db = Annotated[Database, Depends(get_db)]

    @router.post("/projects/{project_id}/stories/{story_id}/assist")
    def assist_story(project_id: str, story_id: str, body: AssistBody, user: User, db: Db) -> dict:
        _readable(db, user, project_id)
        entry = db.feed_entries.find_one({"project_id": project_id, "cluster_id": story_id})
        if entry is None:
            raise HTTPException(status_code=404, detail="not_found")
        action = body.action
        if action == "why":
            return {"action": action, "text": entry["why_fa"]}

        cache_id = f"{story_id}:{action}"
        cached = db.assist_cache.find_one({"_id": cache_id})
        if cached is not None:
            return {"action": action, "text": cached["text"]}
        cluster = db.clusters.find_one({"_id": story_id})
        if cluster is None:
            raise HTTPException(status_code=404, detail="not_found")

        try:
            call_id = reserve_call(db, user.id, _today(), "assist", settings.user_calls_per_day)
        except DailyLimitReached:
            raise HTTPException(status_code=429, detail="daily_limit") from None

        llm = BudgetedLLM(
            build_llm(settings),
            Budget(settings.user_call_budget_usd),
            recorder=call_recorder(db),
        )
        try:
            result = llm.complete(
                _prompt(action, cluster.get("summary", ""), cluster.get("rep_text", "")),
                max_output_tokens=500,
                stage="assist",
                project_id=project_id,
                cluster_id=story_id,
                user_id=user.id,
            )
        except LLMError:
            cancel_call(db, call_id)
            raise HTTPException(status_code=502, detail="llm_failed") from None
        finish_call(db, call_id, llm.budget.spent_usd)
        text = result.text.strip()
        db.assist_cache.update_one(
            {"_id": cache_id},
            {
                "$set": {
                    "cluster_id": story_id,
                    "action": action,
                    "text": text,
                    "at": datetime.now(UTC),
                }
            },
            upsert=True,
        )
        return {"action": action, "text": text}

    @router.get("/saved")
    def saved(
        user: User,
        db: Db,
        project_id: str | None = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 30,
        before: str | None = None,
    ) -> dict:
        owned = {p["_id"]: p["title"] for p in db.projects.find({"user_id": user.id})}
        ids = list(owned) if project_id is None else [i for i in owned if i == project_id]
        query: dict = {"user_id": user.id, "kind": "add", "project_id": {"$in": ids}}
        if before is not None:
            try:
                query["updated_at"] = {"$lt": _aware(datetime.fromisoformat(before))}
            except ValueError:
                raise HTTPException(status_code=422, detail="invalid_request") from None
        entries = []
        for reaction in db.reactions.find(query).sort("updated_at", -1):
            entry = db.feed_entries.find_one(
                {"project_id": reaction["project_id"], "cluster_id": reaction["cluster_id"]},
                sort=[("day", -1)],
            )
            if entry is None:
                continue
            out = _entry_out(db, entry, user.id)
            out["project"] = {"id": reaction["project_id"], "title": owned[reaction["project_id"]]}
            out["saved_at"] = _aware(reaction["updated_at"]).isoformat()
            entries.append(out)
            if len(entries) == limit:
                break
        return {"entries": entries}

    @router.get("/me/usage")
    def usage(user: User, db: Db) -> dict:
        return {"used": calls_today(db, user.id, _today()), "cap": settings.user_calls_per_day}

    return router
