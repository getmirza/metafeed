"""The FastAPI application. All routes live under /api/v1."""

import re
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pymongo import DESCENDING, timeout
from pymongo.database import Database
from pymongo.errors import PyMongoError
from starlette.exceptions import HTTPException as StarletteHTTPException

from metafeed.api.ask import build_ask_router
from metafeed.api.assist import build_assist_router
from metafeed.api.auth import CurrentUser, make_current_user
from metafeed.api.feed import build_feed_router
from metafeed.api.projects import build_projects_router
from metafeed.api.rewrite import build_rewrite_router
from metafeed.api.runs import build_runs_router
from metafeed.config import Settings
from metafeed.db import worker_heartbeat_age_s
from metafeed.library import LibrarySync
from metafeed.log import log_event

MESSAGES = {
    "unauthenticated": "برای ادامه وارد حساب خود شوید.",
    "not_found": "مورد خواسته‌شده پیدا نشد.",
    "invalid_request": "درخواست نامعتبر است.",
    "method_not_allowed": "این روش برای این نشانی مجاز نیست.",
    "too_many_projects": "حداکثر ۱۰ پروژه می‌توانید داشته باشید.",
    "too_many_sources": "هر پروژه حداکثر ۳۰ منبع می‌تواند داشته باشد.",
    "url_not_allowed": "این نشانی مجاز نیست. یک نشانی http یا https عمومی وارد کنید.",
    "run_limit": "برای هر پروژه در هر روز حداکثر ۳ بار می‌توانید ساخت فید را درخواست کنید.",
    "daily_limit": "سهمیهٔ روزانهٔ شما تمام شده است. فردا دوباره تلاش کنید.",
    "llm_failed": "پاسخ‌گویی با مشکل روبه‌رو شد. کمی بعد دوباره تلاش کنید.",
    "internal_error": "مشکلی پیش آمد. کمی بعد دوباره تلاش کنید.",
}
STATUS_CODES = {401: "unauthenticated", 404: "not_found", 405: "method_not_allowed"}
TRACE_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def error_response(status: int, code: str) -> JSONResponse:
    message = MESSAGES.get(code, MESSAGES["internal_error"])
    return JSONResponse({"error": code, "message": message}, status_code=status)


def create_app(
    settings: Settings,
    db: Database,
    usso: Callable[[Request], object] | None = None,
    library_transport: httpx.BaseTransport | None = None,
) -> FastAPI:
    settings.validate()
    app = FastAPI(title="metafeed", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.db = db
    app.state.library = LibrarySync(settings, db, library_transport)
    current_user = make_current_user(settings, db, usso, app.state.library)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = exc.detail if exc.detail in MESSAGES else STATUS_CODES.get(exc.status_code)
        return error_response(exc.status_code, code or "internal_error")

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(422, "invalid_request")

    @app.middleware("http")
    async def access_log(request: Request, call_next):
        header = request.headers.get("x-trace-id", "")
        trace_id = header if TRACE_RE.match(header) else uuid.uuid4().hex
        request.state.trace_id = trace_id
        request.state.user_id = None
        started = time.monotonic()
        try:
            response = await call_next(request)
        except Exception as exc:  # last resort: keep the JSON error contract
            log_event(
                trace_id, "api", "unhandled_error", error=type(exc).__name__, path=request.url.path
            )
            response = error_response(500, "internal_error")
        response.headers["x-trace-id"] = trace_id
        log_event(
            trace_id,
            "api",
            "request",
            user_id=request.state.user_id,
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=round((time.monotonic() - started) * 1000, 1),
        )
        return response

    router = APIRouter(prefix="/api/v1")

    @router.get("/health")
    def health() -> JSONResponse:
        now = datetime.now(UTC)
        try:
            with timeout(1):
                db.command("ping")
                heartbeat_age = worker_heartbeat_age_s(db, now)
                last_job = db.jobs.find_one(
                    {"kind": "run", "ended_at": {"$exists": True}},
                    {"ended_at": 1},
                    sort=[("ended_at", DESCENDING)],
                )
        except PyMongoError:
            return JSONResponse(
                {
                    "status": "unhealthy",
                    "mongo": False,
                    "last_job_finished_at": None,
                    "worker_heartbeat_age_s": None,
                },
                status_code=503,
            )
        last_finished = None
        if last_job is not None:
            last_finished_at = last_job["ended_at"]
            if last_finished_at.tzinfo is None:
                last_finished_at = last_finished_at.replace(tzinfo=UTC)
            last_finished = last_finished_at.isoformat()
        heartbeat_is_fresh = (
            heartbeat_age is not None and heartbeat_age <= 2 * settings.worker_interval_hours * 3600
        )
        return JSONResponse(
            {
                "status": "ok" if heartbeat_is_fresh else "unhealthy",
                "mongo": True,
                "last_job_finished_at": last_finished,
                "worker_heartbeat_age_s": heartbeat_age,
            },
            status_code=200 if heartbeat_is_fresh else 503,
        )

    @router.get("/me")
    def me(user: Annotated[CurrentUser, Depends(current_user)]) -> dict:
        return {"id": user.id, "name": user.name}

    app.include_router(router)
    app.include_router(build_projects_router(current_user))
    app.include_router(build_feed_router(current_user))
    app.include_router(build_runs_router(current_user))
    app.include_router(build_ask_router(current_user, settings))
    app.include_router(build_rewrite_router(current_user, settings))
    app.include_router(build_assist_router(current_user, settings))

    # Keep every API router ABOVE this line: the web app catch-all below must be the last route.
    dist = Path(settings.web_dist)
    if (dist / "index.html").is_file():
        if (dist / "assets").is_dir():
            app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def web_app(path: str):
            if path == "api" or path.startswith("api/"):
                raise StarletteHTTPException(404)
            file = (dist / path).resolve()
            if path and file.is_file() and file.is_relative_to(dist.resolve()):
                return FileResponse(file)
            return FileResponse(dist / "index.html")

    app.state.current_user = current_user
    return app
