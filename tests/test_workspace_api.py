from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
HEADERS = {"Authorization": "Bearer workspace-test-token"}


def configure_test_store(monkeypatch, tmp_path):
    monkeypatch.setenv("KHETRA_API_TOKEN", "workspace-test-token")
    monkeypatch.setenv("KHETRA_DB_PATH", str(tmp_path / "workspace.sqlite3"))


def test_project_and_task_lifecycle_persists(monkeypatch, tmp_path):
    configure_test_store(monkeypatch, tmp_path)

    created_project = client.post(
        "/api/projects",
        headers=HEADERS,
        json={"name": "Открыватели", "description": "Отдельный проект"},
    )
    assert created_project.status_code == 200
    project = created_project.json()
    assert project["status"] == "active"

    created_task = client.post(
        f"/api/projects/{project['id']}/tasks",
        headers=HEADERS,
        json={"title": "Подготовить план", "priority": "high"},
    )
    assert created_task.status_code == 200
    task = created_task.json()
    assert task["status"] == "backlog"
    assert task["priority"] == "high"

    updated = client.patch(
        f"/api/tasks/{task['id']}/status",
        headers=HEADERS,
        json={"status": "in_progress"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "in_progress"

    listed_projects = client.get("/api/projects", headers=HEADERS)
    assert listed_projects.status_code == 200
    assert listed_projects.json()["projects"][0]["id"] == project["id"]

    listed_tasks = client.get(f"/api/projects/{project['id']}/tasks", headers=HEADERS)
    assert listed_tasks.status_code == 200
    assert listed_tasks.json()["tasks"][0]["status"] == "in_progress"

    history = client.get(f"/api/tasks/{task['id']}/events", headers=HEADERS)
    assert history.status_code == 200
    events = history.json()["events"]
    assert [event["event_type"] for event in events] == ["task_created", "status_changed"]
    assert events[1]["from_status"] == "backlog"
    assert events[1]["to_status"] == "in_progress"


def test_project_and_task_routes_require_authentication(monkeypatch, tmp_path):
    configure_test_store(monkeypatch, tmp_path)

    response = client.get("/api/projects")

    assert response.status_code == 401


def test_create_task_returns_404_for_unknown_project(monkeypatch, tmp_path):
    configure_test_store(monkeypatch, tmp_path)

    response = client.post(
        "/api/projects/missing-project/tasks",
        headers=HEADERS,
        json={"title": "Невозможная задача"},
    )

    assert response.status_code == 404


def test_invalid_task_status_is_rejected(monkeypatch, tmp_path):
    configure_test_store(monkeypatch, tmp_path)
    project = client.post("/api/projects", headers=HEADERS, json={"name": "Тест"}).json()
    task = client.post(
        f"/api/projects/{project['id']}/tasks",
        headers=HEADERS,
        json={"title": "Проверка"},
    ).json()

    response = client.patch(
        f"/api/tasks/{task['id']}/status",
        headers=HEADERS,
        json={"status": "unknown"},
    )

    assert response.status_code == 422


def test_task_event_history_requires_authentication(monkeypatch, tmp_path):
    configure_test_store(monkeypatch, tmp_path)

    response = client.get("/api/tasks/unknown/events")

    assert response.status_code == 401


def test_task_event_history_returns_404_for_unknown_task(monkeypatch, tmp_path):
    configure_test_store(monkeypatch, tmp_path)

    response = client.get("/api/tasks/unknown/events", headers=HEADERS)

    assert response.status_code == 404


def test_repeating_same_status_does_not_create_duplicate_event(monkeypatch, tmp_path):
    configure_test_store(monkeypatch, tmp_path)
    project = client.post("/api/projects", headers=HEADERS, json={"name": "Тест"}).json()
    task = client.post(
        f"/api/projects/{project['id']}/tasks",
        headers=HEADERS,
        json={"title": "Без дублей"},
    ).json()

    for _ in range(2):
        response = client.patch(
            f"/api/tasks/{task['id']}/status",
            headers=HEADERS,
            json={"status": "ready"},
        )
        assert response.status_code == 200

    events = client.get(f"/api/tasks/{task['id']}/events", headers=HEADERS).json()["events"]
    assert len(events) == 2
    assert events[-1]["from_status"] == "backlog"
    assert events[-1]["to_status"] == "ready"
