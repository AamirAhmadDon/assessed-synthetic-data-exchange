# ASDE Frontend — Assessed Synthetic Data Exchange

React + TypeScript frontend for ASDE, integrated with the existing Django REST
backend in this repository. This workspace delivers the **Frontend Sprint 1:
Frontend Foundation** and **Frontend Sprint 2: Dataset Management & Data
Profiling** — design system, black sidebar app shell, authentication UI,
protected routing, centralised API client, dataset upload/list/detail/delete,
schema and metadata review, persisted profiling reports with supported charts,
and automated tests.

The frontend never invents endpoints, roles, registration fields, token formats,
profiling metrics, histogram bins or frequency counts; the backend in
`apps/accounts/`, `apps/datasets/`, `apps/profiling/` and
`docs/api-documentation.md` is the source of truth.

## What is real vs placeholder

| Area | Status | Details |
|---|---|---|
| Sign in | Real | `POST /api/v1/accounts/login/`, DRF token auth, redirects to the intended protected route or `/overview` |
| Create account | Real | `POST /api/v1/accounts/register/` with backend-validated fields; no role selection or privilege fields |
| Session restore | Real | Saved token verified with `GET /api/v1/accounts/me/` on load |
| Sign out | Real | `POST /api/v1/accounts/logout/` followed by local token/session cleanup (local cleanup also happens if the request fails) |
| Overview (`/overview`) | Real | Signed-in account summary, module availability from the registry, live service/database status from `GET /api/v1/health/` with refresh and error states |
| Datasets (`/datasets`, `/datasets/:datasetId`) | Real | Owner-scoped paginated list (newest first), multipart CSV upload with client + backend validation and structured CSV validation issues, metadata and schema review, re-validation, delete confirmation and latest profiling summary |
| Profiling (`/profiling`, `/profiling/:datasetId`) | Real | Dataset profiling status index and full persisted report: summary metrics, quality findings, missing-value chart and table, categorical top-value chart and table, expandable column statistics and sensitive-data candidates; synchronous run/re-profile |
| Synthesis, Evaluation, Exchange | **Honest placeholders** | Planned-module pages explaining the module is not yet available. No fake tables, charts, sample numbers or disabled mock actions |
| Settings (`/settings`) | Real, read-only | Profile fields from `GET /api/v1/accounts/me/` and session sign-out; no profile or password editing because the backend exposes no such endpoints |
| App shell, protected routes, design system, API client, charts | Real | Responsive sidebar/sheet navigation, account menu, skip link, typed Axios client, error normalisation, Recharts charts backed only by persisted report data, tests |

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
- **Recharts 3** (`recharts ^3.11.3`) for the supported horizontal bar charts
  on the profiling report; it is loaded lazily with the report route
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
| `VITE_MAX_UPLOAD_SIZE_BYTES` | `26214400` (25 MB) | Client-side upload size guard mirroring the backend `ASDE_MAX_UPLOAD_SIZE_BYTES` setting; invalid or non-positive values fall back to 25 MB. The backend remains authoritative |

`VITE_API_BASE_URL`, `VITE_API_TIMEOUT_MS` and `VITE_MAX_UPLOAD_SIZE_BYTES` are
read once at startup in `src/config/env.ts`. Dataset pagination uses a fixed
`DATASET_PAGE_SIZE` of `20`, matching the backend DRF page size. To point the
frontend at a different backend origin, set an absolute `VITE_API_BASE_URL` (for
example `https://api.example.com/api/v1`) and ensure that backend allows the
frontend origin (see [Production notes](#production-notes)).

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
|   |   |-- env.ts             # API base URL, timeout, upload size guard, page size
|   |   `-- modules.ts         # Single module/nav registry (available vs planned)
|   |-- lib/
|   |   |-- api/
|   |   |   |-- client.ts      # Shared Axios instance + interceptor registration
|   |   |   |-- interceptors.ts# Token header injection, public-auth exception, 401 handling
|   |   |   |-- errors.ts      # ApiError class and response/network normalisation
|   |   |   `-- tokenStorage.ts# localStorage token persistence (asde.auth.token)
|   |   |-- navigation.ts      # Safe internal post-auth redirect handling
|   |   |-- pagination.ts      # Safe `?page=` parsing for backend pagination
|   |   |-- format.ts          # Dates, numbers, percentages, statistics, sizes, durations
|   |   `-- utils.ts           # cn() class merging helper
|   |-- hooks/useDocumentTitle.ts
|   |-- types/api.ts           # Shared backend response types
|   |-- components/
|   |   |-- ui/                # Button, Input, Label, Card, Dialog, Sheet, Select,
|   |   |                      # DropdownMenu, Table, Textarea (shadcn-style primitives)
|   |   |-- common/            # BrandMark, FormField, FormAlert, PasswordInput,
|   |   |                      # PageHeader, MetricCard, StatusIndicator, EmptyState,
|   |   |                      # ErrorState, LoadingIndicator, PaginationControls
|   |   `-- layout/            # AppLayout, AppSidebar/SidebarContent, Topbar
|   |-- features/
|   |   |-- auth/              # Pages, schemas, service, AuthProvider/context,
|   |   |                      # route guards, AuthLayout, error mapping
|   |   |-- overview/          # Overview page, health query, overview service
|   |   |-- datasets/          # Dataset list/detail pages, upload/delete dialogs,
|   |   |                      # metadata/schema/profiling cards, service, schemas,
|   |   |                      # query hooks/keys, error mapping, presentation
|   |   |-- profiling/         # Profiling index/detail pages, report sections
|   |   |                      # (summary, quality, missing values, categorical
|   |   |                      # distributions, column statistics, sensitive data),
|   |   |                      # pure chart data builders, service, query hooks
|   |   |-- settings/          # Read-only account settings + sign-out
|   |   |-- placeholders/      # Honest planned-module page
|   |   `-- misc/              # In-shell not-found page
|   `-- test/                  # setup.ts, mockApi.ts, authenticatedApi.ts,
|                              # renderApp.tsx, fixtures.ts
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
| `/datasets` | Protected | Real dataset list, upload dialog and delete actions |
| `/datasets/:datasetId` | Protected | Real dataset metadata, schema, validation and profiling summary |
| `/profiling` | Protected | Real dataset profiling status index |
| `/profiling/:datasetId` | Protected | Real latest persisted report, run/re-profile action |
| `/synthesis` | Protected | Honest placeholder |
| `/evaluation` | Protected | Honest placeholder |
| `/exchange` | Protected | Honest placeholder |
| `/settings` | Protected | Real read-only account settings |
| `*` | Protected | In-shell not-found page |

Route components are lazily imported so the public sign-in screen does not
download the workspace shell or feature code. The profiling report route also
lazy-loads Recharts in its own chunk; the lazy boundaries are wrapped in
`Suspense` with the shared loading indicator. Sidebar navigation uses prefix
matching so nested routes such as `/datasets/:datasetId` and
`/profiling/:datasetId` keep their parent destination active. Breadcrumbs and
document titles are set per page, and all detail routes support direct refresh
via the SPA history fallback described in [Production notes](#production-notes).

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

- Copper is reserved for primary actions, active navigation, focus rings and
  chart bars; gold is used sparingly.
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

### Charts

Recharts is used only where the persisted profiling report returns suitable
frequency data:

- **Missing values** — horizontal bar chart of missing-cell counts for at most
  the top 10 columns with missing data (ranked by missing count descending, then
  column name). A companion table lists the persisted `columns_with_missing`
  rows (or derives them from column statistics when absent).
- **Categorical top values** — horizontal bar chart and table of the persisted
  `top_values` for the column selected in a client-side selector. The selector
  only offers unredacted categorical/string columns that have persisted
  `top_values`; frequencies are capped by the backend profiling configuration
  and are not a complete frequency table.

Charts use the ASDE palette (`#965e3c` for missing counts, `#a66a45` for top
values) on card/surface backgrounds with the existing border tokens. Each chart
is wrapped in an accessible `<figure>` with a caption and is paired with a data
table or an honest no-data message. There are **no numeric histograms** because
the backend report schema returns numeric summary statistics only — no histogram
bins, binned distributions or raw samples. Redacted columns (`values_redacted:
true`) are excluded from charts and clearly called out in the report.

## Auth and API integration

### Real backend endpoints used

| Method | Path (under `/api/v1`) | Auth | Used for |
|---|---|---|---|
| `POST` | `/accounts/register/` | AllowAny | Account creation. Returns `201 { token, user }`; fields `username`, `email`, `password`, `password_confirm`, optional `first_name`/`last_name` |
| `POST` | `/accounts/login/` | AllowAny | Sign in by username or email. Returns `200 { token, user }`; `401 { detail }` on invalid credentials |
| `GET` | `/accounts/me/` | Token | Current user profile; used for session restore and settings/overview |
| `POST` | `/accounts/logout/` | Token | Deletes the current DRF token; returns `204`. Session is locally cleared even if this request fails |
| `GET` | `/health/` | AllowAny | Live API/database status displayed on Overview; `503 { status, database }` is treated as a failed query with retry/refresh |
| `GET` | `/datasets/?page=&page_size=` | Token | Paginated dataset list (newest first, owner-scoped unless staff/admin). Used by `/datasets` and the `/profiling` status index |
| `POST` | `/datasets/` | Token | Multipart CSV upload (`file` required `.csv`; optional trimmed `name` max 200, `description` max 5000). Validates synchronously, stores metadata and profiles; returns `201` with `completed` or `failed` profile status |
| `GET` | `/datasets/{uuid}/` | Token | Dataset metadata, schema, validation state and profiling status |
| `DELETE` | `/datasets/{uuid}/` | Token | Deletes dataset, private file and its profiling reports (`204`) |
| `POST` | `/datasets/{uuid}/validate/` | Token | Re-validates a dataset; returns updated dataset (`200`) or structured validation error (`400`) |
| `GET` | `/datasets/{uuid}/profile/` | Token | Latest persisted profiling report (`200`) or `404` when no report exists yet |
| `POST` | `/datasets/{uuid}/profile/` | Token | Validates the dataset first if needed, then synchronously computes and stores a new immutable report (`201`); `400` structured validation error, `404` dataset not found, `500` `{ code: "profiling_failed", message }` |

The frontend does not call any other backend endpoint and adds no unsupported
query parameters. The datasets API exposes only `page`/`page_size` (no search,
filter or custom sort parameters), and the profiling API exposes no polling,
progress or report-history endpoint. Registration never sends `role`,
`is_staff`, `is_admin` or other privilege fields; role is read from the profile
returned by the backend.

### Token and session behaviour

- DRF `TokenAuthentication`: protected requests send `Authorization: Token <key>`.
  The token is stored in `localStorage` under the key `asde.auth.token`. No
  dataset metadata, report contents or file data are written to `localStorage`
  or `sessionStorage`; server state stays in the in-memory TanStack Query cache.
- Public login/register requests never send an existing `Authorization` header
  (a stale token would otherwise cause DRF's `LoginView` token check to reject
  the request before credentials are checked).
- Session restore runs on mount: if a token exists, `GET /accounts/me/` verifies
  it. A `401` clears the token silently; a network or server failure keeps the
  saved token, marks the visitor unauthenticated and shows a notice on the login
  page so they can retry or sign in again.
- Any `401` from a protected request (including datasets and profiling)
  clears the token, clears React Query cached data and shows the session-ended
  notice on the login screen. `401` responses from the login/register attempts
  do not trigger this global handler.
- `403` responses on dataset/profiling detail pages show an explicit access
  denied state; `404` responses show a not-found state, including out-of-range
  paginated dataset pages which offer a return to page 1.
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
`fieldErrors`, `details` and `isNetworkError` / `isTimeout` / `isCanceled`
flags. Supported backend shapes:

- DRF `{ "detail": "..." }`
- DRF field errors `{ "field": ["..."] }` (extracted only for 4xx responses, so
  the 503 health payload is not misread as field errors)
- structured `{ "code", "message", "errors": [...] }`, including dataset CSV
  validation issues with optional `row_number` and `column`
- transport failures: network unavailable, timeout, request cancellation and
  safe HTTP fallbacks

All feature services (`datasetService`, `profilingService`) call the central
`apiClient`; pages never use raw Axios and do not log dataset contents or error
payloads. Login, registration and upload forms map backend field errors onto
the matching React Hook Form fields and show non-field errors in a form-level
alert. Client-side Zod validation runs before requests and mirrors documented
input rules.

### Dataset management behaviour

- **List (`/datasets`)** — `GET /datasets/?page=&page_size=20`, newest first.
  Loading, refetching, empty, error/retry and out-of-range page (`404`) states
  are explicit; pagination controls use backend `previous`/`next` and `?page=`.
  There is no invented search, filter or sort UI.
- **Upload dialog** — Local validation requires a non-empty `.csv` file up to
  `VITE_MAX_UPLOAD_SIZE_BYTES`, with optional trimmed name (max 200) and
  description (max 5000). The request sends `FormData` with `file` and optional
  `name`/`description`; no manual `Content-Type` is set so the browser generates
  the multipart boundary. While pending, controls are disabled, upload progress
  is shown when total size is known, and **Cancel upload** aborts the client
  request (cancellation is not shown as a server error). DRF field errors map to
  the matching fields; structured `400 { code: "dataset_invalid", message,
  errors: [...] }` responses display each CSV validation issue with row/column
  context when provided; network and other failures show a recoverable alert.
  Successful uploads clear stale errors, refresh cache and navigate to the new
  dataset detail.
- **Detail (`/datasets/:datasetId`)** — Displays backend metadata (owner, file
  name/format/size, record/column counts, description, statuses, timestamps and
  ID), inferred schema table (zero-based positions, types and nullability) and
  persisted validation issues. The profiling summary card shows completeness,
  duplicates, profiled columns/records, generation time and engine from the
  latest report, or an honest no-report state; a failed profiling status shows
  `profile_error`. **Re-validate** posts to `/validate/` with a pending state,
  surfaces structured validation issues on failure, and refreshes dataset/list/
  profiling queries because validation can change persisted state on either
  outcome. **Delete** opens a confirmation dialog; failures keep the dialog
  open and show the backend message; success removes dataset/profile detail
  caches, invalidates lists, and returns to `/datasets` (list deletion moves to
  the previous page if the last row on a later page was removed).
- No file contents, previews, public download links or fake metrics are shown
  because the backend does not expose raw dataset contents here.

### Profiling report behaviour

- **Index (`/profiling`)** — Uses the paginated datasets API to show validation
  and profiling status per dataset and links to `/profiling/:datasetId` with
  labels such as “View report”, “Open & retry” or “Run profiling”. Loading,
  refetching, empty, error/retry and out-of-range page states are handled.
- **Workspace (`/profiling/:datasetId`)** — Loads dataset metadata and
  `GET /datasets/{uuid}/profile/`. A `404` for the report means no report has
  been stored yet and shows an honest empty state with **Run profiling**; other
  report failures show an error with retry. Dataset `404`/`403` errors show
  recovery/back navigation.
- **Run / Re-profile** — `POST /datasets/{uuid}/profile/` with no body. The
  backend validates the dataset if needed and profiles synchronously, so the
  button shows a pending/disabled state instead of polling. A `400` displays
  structured validation issues; a `500` `profiling_failed` message is surfaced.
  Success stores the immutable report in the cache and refreshes dataset detail/
  lists; failure refreshes dataset metadata because the backend may record
  failed profile/validation state, while any previously loaded latest report
  remains visible.
- **Report sections** — Summary metrics (records, columns, completeness,
  missing cells, duplicate rows, file size, memory usage, engine, duration,
  timestamps and column-type breakdown); quality report (cells, missing cells/
  rows/columns, duplicates, empty/constant columns, non-finite numeric values
  and findings with severity/message); missing-values chart and table;
  categorical distribution selector with chart and top-values table; expandable
  column statistics; sensitive-data analysis.
- **Column statistics** — Common fields (position, pandas dtype, non-null,
  missing count/rate, unique count/rate) plus type-specific fields: numeric
  summaries (count, mean, median, std, min, max, Q1, Q3, IQR, zeros, negative
  and non-finite counts), boolean counts/percentages/parse failures with a
  true/false proportion bar, datetime min/max/range/parse failures/timezone, and
  categorical cardinality/most-frequent/top values. Redacted numeric columns
  omit numeric statistics; redacted categorical columns show `[redacted]` and
  no top-value table, with explanatory notices. Missing or null fields degrade
  to `—`/“Not available” rather than fabricated values.
- **Sensitive data** — Displays persisted method metadata, flagged columns with
  classifications/rule matches/entity types, manual-review columns, detected
  entity types, disclaimer, limitations and `analysis_error` when present.
  Copy makes clear these are heuristic candidates for manual review, not an
  anonymisation guarantee.

### Query cache and invalidation

TanStack Query keys are centralised in `datasetKeys.ts` and `profilingKeys.ts`:

- `['datasets', 'list', { page }]` for paginated lists (shared by datasets and
  profiling index pages),
- `['datasets', 'detail', datasetId]` for dataset detail,
- `['profiling', 'detail', datasetId]` for the latest report.

Upload invalidates dataset lists; validation updates/invalidates dataset
detail/lists and clears/invalidates profiling data; deletion removes dataset
and profiling detail cache entries and invalidates lists; report generation
sets the new report cache entry and invalidates dataset detail/lists. Logout or
a global `401` clears the entire cache. No dataset or report data is persisted
to browser storage.

## Responsive layout and accessibility

- Desktop (`lg` and above): fixed-width black sidebar with brand mark, grouped
  navigation (`Workspace`, `Account`) and signed-in user footer with sign-out.
- Below `lg`: the sidebar is replaced by a Radix Dialog-based off-canvas sheet
  opened from a menu button in the sticky top bar; it closes on navigation,
  Escape or overlay click and restores focus to its trigger.
- Top bar shows the current page name and an account dropdown with Settings and
  Sign out. Nested dataset/profiling routes keep their parent sidebar item
  active via prefix matching.
- A skip link jumps to `#main-content`; landmarks (`aside`, `nav`, `header`,
  `main`) carry labels; active navigation uses `aria-current="page"` and a
  copper indicator. Breadcrumbs and document titles reflect the current page
  and dataset where available.
- Forms use explicit labels, `aria-invalid`, `aria-describedby` links to error
  text and `role="alert"` for form errors; loading buttons expose `aria-busy`
  and remain disabled. Dialogs trap focus via Radix and prevent dismissal while
  upload/delete requests are pending.
- Focus-visible rings use copper on light surfaces and gold on the dark sidebar;
  muted text tones are chosen for readable contrast on cards and workspace.
- Charts are wrapped in `<figure>` elements with captions/accessible names and
  are backed by data tables; expandable column details use native `<details>`/
  `<summary>` controls that remain keyboard-operable.
- Planned modules are marked in the nav and on Overview, and placeholder pages
  state clearly what is not yet implemented.

## Testing

Tests use Vitest with jsdom and React Testing Library. Instead of mocking
services or hooks, each test installs a mock Axios adapter on the **real**
`apiClient` (`src/test/mockApi.ts`, with `installAuthenticatedMockApi` supplying
the `/accounts/me/` response), so real interceptors, authentication headers,
error normalisation, services and TanStack Query hooks execute. `renderApp()`
renders the real route tree inside a memory router with real
`QueryClientProvider` and `AuthProvider`. Recharts receives its
`initialDimension` fallback in jsdom, and test timeouts allow cold lazy route
chunks (including the Recharts report route) to load under parallel workers.

Run:

```powershell
npm run test
```

Latest verified result (18 December 2026):

```text
Test Files  16 passed (16)
Tests       98 passed (98)
```

Coverage by suite:

| Suite | What is covered |
|---|---|
| `src/app/App.test.tsx` | App renders the sign-in screen when unauthenticated |
| `src/app/layout.test.tsx` | Sidebar/app-shell render, all 7 destinations, active states, navigation, root redirect, in-shell not-found, real Datasets route, honest placeholder pages for remaining planned modules, responsive sheet open/close/navigate, skip link and landmarks |
| `src/components/ui/button.test.tsx` | Interaction, keyboard activation, primary/secondary/destructive distinctions, focus/active classes, disabled state, loading state with spinner and click suppression, `asChild` link composition |
| `src/components/ui/input.test.tsx` | Label/error associations, `aria-invalid` lifecycle, password visibility toggle |
| `src/lib/navigation.test.ts` | Safe internal redirects; rejects external, protocol-relative, backslash and auth-loop targets |
| `src/lib/api/client.test.ts` | Env defaults/normalisation, upload size config, client base URL/timeout/headers, token header injection, public-auth exception, 401 token clearing and listener notification, DRF detail/field/structured errors, 500/503 fallbacks, cancellation, network and timeout failures |
| `src/features/auth/auth.login.test.tsx` | Client validation with no request, loading/disabled state during sign-in, success redirect + token storage + body shape, invalid credential message, network failure recovery |
| `src/features/auth/auth.register.test.tsx` | Required/format/password-match validation, successful registration payload (trimmed fields, no role), backend field-error mapping, form-level alert for non-field errors |
| `src/features/auth/auth.session.test.tsx` | Protected-route redirect and post-login return, session restore via `/accounts/me/`, invalid token cleared on 401, transient restore error keeps token + notice, authenticated user redirected away from `/login`, server logout, local logout on failed logout request |
| `src/features/overview/OverviewPage.test.tsx` | Real profile/role/module metrics (4 of 7 available, 3 planned), raw health values, token header on health request, 503 failure state and refresh recovery |
| `src/features/datasets/datasets.list.test.tsx` | Auth header and pagination query params, page navigation, empty state, retrieval error/retry, out-of-range page 404 recovery, delete confirmation/pending state/cache refresh, delete failure keeps dialog open with backend error |
| `src/features/datasets/dataset.upload.test.tsx` | Required CSV validation, extension/empty/size checks before requests, multipart `FormData` with optional metadata + auth header + progress/loading/disabled state + navigation, backend field errors and structured CSV validation issues, network error recovery, abort/cancel handling |
| `src/features/datasets/dataset.detail.test.tsx` | Direct load of metadata/schema/latest profiling summary with active nested navigation, failed profile warning and honest no-report state, re-validation pending/refresh, structured validation issues on failure, delete and return to refreshed list, 404 retry recovery, 403 access denied |
| `src/features/profiling/profiling.index.test.tsx` | Profiling status index rows/links, backend pagination, empty state, retrieval error/retry, out-of-range page 404 recovery |
| `src/features/profiling/profiling.detail.test.tsx` | Full report rendering (summary, quality, missing/numeric/categorical/sensitive data, charts and table values), loading states, no-report empty state and synchronous run with pending state, profile/validation failures while retaining latest report, retrieval error/retry, dataset 404, categorical column switching, zero-missing empty state, partial/null sensitive data tolerance |
| `src/features/profiling/lib/chartData.test.ts` | Label truncation, missing-value chart ranking/filtering/top-10 cap, missing table quality/fallback selection, categorical top-value mapping and redaction exclusion, chart-column filtering, column-type breakdown |

Also verified on 18 December 2026:

```text
npm run typecheck   # tsc -b, no errors
npm run lint        # oxlint, no warnings or errors
npm run build       # tsc -b && vite build, success (code-split lazy route chunks)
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
  `index.html` so deep links such as `/settings`, `/datasets/{uuid}` and
  `/profiling/{uuid}` work on refresh.
- **Upload limits and timeouts:** keep `VITE_MAX_UPLOAD_SIZE_BYTES` aligned with
  backend `ASDE_MAX_UPLOAD_SIZE_BYTES` (backend remains authoritative). Because
  upload validation and profiling run synchronously on the backend, the reverse
  proxy/client timeout (`VITE_API_TIMEOUT_MS`) must accommodate allowed files or
  large uploads may time out client-side while the server finishes processing.
- **Vite proxy:** `VITE_API_PROXY_TARGET` only configures `npm run dev`; it is
  not used by the production build.
- **HTTPS:** serve the app and API over HTTPS; tokens are bearer credentials
  stored in `localStorage`.
- **Security headers:** configure CSP and related headers at the hosting layer.
- **Caching/static assets:** serve hashed Vite assets with long-lived caching;
  the Recharts profiling report is split into its own lazy chunk.

## Limitations (current sprint)

- Synthesis, Evaluation and Exchange are honest placeholder pages; their
  backend APIs exist but no frontend screens consume them yet.
- Profiling is synchronous and bounded by the backend. The UI shows pending
  states where supported but has no job queue, streaming progress, cancellation
  for the profile POST, or report-history browser; only the latest persisted
  report is displayed and every successful POST stores a new immutable report.
- The profiling report schema returns numeric summary statistics only, not
  histogram bins, binned distributions or raw samples; therefore no numeric
  histograms, box plots, heatmaps or raw-row previews are drawn. Categorical
  top values are capped by the backend and are not complete frequency tables.
- Redaction follows persisted backend flags: redacted columns are excluded from
  charts with an explicit notice, categorical redacted values appear as
  `[redacted]`, and redacted numeric columns omit numeric summaries.
- No dataset rename/edit, download/export, search, filtering or custom sorting
  UI; the backend exposes no endpoints or query parameters for them. Dataset
  pagination is fixed at 20 rows per page.
- Uploads use a single multipart request with a client-side size guard mirroring
  the backend limit (25 MB default); there is no chunked/resumable upload.
  Aborting a client request does not cancel synchronous server-side validation/
  profiling already in progress.
- No profile editing, password change, password reset or email verification UI;
  the backend exposes no endpoints for those flows yet.
- No token refresh/expiry UX (backend tokens do not expire), no "remember me"
  toggle, no multi-tab logout synchronisation, and no client-side role-based
  route restrictions beyond displaying the backend-provided role and backend
  ownership responses.
- No dark/light theme switch; the ASDE visual identity is fixed to the matte
  black/workspace palette.
- No end-to-end browser tests, visual regression tests or deployment
  configuration yet; coverage is unit/component/integration-style tests in
  jsdom.
- No i18n framework.

## Sprint 3 readiness

The dataset and profiling features establish the pattern for upcoming modules
without reworking cross-cutting concerns:

- Add a module entry to `src/config/modules.ts` and a lazy route in
  `src/app/lazyPages.ts` + `src/app/router.tsx`; the sidebar, Overview table,
  top-bar label and breadcrumb patterns read from the same conventions.
- Add typed services that use the shared `apiClient` and throw the normalised
  `ApiError`; use TanStack Query hooks with feature query keys, explicit
  invalidation, and loading/refetching/empty/error/retry states (including
  `401`/`403`/`404` handling) as implemented for datasets and profiling.
- Reuse the design tokens and primitives (`Button`, `Input`, `Label`, `Card`,
  `Table`, `Dialog`, `Sheet`, `Select`, `DropdownMenu`, `Textarea`, `FormField`,
  `PageHeader`, `StatusIndicator`, `EmptyState`, `ErrorState`,
  `LoadingIndicator`, `PaginationControls`) for consistent behaviour and
  accessibility.
- For charts, follow the profiling approach: keep pure data-shaping/ranking
  helpers in `lib/` with dedicated unit tests, render with Recharts only when
  persisted data supports the visualisation, and pair charts with accessible
  figures/tables and explicit no-data/redaction states. Future synthesis,
  evaluation and exchange screens must chart only real API metrics.
- Extend the test helpers (`installMockApi`, `installAuthenticatedMockApi`,
  `renderApp`, fixtures) so new feature tests continue exercising the real
  client, interceptors, auth provider, router and TanStack Query hooks. Keep
  dataset contents out of browser storage and logs.
- Future exchange/download UI should stream through the authenticated API client
  and backend authorization rules rather than introducing public URLs, tokens or
  mock bypasses.
