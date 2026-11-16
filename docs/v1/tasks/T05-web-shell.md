# T05 — Web app shell

Goal: an empty but real app: builds, right-to-left, signs in, talks to the API.

Files: everything under `web/` (new), `Dockerfile` (build stage for `web/`, copy `web/dist`),
`src/metafeed/api/app.py` (serve `web/dist`, fall back to `index.html` for non-API paths),
`.dockerignore`, `brand/` is read-only input.

Do:
1. `bun create vite` (React + TypeScript). Add MUI, `stylis-plugin-rtl`, `react-router`, Vitest,
   Testing Library, ESLint. `<html lang="fa" dir="rtl">`. Font Vazirmatn (self-hosted from the npm
   package `vazirmatn`; no external font request).
2. Theme: primary `#075DF0`, secondary `#13D8B8`, light and dark by system setting.
3. `web/src/api.ts`: `api(path, options)` → `fetch('/api/v1' + path, {credentials:'include'})`; throws
   `ApiError {status, code, message}`. On 401 the app shows the sign-in screen.
4. `web/src/fa.ts`: every user-facing string. No Persian literal elsewhere.
5. Layout: top bar with `brand/logo-mark.svg`, the name «متافید», and the user's name; a centred column
   at most 720 px wide. Routes: `/` (placeholder "projects"), `*` (not found).
6. Sign-in screen: one sentence and a button to `VITE_SSO_LOGIN_URL` with `?callback=<current URL>`.
7. Copy `brand/favicon.svg` to `web/public/`.

Tests: `api()` maps a 401 and a JSON error body to `ApiError`; app shows the sign-in screen on 401 from
`/me` and the user's name on 200 (mock `fetch`).

Acceptance: `bun run lint`, `bun run test`, `bun run build` pass; the container serves the app at `/`
and the API at `/api/v1/health`; no horizontal scroll at 360 px width.
