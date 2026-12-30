"""Validated request models for KHETRA APIs."""
from typing import Literal
from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=4000)


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    description: str = Field(default="", max_length=8000)
    priority: Literal["low", "normal", "high", "urgent"] = "normal"


class TaskStatusUpdate(BaseModel):
    status: Literal["backlog", "ready", "in_progress", "blocked", "review", "done", "cancelled"]


class HandoffCreate(BaseModel):
    source_room: str = Field(min_length=1, max_length=64)
    destination_room: str = Field(min_length=1, max_length=64)
    schema_version: int = Field(default=1, ge=1, le=1)
    payload: dict = Field(default_factory=dict)


class HandoffStatusUpdate(BaseModel):
    status: Literal["accepted", "rejected", "cancelled", "failed"]


class SessionCreate(BaseModel):
    bootstrap_token: str = Field(min_length=1, max_length=512)


class KnowledgeCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: dict
    record_type: Literal["fact", "decision", "procedure", "observation", "reference"]
    project_id: str | None = None
    room_id: str | None = Field(default=None, max_length=64)
    source_kind: str = Field(default="user_input", min_length=1, max_length=64)
    source_ref: str | None = Field(default=None, max_length=500)
    confidence: Literal["low", "medium", "high"] = "medium"
    classification: Literal["internal", "confidential"] = "internal"
    supersedes_id: str | None = None


class KnowledgeVersionCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: dict
    source_kind: str = Field(default="owner_revision", min_length=1, max_length=64)
    source_ref: str | None = Field(default=None, max_length=500)
    confidence: Literal["low", "medium", "high"] = "medium"
    classification: Literal["internal", "confidential"] = "internal"
