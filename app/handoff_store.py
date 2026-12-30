"""Persisted, bounded room-to-room context handoffs. No execution is triggered."""
import json
from datetime import datetime, timezone
from uuid import uuid4
from app import workspace_store

ALLOWED_STATUSES = {"pending": {"accepted", "rejected", "cancelled", "failed"},
                    "accepted": set(), "rejected": set(), "cancelled": set(), "failed": set()}

class PayloadTooLarge(ValueError): pass
class InvalidHandoffTransition(ValueError): pass
class ConcurrentHandoffUpdate(RuntimeError): pass

def _now():
    return datetime.now(timezone.utc).isoformat()

def _record(row):
    result = dict(row)
    result["payload"] = json.loads(result.pop("payload_json"))
    return result

def initialize_handoff_store():
    """Idempotent additive schema migration in the existing workspace database."""
    workspace_store.initialize_store()
    with workspace_store._connection() as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS room_handoffs (
            id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE RESTRICT,
            source_room TEXT NOT NULL,
            destination_room TEXT NOT NULL,
            schema_version INTEGER NOT NULL CHECK (schema_version = 1),
            payload_json TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('pending', 'accepted', 'rejected', 'cancelled', 'failed')),
            actor_type TEXT NOT NULL DEFAULT 'service',
            source TEXT NOT NULL DEFAULT 'api',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            CHECK (source_room <> destination_room)
        )""")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_room_handoffs_task_created ON room_handoffs(task_id, created_at, id)")

def create_handoff(task_id, source_room, destination_room, schema_version, payload):
    payload_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    if len(payload_json.encode("utf-8")) > 16000:
        raise PayloadTooLarge()
    initialize_handoff_store()
    now = _now()
    record = {"id": str(uuid4()), "task_id": task_id, "source_room": source_room,
              "destination_room": destination_room, "schema_version": schema_version,
              "payload_json": payload_json, "status": "pending", "actor_type": "service",
              "source": "api", "created_at": now, "updated_at": now}
    with workspace_store._connection() as connection:
        if not connection.execute("SELECT 1 FROM tasks WHERE id = ?", (task_id,)).fetchone():
            return None
        connection.execute("""INSERT INTO room_handoffs
            (id, task_id, source_room, destination_room, schema_version, payload_json,
             status, actor_type, source, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", tuple(record.values()))
    record["payload"] = json.loads(record.pop("payload_json"))
    return record

def list_handoffs(task_id):
    initialize_handoff_store()
    with workspace_store._connection() as connection:
        if not connection.execute("SELECT 1 FROM tasks WHERE id = ?", (task_id,)).fetchone():
            return None
        rows = connection.execute("""SELECT id, task_id, source_room, destination_room, schema_version,
            payload_json, status, actor_type, source, created_at, updated_at
            FROM room_handoffs WHERE task_id = ? ORDER BY created_at ASC, id ASC""", (task_id,)).fetchall()
    return [_record(row) for row in rows]

def update_handoff_status(handoff_id, status):
    initialize_handoff_store()
    with workspace_store._connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute("SELECT status FROM room_handoffs WHERE id = ?", (handoff_id,)).fetchone()
        if row is None:
            return None
        previous = row["status"]
        if previous != status:
            if status not in ALLOWED_STATUSES[previous]:
                raise InvalidHandoffTransition(f"Transition from {previous} to {status} is not allowed")
            now = _now()
            changed = connection.execute("""UPDATE room_handoffs SET status = ?, updated_at = ?
                WHERE id = ? AND status = ?""", (status, now, handoff_id, previous))
            if changed.rowcount != 1:
                raise ConcurrentHandoffUpdate()
        updated = connection.execute("""SELECT id, task_id, source_room, destination_room, schema_version,
            payload_json, status, actor_type, source, created_at, updated_at
            FROM room_handoffs WHERE id = ?""", (handoff_id,)).fetchone()
    return _record(updated) if updated else None
