from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "KHETRA",
    }


def test_chat_requires_proxyapi_key(monkeypatch):
    monkeypatch.delenv("PROXYAPI_KEY", raising=False)

    response = client.post("/api/chat", json={"message": "Hello"})

    assert response.status_code == 503
    assert response.json()["detail"] == "ProxyAPI key is not configured"
