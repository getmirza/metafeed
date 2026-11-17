# V06 — Web shell: routes, sidebar, tabs, bottom bar

Goal: the frame every screen sits in. Design: `docs/v2/design/post-and-desktop.html` (desktop frame)
and `docs/v2/design/feed.html` (phone frame).

Files: `web/src/App.tsx`, `web/src/components/Shell.tsx` (new), `web/src/components/Sidebar.tsx`
(new), `web/src/components/FeedTabs.tsx` (new), `web/src/components/BottomBar.tsx` (new),
`web/src/components/Icon.tsx`, `web/src/components/TopBar.tsx`, `web/src/fa.ts`, tests.

Routes:
- `/` combined feed · `/p/:id` project feed · `/p/:id/s/:storyId` post · `/p/:id/settings` project
  page · `/new` new project · `/me` me page · `*` not found.
- `/p/:id/sources` redirects to `/p/:id/settings`.
Until V07–V10 land, a route may render the existing v1 page or a short «به‌زودی» line.

Layout:
- Below 1100 px: top bar (logo, «متافید», avatar linking to `/me`), `FeedTabs` under it on feed
  routes («همه» then one tab per project, scrolls sideways), page, `BottomBar` («خانه», «من»).
- From 1100 px: `Sidebar` (224 px: search box placeholder is **not** rendered in phase 1; «همه» with
  the total unread; «نگه‌داشته‌ها» linking to `/me`; «پروژه‌ها» with a colour square, title and
  `unread`; under the open project its rss sources; «پروژهٔ تازه»; the user at the bottom), then
  the page. No top bar and no bottom bar at this width.
- Project colour: pick from a fixed list of 6 by the project's position; not stored.

Data: `GET /projects` (with `unread` from V02; show nothing when the field is absent) and
`GET /projects/{id}` for the open project's sources.

Tests: each route renders its page; the tab of the open project is selected; the bottom bar is
absent at 1280 px and present at 390 px; the redirect works; unread numbers show in Persian digits.

Acceptance: lint, tests, build pass.
