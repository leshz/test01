# Frontend — Tax Tracker Agent MVP

React + Vite + TypeScript SPA. State managed with React Context + `useState`
(no Redux/Zustand — locked scope decision). Light, minimalist, responsive
theme. No third-party UI component library — all styling is hand-written CSS
Modules plus a small set of shared CSS custom properties.

## Page / Route Map (`src/App.tsx`)

`BrowserRouter` + `Routes`/`Route` (the legacy-compatible router API, fully
supported in react-router-dom v7 — chosen over `createBrowserRouter` /
`RouterProvider` because the app's flat 3-route structure doesn't need the
data-router features; documented in a code comment in `App.tsx`).

| Route | Page | Access |
|-------|------|--------|
| `/login` | `Login` | **public** |
| `/` | `Chat` | **guarded** — wrapped by `<PrivateRoute />` |
| `/dashboard` | `Dashboard` | **guarded** — wrapped by `<PrivateRoute />` |
| `*` (catch-all) | redirect | → `/` |

`PrivateRoute` (`src/components/PrivateRoute.tsx`):
- shows a loading state while `useAuth().isLoading` is `true`
- renders `<Navigate to="/login" replace />` when not authenticated
- otherwise renders `<NavBar />` + `<Outlet />` inside an `.app-shell` /
  `.app-content` layout

## AuthContext / `useAuth`

Split across **three files** (a deliberate convention, not an oversight) to
satisfy ESLint's `react-refresh/only-export-components` rule, which errors
when a single file exports both a component and a non-component value
(hook/context/types):

```
src/contexts/
  auth-context.ts      — createContext(...) + AuthContextValue type
  AuthContext.tsx      — AuthProvider component (provider logic only)
  useAuth.ts           — useAuth hook (re-exports useContext(AuthContext))
```

`AuthProvider` hydrates session state via `GET /api/session` on mount and
exposes `{ authenticated, isLoading, login, logout }`. This is the standard
pattern for React Context modules under strict fast-refresh linting — split
component-only files from hook/context-only files.

## API Client (`src/services/api.ts`)

A thin `fetch` wrapper. Key facts:

- `BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'`
- **Every** request sets `credentials: 'include'` (so the signed session
  cookie travels with cross-origin requests).
- **No CSRF token logic anywhere** — confirmed by design: `CsrfViewMiddleware`
  is absent project-wide, so there is nothing to fetch or attach. (See
  `Architecture.md` → "CSRF — Intentionally Disabled".)
- `ApiError` class carries `status` + `payload` for typed error handling in
  the UI.
- Exported functions: `login(accessKey)`, `logout()`, `getSession()`,
  `uploadFile(file)` (multipart `FormData`, field name `file`),
  `sendMessage(message)`, `getDashboard()`, `getExportUrl()` (returns
  `${BASE_URL}/api/export`), `triggerExportDownload()` (navigates the browser
  to the export URL — the browser sends the session cookie automatically on a
  same-site `GET`, so no extra auth handling is needed for downloads).

## Styling Convention

- **CSS Modules** (`*.module.css`) co-located with each component/page —
  scoped class names, no global leakage.
- **`src/styles/global.css`**: a small set of CSS custom properties
  (`--color-*`, `--space-*`, `--radius-*`, `--font-sans`) defining a light,
  minimalist theme; imported once in `main.tsx`.
- **No UI component library** — every control (buttons, cards, drop zones,
  tables) is hand-rolled to keep the bundle small and the styling fully under
  the team's control. Production build is ~245KB (78KB gzip), zero TypeScript
  errors, zero lint issues.

## Chat UI (`src/pages/Chat.tsx`)

- **Drag-and-drop** plus manual click-to-browse file selection
  (`FileDropZone` component encapsulates both, plus a hidden
  `<input type="file">`).
- **Client-side validation before upload**: extension allowlist
  (`.pdf .png .jpg .jpeg`), MIME allowlist, and a 25MB size check — rejected
  files show a visible inline error and never reach the backend (the backend
  re-validates independently; defense in depth per spec REQ-2).
- **Processing state**: while an upload is in flight, the UI shows
  *"Processing your invoice, this may take 15–30 seconds…"* with a spinner,
  and disables the drop zone and message composer to prevent double-submission.
- **Response-type rendering**: the composer always sends the raw string to
  `POST /api/chat` — the chat does **not** interpret commands client-side
  (the server router is authoritative, per design constraint #7). Rendering
  switches purely on the response's `type`:
  - `table` → an HTML `<table>`
  - `download` → a clickable link to `getExportUrl()` with a `download`
    attribute
  - `help` / `text` → a plain text bubble
  - upload results (success / duplicate / degraded / error) are rendered as
    chat bubbles using the backend's exact `message` string verbatim.

## Component List

| Component | File | Responsibility |
|-----------|------|----------------|
| `NavBar` | `components/NavBar.tsx` | Top nav for authenticated pages — links to Chat/Dashboard, Logout button |
| `PrivateRoute` | `components/PrivateRoute.tsx` | Auth guard + shell layout for protected routes |
| `ChatMessage` | `components/ChatMessage.tsx` | Renders a single chat bubble; differentiates `user`/`assistant`/`error` styles via `data-role`; handles all 4 response shapes |
| `FileDropZone` | `components/FileDropZone.tsx` | Drag/drop + click-to-browse file selection; emits `onFileSelected(file)` |

## Setting `VITE_API_BASE_URL`

Create `frontend/.env.local` (gitignored — never commit it):

```
VITE_API_BASE_URL=http://localhost:8000
```

If the variable is absent, `api.ts` falls back to `http://localhost:8000`
automatically (see the inline comment in `services/api.ts` — an
`.env.example` could not be written to the repo due to a filesystem
permission constraint encountered during implementation, so this requirement
is documented here and inline in code instead).
</content>
