"""Rewrite a story from a project's feed into a short shareable Persian format."""

import hashlib
import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Literal, TypedDict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StringConstraints
from pymongo.database import Database

from metafeed.api.auth import CurrentUser
from metafeed.api.deps import get_db
from metafeed.api.projects import _readable
from metafeed.api.user_calls import DailyLimitReached, cancel_call, finish_call, reserve_call
from metafeed.config import Settings
from metafeed.llm import Budget, BudgetedLLM, LLMError
from metafeed.runner import build_llm, call_recorder

RewriteFormat = Literal["short", "thread", "note"]
Take = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]


class RewriteBody(BaseModel):
    format: RewriteFormat
    take: Take | None = None


class RewriteResponse(TypedDict):
    text: str


def _prompt(summary: str, representative: str, format: RewriteFormat, take: str) -> str:
    payload = json.dumps(
        {
            "task": "rewrite",
            "format": format,
            "summary": summary,
            "text": representative[:6000],
            "take": take,
        },
        ensure_ascii=False,
    )
    return (
        "مطلب را به فارسی و با واژه‌های تازه بازنویسی کن و جمله‌ای از منبع کپی نکن. "
        "هیچ واقعیت تازه‌ای فراتر از متن نساز. اگر برداشتی داده شده، آن را فقط به‌عنوان دیدگاه "
        "خود کاربر نگه دار. برای short حداکثر ۲۸۰ نویسه، برای thread بین ۳ تا ۵ خط کوتاه "
        "شماره‌دار، و برای note یک بند حداکثر ۱۲۰ واژه بنویس. پیوند منبع را ننویس؛ سرور آن را "
        "اضافه می‌کند.\n"
        f"INPUT_JSON: {payload}"
    )


def _fit_chars(text: str, limit: int) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    shortened = text[:limit].rstrip()
    if " " in shortened:
        shortened = shortened.rsplit(" ", 1)[0].rstrip()
    return shortened or text[:limit]


def _without_link(text: str, source_url: str) -> str:
    return text.replace(source_url, "").strip()


def _short(text: str, source_url: str) -> str:
    body = re.sub(r"\s+", " ", _without_link(text, source_url))
    separator = "\n" if body else ""
    body = _fit_chars(body, 280 - len(separator) - len(source_url))
    return f"{body}{separator}{source_url}"


def _three_parts(text: str) -> list[str]:
    words = text.split()
    if len(words) < 3:
        return []
    size, remainder = divmod(len(words), 3)
    parts = []
    start = 0
    for index in range(3):
        end = start + size + (1 if index < remainder else 0)
        parts.append(" ".join(words[start:end]))
        start = end
    return parts


def _thread(text: str, source_url: str) -> str:
    lines = []
    for raw_line in _without_link(text, source_url).splitlines():
        line = re.sub(r"^\s*(?:\d+[.)]|[-•])\s*", "", raw_line).strip()
        if line:
            lines.append(line)
    if len(lines) < 3:
        lines = _three_parts(" ".join(lines))
    fallbacks = ["خلاصهٔ مطلب", "جزئیات بیشتر در منبع", "منبع"]
    while len(lines) < 3:
        lines.append(fallbacks[len(lines)])
    lines = lines[:5]

    numbered = []
    for number, line in enumerate(lines, 1):
        prefix = f"{number}. "
        suffix = f" {source_url}" if number == len(lines) else ""
        fitted = _fit_chars(line, 280 - len(prefix) - len(suffix))
        numbered.append(f"{prefix}{fitted}{suffix}")
    return "\n".join(numbered)


def _note(text: str, source_url: str) -> str:
    body = re.sub(r"\s+", " ", _without_link(text, source_url))
    body = " ".join(body.split()[:119])
    return f"{body} {source_url}".strip()


def _enforce(text: str, format: RewriteFormat, source_url: str) -> str:
    if format == "short":
        return _short(text, source_url)
    if format == "thread":
        return _thread(text, source_url)
    return _note(text, source_url)


def build_rewrite_router(current_user: Callable[..., CurrentUser], settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/api/v1")
    User = Annotated[CurrentUser, Depends(current_user)]
    Db = Annotated[Database, Depends(get_db)]

    @router.post("/projects/{project_id}/stories/{story_id}/rewrite")
    def rewrite_story(
        project_id: str, story_id: str, body: RewriteBody, user: User, db: Db
    ) -> RewriteResponse:
        _readable(db, user, project_id)
        entry = db.feed_entries.find_one({"project_id": project_id, "cluster_id": story_id})
        if entry is None:
            raise HTTPException(status_code=404, detail="not_found")
        cluster = db.clusters.find_one({"_id": story_id})
        links = entry.get("links", [])
        if cluster is None or not links or not links[0].get("url"):
            raise HTTPException(status_code=404, detail="not_found")

        take = body.take or ""
        take_hash = hashlib.sha256(take.encode()).hexdigest()
        cache_key = {"story_id": story_id, "format": body.format, "take_hash": take_hash}
        cached = db.rewrites.find_one(cache_key)
        if cached is not None:
            return {"text": cached["text"]}

        try:
            call_id = reserve_call(
                db,
                user.id,
                datetime.now(UTC).date().isoformat(),
                "rewrite",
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
                _prompt(cluster.get("summary", ""), cluster.get("rep_text", ""), body.format, take),
                max_output_tokens=400,
                stage="rewrite",
                project_id=project_id,
                cluster_id=story_id,
                user_id=user.id,
            )
        except LLMError:
            cancel_call(db, call_id)
            raise HTTPException(status_code=502, detail="llm_failed") from None

        text = _enforce(result.text.strip(), body.format, links[0]["url"])
        finish_call(db, call_id, llm.budget.spent_usd)
        db.rewrites.update_one(
            cache_key, {"$setOnInsert": {**cache_key, "text": text}}, upsert=True
        )
        return {"text": text}

    return router
