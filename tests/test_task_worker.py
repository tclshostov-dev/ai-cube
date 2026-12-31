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
