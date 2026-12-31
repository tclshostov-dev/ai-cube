"""One-shot, read-only provider status synchronization."""
import os
from pathlib import Path

from app import video_jobs_store as jobs
from app.adapters.video.proxyapi_adapter import ProxyVideoAdapter
from app.video_output import retrieve_mp4


async def sync_video_job(job_id, api_key, output_directory=None):
    job = jobs.get_video_job(job_id)
    if not job:
        return None
    if job["provider"] != "proxyapi":
        raise ValueError("Status synchronization is not enabled for this provider")
    if job["status"] not in {"submitted", "running"} or not job["provider_task_id"]:
        return job
    adapter = ProxyVideoAdapter(api_key=api_key)
    provider = await adapter.get_task(job["provider_task_id"])
    status = provider["status"]
    if status == "running":
        return jobs.update_provider_status(job_id, job["provider_task_id"], "running")
    if status == "failed":
        return jobs.update_provider_status(job_id, job["provider_task_id"], "failed",
                                           provider["error_code"])
    if status == "completed":
        directory = output_directory or os.getenv("KHETRA_VIDEO_OUTPUT_DIR", "data/videos")
        return await retrieve_mp4(job_id, adapter.get_content, Path(directory))
    return job
