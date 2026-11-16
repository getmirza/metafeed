# T08 — Ask a question about a story

Goal: the user asks one question about a story and gets a short Persian answer with the source.

Files: `src/metafeed/api/ask.py`, `src/metafeed/api/user_calls.py` (shared caps for T08 and T09),
`src/metafeed/config.py`, `tests/test_api_ask.py`, `web/src/components/AskBox.tsx`, `web/src/fa.ts`, tests.

API: `POST /api/v1/projects/{id}/stories/{story_id}/ask` `{question}` (5–300 chars). The story must be
in a feed entry of this project. Prompt = the cluster's stored summary and capped representative text
(at most 6000 chars) + the question. Instruction to the model: answer in Persian in at most 5 sentences,
only from the given text; if the text does not answer, say «در این مطلب جوابی برای این پرسش نیست.»
Returns `{answer, links}`. Caps from PLAN.md: per-call budget and per-user daily count
(`user_calls` collection: user id, day, kind, cost; never the question or answer text). Over the cap:
429 `daily_limit` with a Persian message. LLM failure: 502 `llm_failed`, Persian message, no stack trace.

Web: under each `StoryCard`, a link «بپرس» opens one text field and a send button; the answer appears
below with the source links. One question at a time per card.

Tests (FakeLLM): happy path; story not in this project → 404; question length; daily cap; budget guard
refuses before the call; nothing of the question is stored.

Acceptance: tests pass on both sides; the API never returns the representative text.
