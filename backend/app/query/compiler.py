import re
from fastapi import HTTPException
from app.contracts.analysis import AnalysisPlan, FilterSpec

_SAFE_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

def _validate_identifier(name: str, allowed: set[str], label: str = "column") -> str:
    """Validate that *name* is in the allowed set and is a safe SQL identifier."""
    if name not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown {label} '{name}'. Allowed: {sorted(allowed)}",
        )
    if not _SAFE_IDENTIFIER_RE.match(name):
        raise HTTPException(
            status_code=400,
            detail=f"Unsafe {label} identifier: '{name}'",
        )
    return name

_FILTER_OPS = {
    "eq": "=",
    "ne": "!=",
    "gt": ">",
    "gte": ">=",
    "lt": "<",
    "lte": "<=",
    "like": "LIKE",
    "in": "IN",
}

def _build_where_clause(filters: list[FilterSpec], allowed_cols: set[str]) -> tuple[str, list]:
    if not filters:
        return "", []

    parts: list[str] = []
    params: list = []

    for f in filters:
        col = _validate_identifier(f.column, allowed_cols)
        sql_op = _FILTER_OPS.get(f.operator)
        if sql_op is None:
            raise HTTPException(status_code=400, detail=f"Unsupported filter operator: '{f.operator}'")

        if f.operator == "in":
            vals = [v.strip() for v in str(f.value).split(",")]
            placeholders = ", ".join(["?"] * len(vals))
            parts.append(f'"{col}" IN ({placeholders})')
            params.extend(vals)
        else:
            parts.append(f'"{col}" {sql_op} ?')
            params.append(f.value)

    return " WHERE " + " AND ".join(parts), params

def compile_analysis_plan(plan: AnalysisPlan, dataset_map: dict[str, str], allowed_cols: set[str]) -> tuple[str, list]:
    select_parts: list[str] = []

    for dim in plan.dimensions:
        col = _validate_identifier(dim, allowed_cols)
        select_parts.append(f'"{col}"')

    if plan.intent.value == "trend" and plan.time_column:
        tc = _validate_identifier(plan.time_column, allowed_cols)
        grain = plan.time_grain or "month"
        grain_map = {
            "day": "day", "week": "week", "month": "month",
            "quarter": "quarter", "year": "year",
        }
        duckdb_grain = grain_map.get(grain, "month")
        select_parts.append(f"DATE_TRUNC('{duckdb_grain}', CAST(\"{tc}\" AS DATE)) AS time_period")

    for m in plan.metrics:
        col = _validate_identifier(m.column, allowed_cols)
        agg = m.aggregation.value
        alias = m.alias or f"{agg}_{col}"
        alias = re.sub(r"[^A-Za-z0-9_]", "_", alias)

        if agg == "count_distinct":
            select_parts.append(f'COUNT(DISTINCT "{col}") AS "{alias}"')
        else:
            select_parts.append(f'{agg.upper()}("{col}") AS "{alias}"')

    if not select_parts:
        select_parts = ["*"]

    primary_dataset = dataset_map[plan.dataset_ids[0]]
    safe_path = primary_dataset.replace("'", "''")
    
    if hasattr(plan, 'joins') and plan.joins:
        from_clause = f"read_csv_auto('{safe_path}') AS t0"
        for idx, join in enumerate(plan.joins, start=1):
            if join.dataset_id not in dataset_map:
                raise HTTPException(status_code=400, detail=f"Dataset {join.dataset_id} not found for join.")
            join_path = dataset_map[join.dataset_id].replace("'", "''")
            from_clause += f" {join.join_type.upper()} JOIN read_csv_auto('{join_path}') AS t{idx} ON t0.{_validate_identifier(join.left_key, allowed_cols)} = t{idx}.{_validate_identifier(join.right_key, allowed_cols)}"
    else:
        from_clause = f"read_csv_auto('{safe_path}')"

    where_clause, params = _build_where_clause(plan.filters, allowed_cols)

    group_parts: list[str] = []
    for dim in plan.dimensions:
        group_parts.append(f'"{dim}"')
    if plan.intent.value == "trend" and plan.time_column:
        group_parts.append("time_period")

    group_clause = (" GROUP BY " + ", ".join(group_parts)) if group_parts else ""

    order_clause = ""
    if plan.sort:
        order_parts = []
        for s in plan.sort:
            direction = "DESC" if s.direction.upper() == "DESC" else "ASC"
            safe_field = re.sub(r"[^A-Za-z0-9_]", "_", s.field)
            order_parts.append(f'"{safe_field}" {direction}')
        order_clause = " ORDER BY " + ", ".join(order_parts)

    limit_clause = f" LIMIT {plan.limit}"

    sql = f"SELECT {', '.join(select_parts)} FROM {from_clause}{where_clause}{group_clause}{order_clause}{limit_clause}"
    return sql, params
