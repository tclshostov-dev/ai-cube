# Video Engine Lifecycle V1 — execution and recovery design

Status: design baseline; not an execution implementation.
Branch: `feature/runway-video-adapter`.
Safety: provider submission remains disabled. No live provider calls, credentials, billing, deployment, or merge are part of this work.

## Current verified boundary

- Video jobs are persisted locally and begin in `awaiting_approval`.
- Only an authenticated owner session can approve a job. The shared service token is not sufficient.
- Approval changes local state to `approved` and records the owner actor ID.
- Approval does not submit work to Runway or ProxyAPI.
- Adapters are implemented and tested with mocked HTTP; no worker or provider-side reconciliation exists.
- SQLite is currently a single-instance MVP.

## Required lifecycle

Keep human approval separate from execution authorization:

1. `awaiting_approval`: local request stored; no provider side effects.
2. `approved`: owner approval recorded; still no provider side effects.
3. `queued`: durable execution intent created transactionally with a unique submission key.
4. `submitting`: a worker claims the intent with a lease and records an attempt before network I/O.
5. `submitted`: provider task ID is known and durably stored.
6. `running`: provider reports active processing.
7. `succeeded`: provider reports completion and validated output metadata is stored.
8. `failed` / `cancelled`: terminal states with sanitized reason codes.

An interrupted request must never be blindly resubmitted. If the provider may have accepted a request but the response was lost, mark the attempt `outcome_unknown`, then reconcile by provider idempotency key or provider task lookup where supported. If reconciliation is unavailable, stop for owner review rather than risk duplicate generation.

## Idempotency and concurrency

- Accept a client idempotency key for job creation; scope it to the authenticated principal and operation.
- Persist a canonical request hash with the key. Same key + same hash returns the original job; same key + different hash returns HTTP 409.
- Enforce uniqueness in SQLite with a database constraint/index, not an in-process dictionary.
- Generate a separate immutable provider submission key per job. Reuse it for every retry of that same logical submission.
- Use transactional compare-and-set state transitions and append-only attempt/event records.
- A worker claim must use a bounded lease, owner/worker identity, and lease expiry. Expired leases enter reconciliation; they do not automatically trigger a new provider POST.

## Audit trail

Append an event for every state transition and operational decision:
- job ID, prior state, new state;
- actor type and stable actor ID (owner, service, worker);
- source/reason code;
- attempt number and provider request correlation ID where available;
- timestamp;
- sanitized error category.

Never store bearer tokens, provider secrets, raw authorization headers, or full provider error bodies in audit events.

## Worker contract

- Poll/claim only durable queued work.
- Enforce one active submission attempt per job.
- Use provider-specific capability validation before claim.
- Use strict timeouts, bounded response sizes, no automatic POST retry, and redirect refusal.
- Persist provider task ID before polling.
- Poll with bounded backoff and stop after configured attempt/time limits.
- Download output only after success; validate content type, size, checksum, and storage permissions.
- Worker shutdown must release or expire leases safely.
- A watchdog reconciles stale `submitting` / `running` records and reports unresolved outcomes.

## Release gates

Do not enable provider submission until all are true:

1. Owner-only approval and immutable approval audit are tested.
2. Job-creation idempotency and database uniqueness are tested under concurrent requests.
3. Submission outbox, attempt journal, leases, and reconciliation are implemented and tested.
4. Provider capability mapping is verified against the actual provider catalog/schema.
5. Output storage, access control, retention, and content validation are implemented.
6. Worker lifecycle, restart recovery, and duplicate-submit behavior pass fault-injection tests.
7. CI passes on the final PR head and a separate owner-approved deployment plan exists.

## Explicit non-goals for this increment

- No provider request is sent.
- No model is called.
- No billing or provider settings are changed.
- No secrets or server environment are created or modified.
- No production deployment, PR merge, or access change is performed.
