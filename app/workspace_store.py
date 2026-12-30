"""Persistent project/task storage for the single-instance KHETRA MVP."""
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

ALLOWED_TRANSITIONS = {
    "backlog": {"ready", "cancelled"},
    "ready": {"in_progress", "blocked", "cancelled"},
    "in_progress": {"blocked", "review", "cancelled"},
    "blocked": {"ready", "in_progress", "cancelled"},
    "review": {"in_progress", "blocked", "done"},
    "done": set(),
    "cancelled": set(),
}


class InvalidTaskTransition(ValueError):
    """Raised when a task status transition is not allowed."""


class ConcurrentTaskUpdate(RuntimeError):
    """Raised when another request changes the task before this update commits."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _database_path() -> Path:
    path = Path(os.getenv("KHETRA_DB_PATH", "data/khetra.sqlite3"))
    if not path.is_absolute():
        path = Path.cwd() / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(_database_path(), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def _connection():
    connection = _connect()
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize_store() -> None:
    """Create current schema and apply additive migrations idempotently."""
    with _connection() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active', 'paused', 'archived')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'backlog'
                    CHECK (status IN ('backlog', 'ready', 'in_progress', 'blocked', 'review', 'done', 'cancelled')),
                priority TEXT NOT NULL DEFAULT 'normal'
                    CHECK (priority IN ('low', 'normal', 'high', 'urgent')),
                assigned_room TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_tasks_project_created ON tasks(project_id, created_at);
            CREATE TABLE IF NOT EXISTS task_events (
                id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE RESTRICT,
                event_type TEXT NOT NULL CHECK (event_type IN ('task_created', 'status_changed')),
                from_status TEXT,
                to_status TEXT,
                actor_type TEXT NOT NULL DEFAULT 'system',
                source TEXT NOT NULL DEFAULT 'api',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_task_events_task_created ON task_events(task_id, created_at, id);
            """
        )
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(task_events)")}
        if "actor_type" not in columns:
            connection.execute("ALTER TABLE task_events ADD COLUMN actor_type TEXT NOT NULL DEFAULT 'system'")
        if "source" not in columns:
            connection.execute("ALTER TABLE task_events ADD COLUMN source TEXT NOT NULL DEFAULT 'api'")


def _insert_task_event(connection: sqlite3.Connection, task_id: str,
                       event_type: str, from_status: str | None,
                       to_status: str | None, created_at: str,
                       actor_type: str = "system", source: str = "api") -> None:
    connection.execute(
        """INSERT INTO task_events
        (id, task_id, event_type, from_status, to_status, actor_type, source, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (str(uuid4()), task_id, event_type, from_status, to_status, actor_type, source, created_at),
    )


def create_project(name: str, description: str = "") -> dict:
    initialize_store()
    now = _now()
    record = {"id": str(uuid4()), "name": name, "description": description,
              "status": "active", "created_at": now, "updated_at": now}
    with _connection() as connection:
        connection.execute(
            "INSERT INTO projects (id, name, description, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            tuple(record.values()),
        )
    return record


def list_projects() -> list[dict]:
    initialize_store()
    with _connection() as connection:
        rows = connection.execute(
            "SELECT id, name, description, status, created_at, updated_at FROM projects ORDER BY created_at DESC"
        ).fetchall()
    return [dict(row) for row in rows]


def get_project(project_id: str) -> dict | None:
    initialize_store()
    with _connection() as connection:
        row = connection.execute(
            "SELECT id, name, description, status, created_at, updated_at FROM projects WHERE id = ?",
            (project_id,),
        ).fetchone()
    return dict(row) if row else None


def create_task(project_id: str, title: str, description: str = "", priority: str = "normal") -> dict | None:
    initialize_store()
    now = _now()
    record = {"id": str(uuid4()), "project_id": project_id, "title": title,
              "description": description, "status": "backlog", "priority": priority,
              "assigned_room": None, "created_at": now, "updated_at": now}
    with _connection() as connection:
        if not connection.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone():
            return None
        connection.execute(
            """INSERT INTO tasks
            (id, project_id, title, description, status, priority, assigned_room, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            tuple(record.values()),
        )
        _insert_task_event(connection, record["id"], "task_created", None, "backlog", now)
    return record


def list_tasks(project_id: str) -> list[dict]:
    initialize_store()
    with _connection() as connection:
        rows = connection.execute(
            """SELECT id, project_id, title, description, status, priority, assigned_room, created_at, updated_at
            FROM tasks WHERE project_id = ? ORDER BY created_at DESC""", (project_id,)
        ).fetchall()
    return [dict(row) for row in rows]


def update_task_status(task_id: str, status: str, source: str = "api") -> dict | None:
    initialize_store()
    with _connection() as connection:
        # Acquire the SQLite write lock before reading the current status.
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute("SELECT status FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            return None
        previous_status = row["status"]
        if previous_status != status:
            if status not in ALLOWED_TRANSITIONS[previous_status]:
                raise InvalidTaskTransition(f"Transition from {previous_status} to {status} is not allowed")
            now = _now()
            changed = connection.execute(
                "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ? AND status = ?",
                (status, now, task_id, previous_status),
            )
            if changed.rowcount != 1:
                raise ConcurrentTaskUpdate("Task status changed concurrently")
            _insert_task_event(connection, task_id, "status_changed", previous_status, status, now,
                               actor_type="service", source=source)
        updated = connection.execute(
            """SELECT id, project_id, title, description, status, priority, assigned_room, created_at, updated_at
            FROM tasks WHERE id = ?""", (task_id,)
        ).fetchone()
    return dict(updated) if updated else None


def list_task_events(task_id: str) -> list[dict] | None:
    initialize_store()
    with _connection() as connection:
        if not connection.execute("SELECT 1 FROM tasks WHERE id = ?", (task_id,)).fetchone():
            return None
        rows = connection.execute(
            """SELECT id, task_id, event_type, from_status, to_status, actor_type, source, created_at
            FROM task_events WHERE task_id = ? ORDER BY created_at ASC, id ASC""", (task_id,)
        ).fetchall()
    return [dict(row) for row in rows]
