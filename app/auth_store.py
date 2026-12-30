"""Opaque owner sessions for KHETRA. Only token hashes are persisted."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from app import workspace_store

SESSION_HOURS = 12


def _now():
    return datetime.now(timezone.utc)


def _iso(value):
    return value.isoformat()


def _digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def initialize_auth_store():
    workspace_store.initialize_store()
    with workspace_store._connection() as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS auth_sessions (
            token_hash TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('owner')),
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            revoked_at TEXT
        )""")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_auth_sessions_expiry ON auth_sessions(expires_at)")


def create_owner_session(bootstrap_token, expected_bootstrap_token):
    if not expected_bootstrap_token:
        raise RuntimeError("Owner session bootstrap is not configured")
    if not bootstrap_token or not secrets.compare_digest(bootstrap_token, expected_bootstrap_token):
        return None
    initialize_auth_store()
    token = secrets.token_urlsafe(48)
    now = _now()
    expires = now + timedelta(hours=SESSION_HOURS)
    with workspace_store._connection() as connection:
        connection.execute(
            "INSERT INTO auth_sessions (token_hash,user_id,role,created_at,expires_at,revoked_at) VALUES (?,?,?,?,?,NULL)",
            (_digest(token), "owner", "owner", _iso(now), _iso(expires)),
        )
    return {"access_token": token, "token_type": "Bearer", "expires_at": _iso(expires), "role": "owner"}


def get_session(token):
    if not token:
        return None
    initialize_auth_store()
    with workspace_store._connection() as connection:
        row = connection.execute(
            """SELECT user_id, role, expires_at, revoked_at FROM auth_sessions
               WHERE token_hash = ?""", (_digest(token),)
        ).fetchone()
    if row is None or row["revoked_at"] is not None:
        return None
    if datetime.fromisoformat(row["expires_at"]) <= _now():
        return None
    return {"user_id": row["user_id"], "role": row["role"], "expires_at": row["expires_at"]}


def revoke_session(token):
    if not token:
        return False
    initialize_auth_store()
    with workspace_store._connection() as connection:
        changed = connection.execute(
            "UPDATE auth_sessions SET revoked_at = ? WHERE token_hash = ? AND revoked_at IS NULL",
            (_iso(_now()), _digest(token)),
        )
    return changed.rowcount == 1
