# KHETRA Project & Task Engine V1 — technical specification

Status: implemented as an initial API/storage slice on `feature/backend-auth-hardening`; CI verification is pending. This is not yet a complete orchestration engine.

## Purpose

Provide one persistent source of truth for projects and tasks inside the existing KHETRA FastAPI modular monolith. Rooms remain logical contexts; this module does not create room-specific services or another backend.

## Storage

- SQLite via Python standard library; no new third-party dependency.
- Default database path: `data/khetra.sqlite3`; override with `KHETRA_DB_PATH`.
- Tables: `projects`, `tasks`; foreign key from task to project; indexes for project task listing.
- UUID identifiers and UTC ISO-8601 timestamps.
- Parameterized SQL; foreign keys enabled; deterministic connection closing.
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

## Project fields

`id`, `name`, `description`, `status`, `created_at`, `updated_at`. Initial status: `active`; allowed schema values: `active`, `paused`, `archived`.

## Task fields

`id`, `project_id`, `title`, `description`, `status`, `priority`, `assigned_room`, `created_at`, `updated_at`. Initial status: `backlog`; allowed statuses: `backlog`, `ready`, `in_progress`, `blocked`, `review`, `done`, `cancelled`. Priority: `low`, `normal`, `high`, `urgent`. `assigned_room` is reserved for later orchestration and is not currently assigned automatically.

## Explicit limitations

- No user accounts, owner sessions, project-level ACLs, or multi-tenant isolation. Current internal token is a shared service credential, not end-user identity.
- No task dependencies, task action history, artifact attachments, comments, event/audit log, approvals, room handoffs, or recurrence.
- Status updates validate allowed values but do not yet enforce a transition graph.
- The dispatcher remains advisory keyword routing; it does not create or execute plans.
- No AI provider is called by project/task CRUD endpoints.
- No financial calculation, tariff, token cost, or budget feature is included in this development stage.
- No production deployment or server configuration was changed.

## Acceptance tests

- Auth is required for project/task endpoints.
- Project creation and listing work.
- Task creation is scoped to an existing project.
- Unknown project/task returns 404.
- Invalid status/priority is rejected by request validation.
- Task status can be updated and read back.
- Test database is isolated with a temporary path.

## Next development increment

Add task action/event records and a formal state-transition service; then build an orchestrator that creates an execution plan and structured room handoffs. Do not call the model gateway until an explicit task-execution flow is specified and tested.