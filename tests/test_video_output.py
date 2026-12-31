import asyncio
import pytest
from app import video_output, video_worker, video_jobs_store as jobs


def test_retrieve(tmp_path, monkeypatch):
    monkeypatch.setenv("KHETRA_DB_PATH", str(tmp_path / "video.sqlite3"))
    job = jobs.create_video_job("proxyapi", "New Year 2027", "test/mock")
    jobs.approve_video_job(job["id"], "test-owner")
    async def submit(record):
        return {"id": "mock_2027"}
    asyncio.run(video_worker.submit_once(job["id"], submit, enabled=True))
    async def invalid(task_id):
        return b"<html>not a video</html>"
    with pytest.raises(ValueError):
        asyncio.run(video_output.retrieve_mp4(job["id"], invalid, tmp_path))
    payload = b"\x00\x00\x00\x10ftypisom\x00\x00\x00\x00"
    async def content(task_id):
        assert task_id == "mock_2027"
        return payload
    result = asyncio.run(video_output.retrieve_mp4(job["id"], content, tmp_path))
    assert (tmp_path / (job["id"] + ".mp4")).read_bytes() == payload
    assert result["validation"] == "container_signature_only"
    assert result["job_status"] == "succeeded"
    assert jobs.get_video_job(job["id"])["output_url"] == result["path"]
    with pytest.raises(FileExistsError):
        asyncio.run(video_output.retrieve_mp4(job["id"], content, tmp_path))
    assert not list(tmp_path.glob("*.part"))
