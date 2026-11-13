"""Text helpers: HTML cleaning, canonical URLs, Persian normalisation, language guess."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from selectolax.lexbor import LexborHTMLParser as HTMLParser

_TRACKING_PARAMS = ("utm_", "fbclid", "gclid", "ref_src")
_PERSIAN_MAP = str.maketrans({"ي": "ی", "ك": "ک", "ى": "ی", "ة": "ه", "ۀ": "ه"})
_DISPLAY_MAP = str.maketrans({"ي": "ی", "ك": "ک", "ى": "ی"})  # Arabic code points only
_WORD = re.compile(r"\w+")
_SPACE = re.compile(r"\s+")


def clean_html(raw: str | None) -> str:
    """Strip markup and collapse whitespace."""
    if not raw:
        return ""
    text = HTMLParser(raw).text(separator=" ")
    return _SPACE.sub(" ", text).strip()


def canonical_url(url: str) -> str:
    """Lower-case scheme and host, drop fragments and tracking parameters, drop trailing slash."""
    parts = urlsplit(url.strip())
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=False)
        if not k.lower().startswith(_TRACKING_PARAMS)
    ]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, urlencode(query), ""))


def normalize_text(text: str) -> str:
    """Matching key only: Unicode NFKC, Persian letter forms, no ZWNJ, lower case, single spaces.

    Never show this text to people or send it to the summariser; use `display_text`.
    """
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_PERSIAN_MAP).replace("‌", "")
    return _SPACE.sub(" ", text.lower()).strip()


def display_text(text: str) -> str:
    """Text for people and for the LLM: Unicode NFC, Persian letter forms, single spaces.

    Unlike `normalize_text`, this keeps the ZWNJ (half-space) and the original case, because
    Persian words such as «می‌شود» are misspelled without it.
    """
    text = unicodedata.normalize("NFC", text).translate(_DISPLAY_MAP)
    return _SPACE.sub(" ", text).strip()


def tokens(text: str) -> list[str]:
    return _WORD.findall(normalize_text(text))


def detect_lang(text: str) -> str:
    """Return 'fa' when Persian letters dominate the alphabetic characters, else 'en'."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return "und"
    persian = sum(1 for c in letters if "؀" <= c <= "ۿ")
    return "fa" if persian / len(letters) >= 0.3 else "en"


def item_id(url: str) -> str:
    """Deterministic item id from the canonical URL, so re-fetching never duplicates."""
    return hashlib.sha256(canonical_url(url).encode()).hexdigest()[:32]


def content_hash(text: str) -> str:
    return hashlib.sha256(normalize_text(text).encode()).hexdigest()
