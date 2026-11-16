# T03 — Feed and reactions API

Goal: read a project's feed for a day and react to a story.

Files: `src/metafeed/api/feed.py`, `src/metafeed/api/schemas.py`, `src/metafeed/api/app.py`,
`tests/test_api_feed.py`.

Routes:
- `GET /api/v1/projects/{id}/feed?day=YYYY-MM-DD` (default today, UTC day key from `stages.day_key`).
  Returns `{day, status, entries:[{story_id, title, summary, why, links:[{title,url,source}], outside,
  origin, reaction, published_at}]}` ordered by score. `status` is `ready`, `empty` (ran, nothing found)
  or `not_run` (no job covered this project today).
- `GET /api/v1/projects/{id}/feed/days` — the last 14 days that have entries.
- `POST /api/v1/projects/{id}/stories/{story_id}/reaction` `{kind: "add"|"reject"}` — owner only; calls
  `projects.react`. Idempotent. Returns the updated entry.

Rules: never return `text`, `rep_text` or any full article body. Only fields listed above. Links come
from the stored entry (already filtered for readability by the pipeline).

Tests: build a feed with the test helpers and FakeLLM; shape of the response; no body field leaks (assert
the JSON has exactly the listed keys); reaction is idempotent and owner-only; `not_run` vs `empty`.

Acceptance: tests pass.
