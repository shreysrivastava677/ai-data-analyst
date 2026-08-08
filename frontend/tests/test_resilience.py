"""Streamlit regressions for reconnect, auth, and sequential quick actions."""

import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from streamlit.testing.v1 import AppTest


SESSION_ID = "12345678-1234-5678-1234-567812345678"
DATASET_ID = "87654321-4321-8765-4321-876543218765"
APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


class JsonHandler(BaseHTTPRequestHandler):
    def send_json(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


@contextmanager
def serve(handler):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


class QuickActionHandler(JsonHandler):
    actions = []

    def do_GET(self):
        if self.path == "/ready":
            self.send_json(200, {"status": "ok", "database": "ok", "storage": "ok"})
        elif self.path == "/api/config/auth":
            self.send_json(200, {"auth_required": True})
        elif self.path == f"/api/datasets/{SESSION_ID}":
            self.send_json(
                200,
                {
                    "datasets": [
                        {
                            "dataset_id": DATASET_ID,
                            "original_filename": "sales.csv",
                            "schema": [
                                {"name": "date", "type": "object"},
                                {"name": "revenue", "type": "float64"},
                            ],
                        }
                    ]
                },
            )
        else:
            self.send_json(404, {"detail": "not found"})

    def do_POST(self):
        if self.path != f"/api/analysis/{SESSION_ID}/quick":
            self.send_json(404, {"detail": "not found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        action = json.loads(self.rfile.read(length) or b"{}")["action"]
        self.actions.append(action)
        if action == "summary":
            self.send_json(
                200,
                {
                    "answer": "The dataset contains 16 rows and 6 columns.",
                    "preview_rows": [{"date": "2026-01-01", "revenue": 1200.5}],
                    "chart": None,
                },
            )
        else:
            self.send_json(
                200,
                {
                    "answer": "Here is the revenue trend over time.",
                    "preview_rows": [{"date": "2026-01", "revenue": 1200.5}],
                    "chart": {
                        "chart_type": "line",
                        "x": "date",
                        "y": "revenue",
                        "title": "Revenue over time",
                    },
                },
            )


def test_summary_then_trends_does_not_disconnect(monkeypatch):
    QuickActionHandler.actions = []
    with serve(QuickActionHandler) as backend_url:
        monkeypatch.setenv("BACKEND_URL", backend_url)
        monkeypatch.setenv("APP_API_KEY", "shared-secret")
        app = AppTest.from_file(str(APP_PATH))
        app.query_params["session"] = SESSION_ID
        app.run(timeout=15)

        def button(label):
            return next(item for item in app.button if item.label == label)

        button("📊 Show me a summary of this data").click().run(timeout=15)
        button("📈 Are there any trends?").click().run(timeout=15)

        assert QuickActionHandler.actions == ["summary", "trend"]
        assert not list(app.exception)
        assert not list(app.error)


class RecoveryHandler(JsonHandler):
    recoveries = 0

    def do_GET(self):
        if self.path == "/ready":
            self.send_json(200, {"status": "ok", "database": "ok", "storage": "ok"})
        elif self.path == "/api/config/auth":
            self.send_json(200, {"auth_required": True})
        elif self.path == f"/api/datasets/{SESSION_ID}":
            self.send_json(404, {"error_code": "SESSION_NOT_FOUND"})
        else:
            self.send_json(404, {"detail": "not found"})

    def do_PUT(self):
        if self.path == f"/api/sessions/{SESSION_ID}":
            type(self).recoveries += 1
            self.send_json(200, {"session_id": SESSION_ID, "recovered": False})
        else:
            self.send_json(404, {"detail": "not found"})


def test_expired_session_recovers_without_login(monkeypatch):
    RecoveryHandler.recoveries = 0
    with serve(RecoveryHandler) as backend_url:
        monkeypatch.setenv("BACKEND_URL", backend_url)
        monkeypatch.setenv("APP_API_KEY", "shared-secret")
        app = AppTest.from_file(str(APP_PATH))
        app.query_params["session"] = SESSION_ID
        app.run(timeout=15)

        assert RecoveryHandler.recoveries == 1
        assert not [item for item in app.text_input if item.label == "API Key"]
        assert not list(app.exception)


class MissingCredentialHandler(JsonHandler):
    def do_GET(self):
        if self.path == "/api/config/auth":
            self.send_json(200, {"auth_required": True})
        else:
            self.send_json(200, {"status": "ok"})


def test_missing_service_credential_is_not_a_user_login(monkeypatch):
    with serve(MissingCredentialHandler) as backend_url:
        monkeypatch.setenv("BACKEND_URL", backend_url)
        monkeypatch.delenv("APP_API_KEY", raising=False)
        app = AppTest.from_file(str(APP_PATH))
        app.run(timeout=15)

        assert not [item for item in app.text_input if item.label == "API Key"]
        assert any("credential is missing" in item.value.lower() for item in app.error)
        assert not list(app.exception)
