"""Provider-neutral model gateway with a ProxyAPI adapter.

This module performs no retries and never logs prompts, credentials, or provider bodies.
"""
from dataclasses import dataclass
import time
from typing import Any

import httpx


@dataclass(frozen=True)
class GatewayRequest:
    message: str
    model: str
    timeout_seconds: float


@dataclass(frozen=True)
class GatewayResponse:
    text: str
    provider: str
    model: str
    latency_ms: int
    usage: dict[str, Any] | None = None


class GatewayError(Exception):
    """Normalized upstream failure safe to expose through the application API."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class ProxyAPIProvider:
    """OpenAI-compatible chat-completions adapter for ProxyAPI."""

    BASE_URL = "https://api.proxyapi.ru/v1"

    def __init__(self, api_key: str):
        if not api_key:
            raise ValueError("ProxyAPI API key is required")
        self._api_key = api_key

    async def complete(self, request: GatewayRequest) -> GatewayResponse:
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=request.timeout_seconds) as client:
                response = await client.post(
                    f"{self.BASE_URL}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": request.model,
                        "messages": [{"role": "user", "content": request.message}],
                    },
                )
            response.raise_for_status()
            payload = response.json()
            content = payload["choices"][0]["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise GatewayError("invalid_response", "Provider returned no text content")
            usage = payload.get("usage")
            if not isinstance(usage, dict):
                usage = None
            return GatewayResponse(
                text=content,
                provider="proxyapi",
                model=request.model,
                latency_ms=max(0, round((time.perf_counter() - started) * 1000)),
                usage=usage,
            )
        except GatewayError:
            raise
        except httpx.TimeoutException as exc:
            raise GatewayError("timeout", "Provider request timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise GatewayError("upstream_http_error", "Provider rejected the request") from exc
        except httpx.RequestError as exc:
            raise GatewayError("connection_error", "Could not connect to provider") from exc
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise GatewayError("invalid_response", "Provider returned an invalid response") from exc


class ModelGateway:
    """Internal entry point; provider selection is intentionally not implemented yet."""

    def __init__(self, provider: ProxyAPIProvider):
        self._provider = provider

    async def complete(self, request: GatewayRequest) -> GatewayResponse:
        return await self._provider.complete(request)
