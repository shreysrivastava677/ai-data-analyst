"""Regression coverage for the Streamlit multi-question interaction."""

from pathlib import Path
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code
        self.text = str(payload)

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests

            error = requests.HTTPError(str(self.status_code))
            error.response = self
            raise error


class StreamlitConversationTest(unittest.TestCase):
    def setUp(self):
        self.posted_urls = []

    @staticmethod
    def fake_get(url, **_kwargs):
        if url.endswith("/health"):
            return FakeResponse({"status": "ok"})
        if url.endswith("/api/config/auth"):
            return FakeResponse({"auth_required": False})
        if "/api/datasets/" in url:
            return FakeResponse({"datasets": []})
        raise AssertionError(f"Unexpected GET {url}")

    def fake_post(self, url, **_kwargs):
        self.posted_urls.append(url)

        if url.endswith("/quick"):
            return FakeResponse(
                {
                    "answer": "The dataset contains 16 rows and 6 columns.",
                    "preview_rows": [{"region": "North", "revenue": 1200.5}],
                    "chart": None,
                    "sql": "-- deterministic summary",
                    "pandas": "df.describe()",
                    "warnings": [],
                }
            )

        if url.endswith("/ask"):
            return FakeResponse(
                {
                    "answer": "North has the highest revenue.",
                    "preview_rows": [{"region": "North", "total_revenue": 2760.75}],
                    "chart": {
                        "chart_type": "bar",
                        "x": "region",
                        "y": "total_revenue",
                        "title": "Revenue by region",
                    },
                    "sql": "SELECT region, SUM(revenue) FROM dataset",
                    "pandas": "df.groupby('region')['revenue'].sum()",
                    "warnings": [],
                }
            )

        if url.endswith("/api/sessions/"):
            return FakeResponse({"session_id": "session-1"})

        raise AssertionError(f"Unexpected POST {url}")

    def test_quick_action_then_second_question_does_not_crash(self):
        app = AppTest.from_file(str(APP_PATH), default_timeout=10)

        initial_state = {
            "session_id": "session-1",
            "dataset_id": "dataset-1",
            "dataset_schema": [{"name": "revenue", "type": "float64"}],
            "dataset_filename": "sales.csv",
            "datasets": [
                {
                    "dataset_id": "dataset-1",
                    "original_filename": "sales.csv",
                    "schema": [{"name": "revenue", "type": "float64"}],
                }
            ],
            "messages": [],
            "initial_prompt": None,
            "pending_quick_action": None,
            "dashboard_items": [],
            "view_mode": "Chat",
            "api_key": None,
            "auth_required": False,
        }
        for key, value in initial_state.items():
            app.session_state[key] = value

        with patch("requests.get", side_effect=self.fake_get), patch(
            "requests.post", side_effect=self.fake_post
        ):
            app.run()
            self.assertEqual(list(app.exception), [])

            summary_button = next(
                button
                for button in app.button
                if button.label.startswith("📊 Show me a summary")
            )
            summary_button.click().run()
            self.assertEqual(list(app.exception), [])

            app.chat_input[0].set_value("Which region has the highest revenue?").run()
            self.assertEqual(list(app.exception), [])

        self.assertEqual(len(app.session_state["messages"]), 4)
        self.assertTrue(any(url.endswith("/quick") for url in self.posted_urls))
        self.assertTrue(any(url.endswith("/ask") for url in self.posted_urls))


if __name__ == "__main__":
    unittest.main()
