"""Validated request/response models for the KHETRA workspace API."""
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
