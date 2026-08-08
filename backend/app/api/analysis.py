from fastapi import APIRouter, Depends
from app.core.errors import APIError
from sqlalchemy.orm import Session
from sqlalchemy import text
import json
import re
import pandas as pd
from app.core.database import get_db
from app.contracts.analysis import AnalysisPlan
from app.llm.planner import generate_plan
from pydantic import BaseModel
from pydantic import Field
from typing import Literal
from app.tools.anomalies import detect_anomalies
from app.tools.insights import generate_insights
from app.query.compiler import compile_analysis_plan
from app.query.policy import validate_sql
from app.query.executor import execute_safe_query
import tempfile
import os
import math
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID
from contextlib import contextmanager
from google.cloud import storage

router = APIRouter()


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    dataset_ids: list[str] = Field(min_length=1, max_length=5)
    history: list[dict] = Field(default_factory=list, max_length=20)

class QuickActionRequest(BaseModel):
    action: Literal["summary", "trend", "anomaly", "quality"]
    dataset_id: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

@contextmanager
def localize_datasets(dataset_map: dict[str, dict | str]):
    """Materialize GCS, database-backed, or legacy local dataset sources."""
    local_map = {}
    temp_files = []
    try:
        storage_client = None
        for did, source in dataset_map.items():
            if isinstance(source, str):
                path = source
                content = None
            else:
                path = source["storage_object_path"]
                content = source.get("file_content")

            if path.startswith("gs://"):
                if not storage_client:
                    storage_client = storage.Client()
                parts = path[5:].split("/", 1)
                bucket_name = parts[0]
                blob_name = parts[1]
                bucket = storage_client.bucket(bucket_name)
                blob = bucket.blob(blob_name)
                fd, temp_path = tempfile.mkstemp(suffix=".csv")
                os.close(fd)
                blob.download_to_filename(temp_path)
                local_map[did] = temp_path
                temp_files.append(temp_path)
            elif path.startswith("db://"):
                if content is None:
                    raise APIError(
                        status_code=410,
                        error_code="DATASET_CONTENT_MISSING",
                        message="The dataset content is unavailable. Please upload the CSV again.",
                    )
                fd, temp_path = tempfile.mkstemp(suffix=".csv")
                with os.fdopen(fd, "wb") as temp_file:
                    temp_file.write(bytes(content))
                local_map[did] = temp_path
                temp_files.append(temp_path)
            else:
                if not os.path.exists(path):
                    raise APIError(
                        status_code=410,
                        error_code="DATASET_CONTENT_MISSING",
                        message="The dataset file was lost during a service restart. Please upload the CSV again.",
                    )
                local_map[did] = path
        yield local_map
    finally:
        for temp_path in temp_files:
            if os.path.exists(temp_path):
                os.remove(temp_path)


def _json_safe_value(value):
    """Convert Pandas/NumPy values into strict JSON-compatible primitives."""
    if value is None:
        return None
    if isinstance(value, dict):
        return {str(key): _json_safe_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe_value(item) for item in value]
    if isinstance(value, (datetime, date, pd.Timestamp)):
        return value.isoformat()
    if isinstance(value, (Decimal, UUID)):
        return str(value)
    if hasattr(value, "item"):
        try:
            value = value.item()
        except (TypeError, ValueError):
            pass
    if isinstance(value, float) and not math.isfinite(value):
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _json_safe_records(data) -> list[dict]:
    if isinstance(data, pd.DataFrame):
        records = data.to_dict(orient="records")
    else:
        records = data or []
    return [
        {str(key): _json_safe_value(value) for key, value in record.items()}
        for record in records
    ]


def _require_session(db: Session, session_id: str) -> None:
    exists = db.execute(
        text("SELECT session_id FROM sessions WHERE session_id = :sid"),
        {"sid": session_id},
    ).scalar_one_or_none()
    if not exists:
        raise APIError(
            status_code=404,
            error_code="SESSION_NOT_FOUND",
            message="Session not found or expired.",
        )


def _dataset_source(row) -> dict:
    return {
        "storage_object_path": row["storage_object_path"],
        "file_content": row.get("file_content"),
    }

def _summarize_dataset(df: pd.DataFrame) -> dict:
    numeric_columns = df.select_dtypes(include="number").columns
    categorical_columns = df.select_dtypes(include=["object", "category"]).columns

    missing = {
        column: int(df[column].isna().sum())
        for column in df.columns
        if df[column].isna().any()
    }

    numeric_summary = (
        df[numeric_columns].describe().round(2).to_dict()
        if len(numeric_columns) > 0 else {}
    )

    top_categories = {}
    for column in categorical_columns:
        unique_ratio = df[column].nunique(dropna=True) / max(len(df), 1)
        if unique_ratio <= 0.50:
            top_categories[column] = df[column].value_counts(dropna=True).head(5).to_dict()

    return {
        "answer": f"The dataset contains {len(df):,} rows and {len(df.columns)} columns.",
        "summary": {
            "rows": len(df),
            "columns": len(df.columns),
            "missing_values": missing,
            "numeric_summary": _json_safe_value(numeric_summary),
            "top_categories": _json_safe_value(top_categories),
        },
        "calculation_summary": "Calculated directly from the uploaded dataset using descriptive statistics.",
        "pandas": "df.describe(include='all')",
        "sql": "-- Summary generated directly from Pandas dataframe",
        "chart": None,
        "preview_rows": _json_safe_records(df.head(5)),
        "row_count": len(df),
        "warnings": []
    }

def _generate_answer_text(plan: AnalysisPlan, records: list[dict], question: str) -> str:
    """Generate a template-based natural-language answer summary."""
    row_count = len(records)
    intent = plan.intent.value

    if row_count == 0:
        return "No data matched your query."

    metric_names = [m.alias or f"{m.aggregation.value}({m.column})" for m in plan.metrics]
    dim_names = plan.dimensions

    if intent == "aggregate":
        if dim_names and metric_names and row_count > 0:
            # Find the top row for each metric
            top = records[0]
            parts = []
            for mn in metric_names:
                # Try to find the metric key in the top record
                val = top.get(mn) or top.get(list(top.keys())[-1])
                parts.append(f"**{mn}**: {val}")
            dim_val = top.get(dim_names[0], "N/A")
            return (
                f"Grouped by **{', '.join(dim_names)}**, I found **{row_count}** groups. "
                f"The top result is **{dim_val}** with {', '.join(parts)}."
            )
        return f"Aggregation returned **{row_count}** rows."

    elif intent == "trend":
        return f"Trend analysis returned **{row_count}** time periods."

    elif intent == "rank":
        if records and dim_names:
            top_val = records[0].get(dim_names[0], "N/A")
            return f"The top-ranked item is **{top_val}** across **{row_count}** results."
        return f"Ranking returned **{row_count}** results."

    elif intent == "compare":
        if dim_names:
            vals = [str(r.get(dim_names[0], "")) for r in records[:5]]
            return f"Comparison across **{', '.join(dim_names)}**: {', '.join(vals)} ({row_count} total)."
        return f"Comparison returned **{row_count}** results."

    else:
        return f"Analysis ({intent}) returned **{row_count}** results."


def _generate_pandas_code(plan: AnalysisPlan) -> str:
    """Generate display-only Pandas code corresponding to the AnalysisPlan."""
    code = "import pandas as pd\n\n# Assuming df is your dataframe loaded from the CSV\n"
    
    if plan.filters:
        filter_strs = []
        for f in plan.filters:
            val = f.value
            if isinstance(val, str) and f.operator != "in":
                val = f"'{val}'"
            
            if f.operator == "eq":
                filter_strs.append(f"(df['{f.column}'] == {val})")
            elif f.operator == "ne":
                filter_strs.append(f"(df['{f.column}'] != {val})")
            elif f.operator == "gt":
                filter_strs.append(f"(df['{f.column}'] > {val})")
            elif f.operator == "gte":
                filter_strs.append(f"(df['{f.column}'] >= {val})")
            elif f.operator == "lt":
                filter_strs.append(f"(df['{f.column}'] < {val})")
            elif f.operator == "lte":
                filter_strs.append(f"(df['{f.column}'] <= {val})")
            elif f.operator == "in":
                vals = [v.strip() for v in str(f.value).split(",")]
                filter_strs.append(f"(df['{f.column}'].isin({vals}))")
        code += f"df = df[{' & '.join(filter_strs)}]\n\n"
        
    group_cols = plan.dimensions.copy()
    if plan.intent.value == "trend" and plan.time_column:
        grain = plan.time_grain or "month"
        period = {"day": "D", "week": "W", "year": "Y"}.get(grain, "M")
        code += f"df['time_period'] = pd.to_datetime(df['{plan.time_column}']).dt.to_period('{period}')\n"
        group_cols.append("time_period")
        
    if group_cols:
        code += f"grouped = df.groupby({group_cols})\n"
        agg_dict = {}
        for m in plan.metrics:
            if m.aggregation.value == "count_distinct":
                agg_dict[m.column] = "nunique"
            else:
                agg_dict[m.column] = m.aggregation.value
        if agg_dict:
            code += f"result = grouped.agg({agg_dict}).reset_index()\n"
        else:
            code += "result = grouped.size().reset_index(name='count')\n"
    else:
        code += "result = df.copy()\n"
        
    if plan.sort:
        sort_cols = [s.field for s in plan.sort]
        asc = [s.direction.upper() != "DESC" for s in plan.sort]
        code += f"result = result.sort_values(by={sort_cols}, ascending={asc})\n"
        
    if plan.limit:
        code += f"result = result.head({plan.limit})\n"
        
    return code


def _sanitise_alias(alias: str) -> str:
    """Apply the same sanitisation as the SQL compiler so chart axis names match."""
    return re.sub(r"[^A-Za-z0-9_]", "_", alias)


def _metric_y_col(m) -> str:
    """Return the sanitised column alias that the SQL compiler would produce."""
    raw = m.alias or f"{m.aggregation.value}_{m.column}"
    return _sanitise_alias(raw)


def _select_chart(plan: AnalysisPlan, row_count: int) -> dict | None:
    """Deterministically select a chart type based on the AnalysisPlan."""
    if row_count == 0 or row_count > 5000:
        return None
        
    intent = plan.intent.value
    
    if intent == "trend" and plan.time_column and plan.metrics:
        y_col = _metric_y_col(plan.metrics[0])
        return {
            "chart_type": "line",
            "x": "time_period",
            "y": y_col,
            "color": plan.dimensions[0] if plan.dimensions else None,
            "title": f"{y_col} over time"
        }
        
    if intent in ("aggregate", "compare", "rank") and plan.dimensions and plan.metrics:
        x_col = plan.dimensions[0]
        y_col = _metric_y_col(plan.metrics[0])
        
        pref = (plan.chart_preference or "bar").lower()
        if pref not in ["bar", "pie", "line", "scatter", "histogram"]:
            pref = "bar"
            
        return {
            "chart_type": pref,
            "x": x_col,
            "y": y_col,
            "color": plan.dimensions[1] if len(plan.dimensions) > 1 else None,
            "title": f"{y_col} by {x_col}"
        }
        
    if intent == "correlation" and len(plan.metrics) >= 2:
        x_col = _metric_y_col(plan.metrics[0])
        y_col = _metric_y_col(plan.metrics[1])
        return {
            "chart_type": "scatter",
            "x": x_col,
            "y": y_col,
            "color": plan.dimensions[0] if plan.dimensions else None,
            "title": f"Correlation: {y_col} vs {x_col}"
        }
        
    return None



# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/{session_id}/analyze")
def run_analysis(session_id: str, plan: AnalysisPlan, db: Session = Depends(get_db)):
    """Execute a pre-built AnalysisPlan (no LLM call)."""
    _require_session(db, session_id)
    # 1. Fetch datasets from session
    placeholders = ",".join(f":d{i}" for i in range(len(plan.dataset_ids)))
    query = f"SELECT dataset_id, storage_object_path, schema_json, file_content FROM datasets WHERE session_id = :sid AND dataset_id IN ({placeholders})"

    params = {"sid": session_id}
    for i, did in enumerate(plan.dataset_ids):
        params[f"d{i}"] = did

    datasets = db.execute(text(query), params).mappings().fetchall()

    if len(datasets) != len(plan.dataset_ids):
        raise APIError(status_code=400, error_code="BAD_REQUEST", message="One or more datasets not found in this session.")

    dataset_map = {row["dataset_id"]: _dataset_source(row) for row in datasets}

    # Collect allowed columns from schema
    allowed_cols: set[str] = set()
    for row in datasets:
        schema = json.loads(row["schema_json"])
        for col_info in schema:
            allowed_cols.add(col_info["name"])

    with localize_datasets(dataset_map) as local_map:
        primary_dataset = local_map[plan.dataset_ids[0]]
        sql, sql_params = compile_analysis_plan(plan, local_map, allowed_cols)
    
        try:
            validated_sql = validate_sql(sql, allowed_paths={primary_dataset}, max_limit=5000)
            result_df = execute_safe_query(validated_sql, sql_params)
            records = _json_safe_records(result_df)
            
            warnings = []
            if len(records) >= plan.limit:
                warnings.append(f"Data was truncated to {plan.limit} rows. Consider refining your filters.")
                
            chart = _select_chart(plan, len(records))
            
            # Pie chart truncation
            if chart and chart["chart_type"] == "pie" and len(records) > 15:
                warnings.append("Pie chart data was grouped into 'Other' because there were too many categories.")
                x_col = chart["x"]
                y_col = chart["y"]
                
                top_records = records[:14]
                other_records = records[14:]
                try:
                    other_sum = sum(float(r.get(y_col) or 0) for r in other_records)
                    
                    # Create the 'Other' record
                    other_record = {k: None for k in records[0].keys()}
                    other_record[x_col] = "Other"
                    other_record[y_col] = other_sum
                    
                    records = top_records + [other_record]
                except (ValueError, TypeError):
                    pass # Skip if y_col isn't cleanly summable
                
            return {
                "sql": validated_sql,
                "pandas": _generate_pandas_code(plan),
                "chart": chart,
                "preview_rows": records,
                "row_count": len(records),
                "warnings": warnings,
            }
        except ValueError:
            raise APIError(status_code=400, error_code="BAD_REQUEST", message="Your request could not be processed due to a validation error.")


@router.post("/{session_id}/ask")
def ask_question(session_id: str, req: AskRequest, db: Session = Depends(get_db)):
    """Accept a natural-language question, plan via LLM, compile & execute."""
    _require_session(db, session_id)
    placeholders = ",".join(f":d{i}" for i in range(len(req.dataset_ids)))
    query = f"SELECT dataset_id, storage_object_path, schema_json, file_content FROM datasets WHERE session_id = :sid AND dataset_id IN ({placeholders})"

    params = {"sid": session_id}
    for i, did in enumerate(req.dataset_ids):
        params[f"d{i}"] = did

    datasets = db.execute(text(query), params).mappings().fetchall()

    if len(datasets) != len(req.dataset_ids):
        raise APIError(status_code=400, error_code="BAD_REQUEST", message="One or more datasets not found in this session.")

    dataset_schemas = []
    dataset_map = {}
    allowed_cols: set[str] = set()

    for row in datasets:
        dataset_map[row["dataset_id"]] = _dataset_source(row)
        schema = json.loads(row["schema_json"])
        dataset_schemas.append({
            "dataset_id": row["dataset_id"],
            "schema": schema,
        })
        for col_info in schema:
            allowed_cols.add(col_info["name"])

    # Generate Plan from LLM with Agentic Auto-healing loop
    max_retries = 3
    last_error = None
    
    for attempt in range(max_retries):
        try:
            plan = generate_plan(req.question, dataset_schemas, req.history)
            
            # Ensure the LLM used valid dataset_ids
            valid_ids = set(dataset_map.keys())
            plan.dataset_ids = [did for did in plan.dataset_ids if did in valid_ids]
            if not plan.dataset_ids:
                plan.dataset_ids = list(valid_ids)

            # Compile and Execute
            with localize_datasets(dataset_map) as local_map:
                primary_dataset = local_map[plan.dataset_ids[0]]
                
                if plan.intent.value == "anomaly":
                    df = pd.read_csv(primary_dataset)
                    findings = detect_anomalies(df, plan)
                    answer_text = "Anomaly Detection Results:\n"
                    if findings:
                        for f_item in findings:
                            answer_text += f"- {f_item['description']}\n"
                    else:
                        answer_text += "No significant anomalies detected."
                        
                    return {
                        "plan": plan.model_dump(),
                        "sql": "-- Executed via Python Anomaly Tool",
                        "pandas": "# Used IQR statistical method",
                        "chart": None,
                        "answer": answer_text,
                        "preview_rows": _json_safe_records(findings),
                        "row_count": len(findings),
                    }
                        
                elif plan.intent.value == "insights":
                    df = pd.read_csv(primary_dataset)
                    findings = generate_insights(df, plan)
                    answer_text = "Business Insights:\n"
                    if findings:
                        for f_item in findings:
                            answer_text += f"- {f_item['description']}\n"
                    else:
                        answer_text += "No clear insights could be generated."
                        
                    return {
                        "plan": plan.model_dump(),
                        "sql": "-- Executed via Python Insights Tool",
                        "pandas": "# Used deterministic calculation",
                        "chart": None,
                        "answer": answer_text,
                        "preview_rows": _json_safe_records(findings),
                        "row_count": len(findings),
                    }
    
                else:
                    sql, sql_params = compile_analysis_plan(plan, local_map, allowed_cols)
                
                    allowed_paths = {local_map[did] for did in plan.dataset_ids if did in local_map}
                    validated_sql = validate_sql(sql, allowed_paths=allowed_paths, max_limit=5000)
                    result_df = execute_safe_query(validated_sql, sql_params)
                    records = _json_safe_records(result_df)
            
                    answer_text = _generate_answer_text(plan, records, req.question)
                    
                    warnings = []
                    if len(records) >= plan.limit:
                        warnings.append(f"Data was truncated to {plan.limit} rows. Consider refining your filters.")
                        
                    chart = _select_chart(plan, len(records))
                    
                    # Pie chart truncation
                    if chart and chart["chart_type"] == "pie" and len(records) > 15:
                        warnings.append("Pie chart data was grouped into 'Other' because there were too many categories.")
                        x_col = chart["x"]
                        y_col = chart["y"]
                        
                        top_records = records[:14]
                        other_records = records[14:]
                        
                        try:
                            other_sum = sum(float(r.get(y_col) or 0) for r in other_records)
                            other_record = {k: None for k in records[0].keys()}
                            other_record[x_col] = "Other"
                            other_record[y_col] = other_sum
                            records = top_records + [other_record]
                        except (ValueError, TypeError):
                            pass
            
                    return {
                        "plan": plan.model_dump(),
                        "sql": validated_sql,
                        "pandas": _generate_pandas_code(plan),
                        "chart": chart,
                        "answer": answer_text,
                        "preview_rows": records,
                        "row_count": len(records),
                        "warnings": warnings,
                    }
                
        except Exception as e:
            last_error = e
            # Agentic auto-healing: feed the error back as a user message
            err_msg = str(e)
            from pydantic import ValidationError
            if isinstance(e, ValidationError):
                err_msg = f"Validation Error: {e.errors()}"
            if "API Key" in err_msg or "Quota" in err_msg:
                raise APIError(status_code=400, error_code="LLM_ERROR", message=err_msg)
                
            if 'plan' in locals() and plan:
                req.history.append({"role": "assistant", "content": plan.model_dump_json()})
            req.history.append({"role": "user", "content": f"The previous plan failed with error: {err_msg}. Please correct the plan and try again."})
            
    # If we exit the loop, all retries failed
    import logging
    logger = logging.getLogger(__name__)
    logger.error(f"LLM Planning failed after {max_retries} attempts. Last error: {last_error}", exc_info=True)
    if isinstance(last_error, ValueError):
        raise APIError(status_code=400, error_code="BAD_REQUEST", message=f"Validation failed: {last_error}")
    raise APIError(status_code=500, error_code="INTERNAL_SERVER_ERROR", message=f"Analysis failed after {max_retries} attempts: {last_error}")

@router.post("/{session_id}/quick")
def quick_analysis(session_id: str, req: QuickActionRequest, db: Session = Depends(get_db)):
    """Handle deterministic quick actions like summary, trend, and anomaly."""
    _require_session(db, session_id)

    query = "SELECT storage_object_path, file_content FROM datasets WHERE session_id = :sid AND dataset_id = :did"
    row = db.execute(text(query), {"sid": session_id, "did": req.dataset_id}).mappings().fetchone()
    
    if not row:
        raise APIError(status_code=404, error_code="DATASET_NOT_FOUND", message="Dataset not found.")

    with localize_datasets({req.dataset_id: _dataset_source(row)}) as local_map:
        local_path = local_map[req.dataset_id]
        try:
            df = pd.read_csv(local_path)
        except Exception as e:
            raise APIError(status_code=500, error_code="INTERNAL_SERVER_ERROR", message=f"Failed to read dataset: {str(e)}")

    if req.action == "summary":
        return _summarize_dataset(df)

    if req.action == "quality":
        from app.tools.quality import generate_quality_report
        findings = generate_quality_report(df, None)
        answer_text = "Data Quality Report:\n"
        for f in findings:
            answer_text += f"- {f['description']}\n"
        return {
            "answer": answer_text,
            "chart": None,
            "preview_rows": _json_safe_records(findings),
            "row_count": len(findings),
            "sql": "-- Generated via Python Quality Tool",
            "pandas": "# Used df.isna() and df.nunique()"
        }

    # Resolve usable columns from values, not names alone. A column called
    # "date" can contain malformed values; attempting to resample it directly
    # previously produced a 500 and left the Streamlit client reconnecting.
    numeric_cols = [
        col for col in df.select_dtypes(include="number").columns
        if not pd.api.types.is_bool_dtype(df[col]) and df[col].notna().any()
    ]
    if not numeric_cols:
        return {
            "answer": f"{req.action.title()} analysis requires at least one numeric column.",
            "preview_rows": [],
            "chart": None,
            "warnings": [],
        }

    time_col = None
    parsed_time = None
    named_candidates = [
        col for col in df.columns
        if pd.api.types.is_datetime64_any_dtype(df[col])
        or "date" in str(col).lower()
        or "time" in str(col).lower()
    ]
    remaining_candidates = [col for col in df.columns if col not in named_candidates]
    for col in named_candidates + remaining_candidates:
        if col in numeric_cols and col not in named_candidates:
            continue
        converted = pd.to_datetime(df[col], errors="coerce", utc=True)
        valid_count = int(converted.notna().sum())
        if valid_count >= 2 and valid_count / max(len(df), 1) >= 0.60:
            time_col = col
            parsed_time = converted
            break

    num_col = numeric_cols[0]

    if req.action == "trend":
        if time_col is None or parsed_time is None:
            return {
                "answer": "Trend analysis requires a date/time column with at least two valid values.",
                "preview_rows": [],
                "chart": None,
                "warnings": [],
            }

        trend_df = pd.DataFrame({time_col: parsed_time, num_col: df[num_col]})
        trend_df = trend_df.dropna(subset=[time_col, num_col]).set_index(time_col)
        monthly = trend_df[num_col].resample("ME").sum().reset_index()
        monthly[time_col] = monthly[time_col].dt.strftime('%Y-%m')

        records = _json_safe_records(monthly)
        chart = {
            "chart_type": "line",
            "x": time_col,
            "y": num_col,
            "title": f"Trend of {num_col} over time"
        }
        return {
            "answer": f"Here is the trend of **{num_col}** over time based on the data.",
            "chart": chart,
            "preview_rows": records,
            "row_count": len(records),
            "sql": "-- Generated deterministically by Quick Action",
            "pandas": f"df.groupby(pd.to_datetime(df['{time_col}'], errors='coerce').dt.to_period('M'))['{num_col}'].sum()",
            "warnings": [],
        }

    if req.action == "anomaly":
        # Basic anomaly logic
        anomaly_df = df.dropna(subset=[num_col]).copy()
        Q1 = anomaly_df[num_col].quantile(0.25)
        Q3 = anomaly_df[num_col].quantile(0.75)
        IQR = Q3 - Q1
        lower = Q1 - 1.5 * IQR
        upper = Q3 + 1.5 * IQR

        anomalies = anomaly_df[
            (anomaly_df[num_col] < lower) | (anomaly_df[num_col] > upper)
        ].copy()
        if time_col is not None and parsed_time is not None:
            anomalies[time_col] = parsed_time.loc[anomalies.index]
            x_col = time_col
        else:
            x_col = "row_number"
            anomalies[x_col] = anomalies.index.astype(int)

        if anomalies.empty:
            return {
                "answer": f"No significant statistical anomalies detected in **{num_col}**.",
                "preview_rows": [],
                "chart": None,
                "warnings": [],
            }

        records = _json_safe_records(anomalies.head(50))
        chart = {
            "chart_type": "scatter",
            "x": x_col,
            "y": num_col,
            "title": f"Anomalies in {num_col}"
        }
        return {
            "answer": f"Detected **{len(anomalies)}** potential anomalies in **{num_col}**.",
            "chart": chart,
            "preview_rows": records,
            "row_count": len(anomalies),
            "sql": "-- Generated deterministically using IQR method",
            "pandas": f"IQR outlier detection on '{num_col}'",
            "warnings": [],
        }
