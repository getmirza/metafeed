"""Stage 1: fetch new items from enabled sources.

Per-host politeness (min interval), robots.txt, bounded retries on transient errors, and a
per-source failure counter with backoff. One failing source never stops the stage.
"""

from __future__ import annotations

import ipaddress
import socket
import time
import urllib.robotparser
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import httpx
from pymongo.database import Database

from metafeed.log import log_event
from metafeed.parsers import RawItem, parse_article, parse_feed, parse_telegram
from metafeed.text import item_id

RETRYABLE_STATUS = {429, 500, 502, 503, 504}
MAX_BACKOFF_STEPS = 4
MAX_FAIL_BACKOFF_FACTOR = 2**MAX_BACKOFF_STEPS
MAX_ITEM_ATTEMPTS = 3  # a single article that failed this often is not fetched again


class FetchError(Exception):
    pass


def _resolve(host: str) -> list[str]:
    """All addresses a host name resolves to (tests replace this; no real DNS there)."""
    return [info[4][0] for info in socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)]


def is_public_url(url: str) -> bool:
    """True only for http(s) URLs whose host resolves to public addresses.

    Refuses private, loopback, link-local, reserved, multicast and unspecified addresses, and any
    host that does not resolve. Every resolved address must be public.
    """
    parts = urlsplit(url.strip())
    host = parts.hostname
    if parts.scheme not in ("http", "https") or not host:
        return False
    try:
        addresses = _resolve(host)
    except (OSError, UnicodeError):
        return False
    if not addresses:
        return False
    for raw in addresses:
        try:
            ip = ipaddress.ip_address(raw.split("%")[0])
        except ValueError:
            return False
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if ip.is_multicast or not ip.is_global:
            return False
    return True


class Fetcher:
    def __init__(
        self,
        client: httpx.Client,
        user_agent: str,
        host_min_interval: dict[str, float] | None = None,
        default_min_interval: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        retries: int = 2,
    ) -> None:
        self._client = client
        self._ua = user_agent
        self._intervals = host_min_interval or {}
        self._default_interval = default_min_interval
        self._sleep = sleep
        self._clock = clock
        self._retries = retries
        self._last_hit: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}

    def _respect_host_interval(self, host: str) -> None:
        interval = self._intervals.get(host, self._default_interval)
        last = self._last_hit.get(host)
        if last is not None:
            wait = interval - (self._clock() - last)
            if wait > 0:
                self._sleep(wait)
        self._last_hit[host] = self._clock()

    def _robots_for(self, url: str) -> urllib.robotparser.RobotFileParser:
        """RFC 9309: a 4xx robots.txt means no restrictions; 5xx or no answer means do not fetch."""
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            parser = urllib.robotparser.RobotFileParser()
            try:
                resp = self._client.get(
                    f"{origin}/robots.txt", headers={"User-Agent": self._ua}, timeout=10
                )
            except httpx.HTTPError as exc:
                raise FetchError(f"robots.txt unavailable: {type(exc).__name__}") from exc
            if resp.status_code >= 500:
                raise FetchError(f"robots.txt HTTP {resp.status_code}")
            if resp.status_code >= 400:
                parser.parse([])
            else:
                parser.parse(resp.text.splitlines())
            self._robots[origin] = parser
        return self._robots[origin]

    def _allowed(self, url: str) -> bool:
        return self._robots_for(url).can_fetch(self._ua, url)

    def get(self, url: str) -> httpx.Response:
        if not self._allowed(url):
            raise FetchError("disallowed by robots.txt")
        host = urlsplit(url).netloc
        delay = self._robots_for(url).crawl_delay(self._ua)
        if delay is not None:
            self._intervals[host] = max(
                self._intervals.get(host, self._default_interval), float(delay)
            )
        last_error: Exception | None = None
        for attempt in range(self._retries + 1):
            self._respect_host_interval(host)
            try:
                resp = self._client.get(
                    url, headers={"User-Agent": self._ua}, follow_redirects=True, timeout=20
                )
            except httpx.HTTPError as exc:
                last_error = FetchError(f"transport error: {type(exc).__name__}")
            else:
                if resp.status_code < 400:
                    return resp
                last_error = FetchError(f"HTTP {resp.status_code}")
                if resp.status_code not in RETRYABLE_STATUS:
                    raise last_error
            if attempt < self._retries:
                self._sleep(2**attempt)
        assert last_error is not None
        raise last_error


def fetch_source_items(fetcher: Fetcher, source: dict) -> list[RawItem]:
    kind = source["kind"]
    resp = fetcher.get(source["url"])
    if kind in ("rss", "youtube_channel"):
        return parse_feed(resp.content)
    if kind == "telegram_public":
        handle = urlsplit(source["url"]).path.rstrip("/").split("/")[-1]
        return parse_telegram(resp.text, handle=handle)
    raise FetchError(f"unknown source kind {kind!r}")


def is_due(source: dict, now: datetime, refresh_minutes: int) -> bool:
    last_attempt = source.get("last_attempt_at")
    if last_attempt is None:
        return True
    factor = 2 ** min(source.get("fail_count", 0), MAX_BACKOFF_STEPS)
    if last_attempt.tzinfo is None:
        last_attempt = last_attempt.replace(tzinfo=UTC)
    return now - last_attempt >= timedelta(minutes=refresh_minutes * factor)


def store_items(db: Database, source: dict, raws: list[RawItem], now: datetime) -> int:
    new = 0
    for raw in raws:
        # A known picture is never replaced by None: only set it when the new value has one.
        update: dict = {"$set": {"kind": raw.kind}}
        if raw.image_url is not None:
            update["$set"]["image_url"] = raw.image_url
        result = db.items.update_one(
            {"_id": item_id(raw.url)},
            {
                **update,
                "$setOnInsert": {
                    "source_id": source["_id"],
                    "url": raw.url,
                    "title": raw.title,
                    "text": raw.text,
                    "published_at": raw.published_at,
                    "fetched_at": now,
                    "normalized": False,
                    "cluster_id": None,
                },
            },
            upsert=True,
        )
        if result.upserted_id is not None:
            new += 1
    return new


def fetch_stage(
    db: Database,
    fetcher: Fetcher,
    now: datetime,
    refresh_minutes: int,
    trace_id: str,
    only_source_ids: list[str] | None = None,
) -> dict[str, int]:
    counts = {
        "sources_due": 0,
        "sources_ok": 0,
        "sources_failed": 0,
        "sources_empty": 0,
        "items_new": 0,
    }
    query: dict = {"enabled": True}
    if only_source_ids is not None:
        query["_id"] = {"$in": only_source_ids}
    for source in list(db.sources.find(query)):
        if not is_due(source, now, refresh_minutes):
            continue
        counts["sources_due"] += 1
        try:
            raws = fetch_source_items(fetcher, source)
            new = store_items(db, source, raws, now)
        except Exception as exc:  # noqa: BLE001  per-source isolation is the point
            message = str(exc) if isinstance(exc, FetchError) else f"{type(exc).__name__}: {exc}"
            message = message[:300]
            fails = source.get("fail_count", 0) + 1
            db.sources.update_one(
                {"_id": source["_id"]},
                {"$set": {"last_attempt_at": now, "last_error": message, "fail_count": fails}},
            )
            counts["sources_failed"] += 1
            log_event(
                trace_id,
                "fetch",
                "source_failed",
                source_id=source["_id"],
                error=message,
                fail_count=fails,
            )
            continue
        db.sources.update_one(
            {"_id": source["_id"]},
            {
                "$set": {
                    "last_attempt_at": now,
                    "last_fetched_at": now,
                    "last_error": None,
                    "fail_count": 0,
                },
            },
        )
        counts["sources_ok"] += 1
        if not raws:
            counts["sources_empty"] += 1  # reachable, but no items: visible, not silent
        counts["items_new"] += new
        log_event(
            trace_id,
            "fetch",
            "source_ok",
            source_id=source["_id"],
            parsed=len(raws),
            new=new,
        )
    return counts


def fetch_single_items(db: Database, fetcher: Fetcher, now: datetime, trace_id: str) -> dict:
    """Fetch article pages that users added as single-item sources and that are not stored yet.

    A failure is recorded on the project source (and retried next run); it never stops the stage.
    """
    counts = {"items_due": 0, "items_ok": 0, "items_failed": 0, "items_given_up": 0}
    for ps in list(db.project_sources.find({"kind": "item"})):
        if db.items.count_documents({"_id": ps["item_id"]}, limit=1):
            continue
        if ps.get("fail_count", 0) >= MAX_ITEM_ATTEMPTS:
            counts["items_given_up"] += 1  # visible on the source record and in `metafeed status`
            continue
        counts["items_due"] += 1
        try:
            raw = parse_article(fetcher.get(ps["url"]).content, ps["url"])
            store_items(db, {"_id": f"page:{urlsplit(ps['url']).netloc}"}, [raw], now)
        except Exception as exc:  # noqa: BLE001  per-item isolation
            message = (str(exc) if isinstance(exc, FetchError) else type(exc).__name__)[:300]
            db.project_sources.update_one(
                {"_id": ps["_id"]}, {"$set": {"last_error": message}, "$inc": {"fail_count": 1}}
            )
            counts["items_failed"] += 1
            log_event(trace_id, "fetch", "item_failed", project_source_id=ps["_id"], error=message)
            continue
        db.project_sources.update_one(
            {"_id": ps["_id"]}, {"$set": {"last_error": None, "fail_count": 0}}
        )
        counts["items_ok"] += 1
    return counts
