"""Validated API models for video-job management."""
from pydantic import BaseModel, Field


class VideoJobCreate(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)
    model: str = Field(min_length=1, max_length=100)
    duration_seconds: int = Field(default=5, strict=True, ge=1, le=30)
    aspect_ratio: str = Field(default="1280:720", pattern=r"^(1280:720|720:1280|960:960)$")
    project_id: str | None = None
    provider: str = Field(default="runway", pattern=r"^(runway|proxyapi)$")
