# T02 — Projects and sources API

Goal: a signed-in user manages their projects and sources over HTTP. Reuse `metafeed.projects`.

Files: `src/metafeed/api/projects.py`, `src/metafeed/api/schemas.py`, `src/metafeed/api/app.py` (include
router), `src/metafeed/projects.py` (only if a missing function is needed: list, delete, remove source),
`tests/test_api_projects.py`.

Routes (all need sign-in):
- `GET /api/v1/projects` — the caller's projects: `id, title, topic, visibility, source_count`.
- `POST /api/v1/projects` `{title, topic, visibility?}` — id is generated; default visibility `public`.
  Limits: title 3–80 chars, topic 10–500 chars, at most 10 projects per user (409 `too_many_projects`).
- `GET /api/v1/projects/{id}` — project plus its sources.
- `PATCH /api/v1/projects/{id}` `{title?, topic?, visibility?}` — owner only. A topic change must clear
  `terms_cache`.
- `DELETE /api/v1/projects/{id}` — owner only; removes the project, its sources, reactions, judgments,
  feed entries and shown records. Shared `items`, `clusters`, `sources` stay.
- `POST /api/v1/projects/{id}/sources` `{kind: "rss"|"item", url}` — owner only. At most 30 sources per
  project. Only `http`/`https` URLs. Refuse private and loopback hosts (use the check that `fetch.py`
  already has; if there is none, add one in `fetch.py` and test it).
- `DELETE /api/v1/projects/{id}/sources/{source_ref}` — owner only.
- `GET /api/v1/catalog` — enabled catalog feeds: `id, title, url, lang`.

Rules: ownership as in PLAN.md (404 for a project the caller may not read; a public project of another
user is readable, never writable). Validation errors are 422 with a Persian `message`.

Tests: two users; A cannot change, delete or add sources to B's project; A can read B's public project
and gets 404 on B's private one; limits; private-host URL refused; delete removes only that project's data.

Acceptance: tests pass; the pipeline tests still pass unchanged.
