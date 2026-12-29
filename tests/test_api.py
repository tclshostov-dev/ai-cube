from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def auth_headers():
    return {"Authorization": "Bearer internal-test-token"}


def test_health_endpoint():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "KHETRA",
    }


def test_private_rooms_endpoint_requires_authentication(monkeypatch):
    monkeypatch.setenv("KHETRA_API_TOKEN", "internal-test-token")

    response = client.get("/api/rooms")

    assert response.status_code == 401


def test_private_rooms_endpoint_accepts_valid_token(monkeypatch):
    monkeypatch.setenv("KHETRA_API_TOKEN", "internal-test-token")

    response = client.get("/api/rooms", headers=auth_headers())

    assert response.status_code == 200
    assert response.json()["room_count"] == 8


def test_chat_fails_closed_when_internal_token_is_not_configured(monkeypatch):
    monkeypatch.delenv("PROXYAPI_KEY", raising=False)
    monkeypatch.delenv("KHETRA_API_TOKEN", raising=False)

    response = client.post("/api/chat", json={"message": "Hello"})

    assert response.status_code == 503
    assert response.json()["detail"] == "API authentication is not configured"


def test_chat_requires_proxyapi_key_after_authentication(monkeypatch):
    monkeypatch.delenv("PROXYAPI_KEY", raising=False)
    monkeypatch.setenv("KHETRA_API_TOKEN", "internal-test-token")

    response = client.post(
        "/api/chat",
        json={"message": "Hello"},
        headers=auth_headers(),
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "ProxyAPI key is not configured"


def test_internal_api_token_is_enforced(monkeypatch):
    monkeypatch.setenv("KHETRA_API_TOKEN", "internal-test-token")
    monkeypatch.setenv("PROXYAPI_KEY", "proxy-test-key")

    response = client.post("/api/chat", json={"message": "Hello"})

    assert response.status_code == 401
    assert response.json()["detail"] == "Unauthorized"


def test_dispatch_requires_internal_api_token(monkeypatch):
    monkeypatch.setenv("KHETRA_API_TOKEN", "internal-test-token")

    response = client.post("/api/dispatch", json={"task": "Проведи анализ"})

    assert response.status_code == 401


def test_dispatch_accepts_valid_internal_api_token(monkeypatch):
    monkeypatch.setenv("KHETRA_API_TOKEN", "internal-test-token")

    response = client.post(
        "/api/dispatch",
        json={"task": "Рассчитай бюджет и себестоимость проекта"},
        headers=auth_headers(),
    )

    assert response.status_code == 200
    assert response.json()["room"]["id"] == "economics"


def test_internal_api_token_allows_authorized_request(monkeypatch):
    import httpx

    class MockResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "Authorized"}}]}

    class MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def post(self, url, headers, json):
            assert headers["Authorization"] == "Bearer proxy-test-key"
            return MockResponse()

    monkeypatch.setenv("KHETRA_API_TOKEN", "internal-test-token")
    monkeypatch.setenv("PROXYAPI_KEY", "proxy-test-key")
    monkeypatch.setattr(httpx, "AsyncClient", MockAsyncClient)

    response = client.post(
        "/api/chat",
        json={"message": "Hello"},
        headers=auth_headers(),
    )

    assert response.status_code == 200
    assert response.json() == {"reply": "Authorized"}


def test_chat_rejects_empty_message():
    response = client.post("/api/chat", json={"message": ""})
    assert response.status_code == 422


def test_chat_rejects_message_over_schema_limit():
    response = client.post("/api/chat", json={"message": "x" * 12001})
    assert response.status_code == 422


def test_chat_returns_mocked_ai_reply(monkeypatch):
    import httpx

    class MockResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": "Hello from mocked AI",
                        }
                    }
                ]
            }

    class MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def post(self, url, headers, json):
            assert url == "https://api.proxyapi.ru/v1/chat/completions"
            assert headers["Authorization"] == "Bearer test-key"
            assert json["model"] == "openai/gpt-5.4-mini"
            assert json["messages"][0]["content"] == "Hello"
            return MockResponse()

    monkeypatch.setenv("PROXYAPI_KEY", "test-key")
    monkeypatch.setenv("PROXYAPI_MODEL", "openai/gpt-5.4-mini")
    monkeypatch.setenv("KHETRA_API_TOKEN", "internal-test-token")
    monkeypatch.setattr(httpx, "AsyncClient", MockAsyncClient)

    response = client.post(
        "/api/chat",
        json={"message": "Hello"},
        headers=auth_headers(),
    )

    assert response.status_code == 200
    assert response.json() == {"reply": "Hello from mocked AI"}
