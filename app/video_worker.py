"""Single-attempt video submission coordinator; no default live transport."""
import re
from uuid import uuid4
from app import video_jobs_store as jobs, video_execution_store as execution, workspace_store as store


async def submit_once(job_id, submit, *, enabled=False):
    """Explicitly enabled caller supplies transport; never retry ambiguous outcomes."""
    if enabled is not True:
        raise ValueError("Submission disabled")
    execution.initialize_audit()
    attempt = execution.reserve(job_id)
    if attempt is None:
        return None
    job = jobs.get_video_job(job_id)
    try:
        result = await submit(job)
        task_id = result.get("id") if isinstance(result, dict) else None
        if not isinstance(task_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", task_id):
            raise ValueError("Invalid provider task ID")
        with store._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            changed = db.execute("""UPDATE video_jobs SET status='submitted',
                provider_task_id=?,updated_at=? WHERE id=? AND status='approved'
                AND provider_task_id IS NULL AND EXISTS (
                    SELECT 1 FROM video_execution_reservations
                    WHERE job_id=? AND attempt_id=?)""",
                (task_id,jobs._now(),job_id,job_id,attempt))
            if changed.rowcount != 1:
                raise RuntimeError("Submission state changed")
            db.execute("""INSERT INTO video_execution_events
                (id,job_id,attempt_id,event_type,provider_task_id,actor_id,created_at)
                VALUES (?,?,?,'provider_task_found',?,'video_worker',?)""",
                (str(uuid4()),job_id,attempt,task_id,jobs._now()))
    except Exception:
        execution.record_outcome_unknown(job_id,"video_worker","Submission requires reconciliation")
        return {"status":"outcome_unknown","attempt_id":attempt}
    return jobs.get_video_job(job_id)
