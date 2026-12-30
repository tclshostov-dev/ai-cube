from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
HEADERS = {"Authorization": "Bearer workspace-test-token"}
ROOMS = ("architecture", "laboratory", "development", "analytics", "economics", "library", "control", "operations")


def make_task(monkeypatch, tmp_path):
    monkeypatch.setenv("KHETRA_API_TOKEN", "workspace-test-token")
    monkeypatch.setenv("KHETRA_DB_PATH", str(tmp_path / "handoff.sqlite3"))
    project = client.post("/api/projects", headers=HEADERS, json={"name": "Handoff"}).json()
    return client.post(f"/api/projects/{project['id']}/tasks", headers=HEADERS,
                       json={"title": "Context transfer"}).json()


def test_handoff_roundtrip_and_no_task_execution(monkeypatch, tmp_path):
    task = make_task(monkeypatch, tmp_path)
    body = {"source_room": "architecture", "destination_room": "development",
            "schema_version": 1, "payload": {"goal": "Build API", "risks": ["no auto execution"]}}
    created = client.post(f"/api/tasks/{task['id']}/handoffs", headers=HEADERS, json=body)
    assert created.status_code == 200
    handoff = created.json()
    assert handoff["status"] == "pending"
    accepted = client.patch(f"/api/handoffs/{handoff['id']}/status", headers=HEADERS,
                            json={"status": "accepted"})
    assert accepted.status_code == 200
    assert accepted.json()["payload"] == body["payload"]
    listed = client.get(f"/api/tasks/{task['id']}/handoffs", headers=HEADERS).json()["handoffs"]
    assert len(listed) == 1
    current_task = client.get(f"/api/projects/{task['project_id']}/tasks", headers=HEADERS).json()["tasks"][0]
    assert current_task["status"] == "backlog"
    assert current_task["assigned_room"] is None


def test_handoff_requires_auth_and_missing_resources_404(monkeypatch, tmp_path):
    task = make_task(monkeypatch, tmp_path)
    assert client.get(f"/api/tasks/{task['id']}/handoffs").status_code == 401
    assert client.post("/api/tasks/missing/handoffs", headers=HEADERS,
                       json={"source_room": "architecture", "destination_room": "control",
                             "payload": {}}).status_code == 404
    assert client.get("/api/tasks/missing/handoffs", headers=HEADERS).status_code == 404
    assert client.patch("/api/handoffs/missing/status", headers=HEADERS,
                        json={"status": "accepted"}).status_code == 404


def test_all_room_ids_and_invalid_pairs(monkeypatch, tmp_path):
    task = make_task(monkeypatch, tmp_path)
    for room in ROOMS:
        other = "control" if room != "control" else "architecture"
        response = client.post(f"/api/tasks/{task['id']}/handoffs", headers=HEADERS,
                               json={"source_room": room, "destination_room": other, "payload": {}})
        assert response.status_code == 200
    assert client.post(f"/api/tasks/{task['id']}/handoffs", headers=HEADERS,
                       json={"source_room": "unknown", "destination_room": "control"}).status_code == 422
    assert client.post(f"/api/tasks/{task['id']}/handoffs", headers=HEADERS,
                       json={"source_room": "control", "destination_room": "control"}).status_code == 422
    assert client.post(f"/api/tasks/{task['id']}/handoffs", headers=HEADERS,
                       json={"source_room": "control", "destination_room": "library", "schema_version": 2}).status_code == 422


def test_payload_limit_and_terminal_state(monkeypatch, tmp_path):
    task = make_task(monkeypatch, tmp_path)
    too_large = {"data": "x" * 16000}
    response = client.post(f"/api/tasks/{task['id']}/handoffs", headers=HEADERS,
                           json={"source_room": "architecture", "destination_room": "control",
                                 "payload": too_large})
    assert response.status_code == 422
    created = client.post(f"/api/tasks/{task['id']}/handoffs", headers=HEADERS,
                          json={"source_room": "architecture", "destination_room": "control",
                                "payload": {"ok": True}}).json()
    first = client.patch(f"/api/handoffs/{created['id']}/status", headers=HEADERS,
                         json={"status": "rejected"})
    assert first.status_code == 200
    repeated = client.patch(f"/api/handoffs/{created['id']}/status", headers=HEADERS,
                            json={"status": "rejected"})
    assert repeated.status_code == 200
    reopened = client.patch(f"/api/handoffs/{created['id']}/status", headers=HEADERS,
                            json={"status": "accepted"})
    assert reopened.status_code == 409
