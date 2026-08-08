import pytest
from app.contracts.analysis import AnalysisPlan, Intent, FilterSpec
from app.query.compiler import compile_analysis_plan as _compile_plan
from app.query.policy import validate_sql


def test_sql_injection_in_filter():
    # Attempting SQL injection in a filter value
    plan = AnalysisPlan(
        intent=Intent.aggregate,
        dataset_ids=["ds1"],
        filters=[
            FilterSpec(
                column="region", operator="eq", value="North'; DROP TABLE datasets; --"
            )
        ],
    )

    sql, params = _compile_plan(plan, {"ds1": "test.csv"}, {"region"})

    # DuckDB uses ? for parameterized queries, which makes injection impossible here
    assert 'WHERE "region" =' in sql
    assert params == ["North'; DROP TABLE datasets; --"]


def test_path_traversal_in_dataset():
    # Attempting path traversal in dataset filename
    plan = AnalysisPlan(
        intent=Intent.aggregate,
        dataset_ids=["ds1"],
    )

    malicious_path = "../../../etc/passwd"
    sql, params = _compile_plan(plan, {"ds1": malicious_path}, set())

    # The compiler may only use paths supplied by the trusted dataset map. The
    # SQL policy still rejects the path unless it is explicitly allowlisted.
    assert "read_csv_auto" in sql
    with pytest.raises(ValueError, match="Unauthorized file access"):
        validate_sql(sql, allowed_paths={"test.csv"})


def test_sql_injection_in_column_name():
    # Attempting SQL injection in a dimension column name
    plan = AnalysisPlan(
        intent=Intent.aggregate,
        dataset_ids=["ds1"],
        dimensions=["region; DROP TABLE students"],
    )

    from fastapi import HTTPException

    with pytest.raises(HTTPException) as excinfo:
        _compile_plan(plan, {"ds1": "test.csv"}, {"region"})

    assert excinfo.value.status_code == 400
    assert "Unknown column" in str(excinfo.value.detail)


def test_sql_injection_in_alias():
    # Attempting SQL injection in a metric alias
    from app.contracts.analysis import MetricSpec, Aggregation

    plan = AnalysisPlan(
        intent=Intent.aggregate,
        dataset_ids=["ds1"],
        metrics=[
            MetricSpec(
                column="revenue",
                aggregation=Aggregation.sum,
                alias='total"; DROP TABLE datasets; --',
            )
        ],
    )

    sql, params = _compile_plan(plan, {"ds1": "test.csv"}, {"revenue"})

    # Our compiler sanitizes aliases with regex: re.sub(r"[^A-Za-z0-9_]", "_", alias)
    assert "DROP TABLE" not in sql
    assert "total___DROP_TABLE_datasets____" in sql
