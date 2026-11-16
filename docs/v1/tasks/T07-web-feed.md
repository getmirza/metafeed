# T07 — Web: today's feed

Goal: the main screen. A short, finite feed with a reason on every story.

Files: `web/src/pages/Feed.tsx`, `web/src/components/StoryCard.tsx`, `web/src/components/RunStatus.tsx`,
`web/src/fa.ts`, `web/src/App.tsx`, tests.

Screen `/p/{id}`:
1. Header: project title, day picker from `GET /feed/days` (today by default), link to sources.
2. A `StoryCard` per entry: title; summary; a line «چرا اینجاست: …» from `why`; source links (open in a
   new tab, `rel="noopener noreferrer"`); a chip «پیشنهاد از بیرون پروژه» when `outside`; two buttons
   «اضافه کن» and «نخواستم». After a reaction the card shows its state and the buttons are disabled.
3. End of feed: the sentence «تمام شد. فید امروز همین بود.» There is no infinite scroll and no
   "load more".
4. `status: not_run` → `RunStatus`: shows «در حال ساخت فید…» and polls `GET /run` every 5 s (stop after
   10 minutes or on `done`/`failed`); on `done` reload the feed; on `failed` show the message and a retry
   button. `status: empty` → «امروز چیز تازه‌ای برای این موضوع پیدا نشد.» and a link to sources.

Tests: renders entries; reaction calls the API once and updates the card; end-of-feed sentence; the
three statuses; polling stops on `done` (fake timers).

Acceptance: lint, tests, build pass; by hand: react to one story and reload — the state is kept.
