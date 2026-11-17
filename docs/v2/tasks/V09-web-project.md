# V09 — Web: project page

Goal: one page for everything about a project; the same page, empty, creates a project.
Design: `docs/v2/design/project.html`.

Files: `web/src/pages/Project.tsx` (new, replaces `ProjectSources.tsx`, `NewProject.tsx` and
`Projects.tsx`), `web/src/components/SourceRow.tsx` (new), `web/src/fa.ts`, tests. Delete the three
replaced pages and their tests.

Screen `/p/:id/settings` (owner; a reader of a public project sees it read-only):
1. Title (editable), the «خصوصی / عمومی» switch, the topic with «ویرایش», the three week numbers.
2. «دنبال می‌کنم»: one `SourceRow` per rss source: avatar, title, «N مطلب این هفته · M برگزیده», a
   bar for its share of the week's picks, a ⋯ menu with «حذف منبع» (confirm first).
3. The paste box: a URL adds an rss source (`POST .../sources`); show the API's message on failure.
4. «پیشنهاد از فهرست متافید»: `GET /catalog?topic=<project topic>`, the first 5 rows the project
   does not follow and whose `match` is above 0, each with «دنبال کن». Hidden when empty.
   (The design's line «متافید از بیرون پیدا کرده» is phase 3; use the wording above.)
5. Settings, saved at once with `PATCH`: «از بیرون منبع‌هایم هم بیاور» (`outside_enabled`), «شمار
   برگزیدهٔ هر روز» (`feed_cap`, stepper 3–15), «در فید همه نشان بده» (`in_all_feed`). No translation
   switch.
6. «حذف پروژه» with a confirm that asks for the project title.
7. From 1100 px: two columns as in the design (topic and sources; settings).

Screen `/new`: the same page with an empty title and the topic field focused. After 10 characters of
topic (debounced 600 ms) show the ranked catalog rows with a check mark each (first 3 with a match
are checked). «فید را بساز» creates the project, adds the checked sources, starts a run
(`POST .../run` as v1 does) and goes to `/p/:id`.

Tests: every setting patches once; add and remove a source; the suggestion list hides followed
feeds; read-only view for a non-owner; create flow calls the API in order; validation messages.

Acceptance: lint, tests, build pass.
