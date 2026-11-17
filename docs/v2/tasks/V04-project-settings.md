# V04 — Project settings, source stats, catalog ranked by topic

Goal: what the project page needs to show and change.

Files: `src/metafeed/api/schemas.py`, `src/metafeed/api/projects.py`, `src/metafeed/projects.py`,
`src/metafeed/stages.py` (match and assemble only), `seeds/catalog.yaml`, tests `tests/test_api_projects.py`,
`tests/test_stages.py`.

Do:
1. `ProjectPatch` and `ProjectCreate` gain optional `settings`:
   `outside_enabled: bool` (default true), `feed_cap: int` 3–15 (default `METAFEED_FEED_CAP`),
   `in_all_feed: bool` (default true). Stored on the project as `settings`. A missing key means the
   default. `GET /projects/{id}` returns `settings` with every key filled.
2. Pipeline: when `outside_enabled` is false the project gets no outside story. `assemble_stage`
   uses the project's `feed_cap` instead of the global cap (never above the global cap).
3. `GET /projects/{id}`: each rss source gains `week_items` (items of that feed fetched in the last
   7 days) and `week_picked` (feed entries of this project in the last 7 days whose lead item is
   from that feed). The project gains `week: {items, picked, saved}` (`saved` = `add` reactions in
   the last 7 days).
4. Catalog keywords: add `keywords: [...]` (5 to 10 Persian and English words that say what the
   feed covers) to every feed in `seeds/catalog.yaml`; `load_catalog` stores them. Today a feed has
   only `title`, `lang` and `area`, which is not enough to match a topic.
5. `GET /catalog?topic=<text>`: when `topic` is given (10–500 characters), order the catalog by the
   number of distinct topic words (normalised with `text.py`, words of 3+ characters) found in the
   feed's title and keywords; ties keep catalog order. Add `match: int` to each row. No LLM.

Rules: owner-only for writes. An out-of-range `feed_cap` is a 422.

Tests: defaults are filled; patch round trip; `outside_enabled: false` gives a feed with no outside
entry; `feed_cap: 3` gives at most 3 entries; week numbers on a built fixture; catalog order for a
topic and unchanged order without it.

Acceptance: tests pass.
