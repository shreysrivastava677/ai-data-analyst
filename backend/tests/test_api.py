import pytest
from fastapi.testclient import TestClient
from app.main import app
import json
import os

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_test_env(tmp_path, monkeypatch):
    from app.core.config import settings
    import app.core.database as database
    
    # Override settings
    sessions_dir = tmp_path / "sessions"
    os.makedirs(sessions_dir, exist_ok=True)
    monkeypatch.setattr(settings, "SESSIONS_DIR", str(sessions_dir))
    
    # Override database path
    test_db = tmp_path / "test_metadata.db"
    monkeypatch.setattr(database, "db_path", test_db)
    
    # Initialize schema in test DB
    database.init_db()

def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "1.0.0"}

def test_vertical_slice():
    """Full vertical slice: create session → upload CSV → run analysis."""
    # 1. Create Session
    resp = client.post("/api/sessions/")
    assert resp.status_code == 200
    session_id = resp.json()["session_id"]

    # 2. Upload CSV (in-memory, no temp file needed)
    csv_content = "region,revenue\nNorth,1000\nSouth,1500\nEast,1200\nWest,1800"
    upload_resp = client.post(
        f"/api/datasets/{session_id}/upload",
        files={"file": ("test_sales.csv", csv_content.encode(), "text/csv")},
    )
    assert upload_resp.status_code == 200
    dataset_id = upload_resp.json()["dataset_id"]
    
    # 3. Analyze
    plan = {
        "intent": "aggregate",
        "dataset_ids": [dataset_id],
        "metrics": [{"column": "revenue", "aggregation": "sum"}],
        "dimensions": ["region"]
    }
    analyze_resp = client.post(f"/api/analysis/{session_id}/analyze", json=plan)
    assert analyze_resp.status_code == 200
    data = analyze_resp.json()
    assert "sql" in data
    assert "preview_rows" in data
    assert len(data["preview_rows"]) == 4

def test_file_count_limit():
    """Backend should reject uploads when MAX_FILES_PER_SESSION is exceeded."""
    from app.core.config import settings
    
    resp = client.post("/api/sessions/")
    session_id = resp.json()["session_id"]
    
    csv_content = "a,b\n1,2"
    
    # Upload up to the limit
    for i in range(settings.MAX_FILES_PER_SESSION):
        upload_resp = client.post(
            f"/api/datasets/{session_id}/upload",
            files={"file": (f"file_{i}.csv", csv_content.encode(), "text/csv")},
        )
        assert upload_resp.status_code == 200
    
    # The next upload should be rejected
    upload_resp = client.post(
        f"/api/datasets/{session_id}/upload",
        files={"file": ("overflow.csv", csv_content.encode(), "text/csv")},
    )
    assert upload_resp.status_code == 400
    assert "Maximum" in upload_resp.json()["detail"]
