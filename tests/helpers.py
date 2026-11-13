"""Shared builders for pipeline tests: mock HTTP routes, RSS documents, projects and sources."""

from datetime import UTC, datetime
from email.utils import format_datetime

import httpx

from metafeed.config import load_settings
from metafeed.fetch import Fetcher

UA = "metafeed-test/0.1"
NOW = datetime(2026, 11, 12, 6, 0, tzinfo=UTC)


def rss(items: list[tuple[str, str, str]], published=None) -> bytes:
    """items: (title, link, description). Published at `published` (default NOW)."""
    when = format_datetime(published or NOW)
    body = "".join(
        f"<item><title>{t}</title><link>{link}</link><description>{d}</description>"
        f"<pubDate>{when}</pubDate></item>"
        for t, link, d in items
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
        f"<title>test</title>{body}</channel></rss>"
    ).encode()


def telegram_page(handle: str, posts: list[tuple[int, str]]) -> bytes:
    blocks = "".join(
        f'<div class="tgme_widget_message" data-post="{handle}/{pid}">'
        f'<div class="tgme_widget_message_text">{text}</div>'
        f'<a class="tgme_widget_message_date" href="https://t.me/{handle}/{pid}">'
        f'<time datetime="{NOW.isoformat()}">x</time></a></div>'
        for pid, text in posts
    )
    return f"<html><body>{blocks}</body></html>".encode()


def mock_client(routes: dict[str, tuple[int, bytes]], robots: str | None = None) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/robots.txt"):
            if robots is None:
                return httpx.Response(404)
            return httpx.Response(200, content=robots.encode())
        status, body = routes.get(url, (404, b"not found"))
        return httpx.Response(status, content=body)

    return httpx.Client(transport=httpx.MockTransport(handler))


def fetcher_for(client: httpx.Client) -> Fetcher:
    return Fetcher(client, UA, sleep=lambda _s: None, clock=lambda: 0.0)


def settings(**overrides):
    env = {"METAFEED_RUN_BUDGET_USD": "0.20", "METAFEED_DEDUPE_THRESHOLD": "0.5"}
    env.update({k: str(v) for k, v in overrides.items()})
    return load_settings(env)


def add_source(db, source_id, kind, url, enabled=True, catalog=False):
    db.sources.insert_one(
        {
            "_id": source_id,
            "kind": kind,
            "url": url,
            "title": source_id,
            "lang": "fa",
            "enabled": enabled,
            "catalog": catalog,
            "fail_count": 0,
            "last_error": None,
            "last_attempt_at": None,
        }
    )


def add_project(db, project_id, topic, source_urls=(), user_id="u1", visibility="public"):
    """A project with RSS sources. Feeds must already exist in `sources` (see add_source)."""
    from metafeed.projects import add_source as add_project_source
    from metafeed.projects import upsert_project, upsert_user

    upsert_user(db, user_id, user_id, NOW)
    upsert_project(db, project_id, user_id, project_id, topic, NOW, visibility)
    for url in source_urls:
        add_project_source(db, project_id, "rss", url, NOW)
