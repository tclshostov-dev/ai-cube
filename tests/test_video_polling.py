import asyncio
import httpx
import pytest

from app import video_jobs_store as jobs
from app.video_polling import sync_video_job


def _submitted_job(tmp_path, monkeypatch):
    monkeypatch.setenv("KHETRA_DB_PATH", str(tmp_path / "poll.sqlite3"))
    job = jobs.create_video_job("proxyapi", "test", "vendor/model")
    jobs.approve_video_job(job["id"], "owner")
    with __import__("app.workspace_store", fromlist=["_connection"])._connection() as db:
        db.execute("UPDATE video_jobs SET status='submitted',provider_task_id='task-123' WHERE id=?",
                   (job["id"],))
    return job


@pytest.mark.asyncio
async def test_sync_running_status(tmp_path, monkeypatch):
    job = _submitted_job(tmp_path, monkeypatch)
    async def handler(request):
        return httpx.Response(200, json={"id": "task-123", "status": "in_progress"})
    from app import video_polling
    original = video_polling.ProxyVideoAdapter
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        video_polling.ProxyVideoAdapter = lambda api_key: original(api_key, client)
        try:
            result = await sync_video_job(job["id"], "fake", tmp_path)
        finally:
            video_polling.ProxyVideoAdapter = original
    assert result["status"] == "running"


@pytest.mark.asyncio
async def test_sync_failed_status(tmp_path, monkeypatch):
    job = _submitted_job(tmp_path, monkeypatch)
    async def handler(request):
        return httpx.Response(200, json={"id": "task-123", "status": "failed"})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        # Inject a client through the adapter constructor boundary.
        from app import video_polling
        original = video_polling.ProxyVideoAdapter
        video_polling.ProxyVideoAdapter = lambda api_key: original(api_key, client)
        try:
            result = await sync_video_job(job["id"], "fake", tmp_path)
        finally:
            video_polling.ProxyVideoAdapter = original
    assert result["status"] == "failed"
    assert result["error_code"] == "provider_failed"


@pytest.mark.asyncio
async def test_sync_rejects_unknown_provider_status(tmp_path, monkeypatch):
    job = _submitted_job(tmp_path, monkeypatch)
    async def handler(request):
        return httpx.Response(200, json={"id": "task-123", "status": "unexpected"})
    from app import video_polling
    original = video_polling.ProxyVideoAdapter
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        video_polling.ProxyVideoAdapter = lambda api_key: original(api_key, client)
        try:
            with pytest.raises(Exception, match="Unknown provider task status"):
                await sync_video_job(job["id"], "fake", tmp_path)
        finally:
            video_polling.ProxyVideoAdapter = original


@pytest.mark.asyncio
async def test_sync_completed_downloads_and_finalizes(tmp_path, monkeypatch):
    job = _submitted_job(tmp_path, monkeypatch)
    payload = b"\\x00\\x00\\x00\\x10ftypisom\\x00\\x00\\x00\\x00"
    async def handler(request):
        if request.url.path == "/v1/videos/task-123":
            return httpx.Response(200, json={"id": "task-123", "status": "completed"})
        if request.url.path == "/v1/videos/task-123/content":
            return httpx.Response(200, content=payload)
        raise AssertionError(request.url.path)
    from app import video_polling
    original = video_polling.ProxyVideoAdapter
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        video_polling.ProxyVideoAdapter = lambda api_key: original(api_key, client)
        try:
            result = await sync_video_job(job["id"], "fake", tmp_path)
        finally:
            video_polling.ProxyVideoAdapter = original
    assert result["job_status"] == "succeeded"
    assert (tmp_path / (job["id"] + ".mp4")).read_bytes() == payload
    assert jobs.get_video_job(job["id"])["status"] == "succeeded"
