"""Versioned, source-attributed knowledge records for KHETRA."""
import json
from datetime import datetime, timezone
from uuid import uuid4

from app import workspace_store

ROOM_IDS = ("architecture", "laboratory", "development", "analytics",
            "economics", "library", "control", "operations")
RECORD_TYPES = ("fact", "decision", "procedure", "observation", "reference")
CLASSIFICATIONS = ("internal", "confidential")
CONFIDENCE = ("low", "medium", "high")
MAX_CONTENT_BYTES = 12000


class KnowledgePayloadTooLarge(ValueError):
    pass


class InvalidKnowledgeVersion(ValueError):
    pass


def _now():
    return datetime.now(timezone.utc).isoformat()


def initialize_knowledge_store():
    workspace_store.initialize_store()
    with workspace_store._connection() as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS knowledge_records (
            id TEXT PRIMARY KEY,
            logical_key TEXT NOT NULL,
            version INTEGER NOT NULL CHECK (version >= 1),
            project_id TEXT REFERENCES projects(id) ON DELETE RESTRICT,
            room_id TEXT CHECK (room_id IS NULL OR room_id IN
                ('architecture','laboratory','development','analytics',
                 'economics','library','control','operations')),
            record_type TEXT NOT NULL CHECK (record_type IN
                ('fact','decision','procedure','observation','reference')),
            title TEXT NOT NULL,
            content_json TEXT NOT NULL,
            source_kind TEXT NOT NULL,
            source_ref TEXT,
            confidence TEXT NOT NULL CHECK (confidence IN ('low','medium','high')),
            classification TEXT NOT NULL CHECK (classification IN ('internal','confidential')),
            supersedes_id TEXT REFERENCES knowledge_records(id) ON DELETE RESTRICT,
            created_by TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(logical_key, version),
            UNIQUE(supersedes_id)
        )""")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_project_created ON knowledge_records(project_id, created_at)")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_logical_version ON knowledge_records(logical_key, version)")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_room_type ON knowledge_records(room_id, record_type)")


def _decode(row):
    item = dict(row)
    item["content"] = json.loads(item.pop("content_json"))
    return item


def create_knowledge(title, content, record_type, project_id=None, room_id=None,
                     source_kind="user_input", source_ref=None, confidence="medium",
                     classification="internal", created_by="owner",
                     logical_key=None, supersedes_id=None):
    content_json = json.dumps(content, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    if len(content_json.encode("utf-8")) > MAX_CONTENT_BYTES:
        raise KnowledgePayloadTooLarge()
    if room_id is not None and room_id not in ROOM_IDS:
        raise ValueError("Unknown room ID")
    if record_type not in RECORD_TYPES or confidence not in CONFIDENCE or classification not in CLASSIFICATIONS:
        raise ValueError("Invalid knowledge metadata")
    initialize_knowledge_store()
    now = _now()
    with workspace_store._connection() as connection:
        if project_id is not None and not connection.execute(
            "SELECT 1 FROM projects WHERE id = ?", (project_id,)
        ).fetchone():
            return None
        if supersedes_id:
            previous = connection.execute(
                "SELECT logical_key, version, project_id, room_id, record_type FROM knowledge_records WHERE id = ?",
                (supersedes_id,),
            ).fetchone()
            if previous is None:
                raise InvalidKnowledgeVersion("Previous knowledge version not found")
            if logical_key and logical_key != previous["logical_key"]:
                raise InvalidKnowledgeVersion("Logical key cannot change between versions")
            if project_id != previous["project_id"] or room_id != previous["room_id"] or record_type != previous["record_type"]:
                raise InvalidKnowledgeVersion("Project, room and record type are immutable across versions")
            logical_key = previous["logical_key"]
            version = previous["version"] + 1
        else:
            logical_key = logical_key or str(uuid4())
            version = 1
        record = {
            "id": str(uuid4()), "logical_key": logical_key, "version": version,
            "project_id": project_id, "room_id": room_id, "record_type": record_type,
            "title": title, "content_json": content_json, "source_kind": source_kind,
            "source_ref": source_ref, "confidence": confidence,
            "classification": classification, "supersedes_id": supersedes_id,
            "created_by": created_by, "created_at": now,
        }
        connection.execute("""INSERT INTO knowledge_records
            (id,logical_key,version,project_id,room_id,record_type,title,content_json,
             source_kind,source_ref,confidence,classification,supersedes_id,created_by,created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", tuple(record.values()))
    record["content"] = json.loads(record.pop("content_json"))
    return record


def get_knowledge(record_id):
    initialize_knowledge_store()
    with workspace_store._connection() as connection:
        row = connection.execute("SELECT * FROM knowledge_records WHERE id = ?", (record_id,)).fetchone()
    return _decode(row) if row else None


def list_knowledge(project_id=None, room_id=None, record_type=None, limit=50):
    initialize_knowledge_store()
    clauses, params = [], []
    if project_id is not None:
        clauses.append("project_id = ?"); params.append(project_id)
    if room_id is not None:
        clauses.append("room_id = ?"); params.append(room_id)
    if record_type is not None:
        clauses.append("record_type = ?"); params.append(record_type)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    params.append(max(1, min(limit, 100)))
    with workspace_store._connection() as connection:
        rows = connection.execute(
            "SELECT * FROM knowledge_records" + where +
            " ORDER BY created_at DESC, id DESC LIMIT ?", params
        ).fetchall()
    return [_decode(row) for row in rows]


def search_knowledge(query, limit=20):
    initialize_knowledge_store()
    needle = "%" + query.strip().replace("%", "\\%").replace("_", "\\_") + "%"
    with workspace_store._connection() as connection:
        rows = connection.execute("""SELECT * FROM knowledge_records
            WHERE title LIKE ? ESCAPE '\\' OR content_json LIKE ? ESCAPE '\\'
            ORDER BY created_at DESC, id DESC LIMIT ?""",
            (needle, needle, max(1, min(limit, 100)))).fetchall()
    return [_decode(row) for row in rows]
