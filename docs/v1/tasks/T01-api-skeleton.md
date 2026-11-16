# T01 — API skeleton, health, sign-in, `/me`

Goal: a FastAPI app that starts in the container and knows who is calling.

Files: `pyproject.toml` (add `fastapi`, `uvicorn`, `usso`), `src/metafeed/api/__init__.py`,
`src/metafeed/api/app.py`, `src/metafeed/api/auth.py`, `src/metafeed/api/deps.py`, `src/metafeed/cli.py`
(one new command `metafeed serve`), `src/metafeed/config.py` (new settings), `tests/test_api_auth.py`.

Do:
1. `create_app(settings, db)` in `app.py`. Route `GET /api/v1/health` returns `{"status":"ok"}` without sign-in.
2. `auth.py`: one dependency `current_user` built on `USSOAuthentication` (copy the pattern from hub
   `ai-toolkit/app/apps/language/chat/routes.py`, read-only). Settings: `METAFEED_USSO_BASE_URL` (default `https://sso.getmirza.ir`; the JWKS URL is `<base>/.well-known/jwks.json`),
   `METAFEED_AUTH_FAKE_USER` (tests and local only: when set, that id is the user; refuse to start if it
   is set and `METAFEED_ENV=production`).
3. On first sight of a user id, upsert it in `users` with `projects.upsert_user`.
4. `GET /api/v1/me` returns `{id, name}`. Without a valid session: 401 with `{"error":"unauthenticated"}`.
5. Errors are always JSON `{"error": "<code>", "message": "<Persian sentence>"}`.
6. Every request logs one JSON line: trace id (from header `x-trace-id` or new), user id, method, path,
   status, duration. Never log cookies or tokens.

Tests: health is open; `/me` is 401 without session; `/me` returns the fake user and creates the `users`
record once; app refuses to start with fake user in production.

Acceptance: the tests pass; `metafeed serve` answers `/api/v1/health` in the dev container.
