import pytest
from pydantic import ValidationError

from app.video_capabilities import (
    ProviderCatalogSnapshot,
    VideoModelCapabilities,
    VideoModelDescriptor,
)


def test_unknown_capabilities_are_not_filled_with_assumptions():
    model = VideoModelDescriptor(provider="proxyapi", model_id="vendor/model")
    assert model.capabilities_status == "unknown"
    assert model.capabilities.resolutions is None
    assert model.capabilities.audio_generation is None
    assert model.capabilities.input_types is None


def test_verified_capabilities_can_be_explicitly_recorded():
    model = VideoModelDescriptor(
        provider="proxyapi",
        model_id="vendor/model",
        capabilities_status="partial",
        capabilities=VideoModelCapabilities(
            resolutions=["720p", "1080p"],
            audio_generation=False,
        ),
    )
    assert model.capabilities.resolutions == ["720p", "1080p"]
    assert model.capabilities.audio_generation is False
    assert model.capabilities.aspect_ratios is None


def test_catalog_preserves_unmapped_provider_payload():
    payload = {"provider": "proxyapi", "raw_catalog": {"items": [{"id": "x"}]}}
    snapshot = ProviderCatalogSnapshot.model_validate(payload)
    assert snapshot.schema_status == "unmapped"
    assert snapshot.models == []
    assert snapshot.raw_catalog == {"items": [{"id": "x"}]}


def test_unknown_capability_fields_are_rejected():
    with pytest.raises(ValidationError):
        VideoModelCapabilities(frame_rate=60)
