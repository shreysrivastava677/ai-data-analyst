"""Tests for the LLM planner and SQL compiler with mocked Gemini responses."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.contracts.analysis import (
    AnalysisPlan,
    MetricSpec,
    FilterSpec,
    SortSpec,
    Intent,
    Aggregation,
)
from app.main import app


client = TestClient(app)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def session_with_dataset():
    """Create a session, upload a CSV, return (session_id, dataset_id)."""
    # Create session
    resp = client.post("/api/sessions/")
    assert resp.status_code == 200
    session_id = resp.json()["session_id"]

    # Upload CSV
    csv_content = (
        "transaction_id,date,region,product_category,revenue,units_sold\n"
        "1,2023-01-15,North,Electronics,1200.50,2\n"
        "2,2023-01-16,South,Clothing,450.00,5\n"
        "3,2023-01-17,East,Electronics,850.00,1\n"
        "4,2023-01-18,West,Home,320.75,3\n"
        "5,2023-01-19,North,Clothing,210.00,2\n"
    )

    upload_resp = client.post(
        f"/api/datasets/{session_id}/upload",
        files={"file": ("test_sales.csv", csv_content.encode(), "text/csv")},
    )
    assert upload_resp.status_code == 200
    dataset_id = upload_resp.json()["dataset_id"]

    return session_id, dataset_id


# ---------------------------------------------------------------------------
# Planner unit tests (mocked LLM)
# ---------------------------------------------------------------------------


class TestPlannerWithMockedLLM:
    """Test that generate_plan correctly calls the adapter and parses the result."""

    @patch("app.llm.planner.generate_structured_response")
    def test_generate_plan_returns_analysis_plan(self, mock_llm):
        mock_plan = AnalysisPlan(
            intent=Intent.aggregate,
            dataset_ids=["ds-123"],
            metrics=[
                MetricSpec(
                    column="revenue", aggregation=Aggregation.sum, alias="total_revenue"
                )
            ],
            dimensions=["region"],
            sort=[SortSpec(field="total_revenue", direction="desc")],
            limit=100,
        )
        mock_llm.return_value = mock_plan

        from app.llm.planner import generate_plan

        result = generate_plan(
            "Total revenue by region?", [{"dataset_id": "ds-123", "schema": []}]
        )

        assert isinstance(result, AnalysisPlan)
        assert result.intent == Intent.aggregate
        assert result.metrics[0].column == "revenue"
        assert result.dimensions == ["region"]
        mock_llm.assert_called_once()

    @patch("app.llm.planner.generate_structured_response")
    def test_planner_passes_schema_in_system_prompt(self, mock_llm):
        mock_llm.return_value = AnalysisPlan(
            intent=Intent.insights,
            dataset_ids=["ds-1"],
        )

        from app.llm.planner import generate_plan

        schema = [
            {"dataset_id": "ds-1", "schema": [{"name": "revenue", "type": "float64"}]}
        ]
        generate_plan("anything", schema)

        # Verify the system message contains the schema
        call_args = mock_llm.call_args
        messages = call_args[0][0]
        system_msg = next(m["content"] for m in messages if m["role"] == "system")
        assert "revenue" in system_msg
        assert "ds-1" in system_msg


# ---------------------------------------------------------------------------
# SQL compiler tests (via /analyze endpoint, no LLM)
# ---------------------------------------------------------------------------


class TestSQLCompiler:
    """Test the SQL compiler via the /analyze endpoint with pre-built plans."""

    def test_aggregate_sum(self, session_with_dataset):
        session_id, dataset_id = session_with_dataset
        plan = {
            "intent": "aggregate",
            "dataset_ids": [dataset_id],
            "metrics": [
                {"column": "revenue", "aggregation": "sum", "alias": "total_revenue"}
            ],
            "dimensions": ["region"],
            "sort": [{"field": "total_revenue", "direction": "desc"}],
        }
        resp = client.post(f"/api/analysis/{session_id}/analyze", json=plan)
        assert resp.status_code == 200
        data = resp.json()
        assert "sql" in data
        assert "SUM" in data["sql"]
        assert "GROUP BY" in data["sql"]
        assert len(data["preview_rows"]) == 4  # North, South, East, West

    def test_count_distinct(self, session_with_dataset):
        session_id, dataset_id = session_with_dataset
        plan = {
            "intent": "aggregate",
            "dataset_ids": [dataset_id],
            "metrics": [
                {
                    "column": "product_category",
                    "aggregation": "count_distinct",
                    "alias": "num_categories",
                }
            ],
            "dimensions": ["region"],
        }
        resp = client.post(f"/api/analysis/{session_id}/analyze", json=plan)
        assert resp.status_code == 200
        data = resp.json()
        assert "COUNT(DISTINCT" in data["sql"]
        # Verify the SQL is valid (no unclosed parens) by checking execution succeeded
        assert data["row_count"] == 4

    def test_filter_eq(self, session_with_dataset):
        session_id, dataset_id = session_with_dataset
        plan = {
            "intent": "aggregate",
            "dataset_ids": [dataset_id],
            "metrics": [
                {"column": "revenue", "aggregation": "sum", "alias": "total_revenue"}
            ],
            "dimensions": ["region"],
            "filters": [{"column": "region", "operator": "eq", "value": "North"}],
        }
        resp = client.post(f"/api/analysis/{session_id}/analyze", json=plan)
        assert resp.status_code == 200
        data = resp.json()
        assert "WHERE" in data["sql"]
        assert len(data["preview_rows"]) == 1
        assert data["preview_rows"][0]["region"] == "North"

    def test_filter_in(self, session_with_dataset):
        session_id, dataset_id = session_with_dataset
        plan = {
            "intent": "compare",
            "dataset_ids": [dataset_id],
            "metrics": [
                {"column": "revenue", "aggregation": "avg", "alias": "avg_revenue"}
            ],
            "dimensions": ["region"],
            "filters": [{"column": "region", "operator": "in", "value": "North,South"}],
        }
        resp = client.post(f"/api/analysis/{session_id}/analyze", json=plan)
        assert resp.status_code == 200
        data = resp.json()
        assert "IN" in data["sql"]
        assert len(data["preview_rows"]) == 2

    def test_rank_with_limit(self, session_with_dataset):
        session_id, dataset_id = session_with_dataset
        plan = {
            "intent": "rank",
            "dataset_ids": [dataset_id],
            "metrics": [
                {"column": "revenue", "aggregation": "sum", "alias": "total_revenue"}
            ],
            "dimensions": ["region"],
            "sort": [{"field": "total_revenue", "direction": "desc"}],
            "limit": 2,
        }
        resp = client.post(f"/api/analysis/{session_id}/analyze", json=plan)
        assert resp.status_code == 200
        data = resp.json()
        assert "ORDER BY" in data["sql"]
        assert "LIMIT 2" in data["sql"]
        assert len(data["preview_rows"]) == 2

    def test_invalid_column_rejected(self, session_with_dataset):
        session_id, dataset_id = session_with_dataset
        plan = {
            "intent": "aggregate",
            "dataset_ids": [dataset_id],
            "metrics": [{"column": "nonexistent_col", "aggregation": "sum"}],
            "dimensions": ["region"],
        }
        resp = client.post(f"/api/analysis/{session_id}/analyze", json=plan)
        assert resp.status_code == 400
        assert "Unknown" in resp.json()["detail"]

    def test_unknown_dataset_rejected(self, session_with_dataset):
        session_id, _ = session_with_dataset
        plan = {
            "intent": "aggregate",
            "dataset_ids": ["fake-dataset-id"],
            "metrics": [{"column": "revenue", "aggregation": "sum"}],
        }
        resp = client.post(f"/api/analysis/{session_id}/analyze", json=plan)
        assert resp.status_code == 400


# ---------------------------------------------------------------------------
# /ask endpoint tests (mocked LLM)
# ---------------------------------------------------------------------------


class TestAskEndpoint:
    """Test the full /ask pipeline with a mocked LLM planner."""

    @patch("app.api.analysis.generate_plan")
    def test_ask_returns_answer_and_sql(self, mock_planner, session_with_dataset):
        session_id, dataset_id = session_with_dataset

        mock_planner.return_value = AnalysisPlan(
            intent=Intent.aggregate,
            dataset_ids=[dataset_id],
            metrics=[
                MetricSpec(
                    column="revenue", aggregation=Aggregation.sum, alias="total_revenue"
                )
            ],
            dimensions=["region"],
            sort=[SortSpec(field="total_revenue", direction="desc")],
            limit=100,
        )

        resp = client.post(
            f"/api/analysis/{session_id}/ask",
            json={"question": "Total revenue by region?", "dataset_ids": [dataset_id]},
        )
        assert resp.status_code == 200
        data = resp.json()

        assert "answer" in data
        assert "sql" in data
        assert "plan" in data
        assert "preview_rows" in data
        assert data["row_count"] == 4

    @patch("app.api.analysis.generate_plan")
    def test_ask_fixes_invalid_dataset_ids(self, mock_planner, session_with_dataset):
        """If LLM returns wrong dataset_ids, the endpoint should fix them."""
        session_id, dataset_id = session_with_dataset

        mock_planner.return_value = AnalysisPlan(
            intent=Intent.aggregate,
            dataset_ids=["wrong-id"],
            metrics=[
                MetricSpec(
                    column="revenue", aggregation=Aggregation.sum, alias="total_revenue"
                )
            ],
            dimensions=["region"],
        )

        resp = client.post(
            f"/api/analysis/{session_id}/ask",
            json={"question": "Total revenue by region?", "dataset_ids": [dataset_id]},
        )
        # Should succeed because the endpoint fixes the dataset_ids
        assert resp.status_code == 200

    @patch("app.api.analysis.generate_plan")
    def test_ask_with_filters(self, mock_planner, session_with_dataset):
        session_id, dataset_id = session_with_dataset

        mock_planner.return_value = AnalysisPlan(
            intent=Intent.compare,
            dataset_ids=[dataset_id],
            metrics=[
                MetricSpec(
                    column="revenue", aggregation=Aggregation.avg, alias="avg_revenue"
                )
            ],
            dimensions=["region"],
            filters=[FilterSpec(column="region", operator="in", value="North,South")],
        )

        resp = client.post(
            f"/api/analysis/{session_id}/ask",
            json={
                "question": "Compare North vs South revenue",
                "dataset_ids": [dataset_id],
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["preview_rows"]) == 2
