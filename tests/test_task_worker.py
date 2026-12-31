from concurrent.futures import ThreadPoolExecutor

from app import task_worker, workspace_store as store


def test_claim_priority_and_room(tmp_path, monkeypatch):
    monkeypatch.setenv("KHETRA_DB_PATH", str(tmp_path / "worker.sqlite3"))
    project = store.create_project("Test")
    low = store.create_task(project["id"], "Документ", priority="low")
    high = store.create_task(project["id"], "Разработка кода", priority="urgent")
    for task in (low, high):
        store.update_task_status(task["id"], "ready")
    claimed = task_worker.claim_next()
    assert claimed["id"] == high["id"]
    assert claimed["assigned_room"] == "development"
    assert claimed["status"] == "in_progress"
    assert store.list_task_events(high["id"])[-1]["source"] == "task_worker"
    assert task_worker.claim_next()["id"] == low["id"]
    assert task_worker.claim_next() is None


def test_concurrent_claim_has_one_winner(tmp_path, monkeypatch):
    monkeypatch.setenv("KHETRA_DB_PATH", str(tmp_path / "worker.sqlite3"))
    project = store.create_project("Test")
    task = store.create_task(project["id"], "Test")
    store.update_task_status(task["id"], "ready")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: task_worker.claim_next(), range(8)))
    assert sum(result is not None for result in results) == 1


import pytest


def prepared(tmp_path, monkeypatch):
    monkeypatch.setenv("KHETRA_DB_PATH", str(tmp_path / "pipeline.sqlite3"))
    project = store.create_project("Pipeline")
    task = store.create_task(project["id"], "Test")
    store.update_task_status(task["id"], "ready")
    task_worker.claim_next()
    return task["id"], task_worker.get_execution(task["id"])["attempt_id"]


def test_pipeline(tmp_path, monkeypatch):
    task, attempt = prepared(tmp_path, monkeypatch)
    with pytest.raises(ValueError):
        task_worker.advance(task, attempt, "checker", output="skip")
    for role in task_worker.ROLES:
        task_worker.advance(task, attempt, role, output=role)
        with pytest.raises(ValueError):
            task_worker.advance(task, attempt, role, output="duplicate")
    assert len(task_worker.get_execution(task)["outputs"]) == 4
    assert store.list_task_events(task)[-1]["to_status"] == "review"


def test_stop_repeated_error(tmp_path, monkeypatch):
    task, attempt = prepared(tmp_path, monkeypatch)
    task_worker.advance(task, attempt, "planner", error_code="timeout")
    with pytest.raises(ValueError):
        task_worker.advance(task, attempt, "planner", error_code="timeout")
    assert task_worker.advance(task, attempt, "planner", error_code="timeout",
                               expected_failures=1) == "blocked"
    with pytest.raises(ValueError):
        task_worker.advance(task, attempt, "planner", output="late", expected_failures=2)


def test_manual_change_invalidates_execution(tmp_path, monkeypatch):
    task, attempt = prepared(tmp_path, monkeypatch)
    store.update_task_status(task, "blocked")
    store.update_task_status(task, "in_progress")
    with pytest.raises(ValueError):
        task_worker.advance(task, attempt, "planner", output="stale")


def test_total_failure_limit(tmp_path, monkeypatch):
    task, attempt = prepared(tmp_path, monkeypatch)
    for i in range(4):
        result = task_worker.advance(task, attempt, "planner", error_code=str(i),
                                     expected_failures=i)
    assert result == "blocked"
