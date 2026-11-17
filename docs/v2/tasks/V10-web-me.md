# V10 — Web: me page

Goal: what I kept, and my account. Design: `docs/v2/design/me.html`.

Files: `web/src/pages/Me.tsx` (new), `web/src/fa.ts`, tests.

Screen `/me`:
1. Name and avatar.
2. «نگه‌داشته‌ها»: `GET /saved`, filter chips «همه» and one per project, rows in the compact form
   (source, time, title, project tag, small picture), each linking to the post page. «بیشتر» loads
   the next page with `before`. Empty state: one sentence and a link to `/`.
3. Usage box: «دستیار: X از Y کار امروز» with a bar, from `GET /me/usage`.
4. «حساب میرزا»: a link to `import.meta.env.VITE_ACCOUNT_URL` (default `/`, the Mirza site on the
   same host). v1 has no sign-out; do not build one.
5. From 1100 px: saved list in the middle, usage and account at the left, as in the design.

Not in phase 1, do not render: the «جزوه‌ها» and «بازنشرهای من» tabs, subscription, translation
language, appearance, bulletin, library.

Tests: list, filter, paging, empty state, usage numbers in Persian digits.

Acceptance: lint, tests, build pass.
