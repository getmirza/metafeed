# V08 — Web: post page and assistant menu

Goal: the inside of one post, and the assistant. Design: `docs/v2/design/post-and-desktop.html`
(both phones and the left column of the desktop) and phone 2 of `docs/v2/design/feed.html` (menu).

Files: `web/src/pages/Post.tsx` (new), `web/src/components/AssistantMenu.tsx` (new),
`web/src/components/AssistantResult.tsx` (new), `web/src/components/AskBox.tsx`,
`web/src/components/RewriteBox.tsx`, `web/src/pages/Feed.tsx` (third column only), `web/src/fa.ts`, tests.

Screen `/p/:id/s/:storyId` (reads `GET /projects/{id}/stories/{story_id}`, then posts `seen`):
1. Source and time, title, picture, the summary at the reading size (`readingText`), the button
   «خواندن متن کامل در <source>» (new tab, `rel="noopener noreferrer"`).
2. The same action row as `FeedRow`.
3. «همین خبر در N منبع دیگر تو»: the other links, each opening its source in a new tab. Hidden when
   the entry has one link.
4. Quick assistant chips: «خلاصه کن», «جزوه‌اش کن», «چرا مهم است؟». Each calls
   `POST .../assist` and shows the answer in `AssistantResult` under the chips. One result at a time.
5. The assistant button opens `AssistantMenu`: a bottom sheet below 1100 px, a popover from 1100 px.
   Items: «سؤال بپرس» (opens `AskBox`), «خلاصه کن», «جزوه‌اش کن», «چرا این مطلب مهم است؟»,
   «بازآفرینی برای انتشار» (opens `RewriteBox`; as in v1 it needs `reaction: add` — when not kept,
   the item says «اول نگه دار» and is disabled). No translate, no library item.
6. Cap reached or budget error: show the API's Persian message in the result area, as v1 does.
7. From 1100 px `Feed.tsx` renders `Post` in the third column for the selected row; keys `J` next,
   `K` previous, `L` like, `S` keep (ignored while typing in a field).

Tests: the page renders and posts `seen` once; each chip calls `assist` with the right action; the
menu items; rewrite disabled until kept; the cap message; keyboard keys move the selection and are
ignored in an input; no comment box in the DOM.

Acceptance: lint, tests, build pass.
