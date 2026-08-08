"""Backend API and restart-resilience regression tests."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import settings
from app.core.database import engine
from app.main import app


client = TestClient(app)


def create_session() -> str:
    response = client.post("/api/sessions/")
    assert response.status_code == 200
    return response.json()["session_id"]


def upload_csv(session_id: str, content: str, name: str = "sales.csv") -> str:
    response = client.post(
        f"/api/datasets/{session_id}/upload",
        files={"file": (name, content.encode(), "text/csv")},
    )
    assert response.status_code == 200, response.text
    return response.json()["dataset_id"]


def test_health_and_readiness():
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "version": "1.1.0"}

    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ok", "database": "ok", "storage": "ok"}


def test_vertical_slice_and_database_backed_upload():
    session_id = create_session()
    dataset_id = upload_csv(
        session_id,
        "date,region,revenue\n2026-01-01,North,1000\n2026-02-01,South,1500",
    )

    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT storage_object_path, file_content FROM datasets "
                "WHERE dataset_id = :dataset_id"
            ),
            {"dataset_id": dataset_id},
        ).mappings().one()
    assert row["storage_object_path"] == f"db://{dataset_id}"
    assert bytes(row["file_content"]).startswith(b"date,region,revenue")

    summary = client.post(
        f"/api/analysis/{session_id}/quick",
        json={"action": "summary", "dataset_id": dataset_id},
    )
    assert summary.status_code == 200, summary.text

    trend = client.post(
        f"/api/analysis/{session_id}/quick",
        json={"action": "trend", "dataset_id": dataset_id},
    )
    assert trend.status_code == 200, trend.text
    assert trend.json()["chart"]["chart_type"] == "line"
    assert trend.json()["row_count"] == 2


def test_persisted_session_can_be_recovered_idempotently():
    session_id = str(uuid.uuid4())
    first = client.put(f"/api/sessions/{session_id}")
    second = client.put(f"/api/sessions/{session_id}")

    assert first.status_code == 200
    assert first.json()["recovered"] is False
    assert second.status_code == 200
    assert second.json()["recovered"] is True

    with engine.connect() as connection:
        count = connection.execute(
            text("SELECT COUNT(*) FROM sessions WHERE session_id = :session_id"),
            {"session_id": session_id},
        ).scalar_one()
    assert count == 1


def test_invalid_date_trend_returns_guidance_not_500():
    session_id = create_session()
    dataset_id = upload_csv(
        session_id,
        "date,revenue\nnot-a-date,10\nstill-not-a-date,20",
    )

    response = client.post(
        f"/api/analysis/{session_id}/quick",
        json={"action": "trend", "dataset_id": dataset_id},
    )
    assert response.status_code == 200, response.text
    assert response.json()["chart"] is None
    assert "requires a date/time column" in response.json()["answer"]


def test_summary_is_strict_json_with_missing_and_infinite_values():
    session_id = create_session()
    dataset_id = upload_csv(session_id, "value\n1\nNaN\ninf\n")

    response = client.post(
        f"/api/analysis/{session_id}/quick",
        json={"action": "summary", "dataset_id": dataset_id},
    )
    assert response.status_code == 200, response.text
    assert "Infinity" not in response.text
    assert ":NaN" not in response.text


def test_missing_session_has_recoverable_error_code():
    response = client.post(
        f"/api/analysis/{uuid.uuid4()}/quick",
        json={"action": "summary", "dataset_id": str(uuid.uuid4())},
    )
    assert response.status_code == 404
    assert response.json()["error_code"] == "SESSION_NOT_FOUND"
    assert response.json()["retryable"] is False


def test_service_api_key_takes_precedence(monkeypatch):
    monkeypatch.setattr(settings, "SERVICE_API_KEY", "generated-service-key")
    monkeypatch.setattr(settings, "APP_API_KEY", "legacy-key")

    assert client.post("/api/sessions/").status_code == 401
    assert client.post(
        "/api/sessions/",
        headers={"X-API-Key": "legacy-key"},
    ).status_code == 401
    assert client.post(
        "/api/sessions/",
        headers={"X-API-Key": "generated-service-key"},
    ).status_code == 200


def test_file_count_limit():
    session_id = create_session()
    for index in range(settings.MAX_FILES_PER_SESSION):
        upload_csv(session_id, "a,b\n1,2", f"file_{index}.csv")

    response = client.post(
        f"/api/datasets/{session_id}/upload",
        files={"file": ("overflow.csv", b"a,b\n1,2", "text/csv")},
    )
    assert response.status_code == 400
    assert "Maximum" in response.json()["detail"]


@pytest.mark.parametrize("bad_session_id", ["not-a-uuid", "123"])
def test_session_recovery_rejects_invalid_uuid(bad_session_id):
    assert client.put(f"/api/sessions/{bad_session_id}").status_code == 422
