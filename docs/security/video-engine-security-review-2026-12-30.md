# Video Engine Security Review — 2026-12-30

## Scope
Static review of the video request contract, SQLite job store, Runway and ProxyAPI HTTP adapters, API routes, and current tests on `feature/runway-video-adapter`. No production environment, provider credentials, billing, or live generation requests were used.

## Findings and repairs in this increment

### Fixed
1. **Whitespace-only prompts** — request validation previously accepted a string containing only spaces. Added a non-whitespace validator.
2. **Unknown request properties** — Pydantic's default behavior can ignore misspelled fields. The video-job request now forbids extra properties.
3. **Model identifier injection / malformed IDs** — added provider-compatible identifier character validation at the API boundary; adapter-level validation remains in place.
4. **Runway path/input validation** — task IDs now use a strict allowlist; ratio is allowlisted; duration rejects booleans (Python treats bool as int); timeout is bounded to 1–120 seconds.
5. **Provider response size** — ProxyAPI JSON responses are limited to 2 MB and video content to 50 MB; declared Content-Length and actual buffered body size are checked. Runway JSON responses are limited to 2 MB.
6. **Redirect behavior** — both provider adapters explicitly disable redirects so an Authorization header is not forwarded through an unexpected redirect.
7. **Transport errors** — adapter errors remain sanitized; ProxyAPI POST does not auto-retry because a timeout can leave the provider-side outcome unknown.

## Remaining risks / not yet solved

1. **General authorization boundary** — most protected API routes still accept either the shared service bearer token or a valid owner session; there is no complete per-route role/permission model. The video approval endpoint is a deliberate exception: it requires a valid owner session with role `owner`; the shared service token is rejected. Approval is recorded with the owner actor ID.
2. **Approval is not execution** — `approved` only changes local state. No worker, provider submission, idempotency key for job creation/submission, reconciliation loop, or provider callback exists. Do not describe this as a live generation queue.
3. **Response memory bound** — both adapters now use streaming reads, enforce declared Content-Length when present, and stop when incremental decoded bytes exceed the configured limit (2 MB JSON; 50 MB ProxyAPI video content). The accepted body is still accumulated in memory up to that cap; a streaming-to-object-storage design is needed before larger production workloads.
4. **Provider model capabilities** — model catalog remains intentionally unmapped. Resolution and audio settings are accepted as syntactic options for ProxyAPI but are not checked against an individual model's verified capability descriptor. Do not assume every model supports them.
5. **SQLite concurrency/deployment** — current store is a single-instance SQLite MVP. Multi-worker/multi-host execution requires a stronger database and queue design.
6. **Output handling** — no durable object storage, checksum, content-type validation, malware scanning, expiry policy, or signed download flow exists.
7. **Input references** — image/video/audio reference URLs are not yet accepted. When added, require allowlisted schemes, size/type limits, safe fetching, and SSRF protections; never fetch arbitrary user URLs from the server.
8. **Runway live contract** — adapter tests are mocked. No live provider request was made; current API version and payload must be revalidated against official provider docs before enabling submission.

## Verification status
- Earlier CI run #128 for commit `feb14ccbf35636f32f71b3b7be041188ccc370a9` completed successfully.
- This security-hardening increment has new tests. Its CI status must be checked against the latest branch head before treating the changes as verified.
- No paid model calls, provider submission, secrets changes, deployment, merge, or production configuration changes were performed.

## Release gate
Do not enable provider submission until: CI passes on the final head; owner-only approval is enforced and audited; streaming response limits are implemented; model-specific capability validation is enforced; idempotent submission/reconciliation is designed; output storage and access control are defined.
