
import os

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(
    title="KHETRA API",
    version="0.1.0",
)


class ChatRequest(BaseModel):
    message: str


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "KHETRA",
    }


@app.post("/api/chat")
async def chat(request: ChatRequest):
    api_key = os.getenv("PROXYAPI_KEY")

    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="ProxyAPI key is not configured",
        )

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                "https://api.proxyapi.ru/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": os.getenv(
                        "PROXYAPI_MODEL",
                        "openai/gpt-5.4-mini",
                    ),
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

        return {
            "reply": data["choices"][0]["message"]["content"]
        }

    except httpx.HTTPStatusError:
        raise HTTPException(
            status_code=502,
            detail="ProxyAPI returned an error",
        )
    except (httpx.RequestError, KeyError, IndexError):
        raise HTTPException(
            status_code=502,
            detail="Could not get a valid response from AI",
        )
