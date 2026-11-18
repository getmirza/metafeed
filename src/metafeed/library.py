"""Sync of projects and kept stories to the user's Mirza library.

A project is a library; keeping a story saves its link there. The RSS source list stays here.

The Metafeed write always comes first. Each library change is recorded in `library_outbox` as a
request to reconcile one thing (a project's library, or one story's link) with the current state in
this database, and is sent after the response. A failure leaves the entry for the same user's next
authenticated request: the user's own sign-in token is the only credential and is never stored.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
from pymongo import ASCENDING
from pymongo.database import Database

from metafeed.config import Settings
from metafeed.log import log_event

TIMEOUT_S = 5.0
LEASE = timedelta(seconds=30)
COOKIE = "usso-access-token"  # the cookie USSOAuthentication reads
PERMANENT = {
    400,
    403,
    409,
    410,
    413,
    422,
}  # the library refuses this change; retrying will not help


class LibraryError(Exception):
    """A library call failed. `status` is the HTTP status, or None for a network failure."""

    def __init__(self, status: int | None, reason: str):
        super().__init__(reason)
        self.status = status
        self.reason = reason


def credentials(request) -> dict[str, str] | None:
    """The caller's own sign-in as request headers, in the order USSOAuthentication reads them."""
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() == "bearer" and token.strip():
        return {"Authorization": f"Bearer {token.strip()}"}
    if cookie := request.cookies.get(COOKIE):
        return {"Authorization": f"Bearer {cookie}"}
    if key := request.headers.get("x-api-key"):
        return {"x-api-key": key}
    return None


class LibraryClient:
    def __init__(self, base_url: str, transport: httpx.BaseTransport | None = None):
        self._http = httpx.Client(
            base_url=base_url.rstrip("/") + "/library", timeout=TIMEOUT_S, transport=transport
        )

    def _call(self, creds: dict, method: str, path: str, json: dict | None = None):
        try:
            r = self._http.request(method, path, json=json, headers=creds)
        except httpx.HTTPError as exc:
            raise LibraryError(None, type(exc).__name__) from None
        if r.status_code >= 400:
            raise LibraryError(r.status_code, f"http_{r.status_code}")
        return r

    def create_library(self, creds: dict, name: str) -> str:
        return self._call(creds, "POST", "/libraries", {"name": name}).json()["id"]

    def patch_library(self, creds: dict, library_id: str, **fields) -> None:
        self._call(creds, "PATCH", f"/libraries/{library_id}", fields)

    def put_link(self, creds: dict, ref: str, library_id: str, title: str, url: str) -> str:
        body = {
            "kind": "link",
            "library_id": library_id,
            "title": title[:200],
            "url": url,
            "origin": "metafeed",
            "state": "synced",
        }
        return self._call(creds, "PUT", f"/sources/by-ref/{ref}", body).json()["id"]

    def delete_source(self, creds: dict, source_id: str) -> None:
        try:
            self._call(creds, "DELETE", f"/sources/{source_id}")
        except LibraryError as exc:
            if exc.status != 404:  # already gone is the wanted result
                raise


def client_ref(project_id: str, story_id: str) -> str:
    return f"metafeed-{project_id}-{story_id}"[:80]


class LibrarySync:
    def __init__(
        self, settings: Settings, db: Database, transport: httpx.BaseTransport | None = None
    ):
        self.db = db
        self.enabled = bool(settings.library_base_url)
        self.client = LibraryClient(settings.library_base_url, transport) if self.enabled else None

    # ---------- recording what must be sent ----------

    def _enqueue(self, user_id: str, op: str, project_id: str, key: str = "", **extra) -> None:
        if not self.enabled:
            return
        self.db.library_outbox.update_one(
            {"_id": f"{user_id}:{op}:{project_id}:{key}"},
            {
                "$set": {
                    "user_id": user_id,
                    "op": op,
                    "project_id": project_id,
                    "key": key,
                    "status": "pending",
                    "attempts": 0,
                    **extra,
                },
                "$inc": {"rev": 1},
                "$setOnInsert": {"created_at": datetime.now(UTC)},
            },
            upsert=True,
        )

    def project_changed(self, user_id: str, project_id: str) -> None:
        self._enqueue(user_id, "project", project_id)

    def story_changed(self, user_id: str, project_id: str, story_id: str) -> None:
        self._enqueue(user_id, "story", project_id, story_id, story_id=story_id)

    def project_deleted(self, user_id: str, project_id: str, library_id: str | None) -> None:
        if library_id:
            self._enqueue(user_id, "archive", project_id, library_id, library_id=library_id)

    def send_after_response(self, request, background, user_id: str) -> None:
        """Send this user's pending entries once the response is out."""
        if self.enabled:
            background.add_task(self.flush, user_id, credentials(request), request.state.trace_id)

    def has_pending(self, user_id: str) -> bool:
        return (
            self.enabled
            and self.db.library_outbox.count_documents(
                {"user_id": user_id, "status": "pending"}, limit=1
            )
            > 0
        )

    # ---------- sending ----------

    def flush(self, user_id: str, creds: dict | None, trace_id: str | None = None) -> None:
        """Send this user's pending entries with this user's own token. Never raises."""
        if not self.enabled or not creds:
            return
        try:
            entries = self.db.library_outbox.find({"user_id": user_id, "status": "pending"}).sort(
                "created_at", ASCENDING
            )
            for entry in list(entries):
                if not self._claim(entry["_id"]):
                    continue
                if not self._run(entry, creds, trace_id):
                    break  # the token or the library is not usable now; keep the rest in order
        except Exception as exc:  # a background task must not fail the caller's request
            log_event(trace_id, "library", "flush_error", user_id=user_id, error=type(exc).__name__)

    def _claim(self, entry_id: str) -> bool:
        now = datetime.now(UTC)
        got = self.db.library_outbox.update_one(
            {
                "_id": entry_id,
                "status": "pending",
                "$or": [{"locked_until": None}, {"locked_until": {"$lt": now}}],
            },
            {"$set": {"locked_until": now + LEASE}},
        )
        return got.modified_count == 1

    def _run(self, entry: dict, creds: dict, trace_id: str | None) -> bool:
        """True to go on with the next entry."""
        fields = {"user_id": entry["user_id"], "project_id": entry["project_id"], "op": entry["op"]}
        if entry.get("story_id"):
            fields["story_id"] = entry["story_id"]
        try:
            result = self._reconcile(entry, creds)
        except LibraryError as exc:
            permanent = exc.status in PERMANENT
            self.db.library_outbox.update_one(
                {"_id": entry["_id"]},
                {
                    "$set": {
                        "locked_until": None,
                        "last_error": exc.reason,
                        "status": "failed" if permanent else "pending",
                    },
                    "$inc": {"attempts": 1},
                },
            )
            log_event(trace_id, "library", "sync", result="failed", error=exc.reason, **fields)
            if exc.status == 404 and entry["op"] != "archive":
                # the library is gone: the next try makes a new one
                self.db.projects.update_one(
                    {"_id": entry["project_id"]}, {"$unset": {"library_id": ""}}
                )
            return permanent  # a refusal is this entry's problem only; anything else may be ours
        self.db.library_outbox.delete_one({"_id": entry["_id"], "rev": entry["rev"]})
        self.db.library_outbox.update_one({"_id": entry["_id"]}, {"$set": {"locked_until": None}})
        log_event(trace_id, "library", "sync", result=result, **fields)
        return True

    def _reconcile(self, entry: dict, creds: dict) -> str:
        if entry["op"] == "archive":
            try:
                self.client.patch_library(creds, entry["library_id"], archived=True)
            except LibraryError as exc:
                if exc.status != 404:
                    raise
            return "archived"
        project = self.db.projects.find_one(
            {"_id": entry["project_id"], "user_id": entry["user_id"]}
        )
        if project is None:
            return "skipped"
        if entry["op"] == "project":
            return self._sync_project(project, creds)
        return self._sync_story(project, entry["story_id"], creds)

    def _ensure_library(self, project: dict, creds: dict) -> str:
        if library_id := project.get("library_id"):
            return library_id
        library_id = self.client.create_library(creds, project["title"])
        self.db.projects.update_one({"_id": project["_id"]}, {"$set": {"library_id": library_id}})
        project["library_id"] = library_id
        return library_id

    def _sync_project(self, project: dict, creds: dict) -> str:
        if not project.get("library_id"):
            self._ensure_library(project, creds)
            return "created"
        self.client.patch_library(creds, project["library_id"], name=project["title"])
        return "renamed"

    def _sync_story(self, project: dict, story_id: str, creds: dict) -> str:
        key = f"{project['_id']}:{story_id}"
        reaction = self.db.reactions.find_one({"_id": key})
        if reaction is None:
            return "skipped"
        if reaction["kind"] != "add":
            if source_id := reaction.get("library_source_id"):
                self.client.delete_source(creds, source_id)
                self.db.reactions.update_one({"_id": key}, {"$unset": {"library_source_id": ""}})
                return "removed"
            return "skipped"
        item = self.db.items.find_one({"_id": reaction["item_id"]}, {"url": 1})
        if item is None:
            return "skipped"
        library_id = self._ensure_library(project, creds)
        title = (reaction.get("title") or "").strip() or item["url"]
        source_id = self.client.put_link(
            creds, client_ref(project["_id"], story_id), library_id, title, item["url"]
        )
        self.db.reactions.update_one({"_id": key}, {"$set": {"library_source_id": source_id}})
        return "saved"
