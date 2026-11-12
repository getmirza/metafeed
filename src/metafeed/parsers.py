"""Parse RSS/Atom feeds (feedparser) and public Telegram web previews (t.me/s/<handle>)."""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import UTC, datetime

import feedparser
from selectolax.lexbor import LexborHTMLParser as HTMLParser

from metafeed.text import canonical_url, clean_html

MAX_TEXT_CHARS = 4000


class ParseError(Exception):
    pass


@dataclass(frozen=True)
class RawItem:
    url: str
    title: str
    text: str
    published_at: datetime | None


def _struct_time_to_utc(value) -> datetime | None:
    if not value:
        return None
    return datetime.fromtimestamp(calendar.timegm(value), tz=UTC)


def parse_feed(content: bytes) -> list[RawItem]:
    """RSS, Atom and RDF feeds. Raises ParseError for an unreadable document with no entries."""
    parsed = feedparser.parse(content)
    if not parsed.get("version"):
        # feedparser leaves version empty for documents that are not RSS, Atom or RDF (e.g. an HTML page)
        raise ParseError("document is not an RSS or Atom feed")
    if parsed.bozo and not parsed.entries:
        raise ParseError(f"unreadable feed: {parsed.get('bozo_exception')!r}")
    items: list[RawItem] = []
    for entry in parsed.entries:
        link = entry.get("link")
        if not link:
            continue
        body = entry.get("summary") or ""
        if not body and entry.get("content"):
            body = entry["content"][0].get("value", "")
        published = entry.get("published_parsed") or entry.get("updated_parsed")
        items.append(
            RawItem(
                url=canonical_url(link),
                title=clean_html(entry.get("title", ""))[:300],
                text=clean_html(body)[:MAX_TEXT_CHARS],
                published_at=_struct_time_to_utc(published),
            )
        )
    return items


def parse_telegram(html: bytes | str, handle: str) -> list[RawItem]:
    """Posts from a public channel preview page. Each post has a stable t.me/<channel>/<id> link."""
    tree = HTMLParser(html)
    items: list[RawItem] = []
    for node in tree.css("div.tgme_widget_message"):
        post = node.attributes.get("data-post") or ""
        if post.split("/", 1)[0].lower() != handle.lower():  # Telegram handles are case-insensitive
            continue
        body_node = node.css_first("div.tgme_widget_message_text")
        text = clean_html(body_node.html if body_node else "")
        if not text:
            continue
        time_node = node.css_first("time[datetime]")
        published = None
        if time_node is not None:
            published = datetime.fromisoformat(time_node.attributes["datetime"]).astimezone(UTC)
        items.append(
            RawItem(
                url=canonical_url(f"https://t.me/{post}"),
                title=text[:120],
                text=text[:MAX_TEXT_CHARS],
                published_at=published,
            )
        )
    return items
