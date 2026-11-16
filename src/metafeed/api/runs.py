"""Run-now: the owner asks for a project's feed to be built; the worker (not this process) does it."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pymongo import DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from metafeed.api.auth import CurrentUser
from metafeed.api.deps import get_db

MAX_REQUESTS_PER_DAY = 3


def _fail(status: int, code: str) -> HTTPException:
    return HTTPException(status_code=status, detail=code)


def _writable(db: Database, user: CurrentUser, project_id: str) -> dict:
    project = db.projects.find_one({"_id": project_id})
    if project is None or project["user_id"] != user.id:
        raise _fail(404, "not_found")  # same answer as "does not exist": nothing is revealed
    return project


def _status(doc: dict) -> dict:
    return {
        "request_id": doc["_id"],
        "status": doc["status"],
        "error": doc.get("error"),
        "created": doc["created"],
        "finished": doc.get("finished"),
    }


def build_runs_router(current_user: Callable[..., CurrentUser]) -> APIRouter:
    router = APIRouter(prefix="/api/v1")
    User = Annotated[CurrentUser, Depends(current_user)]
    Db = Annotated[Database, Depends(get_db)]

    @router.post("/projects/{project_id}/run")
    def queue_run(project_id: str, user: User, db: Db) -> dict:
        _writable(db, user, project_id)
        open_request = db.run_requests.find_one({"project_id": project_id, "open": True})
        if open_request is not None:
            return {"request_id": open_request["_id"], "status": open_request["status"]}
        now = datetime.now(UTC)
        today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if (
            db.run_requests.count_documents({"project_id": project_id, "created": {"$gte": today}})
            >= MAX_REQUESTS_PER_DAY
        ):
            raise _fail(429, "run_limit")
        doc = {
            "_id": uuid.uuid4().hex,
            "project_id": project_id,
            "user_id": user.id,
            "status": "queued",
            "open": True,
            "created": now,
        }
        try:
            db.run_requests.insert_one(doc)
        except DuplicateKeyError:  # a concurrent request won the race: return that one
            existing = db.run_requests.find_one({"project_id": project_id, "open": True})
            if existing is None:
                raise _fail(500, "internal_error") from None
            return {"request_id": existing["_id"], "status": existing["status"]}
        return {"request_id": doc["_id"], "status": "queued"}

    @router.get("/projects/{project_id}/run")
    def latest_run(project_id: str, user: User, db: Db) -> dict:
        _writable(db, user, project_id)
        doc = db.run_requests.find_one({"project_id": project_id}, sort=[("created", DESCENDING)])
        if doc is None:
            raise _fail(404, "not_found")
        return _status(doc)

    return router
