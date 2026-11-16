# T04 — Run-now for one project

Goal: a new project gets its first feed without waiting for the 6-hour worker.

Files: `src/metafeed/api/runs.py`, `src/metafeed/api/app.py`, `src/metafeed/cli.py` (reuse `_run_once`;
move it to `src/metafeed/runner.py` if the API needs it), `tests/test_api_runs.py`.

Do:
1. `POST /api/v1/projects/{id}/run` — owner only. Inserts a `run_requests` record
   `{project_id, user_id, status: "queued", created}` and returns `{request_id, status}`.
   At most one queued or running request per project (return the existing one). At most 3 per project
   per day (429 `run_limit`).
2. `GET /api/v1/projects/{id}/run` — the latest request: `status` (`queued|running|done|failed`),
   `error` (Persian sentence, no stack trace), `finished`.
3. The worker loop (`metafeed worker`) checks `run_requests` every 20 seconds between cycles and runs the
   pipeline for that one project, under the existing Mongo lock. A request that stays `running` longer
   than 15 minutes is marked `failed` at the next check. Do not run the pipeline inside the web process.

Tests: queue, dedupe of a second request, daily limit, worker picks it and marks `done`, stale `running`
becomes `failed`, pipeline error becomes `failed` with a message.

Acceptance: tests pass; with FakeLLM in the dev stack, a request reaches `done` and the feed has entries.
