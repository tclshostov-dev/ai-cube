"""Minimal async adapter for Runway Dev."""
import os
import re
from typing import Any

import httpx

API_BASE_URL = "https://api.dev.runwayml.com/v1"
API_VERSION = "2024-11-06"
TASK_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,128}")


class RunwayNotConfiguredError(RuntimeError):
    """Raised when the Runway API secret is not configured."""


class RunwayAPIError(RuntimeError):
    """Raised when Runway returns an unsuccessful response."""


class RunwayAdapter:
    def __init__(self, api_key: str | None = None,
                 http_client: httpx.AsyncClient | None = None,
                 timeout_seconds: float = 30.0) -> None:
        if not isinstance(timeout_seconds, (int, float)) or isinstance(timeout_seconds, bool) or not 0 < timeout_seconds <= 120:
            raise ValueError("timeout_seconds must be greater than 0 and at most 120")
        self._api_key = api_key if api_key is not None else os.getenv("RUNWAYML_API_SECRET")
        self._client = http_client
        self._timeout = float(timeout_seconds)

    def _headers(self) -> dict[str, str]:
        if not self._api_key:
            raise RunwayNotConfiguredError("Runway API secret is not configured")
        return {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json",
                "X-Runway-Version": API_VERSION}

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        headers = self._headers()
        try:
            if self._client is not None:
                response = await self._client.request(
                    method, f"{API_BASE_URL}{path}", headers=headers,
                    timeout=self._timeout, follow_redirects=False, **kwargs
                )
            else:
                async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=False) as client:
                    response = await client.request(method, f"{API_BASE_URL}{path}",
                                                    headers=headers, **kwargs)
        except httpx.RequestError:
            raise RunwayAPIError("Runway transport failure") from None
        if not response.is_success:
            raise RunwayAPIError(f"Runway API returned HTTP {response.status_code}")
        if len(response.content) > 2_000_000:
            raise RunwayAPIError("Runway API response exceeds size limit")
        try:
            payload = response.json()
        except ValueError:
            raise RunwayAPIError("Runway API returned invalid JSON") from None
        if not isinstance(payload, dict):
            raise RunwayAPIError("Runway API returned an unexpected response")
        return payload

    async def create_text_to_video(self, prompt_text: str, model: str,
                                   duration: int = 5, ratio: str = "1280:720") -> dict[str, Any]:
        if not isinstance(prompt_text, str) or not prompt_text.strip() or len(prompt_text) > 4000:
            raise ValueError("prompt_text must contain 1-4000 non-whitespace characters")
        if not isinstance(model, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", model):
            raise ValueError("invalid model identifier")
        if type(duration) is not int or not 1 <= duration <= 30:
            raise ValueError("duration must be an integer between 1 and 30 seconds")
        if ratio not in {"1280:720", "720:1280", "960:960"}:
            raise ValueError("unsupported aspect ratio")
        return await self._request("POST", "/text_to_video",
            json={"promptText": prompt_text.strip(), "model": model, "duration": duration, "ratio": ratio})

    async def get_task(self, task_id: str) -> dict[str, Any]:
        if not isinstance(task_id, str) or not TASK_ID_PATTERN.fullmatch(task_id):
            raise ValueError("Invalid Runway task ID")
        return await self._request("GET", f"/tasks/{task_id}")
