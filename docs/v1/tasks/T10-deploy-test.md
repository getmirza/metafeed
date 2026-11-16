# T10 — Test address, worker, logging, runbook

Goal: the app runs on `uln` at `feed.uln.me` for a few test users, and someone else can operate it.

Files: `docker-compose.test.yml` (new; project name `metafeed-test`), `docs/v1/RUNBOOK.md`,
`docs/v1/HUMAN_TEST.md`, `README.md` (short "v1" section), `src/metafeed/cli.py` (`status` shows
run requests and user-call counts).

Do:
1. Compose: `mongo` (own volume, memory limit), `api` (`metafeed serve`), `worker` (`metafeed worker`).
   Traefik labels for host `feed.uln.me` copied from the pattern in hub `docker-compose.yml` (read-only).
   Secrets only from the environment of the shell that runs compose. `METAFEED_ENV=production`, so the
   fake user is refused.
2. `GET /api/v1/health` also reports: Mongo reachable, last finished job time, worker heartbeat age
   (worker writes a heartbeat every cycle). Status 503 when Mongo is down or the heartbeat is older than
   2 worker intervals.
3. `RUNBOOK.md`: start, stop, update, roll back to the previous image, read logs by trace id, what to
   do when the feed is empty, when a source fails, when the LLM budget is hit.
4. `HUMAN_TEST.md`: numbered steps for a person: sign in, make a project, wait for the feed, add, reject,
   ask, rewrite, copy; the expected result of each step; what to report when a step fails.
5. Do NOT start the stack on the real host name yourself and do NOT touch Traefik or any running Mirza
   container. Prove the compose file with `docker compose config` and a run on a local port.

Acceptance: `docker compose -f docker-compose.test.yml config` is valid; on a local port the three
services start, health is 200, and the steps of `HUMAN_TEST.md` pass with FakeLLM; pull request body
lists the owner actions (DNS name, CORS/callback permission for the sign-in service, LLM key with a
spend cap).
