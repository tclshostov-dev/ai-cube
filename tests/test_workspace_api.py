from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
HEADERS = {"Authorization": "Bearer workspace-test-token"}


def configure_test_store(monkeypatch, tmp_path):
    monkeypatch.setenv("KHETRA_API_TOKEN", "workspace-test-token")
    monkeypatch.setenv("KHETRA_DB_PATH", str(tmp_path / "workspace.sqlite3"))


def create_task_for_test(monkeypatch, tmp_path):
    configure_test_store(monkeypatch, tmp_path)
    project = client.post("/api/projects", headers=HEADERS, json={"name": "Тест"}).json()
    return client.post(f"/api/projects/{project['id']}/tasks", headers=HEADERS,
                       json={"title": "Тестовая задача"}).json()


def test_project_task_lifecycle_and_event_history(monkeypatch, tmp_path):
    task = create_task_for_test(monkeypatch, tmp_path)
    updated = client.patch(f"/api/tasks/{task['id']}/status", headers=HEADERS,
                           json={"status": "ready"})
    assert updated.status_code == 200
    updated = client.patch(f"/api/tasks/{task['id']}/status", headers=HEADERS,
                           json={"status": "in_progress"})
    assert updated.status_code == 200
    events = client.get(f"/api/tasks/{task['id']}/events", headers=HEADERS).json()["events"]
    assert [e["event_type"] for e in events] == ["task_created", "status_changed", "status_changed"]
    assert events[1]["actor_type"] == "service"
    assert events[1]["source"] == "api"


def test_routes_require_authentication(monkeypatch, tmp_path):
    configure_test_store(monkeypatch, tmp_path)
    assert client.get("/api/projects").status_code == 401
    assert client.get("/api/tasks/unknown/events").status_code == 401


def test_unknown_project_and_task_return_404(monkeypatch, tmp_path):
    configure_test_store(monkeypatch, tmp_path)
    assert client.post("/api/projects/missing/tasks", headers=HEADERS,
                       json={"title": "x"}).status_code == 404
    assert client.get("/api/tasks/missing/events", headers=HEADERS).status_code == 404


def test_invalid_status_value_is_rejected(monkeypatch, tmp_path):
    task = create_task_for_test(monkeypatch, tmp_path)
    response = client.patch(f"/api/tasks/{task['id']}/status", headers=HEADERS,
                            json={"status": "not-a-status"})
    assert response.status_code == 422


def test_illegal_transition_returns_409_and_preserves_state(monkeypatch, tmp_path):
    task = create_task_for_test(monkeypatch, tmp_path)
    response = client.patch(f"/api/tasks/{task['id']}/status", headers=HEADERS,
                            json={"status": "done"})
    assert response.status_code == 409
    current = client.get(f"/api/projects/{task['project_id']}/tasks", headers=HEADERS).json()["tasks"][0]
    assert current["status"] == "backlog"


def test_terminal_states_cannot_be_reopened(monkeypatch, tmp_path):
    task = create_task_for_test(monkeypatch, tmp_path)
    for status in ("ready", "in_progress", "review", "done"):
        response = client.patch(f"/api/tasks/{task['id']}/status", headers=HEADERS,
                                json={"status": status})
        assert response.status_code == 200
    response = client.patch(f"/api/tasks/{task['id']}/status", headers=HEADERS,
                            json={"status": "in_progress"})
    assert response.status_code == 409


def test_repeating_same_status_is_idempotent(monkeypatch, tmp_path):
    task = create_task_for_test(monkeypatch, tmp_path)
    for _ in range(2):
        response = client.patch(f"/api/tasks/{task['id']}/status", headers=HEADERS,
                                json={"status": "ready"})
        assert response.status_code == 200
    events = client.get(f"/api/tasks/{task['id']}/events", headers=HEADERS).json()["events"]
    assert len(events) == 2


def test_invalid_transition_does_not_add_event(monkeypatch, tmp_path):
    task = create_task_for_test(monkeypatch, tmp_path)
    client.patch(f"/api/tasks/{task['id']}/status", headers=HEADERS, json={"status": "done"})
    events = client.get(f"/api/tasks/{task['id']}/events", headers=HEADERS).json()["events"]
    assert len(events) == 1
