# KHETRA Room Handoff Protocol V1

Status: specification for the first persisted room-to-room context transfer. This is not an execution engine.

## Purpose
A handoff transfers a bounded, versioned context package from one logical KHETRA room to another for the same task. Rooms remain contexts inside one FastAPI modular monolith; they are not separate agents or services.

## Contract
- `task_id`: existing task UUID.
- `source_room`: one of `architecture`, `laboratory`, `development`, `analytics`, `economics`, `library`, `control`, `operations`.
- `destination_room`: one of the same eight room IDs; must differ from source.
- `schema_version`: integer `1` only in V1.
- `payload`: JSON object, maximum 16,000 UTF-8 bytes.
- `status`: `pending`, `accepted`, `rejected`, `cancelled`, or `failed`.
- `created_at`, `updated_at`: UTC timestamps.
- `actor_type`, `source`: service/API metadata; no human identity is asserted until user sessions exist.

## State transitions
- `pending` -> `accepted`, `rejected`, `cancelled`, or `failed`.
- `accepted`, `rejected`, `cancelled`, and `failed` are terminal.
- Repeating the current state is an idempotent no-op.
- Other transitions return HTTP 409.

## API contract
- `POST /api/tasks/{task_id}/handoffs`: create a pending handoff.
- `GET /api/tasks/{task_id}/handoffs`: list handoffs for a task.
- `PATCH /api/handoffs/{handoff_id}/status`: accept, reject, cancel, or fail.
- Every endpoint requires the existing internal Bearer token.
- Invalid room IDs, identical source/destination, unsupported schema versions, malformed payloads, and oversized payloads are rejected with HTTP 422.
- Missing task or handoff returns HTTP 404.

## Safety boundary
Creating or accepting a handoff only persists or acknowledges context. It does not assign the task, change task status, invoke a model, call external services, or execute work in the destination room. All state changes are transactional and concurrency-safe. Project ACLs and human actor identity remain out of scope until user sessions are implemented.

## Acceptance tests
1. Authentication is required for create/list/update.
2. All eight room IDs are accepted; unknown IDs and same-room handoffs are rejected.
3. Missing task/handoff returns 404.
4. Schema version other than 1 and payload over 16 KB are rejected.
5. Pending can transition to each terminal state; terminal states cannot be reopened.
6. Repeating the current state is idempotent.
7. Concurrent updates cannot silently overwrite each other.
8. Creating or accepting a handoff never changes task status or triggers execution.
