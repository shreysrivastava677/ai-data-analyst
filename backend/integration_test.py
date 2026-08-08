import os
import pandas as pd
from fastapi.testclient import TestClient

# Create dummy data
df = pd.DataFrame({
    "category": ["A", "B", "C", "A", "B", "C", "A", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M", "N", "O", "P"],
    "sales": [100, 200, 150, 120, 210, 130, 110, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160, 170],
    "date": pd.date_range(start="2023-01-01", periods=20, freq="D")
})
df.to_csv("test_sales.csv", index=False)

# Override config
os.environ["APP_API_KEY"] = "test_secret"
os.environ["GEMINI_API_KEY"] = os.environ.get("GEMINI_API_KEY", "")

from app.main import app  # noqa: E402
from app.core.config import settings  # noqa: E402
settings.APP_API_KEY = "test_secret"

client = TestClient(app)
headers = {"X-API-Key": "test_secret"}

print("--- STARTING INTEGRATION TESTS ---")

# 1. Test Auth Config
resp = client.get("/api/config/auth")
print("1. Auth Config:", resp.json())

# 2. Test Session Creation (No Auth)
resp = client.post("/api/sessions/")
print("2. Session (No Auth) Status:", resp.status_code)

# 3. Test Session Creation (With Auth)
resp = client.post("/api/sessions/", headers=headers)
print("3. Session (Auth) Status:", resp.status_code)
session_id = resp.json().get("session_id")
print("   Session ID:", session_id)

if session_id:
    # 4. Test File Upload
    with open("test_sales.csv", "rb") as f:
        resp = client.post(f"/api/datasets/{session_id}/upload", headers=headers, files={"file": ("test_sales.csv", f, "text/csv")})
    print("4. File Upload Status:", resp.status_code)
    try:
        dataset_id = resp.json().get("dataset_id")
        print("   Dataset ID:", dataset_id)
    except (TypeError, ValueError):
        dataset_id = None
        print("   Upload Failed:", resp.text)

    if dataset_id:
        # 5. Test Quick Action (Quality)
        payload = {"action": "quality", "dataset_id": dataset_id}
        resp = client.post(f"/api/analysis/{session_id}/quick", headers=headers, json=payload)
        print("5. Data Quality Action Status:", resp.status_code)
        
        # 6. Test Bar Chart Ask
        payload = {
            "question": "Show me total sales by category",
            "dataset_ids": [dataset_id],
            "history": []
        }
        resp = client.post(f"/api/analysis/{session_id}/ask", headers=headers, json=payload)
        print("6. Bar Chart Prompt Status:", resp.status_code)
        if resp.status_code == 200:
            data = resp.json()
            print("   Chart Spec:", data.get("chart"))
            print("   Answer:", data.get("answer"))

        # 7. Test Pie Chart Ask
        payload["question"] = "Show me the distribution of sales across categories as a pie chart"
        resp = client.post(f"/api/analysis/{session_id}/ask", headers=headers, json=payload)
        print("7. Pie Chart Prompt Status:", resp.status_code)
        if resp.status_code == 200:
            print("   Chart Spec:", resp.json().get("chart"))

        # 8. Test Line Chart Ask
        payload["question"] = "Show me the trend of sales over time"
        resp = client.post(f"/api/analysis/{session_id}/ask", headers=headers, json=payload)
        print("8. Line Chart Prompt Status:", resp.status_code)
        if resp.status_code == 200:
            print("   Chart Spec:", resp.json().get("chart"))

print("--- END INTEGRATION TESTS ---")
