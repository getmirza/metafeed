# T06 — Web: projects and sources

Goal: the user creates a project and puts sources in it.

Files: `web/src/pages/Projects.tsx`, `web/src/pages/NewProject.tsx`, `web/src/pages/ProjectSources.tsx`,
`web/src/fa.ts`, `web/src/App.tsx` (routes), tests next to each page.

Screens:
1. `/` — list of projects (title, topic, source count). Empty state: one sentence and a button
   «اولین پروژه را بساز».
2. `/new` — step 1: title and topic (show the limits; topic placeholder is an example). Step 2: pick
   feeds from `GET /catalog` (checkbox list) and/or paste an RSS address. On finish: create the project,
   add the sources, call `POST /run`, go to `/p/{id}`.
3. `/p/{id}/sources` — list sources, add one, remove one, change title/topic/visibility, delete the
   project (confirm dialog that names the project).

Rules: every button shows a loading state and is disabled while its request runs. Every API error
shows its Persian `message` near the control. No request is sent twice by a double tap.

Tests: empty state; create flow sends the calls in order (mock `fetch`); validation message is shown;
delete needs confirmation.

Acceptance: lint, tests, build pass; by hand in the dev stack: create a project with two catalog feeds.
