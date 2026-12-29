"""HTTP entry point for the KHETRA modular monolith."""
import secrets

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from app.config import Settings
from app.model_gateway import GatewayError, GatewayRequest, ModelGateway, ProxyAPIProvider
from app.rooms import list_rooms, suggest_room
from app.workspace_models import ProjectCreate, TaskCreate, TaskStatusUpdate
from app import workspace_store

app = FastAPI(title="KHETRA API", version="0.7.0")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)


class DispatchRequest(BaseModel):
    task: str = Field(min_length=1, max_length=4000)


def require_internal_api_token(authorization: str | None) -> Settings:
    settings = Settings.from_env()
    if not settings.internal_api_token:
        raise HTTPException(status_code=503, detail="API authentication is not configured")
    expected = f"Bearer {settings.internal_api_token}"
    if not authorization or not secrets.compare_digest(authorization, expected):
        raise HTTPException(status_code=401, detail="Unauthorized")
    return settings


@app.get("/health")
async def health():
    return {"status": "ok", "service": "KHETRA"}


@app.get("/api/rooms")
async def rooms(authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    return {"dispatcher": "KHETRA HQ", "room_count": 8, "rooms": list_rooms()}


@app.post("/api/dispatch")
async def dispatch(request: DispatchRequest, authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    return suggest_room(request.task)


@app.post("/api/projects")
def create_project(request: ProjectCreate, authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    return workspace_store.create_project(request.name, request.description)


@app.get("/api/projects")
def projects(authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    return {"projects": workspace_store.list_projects()}


@app.get("/api/projects/{project_id}")
def project(project_id: str, authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    result = workspace_store.get_project(project_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return result


@app.post("/api/projects/{project_id}/tasks")
def create_task(project_id: str, request: TaskCreate, authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    result = workspace_store.create_task(project_id, request.title, request.description, request.priority)
    if result is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return result


@app.get("/api/projects/{project_id}/tasks")
def tasks(project_id: str, authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    if workspace_store.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return {"tasks": workspace_store.list_tasks(project_id)}


@app.patch("/api/tasks/{task_id}/status")
def update_task_status(task_id: str, request: TaskStatusUpdate, authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    try:
        result = workspace_store.update_task_status(task_id, request.status, source="api")
    except workspace_store.InvalidTaskTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except workspace_store.ConcurrentTaskUpdate as exc:
        raise HTTPException(status_code=409, detail="Task changed concurrently; reload and retry") from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return result


@app.get("/api/tasks/{task_id}/events")
def task_events(task_id: str, authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    result = workspace_store.list_task_events(task_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"events": result}


@app.post("/api/chat")
async def chat(request: ChatRequest, authorization: str | None = Header(default=None)):
    settings = require_internal_api_token(authorization)
    if not settings.proxyapi_key:
        raise HTTPException(status_code=503, detail="ProxyAPI key is not configured")
    if len(request.message) > settings.max_message_chars:
        raise HTTPException(status_code=413, detail="Message exceeds configured size limit")
    gateway = ModelGateway(ProxyAPIProvider(settings.proxyapi_key))
    try:
        result = await gateway.complete(
            GatewayRequest(message=request.message, model=settings.proxyapi_model,
                           timeout_seconds=settings.proxyapi_timeout_seconds)
        )
        return {"reply": result.text}
    except GatewayError as exc:
        raise HTTPException(status_code=502, detail="Could not get a valid response from AI") from exc
