# KHETRA Project & Task Engine — V1 technical contract

Status: persistent project/task API and lifecycle event history implemented on `feature/backend-auth-hardening`. CI is required for each change. Not a complete orchestrator.

## Architecture and storage
- One FastAPI modular monolith; rooms are logical contexts, not separate services.
- SQLite standard library, single-instance MVP only. Default `data/khetra.sqlite3`, override `KHETRA_DB_PATH`.
- Tables: projects, tasks, task_events. UUIDs, UTC timestamps, parameterized SQL, foreign keys, indexes.
- Task creation and creation event are transactional. Status update and event are transactional.
- Additive idempotent migration adds `actor_type` and `source` columns to existing task_events databases.
- Backups/restore, multi-replica and distributed workers are not implemented.

## Task status transition graph
Allowed transitions:
- backlog -> ready | cancelled
- ready -> in_progress | blocked | cancelled
- in_progress -> blocked | review | cancelled
- blocked -> ready | in_progress | cancelled
- review -> in_progress | blocked | done
- done -> no transitions (terminal)
- cancelled -> no transitions (terminal)

An unchanged status is an idempotent no-op. A disallowed transition returns HTTP 409 and does not change the task or append an event. Invalid status values are rejected by request validation with HTTP 422. Missing task returns 404.

SQLite obtains a write lock before reading the current state; the update additionally uses the previous status in its WHERE clause. A failed conditional update is treated as a conflict (409), preventing silent lost updates.

## Event metadata
Each event records `actor_type` and `source`:
- Task creation: actor_type=`system`, source=`api`.
- API status change: actor_type=`service`, source=`api`.
No human actor ID is claimed because owner/user sessions do not exist yet. Source is currently controlled by the API, not accepted from untrusted request payloads.

## API
All routes require the existing internal Bearer token:
- POST/GET `/api/projects`
- GET `/api/projects/{project_id}`
- POST/GET `/api/projects/{project_id}/tasks`
- PATCH `/api/tasks/{task_id}/status`
- GET `/api/tasks/{task_id}/events`

## Known limitations
- Shared internal token is service authentication, not user identity or project ACL.
- No task dependencies, comments, artifact attachments, approvals, structured room handoffs, or orchestrator.
- Dispatcher is advisory keyword routing only.
- No AI provider calls are made by CRUD or status-transition endpoints.
- No financial calculations, tariffs, token cost estimates, budgets, or provider billing changes in this stage.
- No deployment, server configuration, secrets, or access permissions changed.

## Next increment
Specify a versioned room-handoff contract and add a persisted handoff record with explicit states, source/destination room, task reference, payload schema version, and approval boundary. Do not autonomously execute handoffs until that contract and permissions are tested.
