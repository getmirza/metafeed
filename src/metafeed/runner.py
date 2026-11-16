"""Running the pipeline: one full run, and the worker's one-project run-now requests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import httpx
from pymongo import ReturnDocument
from pymongo.database import Database

from metafeed.config import Settings
from metafeed.db import acquire_lock, connect, ensure_indexes, release_lock
from metafeed.fetch import Fetcher
from metafeed.llm import LLM, Budget, BudgetedLLM, FakeLLM, OpenAICompatibleLLM
from metafeed.log import log_event
from metafeed.stages import run_pipeline

LOCK_TTL = timedelta(hours=2)
STALE_AFTER = timedelta(minutes=15)
STALE_MESSAGE = "اجرای این درخواست بیش از حد طول کشید و متوقف شد. دوباره تلاش کنید."
FAILED_MESSAGE = "ساخت فید با مشکل روبه‌رو شد. کمی بعد دوباره تلاش کنید."


def build_llm(settings: Settings) -> LLM:
    """OpenAI-compatible gateway when configured; otherwise the fake, which the job record names."""
    if settings.real_llm:
        return OpenAICompatibleLLM(
            settings.llm_base_url,
            settings.llm_api_key,
            settings.llm_model,
            settings.llm_price_in_per_mtok,
            settings.llm_price_out_per_mtok,
            reasoning_effort=settings.llm_reasoning_effort,
        )
    return FakeLLM()


def call_recorder(db):
    """Store one document per LLM attempt: model, tokens, cost, latency. Never the prompt text."""

    def record(fields: dict) -> None:
        db.llm_calls.insert_one({**fields, "at": datetime.now(UTC)})

    return record


def _pipeline(db: Database, settings: Settings, base_llm: LLM, fetcher, trace_id, now, ids):
    llm = BudgetedLLM(base_llm, Budget(settings.run_budget_usd), recorder=call_recorder(db))
    if fetcher is not None:
        return run_pipeline(db, settings, fetcher, llm, trace_id, now, ids)
    with httpx.Client(headers={"Accept": "*/*"}) as client:
        real = Fetcher(
            client,
            settings.user_agent,
            host_min_interval={"rss.arxiv.org": 3.0, "export.arxiv.org": 3.0},
        )
        return run_pipeline(db, settings, real, llm, trace_id, now, ids)


def run_once(settings: Settings, project_ids: list[str] | None) -> tuple[int, str | None]:
    """One run under the lock. Returns (exit code, summary line); code 2 means another run holds the lock."""
    settings.validate()
    db = connect(settings)
    ensure_indexes(db)
    now = datetime.now(UTC)
    trace_id = f"run-{uuid.uuid4().hex[:12]}"
    if not acquire_lock(db, trace_id, now, LOCK_TTL):
        log_event(trace_id, "run", "skipped_locked")
        return 2, None
    try:
        job = _pipeline(db, settings, build_llm(settings), None, trace_id, now, project_ids)
        line = (
            f"{trace_id} {job['status']} {job['duration_s']}s llm={job['llm_model']} "
            f"calls={job['llm_calls']} spent_usd={job['llm_spent_usd']}"
        )
        return (0 if job["status"] == "ok" else 1), line
    finally:
        release_lock(db, trace_id)


def _finish(db: Database, request_id: str, status: str, now: datetime, error: str | None) -> None:
    db.run_requests.update_one(
        {"_id": request_id, "status": {"$in": ["queued", "running"]}},
        {"$set": {"status": status, "error": error, "finished": now}, "$unset": {"open": ""}},
    )


def process_run_requests(
    db: Database, settings: Settings, llm: LLM, now: datetime, fetcher=None
) -> str | None:
    """One worker check. Fails stale `running` requests, then runs the oldest `queued` one.

    The pipeline runs under the shared Mongo lock; when another run holds it, the request stays
    queued for the next check. Returns the id of the request that ran, or None.
    """
    for stale in db.run_requests.find({"status": "running", "started": {"$lt": now - STALE_AFTER}}):
        _finish(db, stale["_id"], "failed", now, STALE_MESSAGE)
        log_event(stale.get("trace_id"), "run_request", "stale", request_id=stale["_id"])

    if db.run_requests.count_documents({"status": "queued"}, limit=1) == 0:
        return None
    trace_id = f"req-{uuid.uuid4().hex[:12]}"
    if not acquire_lock(db, trace_id, now, LOCK_TTL):
        return None
    try:
        request = db.run_requests.find_one_and_update(
            {"status": "queued"},
            {"$set": {"status": "running", "started": now, "trace_id": trace_id}},
            sort=[("created", 1)],
            return_document=ReturnDocument.AFTER,
        )
        if request is None:
            return None
        rid = request["_id"]
        log_event(
            trace_id, "run_request", "started", request_id=rid, project_id=request["project_id"]
        )
        try:
            job = _pipeline(db, settings, llm, fetcher, trace_id, now, [request["project_id"]])
        except Exception as exc:  # noqa: BLE001  the technical error goes to the log only
            log_event(
                trace_id,
                "run_request",
                "error",
                request_id=rid,
                error=f"{type(exc).__name__}: {exc}"[:300],
            )
            _finish(db, rid, "failed", datetime.now(UTC), FAILED_MESSAGE)
            return rid
        if job["status"] == "failed":
            _finish(db, rid, "failed", datetime.now(UTC), FAILED_MESSAGE)
        else:
            _finish(db, rid, "done", datetime.now(UTC), None)
        log_event(trace_id, "run_request", "finished", request_id=rid, job_status=job["status"])
        return rid
    finally:
        release_lock(db, trace_id)
