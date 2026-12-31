from fastapi.testclient import TestClient

from app.main import app
from app import workspace_store

client = TestClient(app)
HEADERS = {"Authorization": "Bearer video-test-token"}


def setup(monkeypatch, tmp_path):
    monkeypatch.setenv("KHETRA_API_TOKEN", "video-test-token")
    monkeypatch.setenv("KHETRA_DB_PATH", str(tmp_path / "video-api.sqlite3"))


def owner_headers(monkeypatch):
    monkeypatch.setenv("KHETRA_OWNER_BOOTSTRAP_TOKEN", "owner-bootstrap-test")
    monkeypatch.delenv("KHETRA_API_TOKEN", raising=False)
    created = client.post("/api/auth/session", json={"bootstrap_token": "owner-bootstrap-test"})
    assert created.status_code == 200
    return {"Authorization": f"Bearer {created.json()['access_token']}"}


def create_job(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    return client.post("/api/video/jobs", headers=HEADERS, json={
        "prompt": "A cinematic spacecraft above an ocean",
        "model": "gen4_turbo",
    })


def test_video_routes_require_authentication(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    assert client.get("/api/video/jobs").status_code == 401
    assert client.post("/api/video/jobs", json={
        "prompt": "Scene", "model": "gen4_turbo"
    }).status_code == 401


def test_create_list_get_and_approve_are_local_only(monkeypatch, tmp_path):
    response = create_job(monkeypatch, tmp_path)
    assert response.status_code == 200
    job = response.json()
    assert job["status"] == "awaiting_approval"
    assert job["provider_task_id"] is None
    assert job["output_url"] is None

    listed = client.get("/api/video/jobs", headers=HEADERS)
    assert listed.status_code == 200
    assert listed.json()["jobs"][0]["id"] == job["id"]

    fetched = client.get(f"/api/video/jobs/{job['id']}", headers=HEADERS)
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "awaiting_approval"

    owner = owner_headers(monkeypatch)
    approved = client.post(f"/api/video/jobs/{job['id']}/approve", headers=owner)
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["provider_task_id"] is None
    with workspace_store._connection() as connection:
        audit = connection.execute(
            "SELECT actor_id FROM video_job_approvals WHERE job_id = ?", (job["id"],)
        ).fetchall()
    assert len(audit) == 1
    assert audit[0]["actor_id"] == "owner"


def test_job_cannot_be_approved_twice(monkeypatch, tmp_path):
    job = create_job(monkeypatch, tmp_path).json()
    owner = owner_headers(monkeypatch)
    assert client.post(f"/api/video/jobs/{job['id']}/approve", headers=owner).status_code == 200
    assert client.post(f"/api/video/jobs/{job['id']}/approve", headers=owner).status_code == 409


def test_unknown_job_and_project_return_404(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    assert client.get("/api/video/jobs/missing", headers=HEADERS).status_code == 404
    response = client.post("/api/video/jobs", headers=HEADERS, json={
        "prompt": "Scene", "model": "gen4_turbo", "project_id": "missing"
    })
    owner = owner_headers(monkeypatch)
    assert client.post("/api/video/jobs/missing/approve", headers=owner).status_code == 404
    assert response.status_code == 404


def test_video_job_validation_and_status_filter(monkeypatch, tmp_path):
    created = create_job(monkeypatch, tmp_path)
    assert created.status_code == 200
    invalid = client.post("/api/video/jobs", headers=HEADERS, json={
        "prompt": "Scene", "model": "gen4_turbo", "duration_seconds": 31
    })
    assert invalid.status_code == 422
    filtered = client.get("/api/video/jobs", headers=HEADERS, params={"status": "not-a-status"})
    assert filtered.status_code == 422


def test_create_proxyapi_job_is_local_only(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    response = client.post("/api/video/jobs", headers=HEADERS, json={
        "provider": "proxyapi",
        "prompt": "A cinematic spacecraft above an ocean",
        "model": "bytedance/seedance-2.6",
        "duration_seconds": 5,
    })
    assert response.status_code == 200
    job = response.json()
    assert job["provider"] == "proxyapi"
    assert job["status"] == "awaiting_approval"
    assert job["provider_task_id"] is None
    assert job["output_url"] is None


def test_proxyapi_video_catalog_requires_authentication(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    assert client.get("/api/video/models/proxyapi").status_code == 401


def test_proxyapi_video_catalog_requires_configured_key(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    monkeypatch.delenv("PROXYAPI_KEY", raising=False)
    response = client.get("/api/video/models/proxyapi", headers=HEADERS)
    assert response.status_code == 503



def test_proxyapi_catalog_is_preserved_as_unmapped_snapshot(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    monkeypatch.setenv("PROXYAPI_KEY", "test-key")
    raw_catalog = {"data": [{"id": "vendor/model-a", "name": "Model A"}]}

    async def fake_list_models(self):
        return raw_catalog

    monkeypatch.setattr("app.main.ProxyVideoAdapter.list_models", fake_list_models)
    response = client.get("/api/video/models/proxyapi", headers=HEADERS)

    assert response.status_code == 200
    payload = response.json()
    assert payload["provider"] == "proxyapi"
    assert payload["schema_status"] == "unmapped"
    assert payload["models"] == []
    assert payload["raw_catalog"] == raw_catalog



def test_proxyapi_job_persists_optional_video_settings(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    response = client.post("/api/video/jobs", headers=HEADERS, json={
        "provider": "proxyapi",
        "prompt": "A cinematic spacecraft above an ocean",
        "model": "bytedance/seedance-2.6",
        "resolution": "1080p",
        "generate_audio": True,
    })
    assert response.status_code == 200
    job = response.json()
    assert job["resolution"] == "1080p"
    assert job["generate_audio"] is True

    fetched = client.get(f"/api/video/jobs/{job['id']}", headers=HEADERS)
    assert fetched.status_code == 200
    assert fetched.json()["generate_audio"] is True


def test_runway_rejects_proxyapi_only_options(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    response = client.post("/api/video/jobs", headers=HEADERS, json={
        "provider": "runway",
        "prompt": "Scene",
        "model": "gen4_turbo",
        "resolution": "1080p",
    })
    assert response.status_code == 422


def test_video_job_rejects_unknown_resolution(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    response = client.post("/api/video/jobs", headers=HEADERS, json={
        "provider": "proxyapi",
        "prompt": "Scene",
        "model": "vendor/model",
        "resolution": "ultra",
    })
    assert response.status_code == 422



def test_video_job_rejects_blank_prompt_and_unknown_fields(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    blank = client.post("/api/video/jobs", headers=HEADERS, json={
        "provider": "proxyapi", "prompt": "   ", "model": "vendor/model"
    })
    assert blank.status_code == 422
    typo = client.post("/api/video/jobs", headers=HEADERS, json={
        "provider": "proxyapi", "prompt": "Scene", "model": "vendor/model",
        "resoluton": "1080p",
    })
    assert typo.status_code == 422


def test_video_job_rejects_invalid_model_identifier(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    response = client.post("/api/video/jobs", headers=HEADERS, json={
        "provider": "proxyapi", "prompt": "Scene", "model": "../outside"
    })
    assert response.status_code == 422



def test_service_token_cannot_approve_video_job(monkeypatch, tmp_path):
    job = create_job(monkeypatch, tmp_path).json()
    response = client.post(f"/api/video/jobs/{job['id']}/approve", headers=HEADERS)
    assert response.status_code == 403
    fetched = client.get(f"/api/video/jobs/{job['id']}", headers=HEADERS)
    assert fetched.json()["status"] == "awaiting_approval"
    with workspace_store._connection() as connection:
        count = connection.execute(
            "SELECT COUNT(*) AS count FROM video_job_approvals WHERE job_id = ?", (job["id"],)
        ).fetchone()["count"]
    assert count == 0

def test_execution_reservations_are_owner_only_and_read_only(monkeypatch, tmp_path):
    from app import video_execution_store

    job = create_job(monkeypatch, tmp_path).json()
    assert client.get("/api/video/execution/reservations", headers=HEADERS).status_code == 403
    owner = owner_headers(monkeypatch)
    assert client.get("/api/video/execution/reservations", headers=owner).json() == {"reservations": []}
    approved = client.post(f"/api/video/jobs/{job['id']}/approve", headers=owner)
    assert approved.status_code == 200
    attempt = video_execution_store.reserve(job["id"])
    assert attempt
    response = client.get("/api/video/execution/reservations", headers=owner)
    assert response.status_code == 200
    item = response.json()["reservations"][0]
    assert item["job_id"] == job["id"]
    assert item["attempt_id"] == attempt
    assert item["provider_task_id"] is None
    assert item["status"] == "approved"
    assert video_execution_store.reserve(job["id"]) is None


def test_execution_reservation_limit_validation(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    owner = owner_headers(monkeypatch)
    response = client.get("/api/video/execution/reservations", headers=owner,
                          params={"limit": "not-an-integer"})
    assert response.status_code == 422

def test_execution_outcome_and_reconciliation_are_owner_audited(monkeypatch, tmp_path):
    from app import video_execution_store

    job = create_job(monkeypatch, tmp_path).json()
    owner = owner_headers(monkeypatch)
    assert client.post(f"/api/video/jobs/{job['id']}/approve", headers=owner).status_code == 200
    assert video_execution_store.reserve(job["id"])
    unknown = client.post(f"/api/video/execution/{job['id']}/outcome-unknown",
                          headers=owner, json={"note": "Connection lost after request"})
    assert unknown.status_code == 200
    assert unknown.json()["events"][-1]["event_type"] == "outcome_unknown"

    found = client.post(f"/api/video/execution/{job['id']}/reconcile", headers=owner,
                        json={"resolution": "provider_task_found",
                              "provider_task_id": "provider-task-123"})
    assert found.status_code == 200
    assert found.json()["events"][-1]["provider_task_id"] == "provider-task-123"
    assert video_execution_store.reserve(job["id"]) is None

    events = client.get(f"/api/video/execution/{job['id']}/events", headers=owner)
    assert [e["event_type"] for e in events.json()["events"]] == [
        "outcome_unknown", "provider_task_found"
    ]
    assert client.get("/api/video/execution/reconciliation", headers=owner).status_code == 200


def test_reconciliation_rejects_invalid_resolution_and_non_owner(monkeypatch, tmp_path):
    from app import video_execution_store

    job = create_job(monkeypatch, tmp_path).json()
    owner = owner_headers(monkeypatch)
    assert client.post(f"/api/video/jobs/{job['id']}/approve", headers=owner).status_code == 200
    video_execution_store.reserve(job["id"])
    assert client.post(f"/api/video/execution/{job['id']}/reconcile",
                       headers=HEADERS, json={"resolution": "retry"}).status_code == 403
    invalid = client.post(f"/api/video/execution/{job['id']}/reconcile", headers=owner,
                          json={"resolution": "retry"})
    assert invalid.status_code == 422
    missing_id = client.post(f"/api/video/execution/{job['id']}/reconcile", headers=owner,
                              json={"resolution": "provider_task_found"})
    assert missing_id.status_code == 422
