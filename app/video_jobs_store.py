"""Persistent video-job queue. Creating a job never calls an external provider."""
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
            resolution TEXT,
            generate_audio INTEGER CHECK(generate_audio IN (0, 1) OR generate_audio IS NULL),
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
        # Additive migration for databases created before provider-neutral options existed.
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(video_jobs)")}
        if "resolution" not in columns:
            connection.execute("ALTER TABLE video_jobs ADD COLUMN resolution TEXT")
        if "generate_audio" not in columns:
            connection.execute(
                "ALTER TABLE video_jobs ADD COLUMN generate_audio INTEGER "
                "CHECK(generate_audio IN (0, 1) OR generate_audio IS NULL)"
            )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_video_jobs_status_created ON video_jobs(status, created_at)"
        )
        connection.execute("""CREATE TABLE IF NOT EXISTS video_job_approvals (
            id TEXT PRIMARY KEY,
            job_id TEXT NOT NULL REFERENCES video_jobs(id) ON DELETE RESTRICT,
            actor_id TEXT NOT NULL,
            approved_at TEXT NOT NULL
        )""")
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_video_job_approvals_job ON video_job_approvals(job_id, approved_at)"
        )


def _serialize(row):
    result = dict(row) if row else None
    if result is not None and result.get("generate_audio") is not None:
        result["generate_audio"] = bool(result["generate_audio"])
    return result


def create_video_job(provider, prompt, model, duration_seconds=5, aspect_ratio="1280:720",
                     project_id=None, resolution=None, generate_audio=None):
    if provider not in {"runway", "proxyapi"}:
        raise ValueError("Unsupported video provider")
    if provider == "runway" and (resolution is not None or generate_audio is not None):
        raise ValueError("resolution and generate_audio are not enabled for the Runway adapter")
    if resolution not in {None, "480p", "720p", "1080p", "2k", "4k"}:
        raise ValueError("Unsupported video resolution")
    if generate_audio is not None and not isinstance(generate_audio, bool):
        raise ValueError("generate_audio must be a boolean or null")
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
        "resolution": resolution, "generate_audio": generate_audio,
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
             resolution, generate_audio, status, provider_task_id, output_url, error_code,
             created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (record["id"], record["project_id"], record["provider"], record["prompt"],
             record["model"], record["duration_seconds"], record["aspect_ratio"],
             record["resolution"],
             None if record["generate_audio"] is None else int(record["generate_audio"]),
             record["status"], record["provider_task_id"], record["output_url"],
             record["error_code"], record["created_at"], record["updated_at"]))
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


def approve_video_job(job_id, actor_id):
    if not isinstance(actor_id, str) or not actor_id.strip():
        raise ValueError("Approval actor is required")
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
        connection.execute(
            "INSERT INTO video_job_approvals (id, job_id, actor_id, approved_at) VALUES (?, ?, ?, ?)",
            (str(uuid4()), job_id, actor_id, now),
        )
        updated = connection.execute("SELECT * FROM video_jobs WHERE id = ?", (job_id,)).fetchone()
    return _serialize(updated)


def complete_video_job(job_id, provider_task_id, output_path):
    """Atomically mark a matching submitted job as completed with a local artifact path."""
    if not isinstance(provider_task_id, str) or not provider_task_id.strip():
        raise ValueError("Provider task ID is required")
    if not isinstance(output_path, str) or not output_path.strip() or len(output_path) > 500:
        raise ValueError("Invalid output path")
    initialize_video_jobs_store()
    with workspace_store._connection() as db:
        db.execute("BEGIN IMMEDIATE")
        changed = db.execute("""UPDATE video_jobs SET status='succeeded',
            output_url=?,updated_at=? WHERE id=? AND provider_task_id=?
            AND status IN ('submitted','running')""",
            (output_path,_now(),job_id,provider_task_id))
        if changed.rowcount != 1:
            raise ValueError("Video job is not eligible for completion")
        return _serialize(db.execute("SELECT * FROM video_jobs WHERE id=?",(job_id,)).fetchone())


def update_provider_status(job_id, provider_task_id, status, error_code=None):
    """Apply only monotonic provider status updates to a matching submitted job."""
    if status not in {"running", "failed"}:
        raise ValueError("Unsupported provider status")
    if error_code is not None and (not isinstance(error_code, str) or len(error_code) > 128):
        raise ValueError("Invalid provider error code")
    initialize_video_jobs_store()
    with workspace_store._connection() as db:
        db.execute("BEGIN IMMEDIATE")
        changed = db.execute("""UPDATE video_jobs SET status=?,error_code=?,updated_at=?
            WHERE id=? AND provider_task_id=? AND status IN ('submitted','running')""",
            (status,error_code,_now(),job_id,provider_task_id))
        if changed.rowcount != 1:
            row=db.execute("SELECT status FROM video_jobs WHERE id=? AND provider_task_id=?",
                           (job_id,provider_task_id)).fetchone()
            if row is None:
                raise ValueError("Video job/provider task mismatch")
            if row["status"] == status:
                return _serialize(db.execute("SELECT * FROM video_jobs WHERE id=?",(job_id,)).fetchone())
            raise ValueError("Video job is not eligible for provider status update")
        return _serialize(db.execute("SELECT * FROM video_jobs WHERE id=?",(job_id,)).fetchone())
