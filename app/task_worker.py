"""Local task claim only. No model calls, external actions or automatic retries."""
from app import rooms, workspace_store
from uuid import uuid4

ROLES = ('planner', 'researcher', 'builder', 'checker')


def initialize():
    workspace_store.initialize_store()
    with workspace_store._connection() as db:
        db.executescript('''CREATE TABLE IF NOT EXISTS task_execution (
            task_id TEXT PRIMARY KEY REFERENCES tasks(id),
            attempt_id TEXT NOT NULL UNIQUE, stage INTEGER NOT NULL DEFAULT 0,
            failures INTEGER NOT NULL DEFAULT 0, last_error TEXT,
            repeated INTEGER NOT NULL DEFAULT 0, fence TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS task_stage_results (
            attempt_id TEXT NOT NULL REFERENCES task_execution(attempt_id),
            stage INTEGER NOT NULL, output TEXT NOT NULL,
            PRIMARY KEY(attempt_id, stage));''')


def claim_next():
    """Claim one ready task in an active project, with a durable status event."""
    initialize()
    with workspace_store._connection() as db:
        db.execute("BEGIN IMMEDIATE")
        task = db.execute("""SELECT t.* FROM tasks t JOIN projects p ON p.id=t.project_id
            WHERE t.status='ready' AND p.status='active'
            AND NOT EXISTS (SELECT 1 FROM task_execution e WHERE e.task_id=t.id)
            ORDER BY CASE t.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1
                WHEN 'normal' THEN 2 ELSE 3 END, t.created_at, t.id LIMIT 1""").fetchone()
        if task is None:
            return None
        room = rooms.suggest_room(task["title"] + " " + task["description"])["room"]["id"]
        now = workspace_store._now()
        changed = db.execute("""UPDATE tasks SET status='in_progress', assigned_room=?, updated_at=?
            WHERE id=? AND status='ready'""", (room, now, task["id"]))
        if changed.rowcount != 1:
            raise workspace_store.ConcurrentTaskUpdate("Task claim failed")
        workspace_store._insert_task_event(db, task["id"], "status_changed",
            "ready", "in_progress", now, actor_type="service", source="task_worker")
        attempt = str(uuid4())
        db.execute("INSERT INTO task_execution(task_id,attempt_id,fence) VALUES (?,?,?)",
                   (task["id"], attempt, now))
        return dict(db.execute("SELECT * FROM tasks WHERE id=?", (task["id"],)).fetchone())


def get_execution(task_id):
    initialize()
    with workspace_store._connection() as db:
        row = db.execute("SELECT * FROM task_execution WHERE task_id=?", (task_id,)).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["role"] = ROLES[row["stage"]] if row["stage"] < len(ROLES) else None
        result["outputs"] = [dict(r) for r in db.execute(
            "SELECT stage,output FROM task_stage_results WHERE attempt_id=? ORDER BY stage",
            (row["attempt_id"],))]
        return result


def advance(task_id, attempt_id, role, output=None, error_code=None, expected_failures=0):
    """Record a local stage outcome; never execute a model or external action."""
    if (output is None) == (error_code is None):
        raise ValueError("Exactly one outcome required")
    value = output if output is not None else error_code
    limit = 16384 if output is not None else 128
    if not isinstance(value, str) or not value.strip() or len(value.encode("utf-8")) > limit:
        raise ValueError("Invalid outcome")
    initialize()
    with workspace_store._connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT e.*, t.status, t.updated_at, p.status AS project_status
            FROM task_execution e JOIN tasks t ON t.id=e.task_id
            JOIN projects p ON p.id=t.project_id WHERE e.task_id=?""", (task_id,)).fetchone()
        if (row is None or row["attempt_id"] != attempt_id or row["status"] != "in_progress"
                or row["project_status"] != "active" or row["fence"] != row["updated_at"]
                or row["stage"] >= len(ROLES) or ROLES[row["stage"]] != role
                or row["failures"] != expected_failures):
            raise ValueError("Stale or inactive execution")
        target = None
        if error_code is not None:
            repeated = row["repeated"] + 1 if row["last_error"] == error_code else 1
            failures = row["failures"] + 1
            db.execute("""UPDATE task_execution SET failures=?,last_error=?,repeated=?
                WHERE task_id=?""", (failures,error_code,repeated,task_id))
            if repeated >= 2 or failures >= 4:
                target = "blocked"
        else:
            db.execute("INSERT INTO task_stage_results VALUES (?,?,?)",
                       (attempt_id,row["stage"],output))
            db.execute("""UPDATE task_execution SET stage=stage+1,last_error=NULL,repeated=0
                WHERE task_id=?""", (task_id,))
            if row["stage"] == len(ROLES)-1:
                target = "review"
        if target:
            now = workspace_store._now()
            db.execute("UPDATE tasks SET status=?,updated_at=? WHERE id=?", (target,now,task_id))
            workspace_store._insert_task_event(db,task_id,"status_changed","in_progress",
                target,now,actor_type="service",source="task_worker")
        return target

