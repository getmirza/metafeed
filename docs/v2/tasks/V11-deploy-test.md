# V11 — Deploy to the test address, human test

Goal: v2 phase 1 runs on the test address and a person can check it.

Files: `docs/v2/HUMAN_TEST.md` (new), `docs/v1/RUNBOOK.md` (only what changed), `README.md`
("Data" and "v1" sections).

Do:
1. Write `docs/v2/HUMAN_TEST.md`: prerequisites, start point, numbered steps with the expected result
   of each, for: combined feed, project feed, a source's items, like, keep, reject, post page, each
   assistant action, the daily cap message, project page settings, new project, me page; at 390 px
   and 1280 px. Say which parts a person must judge (look, wording, picture quality).
2. Update the README data list with `likes`, `seen`, `assist_cache`, the item fields and `settings`.
3. Do not deploy yourself. Write in the pull request the exact deploy command from the runbook and
   the checks to run after it (health, one feed with pictures, one assistant call).

Acceptance: a reviewer can follow the human test without asking a question.
