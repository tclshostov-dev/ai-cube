"""Local task claim only. No model calls, external actions or automatic retries."""
from app import rooms, workspace_store


def claim_next():
    """Claim one ready task in an active project, with a durable status event."""
    workspace_store.initialize_store()
    with workspace_store._connection() as db:
        db.execute("BEGIN IMMEDIATE")
        task = db.execute("""SELECT t.* FROM tasks t JOIN projects p ON p.id=t.project_id
            WHERE t.status='ready' AND p.status='active'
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
        return dict(db.execute("SELECT * FROM tasks WHERE id=?", (task["id"],)).fetchone())
