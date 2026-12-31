"""HTTP entry point for the KHETRA modular monolith."""
import os
import secrets

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from app.config import Settings
from app.model_gateway import GatewayError, GatewayRequest, ModelGateway, ProxyAPIProvider
from app.rooms import list_rooms, suggest_room, ROOMS
from app.workspace_models import (ProjectCreate, TaskCreate, TaskStatusUpdate, HandoffCreate,
                                  HandoffStatusUpdate, SessionCreate, KnowledgeCreate, KnowledgeVersionCreate)
from app import workspace_store, handoff_store, auth_store, knowledge_store, video_jobs_store, video_execution_store
from app.video_models import VideoJobCreate
from app.adapters.video.proxyapi_adapter import ProxyVideoAdapter, ProxyVideoError
from app.video_capabilities import ProviderCatalogSnapshot
from app.video_polling import sync_video_job

app = FastAPI(title="KHETRA API", version="0.9.0")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)


class DispatchRequest(BaseModel):
    task: str = Field(min_length=1, max_length=4000)


def _bearer_token(authorization):
    if not authorization or not authorization.startswith("Bearer "):
        return None
    return authorization[7:].strip()


def require_internal_api_token(authorization: str | None) -> Settings:
    settings = Settings.from_env()
    token = _bearer_token(authorization)
    if token and settings.internal_api_token and secrets.compare_digest(token, settings.internal_api_token):
        return settings
    if token and auth_store.get_session(token):
        return settings
    if not settings.internal_api_token and not os.getenv("KHETRA_OWNER_BOOTSTRAP_TOKEN"):
        raise HTTPException(status_code=503, detail="API authentication is not configured")
    raise HTTPException(status_code=401, detail="Unauthorized")


@app.get("/health")
async def health():
    return {"status": "ok", "service": "KHETRA"}


@app.post("/api/auth/session")
def create_session(request: SessionCreate):
    expected = os.getenv("KHETRA_OWNER_BOOTSTRAP_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="Owner session bootstrap is not configured")
    session = auth_store.create_owner_session(request.bootstrap_token, expected)
    if session is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    return session


@app.delete("/api/auth/session")
def revoke_current_session(authorization: str | None = Header(default=None)):
    token = _bearer_token(authorization)
    if not token or not auth_store.revoke_session(token):
        raise HTTPException(status_code=401, detail="Invalid or already revoked session")
    return {"revoked": True}


@app.get("/api/auth/me")
def current_identity(authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    token = _bearer_token(authorization)
    session = auth_store.get_session(token) if token else None
    if session:
        return session
    return {"user_id": "service", "role": "service"}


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


@app.post("/api/tasks/{task_id}/handoffs")
def create_handoff(task_id: str, request: HandoffCreate, authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    room_ids = {room.id for room in ROOMS}
    if request.source_room not in room_ids or request.destination_room not in room_ids:
        raise HTTPException(status_code=422, detail="Unknown room ID")
    if request.source_room == request.destination_room:
        raise HTTPException(status_code=422, detail="Source and destination rooms must differ")
    try:
        result = handoff_store.create_handoff(
            task_id, request.source_room, request.destination_room,
            request.schema_version, request.payload
        )
    except handoff_store.PayloadTooLarge as exc:
        raise HTTPException(status_code=422, detail="Handoff payload exceeds 16000 UTF-8 bytes") from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return result


@app.get("/api/tasks/{task_id}/handoffs")
def list_handoffs(task_id: str, authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    result = handoff_store.list_handoffs(task_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"handoffs": result}


@app.patch("/api/handoffs/{handoff_id}/status")
def update_handoff_status(handoff_id: str, request: HandoffStatusUpdate,
                          authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    try:
        result = handoff_store.update_handoff_status(handoff_id, request.status)
    except handoff_store.InvalidHandoffTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except handoff_store.ConcurrentHandoffUpdate as exc:
        raise HTTPException(status_code=409, detail="Handoff changed concurrently; reload and retry") from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Handoff not found")
    return result


@app.post("/api/knowledge")
def create_knowledge_record(request: KnowledgeCreate, authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    try:
        result = knowledge_store.create_knowledge(
            request.title, request.content, request.record_type, request.project_id,
            request.room_id, request.source_kind, request.source_ref,
            request.confidence, request.classification, created_by="authenticated_owner_or_service",
            supersedes_id=request.supersedes_id
        )
    except knowledge_store.KnowledgePayloadTooLarge as exc:
        raise HTTPException(status_code=422, detail="Knowledge content exceeds 12000 UTF-8 bytes") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return result


@app.get("/api/knowledge")
def list_knowledge_records(project_id: str | None = None, room_id: str | None = None,
                           record_type: str | None = None, limit: int = 50,
                           authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    if room_id is not None and room_id not in {room.id for room in ROOMS}:
        raise HTTPException(status_code=422, detail="Unknown room ID")
    if record_type is not None and record_type not in knowledge_store.RECORD_TYPES:
        raise HTTPException(status_code=422, detail="Unknown record type")
    return {"records": knowledge_store.list_knowledge(project_id, room_id, record_type, limit)}


@app.get("/api/knowledge/search")
def search_knowledge_records(q: str, limit: int = 20,
                             authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    if not q.strip() or len(q) > 200:
        raise HTTPException(status_code=422, detail="Search query must contain 1-200 characters")
    return {"records": knowledge_store.search_knowledge(q, limit)}


@app.get("/api/knowledge/{record_id}")
def get_knowledge_record(record_id: str, authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    result = knowledge_store.get_knowledge(record_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Knowledge record not found")
    return result


@app.post("/api/knowledge/{record_id}/versions")
def create_knowledge_version(record_id: str, request: KnowledgeVersionCreate,
                              authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    previous = knowledge_store.get_knowledge(record_id)
    if previous is None:
        raise HTTPException(status_code=404, detail="Knowledge record not found")
    try:
        result = knowledge_store.create_knowledge(
            request.title, request.content, previous["record_type"], previous["project_id"],
            previous["room_id"], request.source_kind, request.source_ref,
            request.confidence, request.classification, created_by="authenticated_owner_or_service",
            supersedes_id=record_id
        )
    except knowledge_store.KnowledgePayloadTooLarge as exc:
        raise HTTPException(status_code=422, detail="Knowledge content exceeds 12000 UTF-8 bytes") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return result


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


@app.get("/api/video/models/proxyapi")
async def proxyapi_video_models(authorization: str | None = Header(default=None)):
    settings = require_internal_api_token(authorization)
    if not settings.proxyapi_key:
        raise HTTPException(status_code=503, detail="ProxyAPI key is not configured")
    try:
        catalog = await ProxyVideoAdapter(api_key=settings.proxyapi_key).list_models()
    except ProxyVideoError as exc:
        raise HTTPException(status_code=502, detail="Could not retrieve ProxyAPI video catalog") from exc
    snapshot = ProviderCatalogSnapshot(
        provider="proxyapi", schema_status="unmapped", models=[], raw_catalog=catalog
    )
    return snapshot.model_dump()

class VideoExecutionNote(BaseModel):
    note: str = Field(default="", max_length=1000)


class VideoExecutionReconciliation(BaseModel):
    resolution: str = Field(min_length=1, max_length=64)
    provider_task_id: str | None = Field(default=None, max_length=128)
    note: str = Field(default="", max_length=1000)


def require_video_owner(authorization):
    token = _bearer_token(authorization)
    session = auth_store.get_session(token) if token else None
    if not session or session.get("role") != "owner":
        raise HTTPException(status_code=403, detail="Owner session required")
    return session


@app.post("/api/video/execution/{job_id}/outcome-unknown")
def mark_video_execution_unknown(job_id: str, request: VideoExecutionNote,
                                 authorization: str | None = Header(default=None)):
    owner = require_video_owner(authorization)
    try:
        result = video_execution_store.record_outcome_unknown(job_id, owner["user_id"], request.note)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Execution reservation not found")
    return {"events": result}


@app.post("/api/video/execution/{job_id}/reconcile")
def reconcile_video_execution(job_id: str, request: VideoExecutionReconciliation,
                              authorization: str | None = Header(default=None)):
    owner = require_video_owner(authorization)
    try:
        result = video_execution_store.reconcile(
            job_id, request.resolution, owner["user_id"],
            request.provider_task_id, request.note
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Execution reservation not found")
    return {"events": result}


@app.get("/api/video/execution/{job_id}/events")
def get_video_execution_events(job_id: str,
                                authorization: str | None = Header(default=None)):
    require_video_owner(authorization)
    if video_execution_store.get_reservation(job_id) is None:
        raise HTTPException(status_code=404, detail="Execution reservation not found")
    return {"events": video_execution_store.get_events(job_id)}


@app.get("/api/video/execution/reconciliation")
def list_video_execution_reconciliation(limit: int = 50,
                                         authorization: str | None = Header(default=None)):
    require_video_owner(authorization)
    try:
        return {"items": video_execution_store.list_reconciliation(limit)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/video/execution/reservations")
def list_video_execution_reservations(limit: int = 50,
                                      authorization: str | None = Header(default=None)):
    token = _bearer_token(authorization)
    session = auth_store.get_session(token) if token else None
    if not session or session.get("role") != "owner":
        raise HTTPException(status_code=403, detail="Owner session required")
    try:
        return {"reservations": video_execution_store.list_reservations(limit)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/video/jobs")
def create_video_job(request: VideoJobCreate, authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    try:
        result = video_jobs_store.create_video_job(
            request.provider, request.prompt, request.model, request.duration_seconds,
            request.aspect_ratio, request.project_id,
            request.resolution, request.generate_audio
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return result


@app.get("/api/video/jobs")
def list_video_jobs(status: str | None = None, limit: int = 50,
                    authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    try:
        return {"jobs": video_jobs_store.list_video_jobs(status=status, limit=limit)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/video/jobs/{job_id}")
def get_video_job(job_id: str, authorization: str | None = Header(default=None)):
    require_internal_api_token(authorization)
    result = video_jobs_store.get_video_job(job_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Video job not found")
    return result

@app.post("/api/video/jobs/{job_id}/sync")
async def sync_video_job_status(job_id: str, authorization: str | None = Header(default=None)):
    require_video_owner(authorization)
    settings = Settings.from_env()
    if not settings.proxyapi_key:
        raise HTTPException(status_code=503, detail="ProxyAPI key is not configured")
    try:
        result = await sync_video_job(job_id, settings.proxyapi_key)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ProxyVideoError as exc:
        raise HTTPException(status_code=502, detail="Could not synchronize provider video status") from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Video job not found")
    return result


@app.post("/api/video/jobs/{job_id}/approve")
def approve_video_job(job_id: str, authorization: str | None = Header(default=None)):
    token = _bearer_token(authorization)
    session = auth_store.get_session(token) if token else None
    if not session or session.get("role") != "owner":
        raise HTTPException(status_code=403, detail="Owner session required")
    try:
        result = video_jobs_store.approve_video_job(job_id, actor_id=session["user_id"])
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Video job not found")
    return result
