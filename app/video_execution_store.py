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

def initialize_audit():
    initialize()
    with workspace_store._connection() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS video_execution_events (
            id TEXT PRIMARY KEY,
            job_id TEXT NOT NULL REFERENCES video_jobs(id) ON DELETE RESTRICT,
            attempt_id TEXT NOT NULL REFERENCES video_execution_reservations(attempt_id) ON DELETE RESTRICT,
            event_type TEXT NOT NULL CHECK(event_type IN (
                'reserved', 'outcome_unknown', 'provider_task_found',
                'confirmed_not_submitted', 'operator_note'
            )),
            provider_task_id TEXT,
            note TEXT,
            actor_id TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""")
        db.execute("""CREATE INDEX IF NOT EXISTS idx_video_execution_events_job
            ON video_execution_events(job_id, created_at, id)""")


def record_outcome_unknown(job_id, actor_id, note=""):
    """Mark an attempt as requiring reconciliation; never releases its reservation."""
    if not isinstance(actor_id, str) or not actor_id.strip():
        raise ValueError("Actor is required")
    if not isinstance(note, str) or len(note) > 1000:
        raise ValueError("Note must be at most 1000 characters")
    initialize_audit()
    with workspace_store._connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT attempt_id FROM video_execution_reservations WHERE job_id = ?",
                         (job_id,)).fetchone()
        if row is None:
            return None
        if db.execute("""SELECT 1 FROM video_execution_events WHERE job_id = ?
            AND event_type IN ('provider_task_found', 'confirmed_not_submitted')""",
            (job_id,)).fetchone():
            raise ValueError("Execution attempt is already reconciled")
        db.execute("""INSERT INTO video_execution_events
            (id, job_id, attempt_id, event_type, note, actor_id, created_at)
            VALUES (?, ?, ?, 'outcome_unknown', ?, ?, ?)""",
            (str(uuid4()), job_id, row["attempt_id"], note.strip(), actor_id, video_jobs_store._now()))
    return get_events(job_id)


def reconcile(job_id, resolution, actor_id, provider_task_id=None, note=""):
    """Record an owner reconciliation decision. Does not trigger or authorize retries."""
    allowed = {"provider_task_found", "confirmed_not_submitted"}
    if resolution not in allowed:
        raise ValueError("Unsupported reconciliation resolution")
    if not isinstance(actor_id, str) or not actor_id.strip():
        raise ValueError("Actor is required")
    if not isinstance(note, str) or len(note) > 1000:
        raise ValueError("Note must be at most 1000 characters")
    if resolution == "provider_task_found":
        if not isinstance(provider_task_id, str) or not provider_task_id.strip() or len(provider_task_id) > 128:
            raise ValueError("A provider task ID is required")
    elif provider_task_id is not None:
        raise ValueError("Provider task ID is only valid when a task was found")
    initialize_audit()
    with workspace_store._connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT attempt_id FROM video_execution_reservations WHERE job_id = ?",
                         (job_id,)).fetchone()
        if row is None:
            return None
        if db.execute("""SELECT 1 FROM video_execution_events WHERE job_id = ?
            AND event_type IN ('provider_task_found', 'confirmed_not_submitted')""",
            (job_id,)).fetchone():
            raise ValueError("Execution attempt is already reconciled")
        latest = db.execute("""SELECT event_type FROM video_execution_events
            WHERE job_id = ? ORDER BY created_at DESC, id DESC LIMIT 1""", (job_id,)).fetchone()
        if not latest or latest["event_type"] != "outcome_unknown":
            raise ValueError("Outcome must be marked unknown before reconciliation")
        db.execute("""INSERT INTO video_execution_events
            (id, job_id, attempt_id, event_type, provider_task_id, note, actor_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (str(uuid4()), job_id, row["attempt_id"], resolution, provider_task_id,
             note.strip(), actor_id, video_jobs_store._now()))
    return get_events(job_id)


def get_events(job_id):
    initialize_audit()
    with workspace_store._connection() as db:
        rows = db.execute("""SELECT id, job_id, attempt_id, event_type,
            provider_task_id, note, actor_id, created_at
            FROM video_execution_events WHERE job_id = ?
            ORDER BY created_at ASC, id ASC""", (job_id,)).fetchall()
    return [dict(row) for row in rows]


def list_reconciliation(limit=50):
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError("Limit must be an integer")
    limit = max(1, min(limit, 100))
    initialize_audit()
    with workspace_store._connection() as db:
        rows = db.execute("""SELECT r.job_id, r.attempt_id, r.reserved_at,
            j.provider, j.model, j.status, j.provider_task_id,
            (SELECT e.event_type FROM video_execution_events e
             WHERE e.job_id = r.job_id ORDER BY e.created_at DESC, e.id DESC LIMIT 1) AS last_event
            FROM video_execution_reservations r
            JOIN video_jobs j ON j.id = r.job_id
            ORDER BY r.reserved_at DESC LIMIT ?""", (limit,)).fetchall()
    return [dict(row) for row in rows]
