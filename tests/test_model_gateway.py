import httpx
import pytest

from app.model_gateway import GatewayError, GatewayRequest, ModelGateway, ProxyAPIProvider


class MockResponse:
    def raise_for_status(self):
        return None

    def json(self):
        return {
            "choices": [{"message": {"content": "Gateway reply"}}],
            "usage": {"prompt_tokens": 4, "completion_tokens": 2},
        }


@pytest.mark.asyncio
async def test_proxyapi_adapter_normalizes_success(monkeypatch):
    class MockAsyncClient:
        def __init__(self, *args, **kwargs):
            assert kwargs["timeout"] == 7

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def post(self, url, headers, json):
            assert url == "https://api.proxyapi.ru/v1/chat/completions"
            assert headers["Authorization"] == "Bearer mock-key"
            assert json["model"] == "vendor/model"
            return MockResponse()

    monkeypatch.setattr(httpx, "AsyncClient", MockAsyncClient)
    gateway = ModelGateway(ProxyAPIProvider("mock-key"))
    result = await gateway.complete(
        GatewayRequest(message="hello", model="vendor/model", timeout_seconds=7)
    )

    assert result.text == "Gateway reply"
    assert result.provider == "proxyapi"
    assert result.model == "vendor/model"
    assert result.usage == {"prompt_tokens": 4, "completion_tokens": 2}
    assert result.latency_ms >= 0


@pytest.mark.asyncio
async def test_proxyapi_adapter_rejects_invalid_provider_payload(monkeypatch):
    class InvalidResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": []}

    class MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def post(self, *args, **kwargs):
            return InvalidResponse()

    monkeypatch.setattr(httpx, "AsyncClient", MockAsyncClient)
    provider = ProxyAPIProvider("mock-key")

    with pytest.raises(GatewayError) as error:
        await provider.complete(
            GatewayRequest(message="hello", model="vendor/model", timeout_seconds=5)
        )

    assert error.value.code == "invalid_response"


@pytest.mark.asyncio
async def test_proxyapi_adapter_normalizes_timeout(monkeypatch):
    class MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def post(self, *args, **kwargs):
            raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(httpx, "AsyncClient", MockAsyncClient)
    provider = ProxyAPIProvider("mock-key")

    with pytest.raises(GatewayError) as error:
        await provider.complete(
            GatewayRequest(message="hello", model="vendor/model", timeout_seconds=1)
        )

    assert error.value.code == "timeout"
