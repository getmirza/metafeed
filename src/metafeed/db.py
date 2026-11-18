"""MongoDB access: collections, indexes and the single-run lock."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from pymongo import ASCENDING, MongoClient, ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from metafeed.config import Settings


def connect(settings: Settings) -> Database:
    client = MongoClient(settings.mongo_uri, serverSelectionTimeoutMS=10_000)
    return client[settings.mongo_db]


def ensure_indexes(db: Database) -> None:
    db.items.create_index([("url", ASCENDING)], unique=True)
    db.items.create_index([("cluster_id", ASCENDING)])
    db.items.create_index([("normalized", ASCENDING)])
    db.items.create_index([("fetched_at", ASCENDING)])
    db.clusters.create_index([("fresh_at", ASCENDING)])
    db.projects.create_index([("user_id", ASCENDING)])
    db.project_sources.create_index([("project_id", ASCENDING), ("url", ASCENDING)], unique=True)
    db.project_sources.create_index([("source_id", ASCENDING)])
    # partial: a step-1 database still holds profile-keyed documents until `migrate-profiles`
    has_project = {"partialFilterExpression": {"project_id": {"$exists": True}}}
    db.reactions.create_index(
        [("project_id", ASCENDING), ("cluster_id", ASCENDING)], unique=True, **has_project
    )
    db.judgments.create_index(
        [("project_id", ASCENDING), ("cluster_id", ASCENDING)], unique=True, **has_project
    )
    db.feed_entries.create_index(
        [("project_id", ASCENDING), ("day", ASCENDING), ("cluster_id", ASCENDING)],
        unique=True,
        **has_project,
    )
    db.likes.create_index(
        [("user_id", ASCENDING), ("project_id", ASCENDING), ("cluster_id", ASCENDING)], unique=True
    )
    db.seen.create_index([("user_id", ASCENDING), ("cluster_id", ASCENDING)], unique=True)
    db.shown.create_index([("project_id", ASCENDING), ("first_day", ASCENDING)])
    db.library_outbox.create_index([("user_id", ASCENDING), ("status", ASCENDING)])
    db.llm_calls.create_index([("trace_id", ASCENDING)])
    db.jobs.create_index([("started_at", ASCENDING)])
    db.run_requests.create_index([("project_id", ASCENDING), ("created", ASCENDING)])
    db.run_requests.create_index([("status", ASCENDING), ("created", ASCENDING)])
    # one open (queued or running) request per project, even under concurrent POSTs
    db.run_requests.create_index(
        [("project_id", ASCENDING)],
        unique=True,
        partialFilterExpression={"open": True},
    )


def worker_heartbeat_age_s(db: Database, now: datetime) -> float | None:
    heartbeat = db.heartbeat.find_one({"_id": "worker"}, {"at": 1})
    if heartbeat is None:
        return None
    at = heartbeat["at"]
    if at.tzinfo is None:
        at = at.replace(tzinfo=UTC)
    return max(0.0, (now - at).total_seconds())


def acquire_lock(db: Database, owner: str, now: datetime, ttl: timedelta) -> bool:
    """Take the single pipeline lock unless another live run holds it. Expired locks are taken over."""
    try:
        doc = db.locks.find_one_and_update(
            {"_id": "pipeline", "expires_at": {"$lt": now}},
            {"$set": {"owner": owner, "expires_at": now + ttl, "taken_at": now}},
            return_document=ReturnDocument.AFTER,
        )
        if doc is not None:
            return True
        db.locks.insert_one(
            {"_id": "pipeline", "owner": owner, "expires_at": now + ttl, "taken_at": now}
        )
        return True
    except DuplicateKeyError:
        return False


def release_lock(db: Database, owner: str) -> None:
    db.locks.delete_one({"_id": "pipeline", "owner": owner})
