"""Shared per-user limits for user-triggered LLM calls such as ask and rewrite."""

from bson import ObjectId
from pymongo.database import Database


class DailyLimitReached(Exception):
    """The user has no calls left for this UTC day."""


def reserve_call(db: Database, user_id: str, day: str, kind: str, limit: int) -> ObjectId:
    """Reserve one daily call before contacting the LLM.

    The provisional zero cost keeps in-flight calls inside the same document shape as completed
    calls. Inserting before counting makes concurrent requests fail closed instead of exceeding
    the cap.
    """
    result = db.user_calls.insert_one({"user_id": user_id, "day": day, "kind": kind, "cost": 0.0})
    call_id = result.inserted_id
    if db.user_calls.count_documents({"user_id": user_id, "day": day}) > limit:
        db.user_calls.delete_one({"_id": call_id})
        raise DailyLimitReached
    return call_id


def finish_call(db: Database, call_id: ObjectId, cost: float) -> None:
    db.user_calls.update_one({"_id": call_id}, {"$set": {"cost": cost}})


def cancel_call(db: Database, call_id: ObjectId) -> None:
    db.user_calls.delete_one({"_id": call_id})


def calls_today(db: Database, user_id: str, day: str) -> int:
    """Calls counted against the daily cap: ask, rewrite and assist share one count."""
    return db.user_calls.count_documents({"user_id": user_id, "day": day})
