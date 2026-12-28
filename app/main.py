"""HTTP entry point for the KHETRA modular monolith."""
import secrets

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from app.config import Settings
from app.model_gateway import GatewayError, GatewayRequest, ModelGateway, ProxyAPIProvider

app = FastAPI(
    title="KHETRA API",
    version="0.3.0",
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

    gateway = ModelGateway(ProxyAPIProvider(settings.proxyapi_key))
    try:
        result = await gateway.complete(
            GatewayRequest(
                message=request.message,
                model=settings.proxyapi_model,
                timeout_seconds=settings.proxyapi_timeout_seconds,
            )
        )
        return {"reply": result.text}
    except GatewayError as exc:
        raise HTTPException(
            status_code=502,
            detail="Could not get a valid response from AI",
        ) from exc
