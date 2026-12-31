from concurrent.futures import ThreadPoolExecutor

from app import video_jobs_store as jobs, video_execution_store as execution


def test_reservation_requires_approval_and_survives_reinitialization(tmp_path, monkeypatch):
    monkeypatch.setenv("KHETRA_DB_PATH", str(tmp_path / "execution.sqlite3"))
    job = jobs.create_video_job("runway", "Scene", "model-x")
    assert execution.reserve("missing") is None
    assert execution.reserve(job["id"]) is None
    jobs.approve_video_job(job["id"], "owner")
    attempt = execution.reserve(job["id"])
    assert attempt
    execution.initialize()
    assert execution.get_reservation(job["id"])["attempt_id"] == attempt
    assert execution.reserve(job["id"]) is None
    assert jobs.get_video_job(job["id"])["status"] == "approved"
    assert jobs.get_video_job(job["id"])["provider_task_id"] is None


def test_concurrent_reservations_have_single_winner(tmp_path, monkeypatch):
    monkeypatch.setenv("KHETRA_DB_PATH", str(tmp_path / "execution.sqlite3"))
    job = jobs.create_video_job("runway", "Scene", "model-x")
    jobs.approve_video_job(job["id"], "owner")
    execution.initialize()
    with ThreadPoolExecutor(max_workers=4) as pool:
        attempts = list(pool.map(execution.reserve, [job["id"]] * 8))
    assert sum(a is not None for a in attempts) == 1
