# ASDE Frontend — Assessed Synthetic Data Exchange

React + TypeScript frontend for ASDE, integrated with the existing Django REST
backend in this repository. This workspace delivers the **Frontend Sprint 1:
Frontend Foundation** — design system, black sidebar app shell, authentication
UI, protected routing, centralised API client and automated tests.

The frontend never invents endpoints, roles, registration fields or token
formats; the backend in `apps/accounts/` and `docs/api-documentation.md` is the
source of truth.

## What is real vs placeholder

| Area | Status | Details |
|---|---|---|
| Sign in | Real | `POST /api/v1/accounts/login/`, DRF token auth, redirects to the intended protected route or `/overview` |
| Create account | Real | `POST /api/v1/accounts/register/` with backend-validated fields; no role selection or privilege fields |
| Session restore | Real | Saved token verified with `GET /api/v1/accounts/me/` on load |
| Sign out | Real | `POST /api/v1/accounts/logout/` followed by local token/session cleanup (local cleanup also happens if the request fails) |
| Overview (`/overview`) | Real | Signed-in account summary, module availability from the registry, live service/database status from `GET /api/v1/health/` with refresh and error states |
| Settings (`/settings`) | Real, read-only | Profile fields from `GET /api/v1/accounts/me/` and session sign-out; no profile or password editing because the backend exposes no such endpoints |
| Datasets, Profiling, Synthesis, Evaluation, Exchange | **Honest placeholders** | Planned-module pages explaining the module is not yet available. No fake tables, charts, sample numbers or disabled mock actions |
| App shell, protected routes, design system, API client | Real | Responsive sidebar/sheet navigation, account menu, skip link, typed Axios client, error normalisation, tests |

## Tech stack

- **React 19** with **TypeScript 7** (`strict`, no `any` in application/tests)
- **Vite 8** with `@vitejs/plugin-react` and Vitest integration
- **Tailwind CSS 4** (`@tailwindcss/vite`) with ASDE theme tokens
- **shadcn/ui-style primitives** built on Radix UI packages (dialog, sheet,
  dropdown menu, select, slot) using `class-variance-authority`, `clsx` and
  `tailwind-merge`; `components.json` documents the shadcn conventions
- **React Router 8** (`createBrowserRouter`, data router, lazy route modules)
- **TanStack Query 5** for server state; **Axios 1** for HTTP
- **Zod 4** + **React Hook Form 7** + `@hookform/resolvers` for forms
- **Lucide React** icons; **Inter Variable** self-hosted via `@fontsource-variable/inter`
- **Vitest 5**, **React Testing Library 16**, **jest-dom**, **user-event**, **jsdom**
- **Oxlint 1** for linting

## Requirements

- Node.js 22.22+, 24, or 26+ and npm (verified with Node.js 26.13.0). Vite 8
  requires Node `^20.19.0 || >=22.12.0`, Vitest 5 requires Node
  `^22.12.0 || ^24.0.0 || >=26.0.0`, and React Router 8 requires Node `>=22.22.0`.
- The Django backend for real authentication and API responses:
  `http://127.0.0.1:8000` by default during development.

## Quick start

1. Start the backend from the repository root (see the root `README.md` for
   PostgreSQL, migrations and `.env` setup):

   ```powershell
   .\.venv\Scripts\Activate.ps1
   python manage.py runserver
   ```

2. Install and run the frontend:

   ```powershell
   Set-Location .\frontend
   npm install
   Copy-Item .env.example .env.local   # optional; defaults match local development
   npm run dev
   ```

3. Open `http://localhost:5173`.

Vite proxies `/api` to `http://127.0.0.1:8000` in development. This is required
because the backend currently has no CORS configuration.

## Environment variables

Copy `frontend/.env.example` to `frontend/.env.local` for local overrides. Never
commit real environment files or secrets. Vite exposes every `VITE_*` variable
to browser code, so do not put secrets in them.

| Variable | Default | Purpose |
|---|---|---|
| `VITE_API_BASE_URL` | `/api/v1` | Base URL used by the Axios client |
| `VITE_API_PROXY_TARGET` | `http://127.0.0.1:8000` | Django origin for the Vite dev-server `/api` proxy (development only; not shipped to browser bundles) |
| `VITE_API_TIMEOUT_MS` | `15000` | Request timeout in milliseconds; invalid or non-positive values fall back to `15000` |

`VITE_API_BASE_URL` and `VITE_API_TIMEOUT_MS` are read once at startup in
`src/config/env.ts`. To point the frontend at a different backend origin, set an
absolute `VITE_API_BASE_URL` (for example `https://api.example.com/api/v1`) and
ensure that backend allows the frontend origin (see [Production
notes](#production-notes)).

## Scripts

Run from `frontend/`:

| Command | Description |
|---|---|
| `npm run dev` | Start the Vite dev server with `/api` proxy |
| `npm run build` | Typecheck (`tsc -b`) and build to `dist/` |
| `npm run typecheck` | TypeScript project references check without emitting |
| `npm run lint` | Oxlint over `src/` with React, TypeScript and oxc rules |
| `npm run test` | Run the Vitest + React Testing Library suite once |
| `npm run test:watch` | Run Vitest in watch mode |
| `npm run preview` | Serve the production build locally |

## Architecture

```text
frontend/
|-- index.html                 # Vite entry document and metadata
|-- public/favicon.svg         # ASDE favicon
|-- .env.example               # Documented, secret-free environment template
|-- components.json            # shadcn/ui configuration (aliases, style, CSS)
|-- vite.config.ts             # React/Tailwind plugins, alias, /api proxy, Vitest config
|-- tsconfig*.json             # Strict TS project references, @/* path alias
|-- src/
|   |-- main.tsx               # React root, Inter font, global styles
|   |-- App.tsx                # AppProviders + RouterProvider
|   |-- app/
|   |   |-- queryClient.ts     # Shared TanStack Query defaults
|   |   |-- AppProviders.tsx   # QueryClientProvider -> AuthProvider
|   |   |-- router.tsx         # Route tree (public, protected, in-shell routes)
|   |   `-- lazyPages.ts       # Lazy route components (code splitting)
|   |-- styles/index.css       # Tailwind v4 import, ASDE theme tokens, shadcn vars
|   |-- config/
|   |   |-- env.ts             # API base URL / timeout resolution
|   |   `-- modules.ts         # Single module/nav registry (available vs planned)
|   |-- lib/
|   |   |-- api/
|   |   |   |-- client.ts      # Shared Axios instance + interceptor registration
|   |   |   |-- interceptors.ts# Token header injection, public-auth exception, 401 handling
|   |   |   |-- errors.ts      # ApiError class and response/network normalisation
|   |   |   `-- tokenStorage.ts# localStorage token persistence (asde.auth.token)
|   |   |-- navigation.ts      # Safe internal post-auth redirect handling
|   |   |-- format.ts          # Display name, initials, role labels, dates
|   |   `-- utils.ts           # cn() class merging helper
|   |-- hooks/useDocumentTitle.ts
|   |-- types/api.ts           # Shared backend response types
|   |-- components/
|   |   |-- ui/                # Button, Input, Label, Card, Dialog, Sheet, Select,
|   |   |                      # DropdownMenu, Table (shadcn-style primitives)
|   |   |-- common/            # BrandMark, FormField, FormAlert, PasswordInput,
|   |   |                      # PageHeader, MetricCard, StatusIndicator, EmptyState,
|   |   |                      # ErrorState, LoadingIndicator/FullPageLoader
|   |   `-- layout/            # AppLayout, AppSidebar/SidebarContent, Topbar
|   |-- features/
|   |   |-- auth/              # Pages, schemas, service, AuthProvider/context,
|   |   |                      # route guards, AuthLayout, error mapping
|   |   |-- overview/          # Overview page, health query, overview service
|   |   |-- settings/          # Read-only account settings + sign-out
|   |   |-- placeholders/      # Honest planned-module page
|   |   `-- misc/              # In-shell not-found page
|   `-- test/                  # setup.ts, mockApi.ts, renderApp.tsx, fixtures.ts
`-- README.md
```

### Providers and routing

`AppProviders` nests `QueryClientProvider` outside `AuthProvider` so the auth
provider can clear cached server state on logout/401. The router uses two
guards:

- `PublicOnlyRoute` wraps `/login` and `/register` and sends authenticated users
  to a safe internal `from` path or `/overview`.
- `ProtectedRoute` wraps the app shell. While a saved token is being verified it
  shows a full-page loader; unauthenticated visitors are redirected to `/login`
  with `state.from` so they return to the intended page after signing in.

Routes:

| Path | Access | Rendering |
|---|---|---|
| `/login` | Public only | Real sign-in form |
| `/register` | Public only | Real registration form |
| `/` | Protected | Redirects to `/overview` |
| `/overview` | Protected | Real account + module + health overview |
| `/datasets` | Protected | Honest placeholder |
| `/profiling` | Protected | Honest placeholder |
| `/synthesis` | Protected | Honest placeholder |
| `/evaluation` | Protected | Honest placeholder |
| `/exchange` | Protected | Honest placeholder |
| `/settings` | Protected | Real read-only account settings |
| `*` | Protected | In-shell not-found page |

Route components are lazily imported so the public sign-in screen does not
download the workspace shell or future feature code. Lazy boundaries are wrapped
in `Suspense` with the shared loading indicator.

## Design system

The visual language is defined once in `src/styles/index.css` as Tailwind v4
theme tokens and mapped to the CSS variables expected by shadcn-style
primitives.

| Token | Hex | Role |
|---|---|---|
| `asde-primary` | `#111111` | Matte black brand/ink surfaces |
| `asde-sidebar` | `#0A0A0A` | Black application sidebar |
| `asde-charcoal` | `#292725` | Secondary dark surfaces (avatars, active controls) |
| `asde-workspace` | `#E8E5DF` | Main workspace background |
| `asde-card` | `#F5F3EF` | Card, input and elevated surfaces |
| `asde-copper` | `#A66A45` | Primary brand accent, focus rings, active nav indicator |
| `asde-gold` | `#C6A15B` | Minimal secondary accent (focus rings on dark sidebar, auth accent dot) |
| `asde-ink` | `#171717` | Primary text |
| `asde-muted` | `#77716A` | Muted text (mapped through accessible derivatives for small text) |
| `asde-border` | `#D7D1C8` | Borders and dividers |

Accessible derivatives extend the palette where needed: `asde-copper-strong`
(`#965E3C`, primary button background with white text), `asde-copper-deep`
(`#844F32`, hover), `asde-muted-strong` (`#6B655E`), dark-sidebar text tones,
`asde-surface` (`#FAF9F6`) and muted danger/success/warning tones.

Principles applied:

- Copper is reserved for primary actions, active navigation and focus rings;
  gold is used sparingly.
- No gradients, neon, glassmorphism, decorative SVG illustrations, noisy
  backgrounds, oversized rounding, heavy shadows or ornamental animation.
- Buttons have distinct primary (copper fill), secondary (light bordered) and
  destructive (deep red) variants with hover, 1px active press, visible
  focus-visible rings, disabled styling and loading spinner states.
- Typography is self-hosted Inter Variable; the app uses a compact type scale
  with clear heading hierarchy.
- `prefers-reduced-motion` collapses animations and transitions to near zero.
- Styling intentionally stays close to Tailwind utilities plus the token layer;
  semibold and CSS variables keep the look consistent across modules.

## Auth and API integration

### Real backend endpoints used

| Method | Path (under `/api/v1`) | Auth | Used for |
|---|---|---|---|
| `POST` | `/accounts/register/` | AllowAny | Account creation. Returns `201 { token, user }`; fields `username`, `email`, `password`, `password_confirm`, optional `first_name`/`last_name` |
| `POST` | `/accounts/login/` | AllowAny | Sign in by username or email. Returns `200 { token, user }`; `401 { detail }` on invalid credentials |
| `GET` | `/accounts/me/` | Token | Current user profile; used for session restore and settings/overview |
| `POST` | `/accounts/logout/` | Token | Deletes the current DRF token; returns `204`. Session is locally cleared even if this request fails |
| `GET` | `/health/` | AllowAny | Live API/database status displayed on Overview; `503 { status, database }` is treated as a failed query with retry/refresh |

The frontend does not call any other backend endpoint. Registration never sends
`role`, `is_staff`, `is_admin` or other privilege fields; role is read from the
profile returned by the backend.

### Token and session behaviour

- DRF `TokenAuthentication`: protected requests send `Authorization: Token <key>`.
  The token is stored in `localStorage` under the key `asde.auth.token`.
- Public login/register requests never send an existing `Authorization` header
  (a stale token would otherwise cause DRF's `LoginView` token check to reject
  the request before credentials are checked).
- Session restore runs on mount: if a token exists, `GET /accounts/me/` verifies
  it. A `401` clears the token silently; a network or server failure keeps the
  saved token, marks the visitor unauthenticated and shows a notice on the login
  page so they can retry or sign in again.
- Any `401` from a protected request clears the token, clears React Query cached
  data and shows the session-ended notice on the login screen. `401` responses
  from the login/register attempts do not trigger this global handler.
- Login and registration redirect to a sanitised internal `from` path (path,
  search, hash only; never external origins or `/login`/`/register` loops) or to
  `/overview`.
- Sign out calls the backend to revoke the token, clears React Query state and
  the stored token, and navigates to `/login`.

The backend issues non-expiring DRF tokens with no refresh flow. Treat
`localStorage` as an XSS-sensitive location: serve production over HTTPS, keep
dependencies patched and avoid untrusted third-party scripts. A stricter token
strategy would require backend changes outside this sprint.

### API client and error handling

`src/lib/api/client.ts` creates one Axios instance. Request/response
interceptors in `interceptors.ts`:

- add the `Authorization: Token ...` header to authenticated requests,
- attach `Accept: application/json`,
- normalise errors into `ApiError` via `toApiError()`.

`ApiError` captures `status`, `code` (structured backend code, or a transport
code such as `ERR_NETWORK`, `ECONNABORTED`, `ETIMEDOUT`), `message`,
`fieldErrors`, `details` and `isNetworkError` / `isTimeout` flags. Supported
backend shapes:

- DRF `{ "detail": "..." }`
- DRF field errors `{ "field": ["..."] }` (extracted only for 4xx responses, so
  the 503 health payload is not misread as field errors)
- structured `{ "code", "message", "errors": [...] }`
- transport failures: network unavailable, timeout, and safe HTTP fallbacks

Login and registration map backend field errors onto the matching React Hook
Form fields and show non-field errors in a form-level alert. Client-side Zod
validation runs before any request and mirrors the documented input rules
(required fields, email format, username character set, 8-128 character
password, password confirmation match).

## Responsive layout and accessibility

- Desktop (`lg` and above): fixed-width black sidebar with brand mark, grouped
  navigation (`Workspace`, `Account`) and signed-in user footer with sign-out.
- Below `lg`: the sidebar is replaced by a Radix Dialog-based off-canvas sheet
  opened from a menu button in the sticky top bar; it closes on navigation,
  Escape or overlay click and restores focus to its trigger.
- Top bar shows the current page name and an account dropdown with Settings and
  Sign out.
- A skip link jumps to `#main-content`; landmarks (`aside`, `nav`, `header`,
  `main`) carry labels; active navigation uses `aria-current="page"` and a
  copper indicator.
- Forms use explicit labels, `aria-invalid`, `aria-describedby` links to error
  text and `role="alert"` for form errors; loading buttons expose `aria-busy`
  and remain disabled.
- Focus-visible rings use copper on light surfaces and gold on the dark sidebar;
  muted text tones are chosen for readable contrast on cards and workspace.
- Planned modules are marked in the nav and on Overview, and placeholder pages
  state clearly what is not yet implemented.

## Testing

Tests use Vitest with jsdom and React Testing Library. Instead of mocking
services or hooks, each test installs a mock Axios adapter on the **real**
`apiClient` (`src/test/mockApi.ts`), so real interceptors, error normalisation,
services and TanStack Query hooks execute. `renderApp()` renders the real route
tree inside a memory router with real `QueryClientProvider` and `AuthProvider`.

Run:

```powershell
npm run test
```

Latest verified result (18 December 2026):

```text
Test Files  10 passed (10)
Tests       57 passed (57)
```

Coverage by suite:

| Suite | What is covered |
|---|---|
| `src/app/App.test.tsx` | App renders the sign-in screen when unauthenticated |
| `src/app/layout.test.tsx` | Sidebar/app-shell render, all 7 destinations, active states, navigation, root redirect, in-shell not-found, honest placeholder pages, responsive sheet open/close/navigate, skip link and landmarks |
| `src/components/ui/button.test.tsx` | Interaction, keyboard activation, primary/secondary/destructive distinctions, focus/active classes, disabled state, loading state with spinner and click suppression, `asChild` link composition |
| `src/components/ui/input.test.tsx` | Label/error associations, `aria-invalid` lifecycle, password visibility toggle |
| `src/lib/navigation.test.ts` | Safe internal redirects; rejects external, protocol-relative, backslash and auth-loop targets |
| `src/lib/api/client.test.ts` | Env defaults/normalisation, client base URL/timeout/headers, token header injection, public-auth exception, 401 token clearing and listener notification, DRF detail/field/structured errors, 500/503 fallbacks, network and timeout failures |
| `src/features/auth/auth.login.test.tsx` | Client validation with no request, loading/disabled state during sign-in, success redirect + token storage + body shape, invalid credential message, network failure recovery |
| `src/features/auth/auth.register.test.tsx` | Required/format/password-match validation, successful registration payload (trimmed fields, no role), backend field-error mapping, form-level alert for non-field errors |
| `src/features/auth/auth.session.test.tsx` | Protected-route redirect and post-login return, session restore via `/accounts/me/`, invalid token cleared on 401, transient restore error keeps token + notice, authenticated user redirected away from `/login`, server logout, local logout on failed logout request |
| `src/features/overview/OverviewPage.test.tsx` | Real profile/role/module metrics, raw health values, token header on health request, 503 failure state and refresh recovery |

Also verified on 18 December 2026:

```text
npm run typecheck   # tsc -b, no errors
npm run lint        # oxlint, no warnings or errors
npm run build       # tsc -b && vite build, success (code-split chunks)
```

## Production notes

- **CORS:** the Django backend intentionally has no CORS configuration.
  `VITE_API_BASE_URL=/api/v1` expects the production web server (for example
  Nginx) to serve `frontend/dist/` and reverse-proxy `/api` to Django on the same
  origin. If the SPA is hosted on a separate origin, set an absolute
  `VITE_API_BASE_URL` and add explicit allow-listed origins (and CSRF-trusted
  origins if session auth is ever used) to the backend. Backend CORS changes are
  not part of this sprint.
- **SPA routing:** the production server must rewrite unknown non-API paths to
  `index.html` so deep links such as `/settings` work on refresh.
- **Vite proxy:** `VITE_API_PROXY_TARGET` only configures `npm run dev`; it is
  not used by the production build.
- **HTTPS:** serve the app and API over HTTPS; tokens are bearer credentials
  stored in `localStorage`.
- **Security headers:** configure CSP and related headers at the hosting layer.

## Limitations (current sprint)

- Only authentication, session handling, Overview/health, read-only Settings
  and shell/navigation are implemented against the backend.
- Datasets, Profiling, Synthesis, Evaluation and Exchange are honest
  placeholder pages; their APIs exist in the backend but are not yet consumed
  here.
- No profile editing, password change, password reset or email verification UI;
  the backend exposes no endpoints for those flows yet.
- No token refresh/expiry UX (backend tokens do not expire), no "remember me"
  toggle, no multi-tab logout synchronisation, and no client-side role-based
  route restrictions beyond displaying the backend-provided role.
- No dark/light theme switch; the ASDE visual identity is fixed to the matte
  black/workspace palette.
- No charts or data visualisation library; none are needed for the foundation.
- No end-to-end browser tests, visual regression tests or deployment
  configuration yet; coverage is unit/component/integration-style tests in
  jsdom.
- No i18n framework.

## Sprint 2 readiness

The foundation is structured so upcoming modules can be added without reworking
cross-cutting concerns:

- Add a module entry to `src/config/modules.ts` and a lazy route in
  `src/app/lazyPages.ts` + `src/app/router.tsx`; the sidebar, Overview table and
  top-bar label read from the same registry.
- Add typed services that use the shared `apiClient` and throw the normalised
  `ApiError`; use TanStack Query hooks for server state.
- Reuse the design tokens and primitives (`Button`, `Input`, `Label`, `Card`,
  `Table`, `Dialog`, `Sheet`, `Select`, `DropdownMenu`, `FormField`, `PageHeader`,
  `StatusIndicator`, `EmptyState`, `ErrorState`, `LoadingIndicator`) for
  consistent behaviour and accessibility.
- Extend the test helpers (`installMockApi`, `renderApp`, fixtures) so new
  feature tests continue exercising the real client, interceptors, auth
  provider and router.
