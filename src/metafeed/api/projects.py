"""Projects, sources and the catalog. Ownership: a project the caller may not read is a 404."""

import uuid
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from metafeed.api.auth import CurrentUser
from metafeed.api.deps import get_db
from metafeed.api.schemas import ProjectCreate, ProjectPatch, SourceCreate
from metafeed.fetch import is_public_url
from metafeed.projects import (
    add_source,
    delete_project,
    project_settings,
    remove_source,
    upsert_project,
)
from metafeed.stages import day_key
from metafeed.text import canonical_url, tokens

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


def _settings_changes(body) -> dict:
    """Dotted `$set` keys for the settings the caller gave, so other keys stay."""
    given = body.settings.model_dump(exclude_none=True) if body.settings else {}
    return {f"settings.{k}": v for k, v in given.items()}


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


def _week_stats(db: Database, project_id: str, sources: list[dict]) -> tuple[dict, dict]:
    """Per-feed (items fetched, entries picked) and the project totals for the last 7 days."""
    cutoff = datetime.now(UTC) - timedelta(days=7)
    feed_ids = [s["source_id"] for s in sources if s["kind"] == "rss"]
    items = {
        row["_id"]: row["n"]
        for row in db.items.aggregate(
            [
                {"$match": {"source_id": {"$in": feed_ids}, "fetched_at": {"$gte": cutoff}}},
                {"$group": {"_id": "$source_id", "n": {"$sum": 1}}},
            ]
        )
    }
    entries = list(
        db.feed_entries.find(
            {"project_id": project_id, "created_at": {"$gte": cutoff}}, {"cluster_id": 1}
        )
    )
    lead = {
        c["_id"]: c.get("rep_source_id")
        for c in db.clusters.find({"_id": {"$in": [e["cluster_id"] for e in entries]}})
    }
    picked: dict[str, int] = {}
    for e in entries:
        sid = lead.get(e["cluster_id"])
        picked[sid] = picked.get(sid, 0) + 1
    saved = db.reactions.count_documents(
        {"project_id": project_id, "kind": "add", "updated_at": {"$gte": cutoff}}
    )
    totals = {
        "items": sum(items.values()),
        "picked": len(entries),
        "saved": saved,
    }
    return {sid: (items.get(sid, 0), picked.get(sid, 0)) for sid in feed_ids}, totals


def _detail(db: Database, project: dict, default_cap: int) -> dict:
    sources = list(db.project_sources.find({"project_id": project["_id"]}).sort("created_at", 1))
    per_feed, week = _week_stats(db, project["_id"], sources)
    out = []
    for s in sources:
        row = _source_out(s)
        if s["kind"] == "rss":
            row["week_items"], row["week_picked"] = per_feed[s["source_id"]]
        out.append(row)
    return {
        **_summary(project, len(sources)),
        "settings": project_settings(project, default_cap),
        "sources": out,
        "week": week,
    }


def _checked_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname or not is_public_url(url):
        raise _fail(422, "url_not_allowed")
    return canonical_url(url)


def _cap(request: Request) -> int:
    return request.app.state.settings.feed_cap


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
    def create_project(
        body: ProjectCreate, user: User, db: Db, request: Request, background: BackgroundTasks
    ) -> dict:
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
            if changes := _settings_changes(body):
                db.projects.update_one({"_id": project_id}, {"$set": changes})
            library = request.app.state.library
            library.project_changed(user.id, project_id)
            library.send_after_response(request, background, user.id)
            return _detail(db, db.projects.find_one({"_id": project_id}), _cap(request))
        raise _fail(500, "internal_error")

    @router.get("/projects/{project_id}")
    def get_project(project_id: str, user: User, db: Db, request: Request) -> dict:
        return _detail(db, _readable(db, user, project_id), _cap(request))

    @router.patch("/projects/{project_id}")
    def patch_project(
        project_id: str,
        body: ProjectPatch,
        user: User,
        db: Db,
        request: Request,
        background: BackgroundTasks,
    ) -> dict:
        project = _writable(db, user, project_id)
        changes = body.model_dump(exclude_none=True, exclude={"settings"})
        update: dict = {
            "$set": {**changes, **_settings_changes(body), "updated_at": datetime.now(UTC)}
        }
        if "topic" in changes and changes["topic"] != project["topic"]:
            update["$unset"] = {"terms_cache": ""}
        db.projects.update_one({"_id": project_id}, update)
        if "title" in changes and changes["title"] != project["title"]:
            library = request.app.state.library
            library.project_changed(user.id, project_id)
            library.send_after_response(request, background, user.id)
        return _detail(db, db.projects.find_one({"_id": project_id}), _cap(request))

    @router.delete("/projects/{project_id}", status_code=204)
    def delete_project_route(
        project_id: str, user: User, db: Db, request: Request, background: BackgroundTasks
    ) -> None:
        project = _writable(db, user, project_id)
        delete_project(db, project_id)
        library = request.app.state.library  # the library is archived, never deleted
        library.project_deleted(user.id, project_id, project.get("library_id"))
        library.send_after_response(request, background, user.id)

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
    def catalog(
        user: User,
        db: Db,
        topic: Annotated[str | None, Query(min_length=10, max_length=500)] = None,
    ) -> list[dict]:
        feeds = list(db.sources.find({"catalog": True, "enabled": True}).sort("_id", 1))
        rows = [
            {"id": s["_id"], "title": s.get("title"), "url": s["url"], "lang": s.get("lang")}
            for s in feeds
        ]
        if topic is None:
            return rows
        words = {w for w in tokens(topic) if len(w) >= 3}
        for row, s in zip(rows, feeds, strict=True):
            have = set(tokens(f"{s.get('title') or ''} {' '.join(s.get('keywords') or [])}"))
            row["match"] = len(words & have)
        return sorted(rows, key=lambda r: -r["match"])  # stable: ties keep catalog order

    return router
