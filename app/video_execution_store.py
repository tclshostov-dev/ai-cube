"""Local execution reservations; no network calls or automatic retries."""
from app import workspace_store, video_jobs_store
from uuid import uuid4


def initialize():
    video_jobs_store.initialize_video_jobs_store()
    with workspace_store._connection() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS video_execution_reservations (
            job_id TEXT PRIMARY KEY REFERENCES video_jobs(id) ON DELETE RESTRICT,
            attempt_id TEXT NOT NULL UNIQUE,
            reserved_at TEXT NOT NULL
        )""")


def reserve(job_id):
    """Reserve once, only after recorded approval.

    A reservation surviving a crash must be reconciled manually.
    This function does not authorize or perform a provider call.
    """
    initialize()
    with workspace_store._connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT j.id FROM video_jobs j
            WHERE j.id = ? AND j.status = 'approved'
            AND j.provider_task_id IS NULL
            AND EXISTS (SELECT 1 FROM video_job_approvals a WHERE a.job_id = j.id)
            """, (job_id,)).fetchone()
        if row is None:
            return None
        attempt_id = str(uuid4())
        changed = db.execute("""INSERT INTO video_execution_reservations
            (job_id, attempt_id, reserved_at) VALUES (?, ?, ?)
            ON CONFLICT(job_id) DO NOTHING""",
            (job_id, attempt_id, video_jobs_store._now()))
        return attempt_id if changed.rowcount == 1 else None


def get_reservation(job_id):
    initialize()
    with workspace_store._connection() as db:
        row = db.execute("SELECT * FROM video_execution_reservations WHERE job_id = ?",
                         (job_id,)).fetchone()
        return dict(row) if row else None

def list_reservations(limit=50):
    """Return bounded local reservations for owner reconciliation."""
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError("Limit must be an integer")
    limit = max(1, min(limit, 100))
    initialize()
    with workspace_store._connection() as db:
        rows = db.execute("""SELECT r.job_id, r.attempt_id, r.reserved_at,
            j.provider, j.model, j.status, j.provider_task_id, j.updated_at
            FROM video_execution_reservations r
            JOIN video_jobs j ON j.id = r.job_id
            ORDER BY r.reserved_at DESC LIMIT ?""", (limit,)).fetchall()
    return [dict(row) for row in rows]
