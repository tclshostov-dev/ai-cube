"""Persistent video-job queue. Creating a job never calls an external provider."""
import json
from datetime import datetime, timezone
from uuid import uuid4

from app import workspace_store

STATUSES = {"awaiting_approval", "approved", "submitted", "running", "succeeded", "failed", "cancelled"}
TERMINAL = {"succeeded", "failed", "cancelled"}


def _now():
    return datetime.now(timezone.utc).isoformat()


def initialize_video_jobs_store():
    workspace_store.initialize_store()
    with workspace_store._connection() as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS video_jobs (
            id TEXT PRIMARY KEY,
            project_id TEXT REFERENCES projects(id) ON DELETE RESTRICT,
            provider TEXT NOT NULL,
            prompt TEXT NOT NULL,
            model TEXT NOT NULL,
            duration_seconds INTEGER NOT NULL CHECK(duration_seconds BETWEEN 1 AND 30),
            aspect_ratio TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN (
                'awaiting_approval', 'approved', 'submitted', 'running',
                'succeeded', 'failed', 'cancelled'
            )),
            provider_task_id TEXT,
            output_url TEXT,
            error_code TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""")
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_video_jobs_status_created ON video_jobs(status, created_at)"
        )


def _serialize(row):
    return dict(row) if row else None


def create_video_job(provider, prompt, model, duration_seconds=5, aspect_ratio="1280:720",
                     project_id=None):
    if provider not in {"runway", "proxyapi"}:
        raise ValueError("Unsupported video provider")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 4000:
        raise ValueError("Prompt must contain 1-4000 characters")
    if not isinstance(model, str) or not model.strip() or len(model) > 100:
        raise ValueError("Model must contain 1-100 characters")
    if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, int) or not 1 <= duration_seconds <= 30:
        raise ValueError("Duration must be between 1 and 30 seconds")
    if aspect_ratio not in {"1280:720", "720:1280", "960:960"}:
        raise ValueError("Unsupported aspect ratio")
    initialize_video_jobs_store()
    now = _now()
    record = {
        "id": str(uuid4()), "project_id": project_id, "provider": provider,
        "prompt": prompt.strip(), "model": model.strip(),
        "duration_seconds": duration_seconds, "aspect_ratio": aspect_ratio,
        "status": "awaiting_approval", "provider_task_id": None, "output_url": None,
        "error_code": None, "created_at": now, "updated_at": now,
    }
    with workspace_store._connection() as connection:
        if project_id and not connection.execute(
            "SELECT 1 FROM projects WHERE id = ?", (project_id,)
        ).fetchone():
            return None
        connection.execute("""INSERT INTO video_jobs
            (id, project_id, provider, prompt, model, duration_seconds, aspect_ratio,
             status, provider_task_id, output_url, error_code, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", tuple(record.values()))
    return record


def get_video_job(job_id):
    initialize_video_jobs_store()
    with workspace_store._connection() as connection:
        row = connection.execute("SELECT * FROM video_jobs WHERE id = ?", (job_id,)).fetchone()
    return _serialize(row)


def list_video_jobs(status=None, limit=50):
    initialize_video_jobs_store()
    if status is not None and status not in STATUSES:
        raise ValueError("Unknown video job status")
    limit = max(1, min(int(limit), 100))
    with workspace_store._connection() as connection:
        if status:
            rows = connection.execute(
                "SELECT * FROM video_jobs WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                (status, limit),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM video_jobs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
    return [_serialize(row) for row in rows]


def approve_video_job(job_id):
    initialize_video_jobs_store()
    with workspace_store._connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute("SELECT status FROM video_jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            return None
        if row["status"] != "awaiting_approval":
            raise ValueError("Only jobs awaiting approval can be approved")
        now = _now()
        changed = connection.execute("""UPDATE video_jobs SET status = ?, updated_at = ?
            WHERE id = ? AND status = ?""", ("approved", now, job_id, "awaiting_approval"))
        if changed.rowcount != 1:
            raise RuntimeError("Video job changed concurrently")
        updated = connection.execute("SELECT * FROM video_jobs WHERE id = ?", (job_id,)).fetchone()
    return _serialize(updated)
