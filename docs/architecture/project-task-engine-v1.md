# KHETRA Project & Task Engine V1 — technical specification

Status: implemented as an initial persistent API/storage slice on `feature/backend-auth-hardening`; CI verification is required for each change. This is not yet a complete orchestration engine.

## Purpose

Provide one persistent source of truth for projects and tasks inside the existing KHETRA FastAPI modular monolith. Rooms remain logical contexts; this module does not create room-specific services or another backend.

## Storage

- SQLite via Python standard library; no new third-party dependency.
- Default database path: `data/khetra.sqlite3`; override with `KHETRA_DB_PATH`.
- Tables: `projects`, `tasks`, `task_events`; foreign keys and indexes support task listing and chronological event history.
- UUID identifiers and UTC ISO-8601 timestamps.
- Parameterized SQL; foreign keys enabled; deterministic connection closing.
- Task creation and its `task_created` event are written in one transaction.
- A changed task status and its `status_changed` event are written in one transaction. Repeating the current status is a no-op and does not add a duplicate event.
- Suitable only for a single application instance and early MVP. Before multiple replicas or concurrent distributed workers, migrate to a shared database and migration framework.
- The database file must be stored outside the public web root and excluded from Git. Backups and restore are not yet implemented or verified.

## API contract

All endpoints below require the internal Bearer token currently used by private API routes.

| Method | Route | Purpose |
|---|---|---|
| POST | `/api/projects` | Create a project |
| GET | `/api/projects` | List projects |
| GET | `/api/projects/{project_id}` | Read one project |
| POST | `/api/projects/{project_id}/tasks` | Create a task in a project |
| GET | `/api/projects/{project_id}/tasks` | List project tasks |
| PATCH | `/api/tasks/{task_id}/status` | Change task status |
| GET | `/api/tasks/{task_id}/events` | Read chronological task history |

## Project fields

`id`, `name`, `description`, `status`, `created_at`, `updated_at`. Initial status: `active`; allowed schema values: `active`, `paused`, `archived`.

## Task fields

`id`, `project_id`, `title`, `description`, `status`, `priority`, `assigned_room`, `created_at`, `updated_at`. Initial status: `backlog`; allowed statuses: `backlog`, `ready`, `in_progress`, `blocked`, `review`, `done`, `cancelled`. Priority: `low`, `normal`, `high`, `urgent`. `assigned_room` is reserved for later orchestration and is not currently assigned automatically.

## Task event fields

`id`, `task_id`, `event_type`, `from_status`, `to_status`, `created_at`. Current event types are `task_created` and `status_changed`. This is task lifecycle history, not yet a complete security audit log: actor identity, request correlation, comments, and arbitrary event metadata are not captured.

## Explicit limitations

- No user accounts, owner sessions, project-level ACLs, or multi-tenant isolation. Current internal token is a shared service credential, not end-user identity.
- No task dependencies, artifact attachments, comments, approvals, room handoffs, or recurrence.
- Status updates validate allowed values but do not yet enforce a transition graph.
- The dispatcher remains advisory keyword routing; it does not create or execute plans.
- No AI provider is called by project/task CRUD endpoints.
- No financial calculation, tariff, token cost, or budget feature is included in this development stage.
- No production deployment or server configuration was changed.

## Acceptance tests

- Auth is required for project/task and task-history endpoints.
- Project creation and listing work.
- Task creation is scoped to an existing project.
- Task creation writes a `task_created` event.
- Status changes write chronological `status_changed` events atomically.
- Repeating the current status does not create a duplicate event.
- Unknown project/task returns 404.
- Invalid status/priority is rejected by request validation.
- Test database is isolated with a temporary path.

## Next development increment

Define and enforce a formal task state-transition graph, including actor/source metadata and conflict handling. Then specify structured room handoffs and build an orchestrator that creates execution plans. Do not call the model gateway until an explicit task-execution flow is specified and tested.
