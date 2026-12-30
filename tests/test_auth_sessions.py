from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_owner_session_lifecycle(monkeypatch, tmp_path):
    monkeypatch.setenv("KHETRA_DB_PATH", str(tmp_path / "sessions.sqlite3"))
    monkeypatch.setenv("KHETRA_OWNER_BOOTSTRAP_TOKEN", "one-time-bootstrap-secret")
    monkeypatch.delenv("KHETRA_API_TOKEN", raising=False)

    bad = client.post("/api/auth/session", json={"bootstrap_token": "wrong"})
    assert bad.status_code == 401
    created = client.post("/api/auth/session", json={"bootstrap_token": "one-time-bootstrap-secret"})
    assert created.status_code == 200
    token = created.json()["access_token"]
    assert len(token) >= 40

    headers = {"Authorization": f"Bearer {token}"}
    identity = client.get("/api/auth/me", headers=headers)
    assert identity.status_code == 200
    assert identity.json()["user_id"] == "owner"
    assert client.get("/api/rooms", headers=headers).status_code == 200

    revoked = client.delete("/api/auth/session", headers=headers)
    assert revoked.status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    assert client.delete("/api/auth/session", headers=headers).status_code == 401


def test_bootstrap_disabled_fails_closed(monkeypatch, tmp_path):
    monkeypatch.setenv("KHETRA_DB_PATH", str(tmp_path / "disabled.sqlite3"))
    monkeypatch.delenv("KHETRA_API_TOKEN", raising=False)
    monkeypatch.delenv("KHETRA_OWNER_BOOTSTRAP_TOKEN", raising=False)
    assert client.post("/api/auth/session", json={"bootstrap_token": "anything"}).status_code == 503
    assert client.get("/api/rooms").status_code == 503
