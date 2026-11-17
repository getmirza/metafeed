# V05 — Assistant endpoint, saved list, usage

Goal: one assistant route for the menu, the saved list, and today's usage.

Files: `src/metafeed/api/assist.py` (new), `src/metafeed/api/app.py`, `src/metafeed/api/user_calls.py`,
`src/metafeed/api/feed.py`, tests `tests/test_api_assist.py`, `tests/test_api_saved.py`.

Routes:
1. `POST /api/v1/projects/{id}/stories/{story_id}/assist` body `{action}` where action is
   `summary` (three short Persian lines), `notes` (Persian study notes: 4 to 7 bullet lines, each one
   fact), or `why`. Returns `{action, text}`.
   - `why` returns the stored `why_fa` of the entry. No LLM call, no usage counted.
   - `summary` and `notes` build their prompt from the same grounded material `ask.py` uses and go
     through `user_calls` (reserve, finish, cancel) exactly like `ask.py`. Same errors as `ask.py`
     when the daily cap or the call budget is reached.
   - Cache the answer per story and action (`assist_cache`: `cluster_id`, `action`, `text`, `at`).
     A cached answer costs nothing and counts no usage.
2. `GET /api/v1/saved?project_id=&limit=30&before=<iso>` — the caller's `add` reactions, newest first,
   across owned projects: normal entry shape plus `project: {id, title}` and `saved_at`.
3. `GET /api/v1/me/usage` → `{used, cap}` for today's assistant calls (ask, rewrite, assist together).

Rules: the answer must come only from the story's own material; the prompt says to answer «در منبع
نیامده است» when the material does not say. Never return article text. Persian output, keep half-spaces.

Tests (FakeLLM): each action; `why` makes no LLM call; the cache prevents a second call; the cap
stops the 31st call of the day; saved list order, paging and ownership; usage counts ask + rewrite +
assist.

Acceptance: tests pass.
