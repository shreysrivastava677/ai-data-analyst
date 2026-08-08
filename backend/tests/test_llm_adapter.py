"""Regression tests for multi-turn prompt construction."""

from unittest.mock import MagicMock, patch

from app.contracts.analysis import AnalysisPlan
from app.llm.adapter import generate_structured_response


@patch("app.llm.adapter._get_client")
def test_structured_response_uses_latest_question_and_history(mock_get_client):
    response = MagicMock()
    response.text = '{"intent":"insights"}'

    client = MagicMock()
    client.models.generate_content.return_value = response
    mock_get_client.return_value = client

    messages = [
        {"role": "system", "content": "Use the supplied dataset schema."},
        {"role": "user", "content": "Show a summary."},
        {"role": "assistant", "content": "The dataset contains 16 rows."},
        {"role": "user", "content": "Which region has the highest revenue?"},
    ]

    result = generate_structured_response(messages, AnalysisPlan)

    assert result.intent.value == "insights"
    prompt = client.models.generate_content.call_args.kwargs["contents"]
    assert "Show a summary." in prompt
    assert "The dataset contains 16 rows." in prompt
    assert prompt.endswith("User: Which region has the highest revenue?")
