# V07 — Web: feed rows

Goal: the main screen, for the combined feed and for one project. Design: `docs/v2/design/feed.html`
(phone 1) and the middle column of `docs/v2/design/post-and-desktop.html`.

Files: `web/src/pages/Feed.tsx`, `web/src/components/FeedRow.tsx` (new, replaces `StoryCard.tsx`),
`web/src/components/SourceCircles.tsx` (new), `web/src/components/RunStatus.tsx`, `web/src/fa.ts`,
tests. Delete `StoryCard.tsx` and its test.

Screen:
1. `/` reads `GET /feed`; `/p/:id` reads `GET /projects/{id}/feed`. Day picker as in v1.
2. On a project feed, `SourceCircles` shows the project's rss sources (first letter in a ring). A tap
   opens that source's items (`GET .../sources/{ref}/items`) as plain rows: title, time, a spark
   mark when `picked`; a row with a `story_id` that is picked links to the post page.
3. `FeedRow` (rows separated by a line, not cards): source avatar and name, relative time, the
   project tag on the combined feed, the chip «از بیرون منبع‌های تو» when `outside`; title; the
   picture (16:9, radius 12; a play mark when `kind` is `video`; removed on load error); a small
   label «+N منبع همین را گفته‌اند» when the entry has more than one link.
4. Row actions, in this order: «پسند» (heart, filled and red when liked), «نگه دار» (bookmark, filled
   when `reaction` is `add`), ⋯ menu with «نخواستم», and the assistant button (gradient circle).
   The assistant button and a tap on the row open the post page. No comment, reshare or share button.
5. An unseen row has a bold title; a seen row has a normal-weight, secondary-colour title. A
   rejected row is dimmed.
6. From 1100 px the list is the compact form of the design (small picture at the side) and the open
   post shows in the third column (V08 fills it; until then keep the list full width).
7. End of feed: the marker «برگزیدهٔ امروز تمام شد» with the count. No infinite scroll.
8. The three statuses (`ready`, `empty`, `not_run`) behave as in v1.

Tests: both feeds render; like and unlike call the API once each and update the row; keep and
reject work and are exclusive; a picture error removes the picture; the outside chip; seen styling;
source circle opens the item list; the end marker; no button of a later phase is in the DOM.

Acceptance: lint, tests, build pass; by hand at 390 px: no sideways scroll.
