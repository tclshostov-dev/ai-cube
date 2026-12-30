# KHETRA Runway Video Adapter — V1

Status: adapter scaffold and isolated tests added on `feature/runway-video-adapter`. Not connected to production and not exposed through HQ/API.

## Responsibility
- Encapsulate Runway Dev HTTP communication behind a provider adapter.
- Create an asynchronous text-to-video task and retrieve its task status/output.
- Read `RUNWAYML_API_SECRET` only from the server environment.
- Never log or include credentials in raised errors.

## API contract
- Base URL: `https://api.dev.runwayml.com/v1`
- Version header: `X-Runway-Version: 2024-11-06`
- Authentication: Bearer API key.
- Create: `POST /text_to_video`
- Poll: `GET /tasks/{task_id}`

The adapter uses the existing `httpx` dependency and supports an injected async client for deterministic tests. It makes no network request during import or construction.

## Safety boundaries
- No API key is created, stored in GitHub, or configured on a server.
- No generation is started during tests.
- No paid API request is made as part of this implementation.
- No endpoint, worker, scheduler, deployment, billing setting, or production secret is changed.
- Prompt length and duration are validated locally. Provider-side model/parameter validation remains authoritative.

## Next implementation steps
1. Add persistent video job records and lifecycle states.
2. Add an authenticated KHETRA API for enqueue/status/cancel, with an explicit generation approval checkpoint.
3. Add a background worker with bounded polling, timeout, retry policy, and stop conditions.
4. Download successful output into KHETRA-owned media storage before temporary provider URLs expire.
5. Add HQ controls only after backend tests pass.

## Known limitation
This increment is an adapter foundation only. It does not yet create a complete video workflow or connect to Media Hub.
