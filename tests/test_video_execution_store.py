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

def test_reconciliation_requires_unknown_outcome_and_is_final(tmp_path, monkeypatch):
    monkeypatch.setenv("KHETRA_DB_PATH", str(tmp_path / "reconcile.sqlite3"))
    job = jobs.create_video_job("proxyapi", "Scene", "provider/model")
    jobs.approve_video_job(job["id"], "owner")
    assert execution.reserve(job["id"])

    import pytest
    with pytest.raises(ValueError, match="marked unknown"):
        execution.reconcile(job["id"], "confirmed_not_submitted", "owner")

    execution.record_outcome_unknown(job["id"], "owner", "Timeout after request")
    execution.reconcile(job["id"], "confirmed_not_submitted", "owner",
                        note="Provider confirmed no task exists")
    with pytest.raises(ValueError, match="already reconciled"):
        execution.reconcile(job["id"], "provider_task_found", "owner",
                            provider_task_id="late-task-id")
    assert execution.reserve(job["id"]) is None
    assert [event["event_type"] for event in execution.get_events(job["id"])] == [
        "outcome_unknown", "confirmed_not_submitted"
    ]
