import asyncio
import pytest
from app import video_worker, video_jobs_store as jobs, video_execution_store as execution


def test_new_year_submission(tmp_path, monkeypatch):
    monkeypatch.setenv("KHETRA_DB_PATH", str(tmp_path / "video.sqlite3"))
    job = jobs.create_video_job("proxyapi",
        "Snow, golden particles form a Christmas tree, fireworks, Happy New Year 2027",
        "test/mock", duration_seconds=20, aspect_ratio="720:1280")
    calls = []
    async def fake(record):
        calls.append(record)
        return {"id": "mock_2027"}
    with pytest.raises(ValueError):
        asyncio.run(video_worker.submit_once(job["id"], fake))
    assert asyncio.run(video_worker.submit_once(job["id"], fake, enabled=True)) is None
    jobs.approve_video_job(job["id"], "test-owner")
    result = asyncio.run(video_worker.submit_once(job["id"], fake, enabled=True))
    assert result["status"] == "submitted"
    assert result["provider_task_id"] == "mock_2027"
    assert calls[0]["duration_seconds"] == 20
    assert asyncio.run(video_worker.submit_once(job["id"], fake, enabled=True)) is None
    assert len(calls) == 1


def test_unknown_outcome(tmp_path, monkeypatch):
    monkeypatch.setenv("KHETRA_DB_PATH", str(tmp_path / "unknown.sqlite3"))
    job = jobs.create_video_job("proxyapi", "Test", "test/mock")
    jobs.approve_video_job(job["id"], "test-owner")
    async def fake(record):
        raise TimeoutError()
    result = asyncio.run(video_worker.submit_once(job["id"], fake, enabled=True))
    assert result["status"] == "outcome_unknown"
    assert execution.get_events(job["id"])[-1]["event_type"] == "outcome_unknown"
    assert asyncio.run(video_worker.submit_once(job["id"], fake, enabled=True)) is None
