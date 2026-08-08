import pytest
from app.contracts.analysis import (
    AnalysisPlan,
    Intent,
    MetricSpec,
    Aggregation,
    FilterSpec,
    SortSpec,
)
from app.query.compiler import compile_analysis_plan as _compile_plan


def test_compile_aggregate_plan():
    plan = AnalysisPlan(
        intent=Intent.aggregate,
        dataset_ids=["ds1"],
        metrics=[
            MetricSpec(
                column="revenue", aggregation=Aggregation.sum, alias="total_revenue"
            )
        ],
        dimensions=["region"],
        sort=[SortSpec(field="total_revenue", direction="desc")],
    )

    sql, params = _compile_plan(plan, {"ds1": "test.csv"}, {"revenue", "region"})

    assert "SELECT" in sql
    assert '"region"' in sql
    assert 'SUM("revenue") AS "total_revenue"' in sql
    assert 'GROUP BY "region"' in sql
    assert 'ORDER BY "total_revenue" DESC' in sql


def test_compile_filter_plan():
    plan = AnalysisPlan(
        intent=Intent.aggregate,
        dataset_ids=["ds1"],
        metrics=[
            MetricSpec(column="units", aggregation=Aggregation.sum, alias="total_units")
        ],
        filters=[FilterSpec(column="region", operator="eq", value="North")],
    )

    sql, params = _compile_plan(plan, {"ds1": "test.csv"}, {"units", "region"})

    assert 'WHERE "region" =' in sql
    assert params == ["North"]


def test_compile_trend_plan():
    plan = AnalysisPlan(
        intent=Intent.trend,
        dataset_ids=["ds1"],
        metrics=[MetricSpec(column="revenue", aggregation=Aggregation.sum)],
        time_column="date",
        time_grain="month",
    )

    sql, params = _compile_plan(plan, {"ds1": "test.csv"}, {"revenue", "date"})

    assert "DATE_TRUNC" in sql
    assert "time_period" in sql
    assert "GROUP BY time_period" in sql


def test_invalid_column_rejection():
    plan = AnalysisPlan(
        intent=Intent.aggregate,
        dataset_ids=["ds1"],
        metrics=[MetricSpec(column="hacker_col", aggregation=Aggregation.sum)],
    )

    from fastapi import HTTPException

    with pytest.raises(HTTPException) as excinfo:
        _compile_plan(plan, {"ds1": "test.csv"}, {"revenue"})

    assert excinfo.value.status_code == 400
    assert "Unknown column 'hacker_col'" in str(excinfo.value.detail)
