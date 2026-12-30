"""Validated API models for provider-neutral video-job requests."""
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class VideoJobCreate(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)
    model: str = Field(min_length=1, max_length=100)
    duration_seconds: int = Field(default=5, strict=True, ge=1, le=30)
    aspect_ratio: str = Field(default="1280:720", pattern=r"^(1280:720|720:1280|960:960)$")
    project_id: str | None = None
    provider: Literal["runway", "proxyapi"] = "runway"
    resolution: Literal["480p", "720p", "1080p", "2k", "4k"] | None = None
    generate_audio: bool | None = None

    @model_validator(mode="after")
    def validate_provider_options(self):
        if self.provider == "runway" and (
            self.resolution is not None or self.generate_audio is not None
        ):
            raise ValueError("resolution and generate_audio are not enabled for the Runway adapter")
        return self
