"""Parse RSS/Atom feeds (feedparser) and public Telegram web previews (t.me/s/<handle>)."""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urljoin, urlsplit

import feedparser
from selectolax.lexbor import LexborHTMLParser as HTMLParser

from metafeed.text import canonical_url, clean_html

MAX_TEXT_CHARS = 4000
MAX_IMAGE_URL_CHARS = 2000


class ParseError(Exception):
    pass


@dataclass(frozen=True)
class RawItem:
    url: str
    title: str
    text: str
    published_at: datetime | None
    image_url: str | None = None
    kind: str = "article"


def _struct_time_to_utc(value) -> datetime | None:
    if not value:
        return None
    return datetime.fromtimestamp(calendar.timegm(value), tz=UTC)


def _image_url(value: str | None, base: str) -> str | None:
    """Absolute https URL of at most 2000 characters, else None. No network call."""
    if not value or not value.strip():
        return None
    try:
        url = urljoin(base, value.strip())
        scheme = urlsplit(url).scheme
    except ValueError:
        return None
    if scheme != "https" or len(url) > MAX_IMAGE_URL_CHARS:
        return None
    return url


def _entry_image(entry, link: str, body_html: str) -> str | None:
    """First of: media:content image, media:thumbnail, image enclosure, first <img> of the body."""
    candidates: list[str | None] = []
    for m in entry.get("media_content") or []:
        mtype = m.get("type") or ""
        if m.get("medium") == "image" or mtype.startswith("image/"):
            candidates.append(m.get("url"))
    candidates += [t.get("url") for t in entry.get("media_thumbnail") or []]
    candidates += [
        e.get("href")
        for e in entry.get("enclosures") or []
        if (e.get("type") or "").startswith("image/")
    ]
    if body_html:
        img = HTMLParser(body_html).css_first("img[src]")
        if img is not None:
            candidates.append(img.attributes.get("src"))
    for c in candidates:
        url = _image_url(c, link)
        if url:
            return url
    return None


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
        video = any(
            (e.get("type") or "").startswith("video/") for e in entry.get("enclosures") or []
        )
        items.append(
            RawItem(
                url=canonical_url(link),
                title=clean_html(entry.get("title", ""))[:300],
                text=clean_html(body)[:MAX_TEXT_CHARS],
                published_at=_struct_time_to_utc(published),
                image_url=_entry_image(entry, link, body or ""),
                kind="video" if video else "article",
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


def parse_article(html: bytes | str, url: str) -> RawItem:
    """One article page (a single-item source). Title from og:title or <title>; text from
    og:description plus paragraph text. Raises ParseError when the page has no title and no text."""
    tree = HTMLParser(html)

    def meta(name: str) -> str:
        node = tree.css_first(f'meta[property="{name}"]') or tree.css_first(f'meta[name="{name}"]')
        return (node.attributes.get("content") or "").strip() if node is not None else ""

    title = meta("og:title")
    if not title:
        node = tree.css_first("title")
        title = node.text(strip=True) if node is not None else ""
    paragraphs = [p.text(separator=" ", strip=True) for p in tree.css("article p, main p, p")]
    seen: dict[str, None] = {}
    for p in paragraphs:
        if len(p) >= 40:
            seen.setdefault(p, None)
    text = " ".join([meta("og:description"), *seen]).strip()
    if not title and not text:
        raise ParseError("page has no title and no text")
    published = None
    raw_time = meta("article:published_time")
    if raw_time:
        try:
            published = datetime.fromisoformat(raw_time.replace("Z", "+00:00")).astimezone(UTC)
        except ValueError:
            published = None
    return RawItem(
        image_url=_image_url(meta("og:image") or meta("twitter:image"), url),
        url=canonical_url(url),
        title=clean_html(title)[:300],
        text=clean_html(text)[:MAX_TEXT_CHARS],
        published_at=published,
    )
