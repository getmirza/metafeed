# T09 — Rewrite a story to share (content repurposing)

Goal: one tap turns a story into a short post the user can copy and share.

Files: `src/metafeed/api/rewrite.py`, `src/metafeed/api/user_calls.py` (reuse from T08; create it here if
T08 is not merged yet, same contract), `tests/test_api_rewrite.py`, `web/src/components/RewriteBox.tsx`,
`web/src/fa.ts`, tests.

API: `POST /api/v1/projects/{id}/stories/{story_id}/rewrite` `{format: "short"|"thread"|"note",
take?: string}`. `short` = at most 280 characters. `thread` = 3 to 5 numbered short lines. `note` = one
paragraph of at most 120 words. `take` (optional, at most 300 chars) is the user's own view; the model
must keep it as the user's view and must not invent facts beyond the source. Output is Persian, in new
words (not copied sentences), and always ends with the source link. Cache by
`(story_id, format, hash(take))` in `rewrites` so the same request costs nothing twice. Same caps and
errors as T08.

Web: on a `StoryCard` that the user added, a button «بازآفرینی» opens a small panel: format choice,
optional «برداشت من», result text, and a «کپی» button (`navigator.clipboard`, with a visible «کپی شد»).

Tests (FakeLLM): each format respects its limit (trim and re-check server-side, never trust the model);
source link is always present; cache hit makes no LLM call; caps; copy button calls the clipboard.

Acceptance: tests pass on both sides.
