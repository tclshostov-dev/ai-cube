import httpx
import pytest

from app.adapters.video.runway_adapter import (
    API_VERSION,
    RunwayAdapter,
    RunwayAPIError,
    RunwayNotConfiguredError,
)


@pytest.mark.asyncio
async def test_create_video_sends_expected_headers_and_payload():
    seen = {}

    async def handler(request):
        seen["headers"] = request.headers
        seen["json"] = __import__("json").loads(request.content)
        return httpx.Response(200, json={"id": "task-123"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = RunwayAdapter(api_key="test-secret", http_client=client)
    result = await adapter.create_text_to_video("A cinematic scene", "seedance2_5", duration=5)
    await client.aclose()

    assert result == {"id": "task-123"}
    assert seen["headers"]["Authorization"] == "Bearer test-secret"
    assert seen["headers"]["X-Runway-Version"] == API_VERSION
    assert seen["json"] == {
        "promptText": "A cinematic scene",
        "model": "seedance2_5",
        "duration": 5,
        "ratio": "1280:720",
    }


@pytest.mark.asyncio
async def test_get_task_uses_task_endpoint():
    async def handler(request):
        assert request.method == "GET"
        assert request.url.path.endswith("/tasks/task-123")
        return httpx.Response(200, json={"id": "task-123", "status": "SUCCEEDED"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = RunwayAdapter(api_key="test-secret", http_client=client)
    result = await adapter.get_task("task-123")
    await client.aclose()
    assert result["status"] == "SUCCEEDED"


@pytest.mark.asyncio
async def test_missing_secret_fails_before_network_call():
    adapter = RunwayAdapter(api_key="")
    with pytest.raises(RunwayNotConfiguredError):
        await adapter.get_task("task-123")


@pytest.mark.asyncio
async def test_http_errors_do_not_expose_secret():
    async def handler(request):
        return httpx.Response(401, text="unauthorized")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = RunwayAdapter(api_key="never-print-this", http_client=client)
    with pytest.raises(RunwayAPIError) as error:
        await adapter.get_task("task-123")
    await client.aclose()
    assert "never-print-this" not in str(error.value)


@pytest.mark.asyncio
async def test_invalid_input_is_rejected_without_request():
    adapter = RunwayAdapter(api_key="test-secret")
    with pytest.raises(ValueError):
        await adapter.create_text_to_video("", "seedance2_5")
    with pytest.raises(ValueError):
        await adapter.get_task("../secret")



@pytest.mark.asyncio
async def test_runway_rejects_bool_duration_and_invalid_ratio():
    adapter = RunwayAdapter(api_key="test-secret")
    with pytest.raises(ValueError):
        await adapter.create_text_to_video("scene", "gen4_turbo", duration=True)
    with pytest.raises(ValueError):
        await adapter.create_text_to_video("scene", "gen4_turbo", ratio="../etc")


def test_runway_timeout_is_bounded_and_validated():
    with pytest.raises(ValueError):
        RunwayAdapter(api_key="x", timeout_seconds=0)
    with pytest.raises(ValueError):
        RunwayAdapter(api_key="x", timeout_seconds=999)



@pytest.mark.asyncio
async def test_runway_stream_limit_stops_after_oversized_chunk():
    yielded = []

    class ChunkStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yielded.append("oversized")
            yield b"x" * 2_000_001
            yielded.append("must-not-be-read")
            yield b"x"

    async def handler(request):
        return httpx.Response(200, stream=ChunkStream())

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = RunwayAdapter(api_key="test-secret", http_client=client)
        with pytest.raises(RunwayAPIError, match="size limit"):
            await adapter.get_task("task-123")
    assert yielded == ["oversized"]



@pytest.mark.asyncio
async def test_runway_declared_oversize_rejected_before_stream(monkeypatch):
    monkeypatch.setattr("app.adapters.video.runway_adapter.MAX_JSON_BYTES", 10)
    class NeverRead(httpx.AsyncByteStream):
        async def __aiter__(self):
            pytest.fail("body must not be read when Content-Length exceeds limit")
            yield b""

    async def handler(request):
        return httpx.Response(200, headers={"Content-Length": "11"}, stream=NeverRead())

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = RunwayAdapter(api_key="test-secret", http_client=client)
        with pytest.raises(RunwayAPIError, match="size limit"):
            await adapter.get_task("task-123")


@pytest.mark.asyncio
async def test_runway_exact_limit_json_is_accepted(monkeypatch):
    import json
    body = json.dumps({"id": "task-123"}).encode()
    monkeypatch.setattr("app.adapters.video.runway_adapter.MAX_JSON_BYTES", len(body))
    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, content=body)
    )) as client:
        adapter = RunwayAdapter(api_key="test-secret", http_client=client)
        assert await adapter.get_task("task-123") == {"id": "task-123"}
