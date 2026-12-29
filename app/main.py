"""HTTP entry point for the KHETRA modular monolith."""
import secrets

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from app.config import Settings
from app.model_gateway import GatewayError, GatewayRequest, ModelGateway, ProxyAPIProvider
from app.rooms import list_rooms, suggest_room

app = FastAPI(title="KHETRA API", version="0.4.0")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)


class DispatchRequest(BaseModel):
    task: str = Field(min_length=1, max_length=4000)


def require_internal_api_token(authorization: str | None) -> Settings:
    """Fail closed when the private API token is missing or does not match."""
    settings = Settings.from_env()
    if not settings.internal_api_token:
        raise HTTPException(
            status_code=503,
            detail="API authentication is not configured",
        )

    expected = f"Bearer {settings.internal_api_token}"
    if not authorization or not secrets.compare_digest(authorization, expected):
        raise HTTPException(status_code=401, detail="Unauthorized")

    return settings


@app.get("/health")
async def health():
    # Minimal liveness endpoint; never expose configuration or secrets here.
    return {"status": "ok", "service": "KHETRA"}


@app.get("/api/rooms")
async def rooms(authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    return {"dispatcher": "KHETRA HQ", "room_count": 8, "rooms": list_rooms()}


@app.post("/api/dispatch")
async def dispatch(
    request: DispatchRequest,
    authorization: str | None = Header(default=None),
):
    require_internal_api_token(authorization)
    return suggest_room(request.task)


@app.post("/api/chat")
async def chat(
    request: ChatRequest,
    authorization: str | None = Header(default=None),
):
    settings = require_internal_api_token(authorization)

    if not settings.proxyapi_key:
        raise HTTPException(status_code=503, detail="ProxyAPI key is not configured")

    if len(request.message) > settings.max_message_chars:
        raise HTTPException(status_code=413, detail="Message exceeds configured size limit")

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
