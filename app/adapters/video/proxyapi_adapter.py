"""ProxyAPI video transport. No network on import; submission disabled by default."""
import os
import re
import httpx

BASE_URL = "https://api.proxyapi.ru/v1"


class ProxyVideoError(RuntimeError):
    pass


class ProxyVideoAdapter:
    def __init__(self, api_key=None, http_client=None, *, allow_submission=False):
        self._key = api_key if api_key is not None else os.getenv("PROXYAPI_KEY")
        self._client = http_client
        self._allow_submission = allow_submission

    async def _request(self, method, path, **kwargs):
        if not self._key:
            raise ProxyVideoError("ProxyAPI key not configured")
        headers = {"Authorization": f"Bearer {self._key}"}
        try:
            if self._client is not None:
                response = await self._client.request(method, BASE_URL + path,
                    headers=headers, timeout=30, follow_redirects=False, **kwargs)
            else:
                async with httpx.AsyncClient(timeout=30, follow_redirects=False) as client:
                    response = await client.request(method, BASE_URL + path,
                        headers=headers, **kwargs)
        except httpx.RequestError:
            raise ProxyVideoError("Transport failure; do not retry submissions automatically") from None
        if not response.is_success:
            raise ProxyVideoError(f"ProxyAPI HTTP {response.status_code}")
        try:
            return response.json()
        except ValueError:
            raise ProxyVideoError("Invalid JSON response") from None

    async def list_models(self):
        return await self._request("GET", "/videos/models")

    async def create_text_to_video(self, prompt, model, duration=5, aspect_ratio="16:9"):
        if not self._allow_submission:
            raise ProxyVideoError("Video submission disabled")
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 4000:
            raise ValueError("Invalid prompt")
        if not isinstance(model, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+", model) or len(model) > 100:
            raise ValueError("Invalid model")
        if type(duration) is not int or not 1 <= duration <= 30:
            raise ValueError("Invalid duration")
        if aspect_ratio not in {"16:9", "9:16", "1:1"}:
            raise ValueError("Invalid aspect ratio")
        result = await self._request("POST", "/videos", json={
            "prompt": prompt, "model": model, "duration": duration,
            "aspect_ratio": aspect_ratio,
        })
        if not isinstance(result, dict) or not isinstance(result.get("id"), str) or not result["id"]:
            raise ProxyVideoError("Missing job ID; reconcile before retrying")
        return result

    async def get_task(self, task_id):
        if not isinstance(task_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", task_id):
            raise ValueError("Invalid task ID")
        return await self._request("GET", f"/videos/{task_id}")
