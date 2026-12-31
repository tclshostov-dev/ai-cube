import json

import httpx
import pytest
from app.adapters.video.proxyapi_adapter import ProxyVideoAdapter, ProxyVideoError


@pytest.mark.asyncio
async def test_submission_disabled():
    def handler(request):
        pytest.fail("Unexpected network request")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = ProxyVideoAdapter("fake", client)
        with pytest.raises(ProxyVideoError, match="disabled"):
            await adapter.create_text_to_video("test", "bytedance/seedance-2.6")


@pytest.mark.asyncio
async def test_documented_video_flow_and_content():
    def handler(request):
        assert request.headers["Authorization"] == "Bearer fake"
        assert request.url.host == "api.proxyapi.ru"
        if request.method == "POST":
            assert request.url.path == "/v1/videos"
            body = json.loads(request.content)
            assert body == {
                "model": "bytedance/seedance-2.6",
                "prompt": "test",
                "resolution": "720p",
                "duration": 5,
            }
            return httpx.Response(200, json={"id": "job-123", "status": "pending"})
        if request.url.path == "/v1/videos/models":
            return httpx.Response(200, json={"data": []})
        if request.url.path == "/v1/videos/job-123":
            return httpx.Response(200, json={"id": "job-123", "status": "completed"})
        assert request.url.path == "/v1/videos/job-123/content"
        return httpx.Response(200, content=b"fake-mp4")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = ProxyVideoAdapter("fake", client, allow_submission=True)
        assert await adapter.list_models() == {"data": []}
        job = await adapter.create_text_to_video(
            "test", "bytedance/seedance-2.6", duration=5
        )
        assert (await adapter.get_task(job["id"]))["status"] == "completed"
        assert await adapter.get_content(job["id"]) == b"fake-mp4"


@pytest.mark.asyncio
async def test_error_redaction():
    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(401, text="fake-secret")
    )) as client:
        adapter = ProxyVideoAdapter("fake-secret", client)
        with pytest.raises(ProxyVideoError, match="HTTP 401") as exc:
            await adapter.list_models()
        assert "fake-secret" not in str(exc.value)


@pytest.mark.asyncio
async def test_invalid_task_id_rejected():
    adapter = ProxyVideoAdapter("fake")
    with pytest.raises(ValueError):
        await adapter.get_task("../other")



@pytest.mark.asyncio
async def test_video_catalog_accepts_top_level_array():
    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json=[{"id": "vendor/model-a"}])
    )) as client:
        adapter = ProxyVideoAdapter("fake", client)
        assert await adapter.list_models() == [{"id": "vendor/model-a"}]


@pytest.mark.asyncio
async def test_video_catalog_rejects_scalar_json():
    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json="unexpected")
    )) as client:
        adapter = ProxyVideoAdapter("fake", client)
        with pytest.raises(ProxyVideoError, match="Unexpected API response"):
            await adapter.list_models()



@pytest.mark.asyncio
async def test_proxyapi_rejects_bool_duration_and_invalid_model():
    adapter = ProxyVideoAdapter("fake", allow_submission=True)
    with pytest.raises(ValueError):
        await adapter.create_text_to_video("scene", "vendor/model", duration=True)
    with pytest.raises(ValueError):
        await adapter.create_text_to_video("scene", "../model")
    with pytest.raises(ValueError):
        await adapter.create_text_to_video("scene", "vendor/..")


@pytest.mark.asyncio
async def test_proxyapi_rejects_oversized_content():
    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, content=b"x" * (50_000_001))
    )) as client:
        adapter = ProxyVideoAdapter("fake", client)
        with pytest.raises(ProxyVideoError, match="size limit"):
            await adapter.get_content("job-123")



@pytest.mark.asyncio
async def test_proxyapi_stream_limit_stops_after_first_oversized_chunk(monkeypatch):
    monkeypatch.setattr("app.adapters.video.proxyapi_adapter.MAX_VIDEO_BYTES", 1_500_000)
    yielded = []

    class ChunkStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yielded.append("first")
            yield b"x" * 2_000_000
            yielded.append("second")
            yield b"x" * 100

    async def handler(request):
        return httpx.Response(200, stream=ChunkStream())

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = ProxyVideoAdapter("fake", client)
        with pytest.raises(ProxyVideoError, match="size limit"):
            await adapter.get_content("job-123")
    assert yielded == ["first"]



@pytest.mark.asyncio
async def test_proxyapi_declared_oversize_rejected_before_stream(monkeypatch):
    monkeypatch.setattr("app.adapters.video.proxyapi_adapter.MAX_VIDEO_BYTES", 10)
    class NeverRead(httpx.AsyncByteStream):
        async def __aiter__(self):
            pytest.fail("body must not be read when Content-Length exceeds limit")
            yield b""

    async def handler(request):
        return httpx.Response(200, headers={"Content-Length": "11"}, stream=NeverRead())

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = ProxyVideoAdapter("fake", client)
        with pytest.raises(ProxyVideoError, match="size limit"):
            await adapter.get_content("job-123")


@pytest.mark.asyncio
async def test_proxyapi_exact_limit_body_is_accepted(monkeypatch):
    monkeypatch.setattr("app.adapters.video.proxyapi_adapter.MAX_VIDEO_BYTES", 4)
    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, content=b"1234")
    )) as client:
        adapter = ProxyVideoAdapter("fake", client)
        assert await adapter.get_content("job-123") == b"1234"


@pytest.mark.asyncio
@pytest.mark.parametrize(("raw", "expected"), [
    ("pending", "submitted"),
    ("in_progress", "running"),
    ("completed", "completed"),
    ("failed", "failed"),
])
async def test_documented_provider_status_mapping(raw, expected):
    async def handler(request):
        return httpx.Response(200, json={"id": "job-123", "status": raw})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await ProxyVideoAdapter("fake", client).get_task("job-123")
    assert result["status"] == expected


@pytest.mark.asyncio
async def test_unknown_provider_status_rejected():
    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={"id": "job-123", "status": "queued-ish"})
    )) as client:
        with pytest.raises(ProxyVideoError, match="Unknown provider task status"):
            await ProxyVideoAdapter("fake", client).get_task("job-123")
