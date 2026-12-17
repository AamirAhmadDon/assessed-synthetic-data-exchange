# Sprint 3 Stage B — Secure Delivery, Audit, History and Report Retrieval

## 1. Scope and deliverables

Sprint 3 Stage B completes the backend synthetic-dataset exchange workflow begun
in Stage A. It builds on the persisted `ExchangeRequest` lifecycle without
changing Stage 1/2/3A model constraints, endpoints or decisions. Delivered
behaviour:

- Requester-only `GET /api/v1/exchange/requests/{uuid:pk}/download/` for
  `approved` requests. The view streams the existing private synthetic CSV from
  Django file storage after re-checking authorization/eligibility, chunked
  SHA-256 and file-size verification, and rewinding the verified handle.
  Responses use a slugified safe attachment filename, `text/csv`, private/no-store
  caching headers and `nosniff`. No public media route, signed URL, download
  token or storage-path disclosure is added.
- Append-only `ExchangeAuditEvent` model, migration, service-layer write path,
  conservative JSON metadata validation, instance-level update/delete guards
  and read-only Django admin. Lifecycle events (`request_created`,
  `request_approved`, `request_rejected`, `request_cancelled`) are written in
  the same transaction as the request mutation; `dataset_downloaded` and
  `evaluation_report_accessed` are recorded only on successful delivery/report
  access. Failed attempts are not audited; audit persistence failure aborts the
  operation with safe `500 exchange_audit_failed`.
- Read-only authenticated paginated `GET /api/v1/exchange/history/` and
  `GET /api/v1/exchange/audit-events/` with requester/owner/admin visibility,
  validated filters, newest-first ordering and OpenAPI documentation.
- `GET /api/v1/exchange/requests/{uuid:pk}/evaluation-report/` returning
  persisted aggregate evaluation metrics without invoking the ML worker.
  Requesters require an approved request; dataset owners and explicit
  administrators retain existing evaluation access; unrelated users receive
  404. An optional `evaluation` UUID selects a specific completed evaluation;
  otherwise the latest completed evaluation is chosen deterministically and the
  selection strategy/count are included in the response.
- New focus suites, shared test helpers, integration workflow/schema tests,
  updated architecture/database/API/README documentation, and this delivery
  report.

Explicitly **not** added: frontend/UI work, CORS changes, Docker/deployment
configuration, new Python dependencies, public `/media/` serving, signed URLs,
download tokens, notifications, request expiry, bulk actions, audit dashboards,
source-dataset downloads or unrelated refactoring.

## 2. Architecture and components

Stage 3B extends the existing `apps.exchange` app using the same thin-view,
service/access/exception pattern:

| Path | Responsibility |
|---|---|
| `apps/exchange/models.py` | Existing `ExchangeRequest` plus append-only `ExchangeAuditEvent` model, event choices, indexes, check constraint and append-only guards. |
| `apps/exchange/migrations/0002_exchangeauditevent.py` | Adds only `exchange_exchangeauditevent` and its indexes/constraint; no existing tables altered. |
| `apps/exchange/services/audit.py` | Sole audit write path (`record_audit_event`), actor/dataset/request provenance checks, safe metadata validator and safe error propagation. |
| `apps/exchange/services/requests.py` | Existing atomic lifecycle services now also write lifecycle audit events inside the same transaction; savepoint handling preserved for duplicate creation races. |
| `apps/exchange/services/downloads.py` | Requester-only verified streaming delivery, safe filename builder and download audit recording. |
| `apps/exchange/services/reports.py` | Visibility/approval authorization, explicit/latest-completed report selection and report-access audit recording. |
| `apps/exchange/access.py` | Existing request visibility/filtering extended with date filters and visible/filterable audit-event querysets. |
| `apps/exchange/serializers.py` | Existing request serializers plus audit-event, report, report-error, history-filter, audit-filter and report-filter serializers. |
| `apps/exchange/exceptions.py` | Existing safe error hierarchy extended with 404/409/500 delivery/report/audit errors and nullable `evaluation_status`; raw `APIException.detail` mapping preserves `null`. |
| `apps/exchange/views.py` | Existing request/lifecycle views plus download, evaluation-report, exchange-history and audit-event-list views with OpenAPI schemas. |
| `apps/exchange/urls.py` | Registers the new download, evaluation-report, history and audit-event routes under `/api/v1/exchange/`. |
| `apps/exchange/admin.py` | Read-only `ExchangeAuditEventAdmin` (no add/change/delete). |
| `config/views.py` | API root adds `exchange_history` and `exchange_audit_events`. |
| `config/settings.py` | OpenAPI title/description and `exchange` tag description updated for Stage 3B. |

No new dependency was installed. No existing migration was edited.

## 3. Data model and database integrity

`ExchangeAuditEvent`:

- `id`: UUID primary key (`uuid4`, non-editable).
- `actor`: nullable FK to the user model, `ON DELETE SET NULL`, related name
  `exchange_audit_events`.
- `exchange_request`: nullable FK to `ExchangeRequest`, `ON DELETE SET NULL`,
  related name `audit_events`.
- `synthetic_dataset`: nullable FK to `SyntheticDataset`, `ON DELETE SET NULL`,
  related name `exchange_audit_events`.
- `event_type`: indexed `varchar(40)` with choices `request_created`,
  `request_approved`, `request_rejected`, `request_cancelled`,
  `dataset_downloaded` and `evaluation_report_accessed`.
- `metadata`: `JSONField(default=dict, blank=True)` containing only small,
  validated safe metadata.
- `created_at`: indexed `auto_now_add` timestamp; default ordering
  `-created_at` (newest first).

Indexes and constraint:

| Name | Definition | Purpose |
|---|---|---|
| `exaudit_request_created_idx` | `(exchange_request_id, created_at DESC)` | Audit history for one exchange request. |
| `exaudit_synthetic_created_idx` | `(synthetic_dataset_id, created_at DESC)` | Audit history for one synthetic dataset. |
| `exaudit_actor_created_idx` | `(actor_id, created_at DESC)` | Audit history by acting user. |
| `exaudit_event_created_idx` | `(event_type, created_at DESC)` | Audit history by event type. |
| `exchange_audit_valid_event` | `CHECK (event_type IN (...six choices...))` | Reject unsupported event types at database level. |

`ExchangeAuditEvent.save()` rejects updates to existing instances and `delete()`
rejects instance deletion; both raise `ValidationError`. Because all three
foreign keys use `SET_NULL`, events survive deletion of the exchange request,
synthetic dataset, requester/owner or actor with null provenance rather than
being cascaded away. Events whose exchange request was deleted are visible only
to explicit administrators.

`ExchangeRequest` itself is unchanged from Stage 3A: UUID PK, requester/owner/
synthetic references, status constraints, partial unique pending constraint and
indexes remain intact. Deleting a dataset, synthetic dataset or user still
cascades to exchange requests; audit events remain.

## 4. Secure download architecture

Endpoint: `GET /api/v1/exchange/requests/{uuid:pk}/download/` (authenticated,
GET only).

### Authorization and eligibility

1. Authentication is required by DRF (`401` anonymously).
2. `prepare_exchange_download` loads the request through a **requester-scoped**
   queryset (`pk=request_id, requester=actor`). Missing, malformed, unrelated
   and owner/admin requests all receive **404** `exchange_not_found` to avoid
   leaking existence. Owners and administrators keep their existing access via
   `GET /api/v1/synthetic/{id}/download/` and do not gain access here.
3. The request must have `status="approved"`; otherwise **409**
   `exchange_not_approved`.
4. Synthetic-dataset eligibility is re-checked at download time: source dataset
   `validated`, positive row/column counts and an existing private stored file.
   Failure returns **409** `exchange_download_unavailable`.

### Streaming integrity verification

`_open_verified_artifact(synthetic)` opens the stored file via Django storage in
binary mode and reads it in 1 MiB chunks through `hashlib.sha256()`, counting
bytes without loading the file into memory. It then:

- requires a non-empty stored `checksum_sha256` and a non-empty file (`total > 0`);
- requires the computed digest to equal the stored lowercase digest;
- requires `file_size` to match the number of bytes read when stored;
- rewinds (`seek(0)`) and returns the **same handle**, so the bytes served are
  the bytes verified;
- maps missing/unreadable/corrupt/mismatched artifacts to safe **409**
  `exchange_download_unavailable` and closes the handle on every failure.

### Response safety

`FileResponse` serves the handle as an attachment with `content_type="text/csv"`
and filename `safe_download_filename(synthetic)`: a bounded slug of the
synthetic dataset name (or `synthetic-dataset`) followed by the first eight hex
characters of the synthetic UUID and `.csv`. Responses add:

- `Cache-Control: private, no-store`
- `X-Content-Type-Options: nosniff`

Raw stored filenames, absolute paths, storage internals, stack traces, tokens
and dataset bytes beyond the authorized stream never appear in responses or
audit metadata.

### Audit semantics

After verification succeeds and before the response is returned, one
`dataset_downloaded` event is recorded with
`{"file_size": <total>, "checksum_verified": true}`. If the audit write fails,
the handle is closed and the request fails with safe **500**
`exchange_audit_failed`; no file bytes are streamed. Unauthenticated,
non-approved, missing/corrupt and ineligible attempts create no event. Because
Django streams the response after returning it, the event records successful
delivery initiation and HTTP-level limitations mean the server cannot confirm
the client read every byte.

## 5. Append-only audit architecture

### Write path and validation

`apps.exchange.services.audit.record_audit_event()` is the only supported write
path. It:

- accepts only the six defined `ExchangeAuditEvent.EventType` values;
- requires an existing (saved) exchange request and a matching synthetic
  dataset; if `synthetic_dataset` is omitted it uses the request's dataset;
- rejects anonymous user objects (`is_authenticated` must be true) while
  allowing an explicit system `None` actor;
- requires `metadata` to be a JSON object (or `None` → `{}`);
- recursively validates metadata: maximum depth 4, maximum 50 items per
  object/list, keys non-empty strings of at most 64 characters and not in the
  forbidden-key set, string values at most 500 characters, only `bool`/`None`/
  `int`/finite `float`/`str`/`list`/`dict` values, and `json.dumps(...,
  allow_nan=False)` compatibility;
- rejects forbidden/sensitive keys such as `path`, `file_path`,
  `storage_path`, `absolute_path`, `content`/`file_content`/`dataset_content`,
  `raw`/`raw_data`/`rows`/`records`, `token`/`auth_token`/`authorization`,
  `password`/`secret`, `cookie`, `session`/`session_id`,
  `justification`, `email`, `phone`, `address`, `file` and `storage`;
- catches unexpected persistence/database errors and re-raises
  `ExchangeAuditError`, whose constructor ignores arbitrary lower-level messages
  so API clients always receive the fixed safe default message.

### Event lifecycle and atomicity

| Event type | Trigger | Metadata |
|---|---|---|
| `request_created` | Successful `create_exchange_request` | `{"status": "pending"}` |
| `request_approved` | Successful approve transition | `{"previous_status": "pending", "new_status": "approved"}` |
| `request_rejected` | Successful reject transition | `{"previous_status": "pending", "new_status": "rejected"}` |
| `request_cancelled` | Successful cancel transition | `{"previous_status": "pending", "new_status": "cancelled"}` |
| `dataset_downloaded` | Successful approved streaming preparation | `{"file_size": <int>, "checksum_verified": true}` |
| `evaluation_report_accessed` | Successful authorized report selection | `{"evaluation_id": "<uuid>", "selection": "explicit"|"latest_completed", "evaluation_status": "completed"}` |

- Create/approve/reject/cancel run inside `transaction.atomic()`; the state
  change and audit insert commit or roll back together. Creation uses a savepoint
  around the request insert so concurrent duplicate `IntegrityError` still maps
  to `exchange_duplicate_pending` without poisoning the outer transaction; audit
  failure propagates a safe 500 and leaves no created/changed request.
- Download/report events are written only after authorization, verification and
  selection succeed. Audit failure aborts the response with safe 500. Failed
  attempts are not audited.
- Model `save()`/`delete()` guards and read-only admin prevent rewriting or
  removing history through normal ORM/admin paths; no API write method exists for
  audit events.

## 6. History and audit APIs

Both endpoints are authenticated, read-only (`GET` only; other methods return
405 for authenticated users and 401 anonymously), paginated with the project's
standard page-number pagination (default 20, maximum 100) and ordered newest
first by the model default `-created_at`.

### `GET /api/v1/exchange/history/`

- Visibility: requesters see requests they submitted, dataset owners see
  requests for their synthetic datasets, explicit administrators see all;
  unrelated users get an empty page. Cross-user resources remain hidden.
- Filters:
  - `status` (`pending`/`approved`/`rejected`/`cancelled`)
  - `synthetic_dataset` (UUID string)
  - `role` (`requester`/`owner`) — relative to the requesting user
  - `created_after`, `created_before` (ISO 8601 datetimes; `created_after` must
    not be later than `created_before`)
- Items use the existing safe `ExchangeRequestSerializer` shape (§8.3 of the API
  documentation); no file path or raw content is exposed.

### `GET /api/v1/exchange/audit-events/`

- Visibility is scoped **before** filters:
  - explicit administrators see all events;
  - other users see events whose `exchange_request` belongs to them as requester
    or owner;
  - events with a null/deleted request are visible only to administrators.
- Filters: `event_type`, `exchange_request` (UUID), `synthetic_dataset` (UUID),
  `actor` (positive integer user ID), `created_after`, `created_before` (ISO
  8601; inverted range rejected).
- Item shape: `id`, `event_type`, `event_type_display`, `actor`,
  `actor_username`, `exchange_request`, `synthetic_dataset`, `metadata`,
  `created_at`. Actor username is derived from the linked user or `null` when
  the actor was deleted; no private fields are included.

## 7. Evaluation report retrieval

Endpoint: `GET /api/v1/exchange/requests/{uuid:pk}/evaluation-report/`.

### Authorization

- Unrelated users and missing/malformed requests receive **404**
  `exchange_not_found` (same visibility helper as requests).
- The requester requires `status="approved"`, else **409**
  `exchange_not_approved`.
- The dataset owner and explicit administrators retain existing evaluation
  access even for pending requests.
- The service reads persisted `EvaluationJob` rows only and never imports or
  invokes the evaluation service, ML worker or subprocess path.

### Selection

- Optional `evaluation=<uuid>` query parameter (strict UUID serializer). The
  evaluation must belong to the exchange's synthetic dataset; unknown/malformed
  or other-dataset UUIDs return **404** `exchange_report_not_found`. A
  non-`completed` evaluation returns **409** `exchange_report_unavailable` with
  that evaluation's status in `evaluation_status`.
- Without `evaluation`, completed evaluations for the synthetic dataset are
  ordered by `completed_at DESC NULLS LAST`, `created_at DESC`, `id DESC`; the
  first is selected with strategy `"latest_completed"`.
- If no completed evaluation exists, returns **409**
  `exchange_report_unavailable` with `evaluation_status` set to the latest
  evaluation's status by `-created_at, -id`, or `null` when no evaluation row
  exists at all. `ExchangeAPIError` keeps the raw detail mapping so `null`
  serializes as JSON `null` rather than being coerced to a string.

### Response and audit

Response **200** extends `EvaluationResultSerializer` fields (`id`,
`source_dataset`, `synthetic_dataset`, `status`, `configuration`, `metrics`,
`metadata`, `completed_at`) with `status_display`, `duration_ms`,
`exchange_request`, `selection` (`explicit`/`latest_completed`) and
`available_completed_evaluations` (count of completed evaluations for the
synthetic dataset). Successful retrieval records one
`evaluation_report_accessed` event with `{evaluation_id, selection,
evaluation_status}`; audit failure blocks the response with safe 500 and failed
attempts write no event.

## 8. API surface and errors

New paths (all require authentication, token or session):

| Method | Path | Behaviour |
|---|---|---|
| `GET` | `/api/v1/exchange/requests/{id}/download/` | Approved requester receives streaming `text/csv` with verified bytes and safe headers; 404 hidden/non-requester; 409 non-approved/unavailable. |
| `GET` | `/api/v1/exchange/requests/{id}/evaluation-report/[?evaluation=uuid]` | Authorized persisted evaluation report with selection metadata; never invokes worker; 404 hidden/unknown evaluation; 409 not approved/unavailable. |
| `GET` | `/api/v1/exchange/history/` | Read-only paginated exchange history with status/dataset/role/date filters. |
| `GET` | `/api/v1/exchange/audit-events/` | Read-only paginated audit history with event/request/dataset/actor/date filters. |

Additional safe error codes (Stage 3A codes unchanged):

| Code | HTTP | Trigger |
|---|---:|---|
| `exchange_not_approved` | 409 | Requester download/report on a pending/rejected/cancelled request. |
| `exchange_download_unavailable` | 409 | Missing/empty/corrupt/unverifiable/ineligible artifact. |
| `exchange_report_not_found` | 404 | Explicit evaluation UUID malformed, missing or outside the exchange's synthetic dataset. |
| `exchange_report_unavailable` | 409 | No completed evaluation for default selection or explicit non-completed evaluation; includes nullable `evaluation_status`. |
| `exchange_audit_failed` | 500 | Audit insert failed; no internal message/detail is exposed. |

The API root now exposes `exchange_requests`, `exchange_history` and
`exchange_audit_events`. OpenAPI documents every path and schema under the
`exchange` tag, including binary `text/csv` download response, report filter
parameter, history/audit filter parameters, pagination parameters and safe error
serializers.

## 9. Security and privacy controls

- **No existence disclosure:** unauthorized/missing request access returns 404
  for download, report and detail; unrelated users get empty history/audit
  lists. Owner/admin use the existing synthetic download endpoint and get 404 on
  the requester-only exchange download.
- **No path/content leakage:** API responses and audit metadata omit storage
  paths, raw dataset rows, generated file bytes, justification in audit events,
  tokens, sessions, credentials and internal exception text.
- **Integrity before delivery:** full SHA-256 checksum and size verification run
  before any file bytes are returned; the same handle is rewound and streamed.
- **Safe attachment handling:** slugified bounded filename plus UUID prefix,
  fixed `text/csv`, attachment disposition, `no-store` cache and `nosniff`.
- **Read-only audit:** model guards, read-only admin, no API writes, and
  visibility scoping. `SET_NULL` provenance preserves historical traceability
  after deletions (administrators retain visibility).
- **Fail-closed auditing:** lifecycle transaction rolls back on audit failure;
  download/report aborts with safe 500 rather than delivering without its event.
- **No ML worker side effects:** report retrieval is persisted-row-only.
- **No decryption/secret handling:** no signed URLs/tokens or new secrets; DRF
  authentication and existing private storage rules remain in force.

## 10. Test coverage

New/updated automated tests on 17 December 2026:

| Suite | Tests | Focus |
|---|---:|---|
| `tests/test_exchange.py` (Stage 3A baseline, unchanged expectations) | 58 | Model/constraints, creation/eligibility, authorization/hiding, lifecycle transitions, forged fields, filters/pagination, error mapping, schema, PostgreSQL concurrency races. |
| `tests/test_exchange_audit.py` | 35 | Audit model/defaults/choices/constraint, append-only guards, lifecycle event creation for all four transitions, atomic rollback on audit failure for create/approve/reject/cancel, metadata validator acceptance/rejection (paths/tokens/PII/nesting/size/types/non-finite), safe provenance inputs, `SET_NULL` survival after actor/request/dataset deletion, admin-only deleted-request visibility, audit endpoint auth/visibility/read-only/forged-event rejection, filters/pagination/validation/ordering, sensitive-data exclusion, history visibility/filters/pagination/read-only/private-field exclusion. |
| `tests/test_exchange_download.py` | 13 | Approved requester streaming CSV + headers/checksum/audit metadata, authentication requirement and no audit, requester-only vs owner/admin/outsider, non-approved statuses, missing/corrupt/mismatched artifacts, missing checksum/invalid dimensions, eligibility re-check, large multi-chunk streaming and single audit, filename sanitization, audit-failure abort, event survival/actor username null serialization. |
| `tests/test_exchange_report.py` | 10 | Approved requester latest-completed retrieval without worker invocation, explicit evaluation selection, deterministic fallback ordering for null/equal timestamps, requester approval requirement, owner/admin existing access on pending requests, unrelated/missing 404 without audit, unavailable 409 with nullable status and no audit, explicit selection ownership/completion validation, private-field/request-justification exclusion, audit-failure blockage. |
| `tests/test_exchange_sprint3b_integration.py` | 2 | Full API workflow create → pending blocks → approve → report/download → history/audit visibility → owner/admin endpoints → outsider isolation → immutable decisions/no extra events/sensitive-data assertions; API root and OpenAPI path/parameter/response/schema documentation plus anonymous 401 and no writes. |
| **New Stage 3B total** | **60** | Shared fixtures/helpers in `tests/exchange_helpers.py`. |

Focused suite result: **118 passed** (58 Stage 3A + 60 Stage 3B).
Evaluation regression suite (`tests/test_evaluation.py`): **83 passed**.

Full-suite result and command verification:

```text
> .\.venv\Scripts\python.exe -m pytest tests/test_exchange.py tests/test_exchange_audit.py tests/test_exchange_download.py tests/test_exchange_report.py tests/test_exchange_sprint3b_integration.py -q
118 passed in 146.15s (0:02:26)

> .\.venv\Scripts\python.exe -m pytest tests/test_evaluation.py -q
83 passed in 59.27s

> .\.venv\Scripts\python.exe -m pytest -q
379 passed in 671.80s (0:11:11) — 0 failed, 0 skipped

> .\.venv\Scripts\python.exe manage.py check
System check identified no issues (0 silenced).

> .\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
No changes detected

> .\.venv\Scripts\python.exe manage.py migrate
Applying exchange.0002_exchangeauditevent... OK

> .\.venv\Scripts\python.exe manage.py spectacular --validate --file <temp yaml>
Schema generation summary:
Warnings: 1 (1 unique)
Errors:   0 (0 unique)
exit code 0

> git diff --check
(no whitespace errors; Git emitted line-ending conversion notices only)
```

The single OpenAPI warning is the pre-existing `status` enum-name collision
(`Status5e4Enum`) across model serializers, unchanged from earlier sprints;
there are zero schema validation errors. The schema file was written to a
temporary path outside the repository.

## 11. Documentation updates

- `README.md`: current status, Stage 3B features, delivery/audit/history/report
  details, test instructions/results, security checklist, limits, limitations
  and Sprint 3B report link.
- `docs/architecture.md`: Stage 3B scope, component diagram and
  `apps.exchange` responsibilities, lifecycle/access/error contracts,
  configuration decisions, extension points and new §14 describing secure
  delivery, audit, history APIs and report retrieval.
- `docs/database-design.md`: ER diagram/audit table `3.8`, metadata shape `4.8`,
  deletion/retention/access/migration notes.
- `docs/api-documentation.md`: exchange API surface, error codes, download
  headers/integrity/audit semantics, report selection/response, history and
  audit-event endpoints, API root, end-to-end example, limits and permissions.
- `docs/sprint-3-stage-b.md` (this report).

## 12. Limitations and out-of-scope work

- No frontend integration, UI, audit dashboard, browser download UX, CORS or
  client-side report presentation is included; the backend API is ready for
  future frontend integration.
- No Docker, deployment, reverse-proxy, object-storage migration, queue/worker
  integration, observability/tracing or production hardening changes are
  included. Streaming works with current local private storage; multi-instance
  deployments should use shared private storage and preserve authorization and
  checksum semantics.
- No signed URLs or download tokens are implemented; delivery remains an
  authenticated endpoint streaming from private storage.
- Download audit proves authorization/verification/delivery initiation, not that
  the client fully received the streamed file. Failed/unauthenticated/non-
  approved attempts are not audited. There is no byte-range/resume support,
  download cancellation, rate limiting or per-user download quota.
- Audit events are append-only through application/model/admin guards, not a
  cryptographic hash chain or WORM ledger; direct privileged database writes
  could still alter rows. There is no audit export, retention policy job or
  notification on anomalous access.
- Report retrieval is read-only over persisted completed evaluations and does
  not trigger evaluation jobs; it inherits Stage D's aggregate-only empirical
  metrics and their statistical/privacy limitations. There is no downloadable
  PDF/CSV report format.
- History/audit list endpoints support the documented filters and standard
  pagination only; there is no free-text search, CSV export, bulk action or
  cursor pagination.
- Request expiry, notifications, bulk approve/reject, moderation dashboard,
  ownership transfer, request comments/attachments and request deletion API
  remain future work. Owner remains a creation-time snapshot; deleting a
  request/dataset/user leaves audit events with null provenance for
  administrators only.

## 13. Backend roadmap status

All three planned backend sprints are complete:

1. **Sprint 1 — Backend Foundation & Data Management:** accounts, private CSV
   ingestion/validation, profiling, sensitive-data layer and OpenAPI.
2. **Sprint 2 — Isolated ML/NLP worker and empirical evaluation:** Python 3.12
   worker protocol, SDV generation, Presidio/Nepal PII detection, and bounded
   statistical utility/TSTR/MIA/DCR evaluation.
3. **Sprint 3 — Synthetic data exchange:** Stage A request/decision workflow and
   Stage B secure approved delivery, append-only audit history, exchange/audit
   history APIs, persisted evaluation-report retrieval and end-to-end tests.

Remaining work is outside the backend sprint scope: frontend implementation and
integration, deployment/operations hardening, and any future enhancements such
as notifications, expiry, signed-URL/object-storage delivery, audit export/WORM
retention and background job queues.
