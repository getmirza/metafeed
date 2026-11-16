# Metafeed v1 — build plan for small agents

Source: owner, 2026-11-16 («توسعهٔ نسخهٔ اولیهٔ این اپ را برنامه‌ریزی کن که ایجنت‌های ارزان‌تر مثل
سونت بتوانند بخش‌بخش پیاده کنند»). Trello: https://trello.com/c/abya58Jl. Product definition: hub
`docs/METAFEED_PRODUCT_2026-11.md`. Pitch: https://getmirza.ir/metafeed/.

## What v1 is

One signed-in person can: make a project (topic + RSS sources), open today's finite feed for that
project, see why each story is there, add or reject a story, ask a question about a story, and get a
short rewritten version of a story to share (content repurposing). Persian, right-to-left, phone first.

Not in v1: closed networks, YouTube, Telegram sources, bulletin by message, follow/like/comment,
payments, Android app, organisation feeds, ads.

## What already exists (do not rebuild)

The pipeline in `src/metafeed/` (fetch, dedupe, match, summarize, assemble), the data model in
`README.md`, the CLI, 65 tests. v1 adds an HTTP API and a web app on top. Pipeline behaviour changes
only where a task says so.

## Fixed decisions (do not reopen in a task)

| Topic | Decision |
|---|---|
| Repository | Everything in `getmirza/metafeed`. API in `src/metafeed/api/`, web app in `web/`. |
| API | FastAPI, sync pymongo through the existing `db.py`. All routes under `/api/v1`. JSON only. |
| Sign-in | Mirza account (USSO). Use `usso.integrations.fastapi.USSOAuthentication` the way `ai-toolkit` does (read-only reference: hub `ai-toolkit/app/apps/language/chat/routes.py`). The web app sends cookies (`credentials: 'include'`). No own password or user table beyond `users`. |
| Ownership | Every project route checks `project.user_id == signed-in user id`. A public project is readable by anyone signed in, writable only by its owner. Return 404, not 403, for a project the caller may not read. |
| Web app | Vite + React + TypeScript, Bun, MUI with RTL, font Vazirmatn. Plain `fetch` in one `web/src/api.ts`. No state library, no router beyond `react-router`. |
| Serving | One container: FastAPI serves `/api/v1/*` and the built web app for every other path. |
| LLM | Only through `metafeed.llm` with the budget guard. A user-triggered call (ask, rewrite) has its own cap `METAFEED_USER_CALL_BUDGET_USD` (default 0.01) and a per-user daily count cap `METAFEED_USER_CALLS_PER_DAY` (default 30). |
| Text | All user-facing text Persian, in `web/src/fa.ts`. No English in the UI. Keep half-spaces. |
| Copyright | A rewrite is a short summary in new words plus a link to the source. Never show or return the full text of a source article. |
| Test address | `feed.getmirza.ir` on `uln` (owner, 2026-11-16). The Mirza sign-in cookie is set for the parent domain `getmirza.ir`, so it does not reach `uln.me`. |

## Rules for every task

1. Read this file, `README.md`, and your task file. Read nothing else unless the task names it.
2. Branch `feature/v1-<task id>` from `main`. One task = one pull request. Do not merge it.
3. Write the tests named in the task first. Run:
   `docker compose -p metafeed-dev run --rm app sh -c 'ruff check --no-cache src tests && ruff format --check --no-cache src tests && pytest -q -p no:cacheprovider'`
   and for web tasks `cd web && bun run lint && bun run test && bun run build`.
4. Touch only the files the task lists. If you think another file must change, stop and say so in
   the pull request body under "Blockers".
5. No secret in code, logs, commits or reports. No change to running Mirza containers.
6. Pull request body: what changed, test output summary, how to check by hand, blockers.
7. Stop when the acceptance list of the task is true. Do not add features.

## Tasks and order

| Id | Task | Depends on | Size |
|---|---|---|---|
| T01 | API skeleton, health, sign-in, `/me` | — | small |
| T02 | Projects and sources API | T01 | medium |
| T03 | Feed and reactions API | T02 | small |
| T04 | Run-now for one project (background job) | T02 | medium |
| T05 | Web app shell: build, layout, sign-in gate, API client | T01 | medium |
| T06 | Web: projects list, create project, sources | T02, T05 | medium |
| T07 | Web: today's feed, why, add, reject | T03, T06 | medium |
| T08 | Ask a question about a story (API + web) | T03, T07 | medium |
| T09 | Rewrite a story to share (API + web) | T03, T07 | medium |
| T10 | Compose for `feed.uln.me`, worker, logging, runbook | T01–T09 | medium |

T02–T04 and T05 can run at the same time. T08 and T09 can run at the same time.
Each task file is in `docs/v1/tasks/`.

## Review (not a small-agent job)

After each pull request a stronger reviewer checks: ownership checks on every route, no full source
text leaves the API, budget caps, tests really test behaviour. After T10 the reviewer runs the human
test in `docs/v1/HUMAN_TEST.md` (written in T10) on `feed.uln.me`.
