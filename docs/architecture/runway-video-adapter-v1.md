# KHETRA Runway Video Adapter — V1

Status: isolated provider adapter, persistent video-job queue and authenticated local queue API implemented on `feature/runway-video-adapter`. Not deployed and not connected to a live Runway account.

## Components
- `app/adapters/video/runway_adapter.py`: async HTTP adapter for Runway Dev task creation and polling.
- `app/video_jobs_store.py`: SQLite persistence for video jobs in the existing KHETRA database.
- `app/video_models.py`: validated request model.
- `app/main.py`: authenticated endpoints to create, list, inspect and approve local video jobs.

## API
All endpoints require the existing KHETRA Bearer authentication:
- `POST /api/video/jobs` — create a local job in `awaiting_approval`.
- `GET /api/video/jobs` — list jobs; optional status and limit filters.
- `GET /api/video/jobs/{job_id}` — inspect one job.
- `POST /api/video/jobs/{job_id}/approve` — move a local job to `approved`.

## Job lifecycle
`awaiting_approval` -> `approved` -> `submitted` -> `running` -> `succeeded` / `failed`; cancellation is terminal.
Only `awaiting_approval` and `approved` are implemented in this increment. Approval changes only the local record. It does not call Runway.

## Safety boundaries
- No API key is created, stored in GitHub, or configured on a server.
- No generation is started by job creation or approval.
- No paid API request is made.
- No deployment, billing, production secrets, or access permissions changed.
- Provider task IDs and output URLs remain empty until a future separately gated execution workflow.

## Next increment
Add authenticated API tests for the video-job endpoints, then implement a separately gated worker, bounded polling and media storage handoff after review.

## ProxyAPI video transport

- `app/adapters/video/proxyapi_adapter.py` implements the documented ProxyAPI video endpoints:
  - `GET /v1/videos/models`
  - `POST /v1/videos`
  - `GET /v1/videos/{id}`
  - `GET /v1/videos/{id}/content`
- Uses the existing server-side `PROXYAPI_KEY`; no key is stored in source control.
- Request fields follow the current ProxyAPI documentation: `model`, `prompt`, `resolution`, and optional `duration`. Model capabilities determine accepted combinations.
- Submission is disabled by default and requires an explicit constructor opt-in. Network errors on submission are treated as an unknown outcome; the adapter does not retry automatically.
- All tests use mocked HTTP responses. No live provider calls or generated media are involved.
- The ProxyAPI adapter is not yet wired into the persistent video-job queue or KHETRA HQ. The existing queue still accepts the Runway provider only.
- Reference: https://proxyapi.ru/docs/video-generation


## Unified provider queue — increment 1

- The local video-job request accepts `runway` and `proxyapi` provider identifiers.
- Both providers use the same persisted job record and authenticated queue endpoints.
- Creating or approving a job remains local-only; no provider submission is triggered.
- ProxyAPI model identifiers are stored as supplied. Capability validation and provider execution are separate future increments.
- Automated tests cover creation of a ProxyAPI job without network activity.


## Provider model catalog — increment 2

- Added authenticated GET /api/video/models/proxyapi.
- The endpoint retrieves the live model catalog through GET /v1/videos/models using the server-side PROXYAPI_KEY.
- The provider catalog is returned without assuming an undocumented response schema; the API wraps it with the provider identifier.
- Missing credentials fail closed with HTTP 503. Provider transport/API failures return a sanitized HTTP 502.
- The endpoint is read-only and does not submit a generation job.
- No live catalog request is made during automated tests.
