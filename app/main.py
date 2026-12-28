"""HTTP entry point for the KHETRA modular monolith."""
import secrets

import httpx
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from app.config import Settings

app = FastAPI(
    title="KHETRA API",
    version="0.2.0",
)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "KHETRA",
    }


@app.post("/api/chat")
async def chat(
    request: ChatRequest,
    authorization: str | None = Header(default=None),
):
    settings = Settings.from_env()

    # Optional shared-secret protection for private deployments.
    # When configured, callers must send Authorization: Bearer <token>.
    if settings.internal_api_token:
        expected = f"Bearer {settings.internal_api_token}"
        if not authorization or not secrets.compare_digest(authorization, expected):
            raise HTTPException(status_code=401, detail="Unauthorized")

    if not settings.proxyapi_key:
        raise HTTPException(
            status_code=503,
            detail="ProxyAPI key is not configured",
        )

    if len(request.message) > settings.max_message_chars:
        raise HTTPException(
            status_code=413,
            detail="Message exceeds configured size limit",
        )

    try:
        async with httpx.AsyncClient(
            timeout=settings.proxyapi_timeout_seconds
        ) as client:
            response = await client.post(
                "https://api.proxyapi.ru/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.proxyapi_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.proxyapi_model,
                    "messages": [
                        {
                            "role": "user",
                            "content": request.message,
                        }
                    ],
                },
            )

        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        if not isinstance(content, str):
            raise ValueError("AI response content is not text")
        return {"reply": content}

    except httpx.HTTPStatusError:
        raise HTTPException(
            status_code=502,
            detail="ProxyAPI returned an error",
        )
    except (httpx.RequestError, KeyError, IndexError, ValueError):
        raise HTTPException(
            status_code=502,
            detail="Could not get a valid response from AI",
        )
