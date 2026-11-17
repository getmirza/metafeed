"""A project's daily feed and reactions. Readable like a project; reactions are owner only."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.database import Database

from metafeed.api.auth import CurrentUser
from metafeed.api.deps import get_db
from metafeed.api.projects import _readable, _writable
from metafeed.api.schemas import ReactionBody
from metafeed.projects import ProjectError, mark_seen, react, remove_like, set_like
from metafeed.stages import day_key

DAYS_LISTED = 14
DAY_PATTERN = r"^\d{4}-\d{2}-\d{2}$"


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def _links(db: Database, entry: dict) -> list[dict]:
    """Link title and source name come from the item and source records, never from the body."""
    out = []
    for link in entry.get("links", []):
        item = db.items.find_one({"url": link["url"]}, {"title": 1})
        source = db.sources.find_one({"_id": link["source_id"]}, {"title": 1})
        out.append(
            {
                "title": (item or {}).get("title") or entry["title"],
                "url": link["url"],
                "source": (source or {}).get("title"),
            }
        )
    return out


def _flags(db: Database, user_id: str, project_id: str, cluster_ids: list[str]):
    """The caller's own liked and seen story ids. Nobody else's likes are read."""
    liked = {
        d["cluster_id"]
        for d in db.likes.find(
            {"user_id": user_id, "project_id": project_id, "cluster_id": {"$in": cluster_ids}}
        )
    }
    seen = {
        d["cluster_id"]
        for d in db.seen.find({"user_id": user_id, "cluster_id": {"$in": cluster_ids}})
    }
    return liked, seen


def _entry_out(db: Database, entry: dict, user_id: str | None = None, flags=None) -> dict:
    if flags is None:
        flags = _flags(db, user_id, entry["project_id"], [entry["cluster_id"]]) if user_id else ()
    liked, seen = flags or (set(), set())
    fresh = _aware(entry.get("fresh_at"))
    out = {
        "story_id": entry["cluster_id"],
        "title": entry["title"],
        "summary": entry["summary"],
        "why": entry["why_fa"],
        "links": _links(db, entry),
        "outside": bool(entry["outside"]),
        "origin": entry["origin"],
        "reaction": entry.get("reaction"),
        "published_at": fresh.isoformat() if fresh else None,
        "image": entry.get("image_url"),
        "kind": entry.get("kind") or "article",
        "liked": entry["cluster_id"] in liked,
        "seen": entry["cluster_id"] in seen,
    }
    if entry.get("original_title"):
        out["original_title"] = entry["original_title"]
    return out


def _shown_entry(db: Database, project_id: str, story_id: str) -> dict:
    entry = db.feed_entries.find_one(
        {"project_id": project_id, "cluster_id": story_id}, sort=[("day", -1)]
    )
    if entry is None:
        raise HTTPException(status_code=404, detail="not_found")
    return entry


def _job_covered(db: Database, project_id: str, day: str) -> bool:
    """A finished (ok or partial) run ended on `day` and ran with `--all` or listed this project.

    `jobs.project_ids` is null for a run over all projects, else the list given to the run.
    """
    around = datetime.fromisoformat(day).replace(tzinfo=UTC)
    jobs = db.jobs.find(
        {
            "status": {"$in": ["ok", "partial"]},
            "ended_at": {"$gte": around - timedelta(days=1), "$lt": around + timedelta(days=2)},
            "$or": [{"project_ids": None}, {"project_ids": project_id}],
        },
        {"ended_at": 1},
    )
    return any(day_key(_aware(j["ended_at"])) == day for j in jobs)


def build_feed_router(current_user: Callable[..., CurrentUser]) -> APIRouter:
    router = APIRouter(prefix="/api/v1")
    User = Annotated[CurrentUser, Depends(current_user)]
    Db = Annotated[Database, Depends(get_db)]

    @router.get("/projects/{project_id}/feed")
    def get_feed(
        project_id: str,
        user: User,
        db: Db,
        day: Annotated[str | None, Query(pattern=DAY_PATTERN)] = None,
    ) -> dict:
        _readable(db, user, project_id)
        if day is None:
            day = day_key(datetime.now(UTC))
        else:
            try:
                datetime.fromisoformat(day)
            except ValueError:
                raise HTTPException(status_code=422, detail="invalid_request") from None
        entries = list(
            db.feed_entries.find({"project_id": project_id, "day": day}).sort(
                [("score", -1), ("cluster_id", 1)]
            )
        )
        if entries:
            status = "ready"
        else:
            status = "empty" if _job_covered(db, project_id, day) else "not_run"
        flags = _flags(db, user.id, project_id, [e["cluster_id"] for e in entries])
        out = [_entry_out(db, e, user.id, flags) for e in entries]
        return {"day": day, "status": status, "entries": out}

    @router.get("/projects/{project_id}/feed/days")
    def feed_days(project_id: str, user: User, db: Db) -> dict:
        _readable(db, user, project_id)
        days = sorted(db.feed_entries.distinct("day", {"project_id": project_id}), reverse=True)
        return {"days": days[:DAYS_LISTED]}

    @router.post("/projects/{project_id}/stories/{story_id}/reaction")
    def react_to_story(project_id: str, story_id: str, body: ReactionBody, user: User, db: Db):
        _writable(db, user, project_id)
        entry = _shown_entry(db, project_id, story_id)  # only shown stories can be reacted to
        try:
            react(db, project_id, story_id, body.kind, datetime.now(UTC))
        except ProjectError:
            raise HTTPException(status_code=404, detail="not_found") from None
        db.feed_entries.update_many(
            {"project_id": project_id, "cluster_id": story_id}, {"$set": {"reaction": body.kind}}
        )
        mark_seen(db, user.id, story_id, datetime.now(UTC))
        return _entry_out(db, db.feed_entries.find_one({"_id": entry["_id"]}), user.id)

    @router.put("/projects/{project_id}/stories/{story_id}/like")
    def like_story(project_id: str, story_id: str, user: User, db: Db):
        _writable(db, user, project_id)
        entry = _shown_entry(db, project_id, story_id)
        cluster = db.clusters.find_one({"_id": story_id}, {"title": 1})
        now = datetime.now(UTC)
        set_like(db, user.id, project_id, story_id, (cluster or entry)["title"], now)
        mark_seen(db, user.id, story_id, now)
        return _entry_out(db, entry, user.id)

    @router.delete("/projects/{project_id}/stories/{story_id}/like")
    def unlike_story(project_id: str, story_id: str, user: User, db: Db):
        _writable(db, user, project_id)
        entry = _shown_entry(db, project_id, story_id)
        remove_like(db, user.id, project_id, story_id)
        return _entry_out(db, entry, user.id)

    @router.post("/projects/{project_id}/stories/{story_id}/seen", status_code=204)
    def see_story(project_id: str, story_id: str, user: User, db: Db) -> None:
        _readable(db, user, project_id)
        _shown_entry(db, project_id, story_id)
        mark_seen(db, user.id, story_id, datetime.now(UTC))

    return router
