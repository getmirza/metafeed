# V03 — Combined feed, items of one source, one story

Goal: the three reads the new screens need.

Files: `src/metafeed/api/feed.py`, `src/metafeed/api/projects.py`, `src/metafeed/api/app.py`,
tests `tests/test_api_feed.py`, `tests/test_api_projects.py`.

Routes:
1. `GET /api/v1/feed?day=YYYY-MM-DD` — entries of that day from every project the caller **owns**
   whose setting `in_all_feed` is not false (missing means true). One row per story: when two
   projects have the same story keep the higher score. Each entry is the normal entry plus
   `projects: [{id, title}]` (every owned project that has it). Order: score, then story id.
   `status` is `ready` when any entry exists, else `not_run` when no owned project was covered by a
   job that day, else `empty`. Returns `{day, status, entries}`.
2. `GET /api/v1/projects/{id}/stories/{story_id}` — the newest entry of that story in that project,
   in the normal shape. 404 when the project never had it.
3. `GET /api/v1/projects/{id}/sources/{source_ref}/items?limit=30` (limit 1–50) — the newest items
   of one **rss** source of the project: `[{title, url, published_at, image, kind, story_id,
   picked}]`. `picked` is true when a feed entry of this project has that story. 404 when the source
   is not in this project.

Rules: readable-project check on every route; the item route never returns `text`. Assert the
exact key set in tests, as v1 does.

Tests: the combined feed merges two projects and removes the duplicate; a project with
`in_all_feed: false` is left out; another user's project never appears; story route 404; item
route key set, `picked`, limit bounds, foreign source 404.

Acceptance: tests pass.
