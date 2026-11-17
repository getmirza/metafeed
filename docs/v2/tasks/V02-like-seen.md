# V02 — Like, seen, unread counts

Goal: a private like, a read state, and unread counts for the sidebar.

Files: `src/metafeed/projects.py`, `src/metafeed/db.py`, `src/metafeed/stages.py` (taste only),
`src/metafeed/api/feed.py`, `src/metafeed/api/projects.py`, `src/metafeed/api/schemas.py`,
tests `tests/test_api_feed.py`, `tests/test_projects.py`.

Data:
- `likes` (`user_id`, `project_id`, `cluster_id`, `at`), unique on the first three.
- `seen` (`user_id`, `cluster_id`, `at`), unique on the first two.

Routes (all under `/api/v1`, project must be readable; like needs the owner):
- `PUT /projects/{id}/stories/{story_id}/like` and `DELETE` of the same path. Idempotent. 404 when the
  project was never shown the story. Return the updated entry.
- `POST /projects/{id}/stories/{story_id}/seen`. Idempotent. 204.
- A reaction (`add`, `reject`) and a like also mark the story seen.
- Every entry returned by a feed route gains `liked: bool` and `seen: bool` for the caller.
- `GET /projects` gains `unread: int` per project: today's entries of that project not seen by the
  caller.

Taste: where the judge prompt lists the user's added titles, also list liked titles (same list, no
duplicates). Liked titles are part of the taste, so the taste version (see how `stages.py` builds
it) must change when a like is added or removed, and the story is judged again as after a reaction.

Rules: a like never creates a `project_sources` row. No count of other users' likes exists anywhere.

Tests: like and unlike are idempotent and owner-only; a like marks seen; `unread` goes down after
`seen`; liked titles reach the judge prompt (FakeLLM records the prompt); `add` still works as in v1.

Acceptance: tests pass.
