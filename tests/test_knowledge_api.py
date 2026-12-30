from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
HEADERS = {"Authorization": "Bearer knowledge-test-token"}


def setup(monkeypatch, tmp_path):
    monkeypatch.setenv("KHETRA_API_TOKEN", "knowledge-test-token")
    monkeypatch.setenv("KHETRA_DB_PATH", str(tmp_path / "knowledge.sqlite3"))
    project = client.post("/api/projects", headers=HEADERS, json={"name": "Knowledge project"}).json()
    return project


def test_knowledge_create_list_search_and_get(monkeypatch, tmp_path):
    project = setup(monkeypatch, tmp_path)
    created = client.post("/api/knowledge", headers=HEADERS, json={
        "title": "Architecture decision", "content": {"decision": "single modular monolith"},
        "record_type": "decision", "project_id": project["id"], "room_id": "architecture",
        "source_kind": "owner_input", "source_ref": "chat:design-review", "confidence": "high"
    })
    assert created.status_code == 200
    record = created.json()
    assert record["version"] == 1
    assert record["source_ref"] == "chat:design-review"
    assert client.get(f"/api/knowledge/{record['id']}", headers=HEADERS).json()["content"]["decision"] == "single modular monolith"
    assert len(client.get("/api/knowledge", headers=HEADERS, params={"project_id": project["id"]}).json()["records"]) == 1
    assert len(client.get("/api/knowledge/search", headers=HEADERS, params={"q": "modular"}).json()["records"]) == 1


def test_knowledge_versions_are_append_only(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    first = client.post("/api/knowledge", headers=HEADERS, json={
        "title": "Fact", "content": {"value": "old"}, "record_type": "fact"
    }).json()
    second = client.post(f"/api/knowledge/{first['id']}/versions", headers=HEADERS, json={
        "title": "Fact revised", "content": {"value": "new"}, "source_kind": "correction"
    })
    assert second.status_code == 200
    assert second.json()["version"] == 2
    assert second.json()["supersedes_id"] == first["id"]
    assert client.get(f"/api/knowledge/{first['id']}", headers=HEADERS).json()["content"]["value"] == "old"


def test_knowledge_validation_auth_and_project_scope(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    assert client.get("/api/knowledge").status_code == 401
    invalid_room = client.post("/api/knowledge", headers=HEADERS, json={
        "title": "Bad room", "content": {}, "record_type": "fact", "room_id": "unknown"
    })
    assert invalid_room.status_code == 422
    missing_project = client.post("/api/knowledge", headers=HEADERS, json={
        "title": "Missing project", "content": {}, "record_type": "fact", "project_id": "missing"
    })
    assert missing_project.status_code == 404


def test_knowledge_payload_limit(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    response = client.post("/api/knowledge", headers=HEADERS, json={
        "title": "Too large", "content": {"text": "x" * 13000}, "record_type": "observation"
    })
    assert response.status_code == 422
