import duckdb
import threading
import pandas as pd
import re
from fastapi import HTTPException

import functools

@functools.lru_cache(maxsize=50)
def _execute_cached(sql: str, params: tuple, memory_limit_gb: int, timeout_sec: int) -> pd.DataFrame:
    conn = duckdb.connect(database=":memory:")
    
    timer = None
    stop_event = threading.Event()
    
    try:
        conn.execute(f"PRAGMA memory_limit='{memory_limit_gb}GB'")
        
        def interrupt_timer():
            if not stop_event.wait(timeout_sec):
                try:
                    conn.interrupt()
                except Exception:
                    pass
                    
        timer = threading.Thread(target=interrupt_timer, daemon=True)
        timer.start()
        
        try:
            result = conn.execute(sql, list(params)).fetchdf()
            return result
        except duckdb.InterruptException:
            raise HTTPException(status_code=408, detail=f"Query execution timed out after {timeout_sec} seconds.")
        except Exception as e:
            err_str = str(e)
            err_str = re.sub(r'(/[a-zA-Z0-9_\.\-]+)+', '[REDACTED_PATH]', err_str)
            err_str = re.sub(r'[a-zA-Z]:\\[a-zA-Z0-9_\.\-\\]+', '[REDACTED_PATH]', err_str)
            raise HTTPException(status_code=400, detail=f"Execution error: {err_str}")
    finally:
        stop_event.set()
        if timer:
            timer.join(timeout=1.0)
        conn.close()

def execute_safe_query(sql: str, params: list, memory_limit_gb: int = 1, timeout_sec: int = 10) -> pd.DataFrame:
    """
    Executes a validated SQL query in a safe, memory-bounded, time-bounded DuckDB session.
    """
    return _execute_cached(sql, tuple(params), memory_limit_gb, timeout_sec)
