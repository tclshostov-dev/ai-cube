import pytest

from app import video_jobs_store


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setenv("KHETRA_DB_PATH", str(tmp_path / "video-tests.sqlite3"))


def test_create_job_waits_for_approval_and_does_not_submit(isolated_db):
    job = video_jobs_store.create_video_job("runway", "A cinematic space station", "model-x")
    assert job["status"] == "awaiting_approval"
    assert job["provider_task_id"] is None
    assert job["output_url"] is None


def test_approve_job_changes_state_only(isolated_db):
    job = video_jobs_store.create_video_job("runway", "A cinematic space station", "model-x")
    approved = video_jobs_store.approve_video_job(job["id"], actor_id="owner")
    assert approved["status"] == "approved"
    assert approved["provider_task_id"] is None


def test_cannot_approve_twice(isolated_db):
    job = video_jobs_store.create_video_job("runway", "Scene", "model-x")
    video_jobs_store.approve_video_job(job["id"], actor_id="owner")
    with pytest.raises(ValueError):
        video_jobs_store.approve_video_job(job["id"], actor_id="owner")


def test_invalid_job_parameters_are_rejected(isolated_db):
    with pytest.raises(ValueError):
        video_jobs_store.create_video_job("runway", "", "model-x")
    with pytest.raises(ValueError):
        video_jobs_store.create_video_job("runway", "Scene", "model-x", duration_seconds=31)


def test_list_jobs_can_filter_by_status(isolated_db):
    video_jobs_store.create_video_job("runway", "Scene", "model-x")
    assert len(video_jobs_store.list_video_jobs(status="awaiting_approval")) == 1
    assert video_jobs_store.list_video_jobs(status="approved") == []


def test_create_job_supports_proxyapi_without_submission(isolated_db):
    job = video_jobs_store.create_video_job(
        "proxyapi", "A cinematic space station", "bytedance/seedance-2.6"
    )
    assert job["provider"] == "proxyapi"
    assert job["status"] == "awaiting_approval"
    assert job["provider_task_id"] is None
    assert job["output_url"] is None
