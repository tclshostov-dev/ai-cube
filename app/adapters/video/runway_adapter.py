"""Minimal async adapter for Runway Dev.

No requests are made at import time. A caller must explicitly invoke a method.
The API secret is read only from the server environment.
"""
import os
from typing import Any

import httpx


API_BASE_URL = "https://api.dev.runwayml.com/v1"
API_VERSION = "2024-11-06"


class RunwayNotConfiguredError(RuntimeError):
    """Raised when the Runway API secret is not configured."""


class RunwayAPIError(RuntimeError):
    """Raised when Runway returns an unsuccessful response."""


class RunwayAdapter:
    def __init__(
        self,
        api_key: str | None = None,
        http_client: httpx.AsyncClient | None = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._api_key = api_key if api_key is not None else os.getenv("RUNWAYML_API_SECRET")
        self._client = http_client
        self._timeout = timeout_seconds

    def _headers(self) -> dict[str, str]:
        if not self._api_key:
            raise RunwayNotConfiguredError("Runway API secret is not configured")
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "X-Runway-Version": API_VERSION,
        }

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        headers = self._headers()
        if self._client is not None:
            response = await self._client.request(
                method, f"{API_BASE_URL}{path}", headers=headers, timeout=self._timeout, **kwargs
            )
        else:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.request(
                    method, f"{API_BASE_URL}{path}", headers=headers, **kwargs
                )
        if response.is_error:
            # Do not include request headers or secrets in raised errors.
            raise RunwayAPIError(f"Runway API returned HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise RunwayAPIError("Runway API returned invalid JSON") from exc
        if not isinstance(payload, dict):
            raise RunwayAPIError("Runway API returned an unexpected response")
        return payload

    async def create_text_to_video(
        self,
        prompt_text: str,
        model: str,
        duration: int = 5,
        ratio: str = "1280:720",
    ) -> dict[str, Any]:
        if not prompt_text or len(prompt_text) > 4000:
            raise ValueError("prompt_text must contain 1-4000 characters")
        if not model or len(model) > 100:
            raise ValueError("model must contain 1-100 characters")
        if duration < 1 or duration > 30:
            raise ValueError("duration must be between 1 and 30 seconds")
        return await self._request(
            "POST",
            "/text_to_video",
            json={
                "promptText": prompt_text,
                "model": model,
                "duration": duration,
                "ratio": ratio,
            },
        )

    async def get_task(self, task_id: str) -> dict[str, Any]:
        if not task_id or len(task_id) > 128 or "/" in task_id:
            raise ValueError("Invalid Runway task ID")
        return await self._request("GET", f"/tasks/{task_id}")
