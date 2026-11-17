# V01 — Item picture and kind

Goal: every stored item can carry one picture and a kind, and the feed API returns them.

Files: `src/metafeed/parsers.py`, `src/metafeed/fetch.py`, `src/metafeed/stages.py` (assemble only),
`src/metafeed/api/feed.py`, tests `tests/test_parsers.py`, `tests/test_api_feed.py`.

Do:
1. Add `image_url: str | None = None` and `kind: str = "article"` to `RawItem`.
2. `parse_feed`: take the first of `media_content` (medium image or an image type), `media_thumbnail`,
   an `enclosures` entry whose type starts with `image/`, the first `<img src>` in the entry body.
   `parse_article`: take `og:image`, then `twitter:image`. Make the URL absolute against the item URL.
   Keep it only when the scheme is `https` and the length is at most 2000; else `None`.
3. `kind` is `"video"` when the entry has an enclosure whose type starts with `video/`; else `"article"`.
4. `store_items` saves both fields. An existing item keeps its picture when the new value is `None`.
5. `assemble_stage` copies the lead item's `image_url` and `kind` to the feed entry.
6. `_entry_out` returns `image` (string or null) and `kind`.

Rules: no network call for the picture. No new dependency.

Tests: each picture source in step 2; `http://` and `data:` are dropped; a relative URL becomes
absolute; the feed response has `image` and `kind`; an old entry without the fields returns
`image: null`, `kind: "article"`.

Acceptance: tests pass.
