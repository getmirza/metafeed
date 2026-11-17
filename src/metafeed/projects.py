"""Users, projects, project sources, reactions, and the source catalog.

A project is a topic a user chose plus the sources the user put in. A source is either an ongoing
RSS feed (`kind: rss`) or one article (`kind: item`). Adding an item from the feed puts it into the
same source list. The catalog is a curated list of RSS feeds users can pick from; it is not a
global feed.

Fetch state lives in `sources`, one document per distinct feed URL, so a feed used by several
projects is fetched once.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path

import yaml
from pymongo.database import Database

from metafeed.text import canonical_url, item_id

KINDS = ("rss", "item")
VISIBILITIES = ("public", "private")


class ProjectError(ValueError):
    pass


def project_settings(project: dict, default_feed_cap: int) -> dict:
    """The project's settings with every key filled. A missing key means the default."""
    stored = project.get("settings") or {}
    return {
        "outside_enabled": stored.get("outside_enabled", True),
        "feed_cap": stored.get("feed_cap", default_feed_cap),
        "in_all_feed": stored.get("in_all_feed", True),
    }


def _short_hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:16]


# ---------- catalog and fetch registry ----------


def load_catalog(db: Database, path: Path) -> int:
    """Upsert catalog feeds into `sources`. Only RSS is accepted in this step. Fetch state is kept."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    count = 0
    for src in data["sources"]:
        if src.get("kind") != "rss":
            raise ProjectError(f"catalog entry {src.get('id')!r}: only kind rss is allowed")
        doc = {k: v for k, v in src.items() if k != "id"}
        doc["url"] = canonical_url(doc["url"])
        db.sources.update_one(
            {"_id": src["id"]},
            {
                "$set": {**doc, "catalog": True},
                "$setOnInsert": {"fail_count": 0, "last_error": None, "last_attempt_at": None},
            },
            upsert=True,
        )
        count += 1
    return count


def ensure_feed_source(db: Database, url: str, title: str | None = None) -> str:
    """Return the `sources` id for an RSS URL, creating a non-catalog entry when it is new."""
    url = canonical_url(url)
    existing = db.sources.find_one({"url": url}, {"_id": 1})
    if existing:
        return existing["_id"]
    source_id = f"feed-{_short_hash(url)}"
    db.sources.update_one(
        {"_id": source_id},
        {
            "$setOnInsert": {
                "kind": "rss",
                "url": url,
                "title": title or url,
                "enabled": True,
                "catalog": False,
                "fail_count": 0,
                "last_error": None,
                "last_attempt_at": None,
            }
        },
        upsert=True,
    )
    return source_id


# ---------- users and projects ----------


def upsert_user(db: Database, user_id: str, name: str, now: datetime) -> None:
    db.users.update_one(
        {"_id": user_id},
        {"$set": {"name": name}, "$setOnInsert": {"created_at": now}},
        upsert=True,
    )


def upsert_project(
    db: Database,
    project_id: str,
    user_id: str,
    title: str,
    topic: str,
    now: datetime,
    visibility: str = "public",
) -> None:
    if visibility not in VISIBILITIES:
        raise ProjectError(f"visibility must be one of {VISIBILITIES}")
    if not topic.strip():
        raise ProjectError("topic must not be empty")
    if db.users.count_documents({"_id": user_id}) == 0:
        raise ProjectError(f"unknown user {user_id!r}")
    db.projects.update_one(
        {"_id": project_id},
        {
            "$set": {
                "user_id": user_id,
                "title": title,
                "topic": topic.strip(),
                "visibility": visibility,
                "updated_at": now,
            },
            "$setOnInsert": {"created": now},
        },
        upsert=True,
    )


def add_source(
    db: Database,
    project_id: str,
    kind: str,
    url: str,
    now: datetime,
    title: str | None = None,
    added_from_item_id: str | None = None,
) -> str:
    """Add an RSS feed or one article to a project. Idempotent per project and URL."""
    if kind not in KINDS:
        raise ProjectError(f"kind must be one of {KINDS}")
    if db.projects.count_documents({"_id": project_id}) == 0:
        raise ProjectError(f"unknown project {project_id!r}")
    url = canonical_url(url)
    doc: dict = {"project_id": project_id, "kind": kind, "url": url, "title": title}
    if kind == "rss":
        doc["source_id"] = ensure_feed_source(db, url, title)
    else:
        doc["item_id"] = item_id(url)
        doc["added_from_item_id"] = added_from_item_id
    ps_id = f"{project_id}:{_short_hash(url)}"
    db.project_sources.update_one(
        {"_id": ps_id}, {"$set": doc, "$setOnInsert": {"created_at": now}}, upsert=True
    )
    return ps_id


def remove_source(db: Database, project_id: str, source_ref: str) -> bool:
    """Remove one source of a project. The shared feed or item records stay."""
    return (
        db.project_sources.delete_one({"_id": source_ref, "project_id": project_id}).deleted_count
        == 1
    )


# Collections whose documents belong to one project. Shared `items`, `clusters`, `sources` are not.
PROJECT_OWNED = (
    "project_sources",
    "reactions",
    "likes",
    "judgments",
    "feed_entries",
    "shown",
    "judge_usage",
)


def delete_project(db: Database, project_id: str) -> bool:
    """Delete a project and only its own records."""
    for name in PROJECT_OWNED:
        db[name].delete_many({"project_id": project_id})
    return db.projects.delete_one({"_id": project_id}).deleted_count == 1


def load_projects(db: Database, path: Path, now: datetime) -> int:
    """Seed users, projects and their sources. Catalog sources are referenced by catalog id."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    for user in data.get("users", []):
        upsert_user(db, user["id"], user.get("name", user["id"]), now)
    for proj in data["projects"]:
        upsert_project(
            db,
            proj["id"],
            proj["user_id"],
            proj["title"],
            proj["topic"],
            now,
            proj.get("visibility", "public"),
        )
        for ref in proj.get("catalog_sources", []):
            src = db.sources.find_one({"_id": ref, "catalog": True})
            if src is None:
                raise ProjectError(f"project {proj['id']}: catalog source {ref!r} is not loaded")
            add_source(db, proj["id"], "rss", src["url"], now, title=src.get("title"))
        for src in proj.get("sources", []):
            add_source(db, proj["id"], src["kind"], src["url"], now, title=src.get("title"))
    return len(data["projects"])


def migrate_profiles(db: Database, user_id: str, now: datetime) -> int:
    """One-off: turn step-1 `profiles` into projects owned by `user_id`. Idempotent.

    A profile had no sources of its own, so the migrated project starts with none; add them from
    the catalog. Old judgments and feed entries keyed by profile are dropped (they used keywords
    only and are cheap to rebuild).
    """
    upsert_user(db, user_id, user_id, now)
    moved = 0
    for prof in db.profiles.find():
        if db.projects.count_documents({"_id": prof["_id"]}) == 0:
            upsert_project(db, prof["_id"], user_id, prof["_id"], prof.get("interests", ""), now)
            moved += 1
    db.judgments.delete_many({"profile_id": {"$exists": True}})
    db.feed_entries.delete_many({"profile_id": {"$exists": True}})
    for coll in (db.judgments, db.feed_entries):
        for name, spec in coll.index_information().items():
            if any(key == "profile_id" for key, _dir in spec["key"]):
                coll.drop_index(name)  # old unique keys would clash on project-keyed documents
    return moved


# ---------- reactions ----------


def react(db: Database, project_id: str, cluster_id: str, kind: str, now: datetime) -> None:
    """`add` puts the story's lead article into the project's sources; `reject` hides it.

    Both are remembered, so the story is never suggested again and the judge sees it as taste.
    """
    if kind not in ("add", "reject"):
        raise ProjectError("reaction must be add or reject")
    project = db.projects.find_one({"_id": project_id})
    if project is None:
        raise ProjectError(f"unknown project {project_id!r}")
    cluster = db.clusters.find_one({"_id": cluster_id})
    if cluster is None:
        raise ProjectError(f"unknown story {cluster_id!r}")
    rep = db.items.find_one({"_id": cluster["rep_item_id"]})
    db.reactions.update_one(
        {"_id": f"{project_id}:{cluster_id}"},
        {
            "$set": {
                "user_id": project["user_id"],
                "project_id": project_id,
                "cluster_id": cluster_id,
                "item_id": cluster["rep_item_id"],
                "title": cluster["title"],
                "kind": kind,
                "updated_at": now,
            },
            "$setOnInsert": {"created_at": now},
        },
        upsert=True,
    )
    if kind == "add" and rep is not None:
        add_source(
            db,
            project_id,
            "item",
            rep["url"],
            now,
            title=rep["title"],
            added_from_item_id=rep["_id"],
        )
    if kind == "reject":
        db.project_sources.delete_many(
            {"project_id": project_id, "kind": "item", "added_from_item_id": cluster["rep_item_id"]}
        )


# ---------- likes and seen ----------


def set_like(
    db: Database, user_id: str, project_id: str, cluster_id: str, title: str, now: datetime
) -> None:
    """A private like. It is taste for the judge but never creates a project source."""
    db.likes.update_one(
        {"user_id": user_id, "project_id": project_id, "cluster_id": cluster_id},
        {"$set": {"title": title}, "$setOnInsert": {"at": now}},
        upsert=True,
    )


def remove_like(db: Database, user_id: str, project_id: str, cluster_id: str) -> None:
    db.likes.delete_one({"user_id": user_id, "project_id": project_id, "cluster_id": cluster_id})


def mark_seen(db: Database, user_id: str, cluster_id: str, now: datetime) -> None:
    """Idempotent: the first time a user saw the story stays."""
    db.seen.update_one(
        {"user_id": user_id, "cluster_id": cluster_id}, {"$setOnInsert": {"at": now}}, upsert=True
    )


# ---------- what a project reads ----------


def project_rss_source_ids(db: Database, project_id: str) -> set[str]:
    return {
        ps["source_id"] for ps in db.project_sources.find({"project_id": project_id, "kind": "rss"})
    }


def fetchable_source_ids(db: Database, include_catalog: bool) -> list[str]:
    """Feeds used by any project, plus enabled catalog feeds when asked. Each is fetched once."""
    ids = set(db.project_sources.distinct("source_id", {"kind": "rss"}))
    if include_catalog:
        ids |= {s["_id"] for s in db.sources.find({"catalog": True, "enabled": True}, {"_id": 1})}
    enabled = {s["_id"] for s in db.sources.find({"_id": {"$in": list(ids)}, "enabled": True})}
    return sorted(enabled)


def source_origins(db: Database, project: dict) -> dict[str, str]:
    """For each source the project may read: "own", "catalog" or "public_project".

    Feeds that only private projects of other users read are missing, so their items are never
    suggested to this project.
    """
    own = project_rss_source_ids(db, project["_id"])
    origins = {sid: "own" for sid in own}
    for src in db.sources.find({"catalog": True, "enabled": True}, {"_id": 1}):
        origins.setdefault(src["_id"], "catalog")
    public = [
        p["_id"]
        for p in db.projects.find(
            {"visibility": "public", "_id": {"$ne": project["_id"]}}, {"_id": 1}
        )
    ]
    for sid in db.project_sources.distinct(
        "source_id", {"kind": "rss", "project_id": {"$in": public}}
    ):
        origins.setdefault(sid, "public_project")
    return origins
