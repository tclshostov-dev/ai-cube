"""Retrieve a submitted video using an injected content transport."""
import os
import tempfile
from pathlib import Path
from app import video_jobs_store as jobs

MAX_BYTES = 50_000_000


async def retrieve_mp4(job_id, get_content, directory):
    job = jobs.get_video_job(job_id)
    if not job or job["status"] not in {"submitted", "running", "succeeded"} or not job["provider_task_id"]:
        raise ValueError("No submitted video")
    content = await get_content(job["provider_task_id"])
    if not isinstance(content, bytes) or not 16 <= len(content) <= MAX_BYTES:
        raise ValueError("Invalid video size")
    if content[4:8] != b"ftyp" or not 16 <= int.from_bytes(content[:4], "big") <= len(content):
        raise ValueError("Missing MP4 file type box")
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    from uuid import UUID
    name = str(UUID(job_id)) + ".mp4"
    target = root / name
    fd, temporary = tempfile.mkstemp(dir=root, suffix=".part")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, target)
        try:
            completed = jobs.complete_video_job(job_id, job["provider_task_id"], str(target))
        except Exception:
            target.unlink(missing_ok=True)
            raise
    finally:
        os.unlink(temporary)
    return {"path": str(target), "bytes": len(content), "validation": "container_signature_only",
            "job_status": completed["status"]}
