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
