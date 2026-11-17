"""Projects, sources and the catalog. Ownership: a project the caller may not read is a 404."""

import uuid
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from metafeed.api.auth import CurrentUser
from metafeed.api.deps import get_db
from metafeed.api.schemas import ProjectCreate, ProjectPatch, SourceCreate
from metafeed.fetch import is_public_url
from metafeed.projects import (
    add_source,
    delete_project,
    remove_source,
    upsert_project,
)
from metafeed.stages import day_key
from metafeed.text import canonical_url

MAX_PROJECTS = 10
MAX_SOURCES = 30


def _fail(status: int, code: str) -> HTTPException:
    return HTTPException(status_code=status, detail=code)


def _summary(project: dict, source_count: int) -> dict:
    return {
        "id": project["_id"],
        "title": project["title"],
        "topic": project["topic"],
        "visibility": project["visibility"],
        "source_count": source_count,
    }


def _source_out(doc: dict) -> dict:
    return {"id": doc["_id"], "kind": doc["kind"], "url": doc["url"], "title": doc.get("title")}


def _readable(db: Database, user: CurrentUser, project_id: str) -> dict:
    project = db.projects.find_one({"_id": project_id})
    if project is None or (project["user_id"] != user.id and project["visibility"] != "public"):
        raise _fail(404, "not_found")
    return project


def _writable(db: Database, user: CurrentUser, project_id: str) -> dict:
    project = db.projects.find_one({"_id": project_id})
    if project is None or project["user_id"] != user.id:
        raise _fail(404, "not_found")  # same answer as "does not exist": nothing is revealed
    return project


def _detail(db: Database, project: dict) -> dict:
    sources = list(db.project_sources.find({"project_id": project["_id"]}).sort("created_at", 1))
    return {**_summary(project, len(sources)), "sources": [_source_out(s) for s in sources]}


def _checked_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname or not is_public_url(url):
        raise _fail(422, "url_not_allowed")
    return canonical_url(url)


def build_projects_router(current_user: Callable[..., CurrentUser]) -> APIRouter:
    router = APIRouter(prefix="/api/v1")
    User = Annotated[CurrentUser, Depends(current_user)]
    Db = Annotated[Database, Depends(get_db)]

    @router.get("/projects")
    def list_projects(user: User, db: Db) -> list[dict]:
        projects = list(db.projects.find({"user_id": user.id}).sort("created", 1))
        counts = {
            row["_id"]: row["n"]
            for row in db.project_sources.aggregate(
                [
                    {"$match": {"project_id": {"$in": [p["_id"] for p in projects]}}},
                    {"$group": {"_id": "$project_id", "n": {"$sum": 1}}},
                ]
            )
        }
        today = defaultdict(list)  # project id -> story ids in today's feed
        for e in db.feed_entries.find(
            {
                "project_id": {"$in": [p["_id"] for p in projects]},
                "day": day_key(datetime.now(UTC)),
            },
            {"project_id": 1, "cluster_id": 1},
        ):
            today[e["project_id"]].append(e["cluster_id"])
        seen = {
            d["cluster_id"]
            for d in db.seen.find(
                {"user_id": user.id, "cluster_id": {"$in": [c for v in today.values() for c in v]}}
            )
        }
        return [
            {
                **_summary(p, counts.get(p["_id"], 0)),
                "unread": sum(1 for c in today[p["_id"]] if c not in seen),
            }
            for p in projects
        ]

    @router.post("/projects", status_code=201)
    def create_project(body: ProjectCreate, user: User, db: Db) -> dict:
        if db.projects.count_documents({"user_id": user.id}) >= MAX_PROJECTS:
            raise _fail(409, "too_many_projects")
        now = datetime.now(UTC)
        for _ in range(5):
            project_id = uuid.uuid4().hex[:12]  # URL-safe; the insert below refuses a duplicate
            try:
                db.projects.insert_one({"_id": project_id, "user_id": user.id, "created": now})
            except DuplicateKeyError:
                continue
            upsert_project(db, project_id, user.id, body.title, body.topic, now, body.visibility)
            return _detail(db, db.projects.find_one({"_id": project_id}))
        raise _fail(500, "internal_error")

    @router.get("/projects/{project_id}")
    def get_project(project_id: str, user: User, db: Db) -> dict:
        return _detail(db, _readable(db, user, project_id))

    @router.patch("/projects/{project_id}")
    def patch_project(project_id: str, body: ProjectPatch, user: User, db: Db) -> dict:
        project = _writable(db, user, project_id)
        changes = body.model_dump(exclude_none=True)
        update: dict = {"$set": {**changes, "updated_at": datetime.now(UTC)}}
        if "topic" in changes and changes["topic"] != project["topic"]:
            update["$unset"] = {"terms_cache": ""}
        db.projects.update_one({"_id": project_id}, update)
        return _detail(db, db.projects.find_one({"_id": project_id}))

    @router.delete("/projects/{project_id}", status_code=204)
    def delete_project_route(project_id: str, user: User, db: Db) -> None:
        _writable(db, user, project_id)
        delete_project(db, project_id)

    @router.post("/projects/{project_id}/sources", status_code=201)
    def create_source(project_id: str, body: SourceCreate, user: User, db: Db) -> dict:
        _writable(db, user, project_id)
        url = _checked_url(body.url)
        known = db.project_sources.count_documents({"project_id": project_id, "url": url}) > 0
        if (
            not known
            and db.project_sources.count_documents({"project_id": project_id}) >= MAX_SOURCES
        ):
            raise _fail(409, "too_many_sources")
        ref = add_source(db, project_id, body.kind, url, datetime.now(UTC))
        return _source_out(db.project_sources.find_one({"_id": ref}))

    @router.delete("/projects/{project_id}/sources/{source_ref}", status_code=204)
    def delete_source(project_id: str, source_ref: str, user: User, db: Db) -> None:
        _writable(db, user, project_id)
        if not remove_source(db, project_id, source_ref):
            raise _fail(404, "not_found")

    @router.get("/catalog")
    def catalog(user: User, db: Db) -> list[dict]:
        feeds = db.sources.find({"catalog": True, "enabled": True}).sort("_id", 1)
        return [
            {"id": s["_id"], "title": s.get("title"), "url": s["url"], "lang": s.get("lang")}
            for s in feeds
        ]

    return router
