# Metafeed v2 — build plan for small agents

Source: owner, 2026-11-17 («برای اجرای این چیزی که در آوردی هم یه پلن کن که بدم sonnet را پیاده کنه»).
Trello: https://trello.com/c/abya58Jl. Design mock-ups (open in a browser): `docs/v2/design/`.
This plan is a draft until the owner approves the order in "Phases".

## What v2 is

v1 is a daily digest. v2 turns it into a **feed reader with a familiar social look**: rows with a
picture, a like, a combined feed over all projects, sources visible under each project, a page per
post, one assistant button with a menu, one page per project, and a "me" page.

Owner decisions that shape it (2026-11-17):

- It must feel familiar (like a social feed) and must not look like a copy of Twitter. What makes it
  ours: the gradient assistant button, the source circles, the end-of-picks marker.
- Rows, not cards. Posts have pictures.
- A user has one feed per project and one combined feed over all projects.
- The system itself brings stories from outside the project's own sources.
- The «چرا برگزیده شد» ribbon is gone. The reason is one item of the assistant menu.
- Social (friends, reshare, comments, public counts) is **later**. The idea: show what others
  reshare or repurpose under «دوستان».

## Phases and estimates

Basis for the estimates: the ten v1 tasks were built, reviewed and merged in about one working day.
These are estimates, not promises. "Days" are working days including review and the human test.

| Phase | What the user gets | Days | Blocked by an owner decision? |
|---|---|---|---|
| 1 | New look on today's data: pictures, like, combined feed, read/unread, post page, assistant menu (ask, summary, notes, why, rewrite), project page, me page | 3–4 | No |
| 2 | Assistant, full: translate on request, saved notes («جزوه‌ها»), "what is new against my library" | 3–4 | Yes: how Metafeed reads the Mirza library |
| 3 | More sources: automatic source discovery for a topic, public Telegram channels, YouTube | 4–6 | Yes: allowed way to read YouTube |
| 4 | Social: public like counts, reshare with a note, «دوستان» tab, comments, following a public feed | 6–8 | Yes: who is a "friend", moderation rules |
| 5 | Subscription (automatic translation, higher limits), daily bulletin in Telegram and Bale | 4–6 | Yes: plans and prices |

Only phase 1 has task files. A later phase gets task files after its decision is made.

## Fixed decisions for phase 1 (do not reopen in a task)

| Topic | Decision |
|---|---|
| Base | Everything in v1 stays valid unless this file says otherwise: `docs/v1/PLAN.md` "Fixed decisions" and "Rules for every task". |
| Design | Follow `docs/v2/design/*.html` for layout and wording. Colours, font and sizes stay in `web/src/theme.ts` (Mirza design system). Do not add new colours except the assistant gradient `#075DF0 → #14C5E4 → #13D8B8`. |
| Not in phase 1 | Comments, reshare, friends, public counts, translation, saved notes, library, discovery, YouTube, Telegram, subscription. **Do not render their buttons at all** (no disabled placeholders). |
| Reactions | Three kinds: `like` (new), `add` (shown as «نگه دار»), `reject` (shown as «نخواستم», inside the ⋯ menu). `like` is private: no count is stored for others and no count is shown. `add` and `reject` are exclusive, as in v1. `like` is independent of them and can be removed. `like` counts as positive taste for the judge, like `add`, but does not create a source. |
| Pictures | Store one `image_url` per item (https only). The browser loads it directly with `referrerpolicy="no-referrer"` and `loading="lazy"`; on error the picture area is removed. No image proxy in phase 1. |
| Read state | A story is "seen" when its post page is opened or a reaction is made. Stored per user and story. |
| Full text | Unchanged from v1: never return or show the full text of a source article. The post page shows the summary and a button to the source. |
| Assistant | One endpoint, one cap: every assistant action uses `user_calls` (v1 daily cap and per-call budget). `why` uses the stored sentence and costs nothing. |
| Layout | Phone first. From 1100 px wide: three columns (feeds, list, post). Below that: one column with a bottom bar («خانه», «من»). |
| Text | Persian, in `web/src/fa.ts`. Words to use: «نگه دار», «نخواستم», «پسند», «دستیار», «برگزیده», «تازه‌ترین», «همه», «از بیرون منبع‌های تو». |

## Tasks (phase 1)

| Id | Task | Depends on | Size |
|---|---|---|---|
| V01 | Item picture and kind (pipeline + API field) | — | small |
| V02 | Like, seen, unread counts (API) | — | medium |
| V03 | Combined feed, items of one source, one story (API) | V01, V02 | medium |
| V04 | Project settings, source stats, catalog ranked by topic (API + pipeline) | — | medium |
| V05 | Assistant endpoint, saved list, usage (API) | — | medium |
| V06 | Web shell: routes, sidebar, tabs, bottom bar | — | medium |
| V07 | Web: feed rows (combined and per project) | V02, V03, V06 | medium |
| V08 | Web: post page and assistant menu | V05, V07 | medium |
| V09 | Web: project page (topic, sources, settings, new project) | V04, V06 | medium |
| V10 | Web: me page | V05, V06 | small |
| V11 | Deploy to the test address, update the human test | V01–V10 | small |

V01, V02, V04, V05 and V06 can run at the same time. Each task file is in `docs/v2/tasks/`.

## Rules for every task

The seven rules of `docs/v1/PLAN.md` apply, with these changes:

1. Read this file, `README.md`, your task file and the design file your task names.
2. Branch `feature/v2-<task id>` from `main`.
3. A web task opens the design file in a browser and matches layout, order and wording. It does not
   copy the mock-up's CSS; it builds with MUI and `theme.ts`.
4. Remove what your task replaces (old component, old test, old string). Do not leave both.

## Review (not a small-agent job)

After each pull request a stronger reviewer checks: ownership on every new route, no article text
leaves the API, the assistant cap cannot be passed, pictures are https and never proxied, and
buttons of later phases are not rendered. After V11 the reviewer runs `docs/v2/HUMAN_TEST.md` on
the test address at 390 px and 1280 px.
