import pytest
from app.llm.planner import generate_plan
from app.contracts.analysis import AnalysisPlan

# Requires OPENAI_API_KEY or GEMINI_API_KEY in .env

@pytest.mark.parametrize(
    "question, expected_intent, expected_metric_col",
    [
        ("What is the total sales amount?", "aggregate", "sales_amount"),
        ("Show me the top 5 product categories by sales", "aggregate", "sales_amount"),
        ("Are there any anomalies in the sales data?", "anomaly", None),
        ("Give me some insights about the dataset", "insights", None),
    ]
)
def test_generate_plan_intents(sample_sales_schema, question, expected_intent, expected_metric_col):
    """
    Evaluate the LLM's ability to correctly classify the intent and pick metrics.
    """
    plan = generate_plan(question, sample_sales_schema, history=[])
    
    assert isinstance(plan, AnalysisPlan)
    assert plan.intent.value == expected_intent
    
    if expected_metric_col:
        metric_cols = [m.column for m in plan.metrics]
        assert expected_metric_col in metric_cols, f"Expected metric '{expected_metric_col}' not found in {metric_cols}"
