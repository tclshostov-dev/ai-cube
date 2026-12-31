"""Provider-neutral video model capability contracts.

Unknown capabilities stay unknown. This module deliberately does not infer
support from provider/model names or fill missing values with defaults.
"""
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class VideoModelCapabilities(BaseModel):
    """Only explicitly verified capabilities may be populated."""

    model_config = ConfigDict(extra="forbid")

    resolutions: list[str] | None = None
    durations_seconds: list[int] | None = None
    aspect_ratios: list[str] | None = None
    audio_generation: bool | None = None
    input_types: list[Literal["text", "image", "video", "audio"]] | None = None


class VideoModelDescriptor(BaseModel):
    """Normalized identity plus optional verified capabilities."""

    model_config = ConfigDict(extra="forbid")

    provider: str = Field(min_length=1, max_length=64)
    model_id: str = Field(min_length=1, max_length=160)
    display_name: str | None = Field(default=None, max_length=200)
    capabilities_status: Literal["verified", "partial", "unknown"] = "unknown"
    capabilities: VideoModelCapabilities = Field(default_factory=VideoModelCapabilities)


class ProviderCatalogSnapshot(BaseModel):
    """Preserve provider catalog data until its schema is explicitly mapped."""

    model_config = ConfigDict(extra="forbid")

    provider: str = Field(min_length=1, max_length=64)
    schema_status: Literal["unmapped", "mapped"] = "unmapped"
    models: list[VideoModelDescriptor] = Field(default_factory=list)
    raw_catalog: dict[str, Any] | list[Any] | None = None
