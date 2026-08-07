import sqlglot
from sqlglot import exp
from typing import Set

def validate_sql(sql: str, allowed_paths: Set[str], max_limit: int = 1000) -> str:
    """
    Validates a SQL query against strict security policies for DuckDB execution.
    - Exactly one statement.
    - Only SELECT (and CTEs ending in SELECT).
    - No forbidden file access or extensions.
    - Result limits enforced.
    """
    try:
        statements = sqlglot.parse(sql, read="duckdb")
    except Exception as e:
        raise ValueError(f"Failed to parse SQL: {str(e)}")
        
    if not statements:
        raise ValueError("No SQL statements found.")
        
    if len(statements) != 1:
        raise ValueError("Query must contain exactly one SQL statement.")
        
    stmt = statements[0]
    
    if not isinstance(stmt, exp.Select):
        raise ValueError(f"Only SELECT statements are permitted. Found: {type(stmt).__name__}")
        
    import os
    norm_allowed = {os.path.normcase(os.path.abspath(p)) for p in allowed_paths}

    # Validate all functions
    for func in stmt.find_all(exp.Func):
        name = func.name.lower()
        if name in ("read_csv", "read_csv_auto", "read_parquet", "read_json", "read_json_auto"):
            args = func.expressions
            if not args:
                continue
            path_arg = args[0]
            if isinstance(path_arg, exp.Literal) and path_arg.is_string:
                path = path_arg.this
                if os.path.normcase(os.path.abspath(path)) not in norm_allowed:
                    raise ValueError(f"Unauthorized file access attempted: {path}")
        elif name in ("install", "load", "copy", "attach", "detach", "pragma"):
            raise ValueError(f"Prohibited function used: {name}")

    # Validate against forbidden node types
    for node in stmt.find_all(exp.Expression):
        if isinstance(node, (exp.Command, exp.Drop, exp.Create, exp.Insert, exp.Update, exp.Delete)):
            raise ValueError(f"Prohibited SQL operation used: {type(node).__name__}")
            
    # Enforce limit
    if stmt.args.get("limit"):
        limit_expr = stmt.args["limit"].expression
        if isinstance(limit_expr, exp.Literal) and limit_expr.is_int:
            val = int(limit_expr.this)
            if val > max_limit:
                stmt.args["limit"].set("expression", exp.Literal.number(max_limit))
    else:
        stmt.set("limit", exp.Limit(expression=exp.Literal.number(max_limit)))
        
    return stmt.sql(dialect="duckdb")
