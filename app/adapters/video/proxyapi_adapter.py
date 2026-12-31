"""ProxyAPI video transport. Importing this module never makes network requests."""
import os
import re

import httpx

BASE_URL = "https://api.proxyapi.ru/v1"
MODEL_PATTERN = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*/[a-zA-Z0-9][a-zA-Z0-9_.-]*")
TASK_ID_PATTERN = re.compile(r"[a-zA-Z0-9_-]{1,128}")
MAX_JSON_BYTES = 2_000_000
MAX_VIDEO_BYTES = 50_000_000


class ProxyVideoError(RuntimeError):
    """Sanitized provider or transport error."""


class ProxyVideoAdapter:
    def __init__(self, api_key=None, http_client=None, *, allow_submission=False):
        self._key = api_key if api_key is not None else os.getenv("PROXYAPI_KEY")
        self._client = http_client
        self._allow_submission = allow_submission

    async def _send(self, method, path, **kwargs):
        if not self._key:
            raise ProxyVideoError("ProxyAPI key not configured")
        headers = {"Authorization": f"Bearer {self._key}"}
        limit = MAX_VIDEO_BYTES if path.endswith("/content") else MAX_JSON_BYTES

        async def read_limited(client):
            async with client.stream(
                method, BASE_URL + path, headers=headers,
                timeout=30, follow_redirects=False, **kwargs
            ) as response:
                if not response.is_success:
                    raise ProxyVideoError(f"ProxyAPI HTTP {response.status_code}")
                declared = response.headers.get("content-length")
                if declared and declared.isdigit() and int(declared) > limit:
                    raise ProxyVideoError("ProxyAPI response exceeds size limit")
                chunks = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > limit:
                        raise ProxyVideoError("ProxyAPI response exceeds size limit")
                    chunks.append(chunk)
                return b"".join(chunks)

        try:
            if self._client is not None:
                return await read_limited(self._client)
            async with httpx.AsyncClient(timeout=30, follow_redirects=False) as client:
                return await read_limited(client)
        except httpx.RequestError:
            raise ProxyVideoError(
                "Transport failure; submission outcome may be unknown; reconcile before retry"
            ) from None

    async def _json(self, method, path, **kwargs):
        response = await self._send(method, path, **kwargs)
        try:
            payload = __import__("json").loads(response)
        except ValueError:
            raise ProxyVideoError("Invalid JSON response") from None
        if not isinstance(payload, (dict, list)):
            raise ProxyVideoError("Unexpected API response")
        return payload

    async def list_models(self):
        return await self._json("GET", "/videos/models")

    async def create_text_to_video(self, prompt, model, duration=None, resolution="720p"):
        if not self._allow_submission:
            raise ProxyVideoError("Video submission disabled")
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 4000:
            raise ValueError("Invalid prompt")
        if not isinstance(model, str) or not MODEL_PATTERN.fullmatch(model):
            raise ValueError("Invalid model identifier")
        if duration is not None and (type(duration) is not int or not 1 <= duration <= 30):
            raise ValueError("Invalid duration")
        if resolution not in {"480p", "720p", "1080p", "2k", "4k"}:
            raise ValueError("Invalid resolution")
        body = {"model": model, "prompt": prompt.strip(), "resolution": resolution}
        if duration is not None:
            body["duration"] = duration
        result = await self._json("POST", "/videos", json=body)
        if not isinstance(result, dict) or not isinstance(result.get("id"), str) or not result["id"]:
            raise ProxyVideoError("Missing job ID; reconcile provider state before retry")
        return result

    async def get_task(self, task_id):
        if not isinstance(task_id, str) or not TASK_ID_PATTERN.fullmatch(task_id):
            raise ValueError("Invalid task ID")
        result = await self._json("GET", f"/videos/{task_id}")
        if not isinstance(result, dict) or result.get("id") != task_id:
            raise ProxyVideoError("Unexpected task status response")
        raw_status = result.get("status")
        mapping = {"pending": "submitted", "in_progress": "running",
                   "completed": "completed", "failed": "failed"}
        if raw_status not in mapping:
            raise ProxyVideoError("Unknown provider task status")
        return {"id": task_id, "status": mapping[raw_status],
                "error_code": "provider_failed" if raw_status == "failed" else None}

    async def get_content(self, task_id):
        if not isinstance(task_id, str) or not TASK_ID_PATTERN.fullmatch(task_id):
            raise ValueError("Invalid task ID")
        response = await self._send("GET", f"/videos/{task_id}/content")
        return response
