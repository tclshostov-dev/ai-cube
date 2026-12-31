# KHETRA Video Engine — current implementation

Status: provider adapters, a local persistent queue, authenticated queue endpoints and a read-only ProxyAPI model-catalog endpoint exist on `feature/runway-video-adapter`. This is an integration foundation, not a working end-to-end video generation service. It is not deployed.

## Implemented components

- `app/adapters/video/runway_adapter.py`: isolated asynchronous Runway Dev transport for task submission and polling.
- `app/adapters/video/proxyapi_adapter.py`: ProxyAPI video transport for model catalog, submission, task lookup and content retrieval. Submission is disabled by default.
- `app/video_jobs_store.py`: SQLite persistence for video jobs.
- `app/video_models.py`: validated job input model.
- `app/main.py`: authenticated local queue endpoints and the read-only ProxyAPI model-catalog endpoint.
- Tests use mocked provider responses and local SQLite databases.

## Authenticated API

- `POST /api/video/jobs` — create a local job in `awaiting_approval`.
- `GET /api/video/jobs` — list local jobs.
- `GET /api/video/jobs/{job_id}` — inspect one local job.
- `POST /api/video/jobs/{job_id}/approve` — approve locally; does not submit to a provider.
- `GET /api/video/models/proxyapi` — retrieve the ProxyAPI model catalog using the server-side key.

## Current job lifecycle

The database schema reserves these states: `awaiting_approval`, `approved`, `submitted`, `running`, `succeeded`, `failed`, `cancelled`.

Only local creation and local approval are currently implemented in the queue. There is no worker connecting an approved queue item to either provider. There is no automatic polling, output download, durable media storage handoff, or HQ video workflow.

## Known request-schema limitation

The current shared job request stores provider, prompt, model, duration and aspect ratio. It does not yet represent provider-specific resolution, audio generation, or image/video reference inputs. Its aspect-ratio validation is currently restricted to three values. Do not assume that every provider/model supports the same options.

The ProxyAPI adapter's direct submission method accepts prompt, model, duration and resolution, but it is not wired to the persistent queue. No live response fixture has yet been captured for the ProxyAPI model catalog, so capability normalization must not invent unsupported fields or defaults.

## Safety boundaries

- No live generation request has been made.
- No paid model call has been made.
- No provider key has been added to source control.
- No deployment, billing change, production-secret change, access change, or merge has been performed.
- Submission remains disabled by default in the ProxyAPI adapter.
- A transport timeout during submission is an unknown provider-side outcome; do not automatically retry it.

## Completion path

1. Define a provider-neutral job contract while preserving provider-specific optional capabilities.
2. Add a controlled worker with explicit approval, idempotency protection and reconciliation for unknown submission outcomes.
3. Add bounded status polling and persist normalized provider states plus sanitized errors.
4. Download completed media and store it through a durable storage adapter.
5. Connect the mobile HQ to job creation, approval, progress and result retrieval.
6. Run mocked integration tests, then a separately approved live smoke test and deployment.

Reference: https://proxyapi.ru/docs/video-generation

## Provider-neutral capability contract — increment 3

- Added `app/video_capabilities.py` with normalized model descriptors, optional capability fields and a provider catalog snapshot.
- Capability values remain `null`/unknown until explicitly verified. The contract does not infer support from model names or apply provider-wide defaults.
- Unmapped provider catalog payloads can be preserved as raw data while the mapping is developed.
- Automated tests cover unknown capabilities, explicitly supplied capabilities, raw catalog preservation and rejection of undeclared fields.
- This is a data contract only. It does not yet parse the live ProxyAPI catalog, validate job requests against model capabilities, submit jobs, or connect to HQ.
