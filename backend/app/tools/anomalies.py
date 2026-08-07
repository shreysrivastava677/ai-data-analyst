import pandas as pd
import numpy as np
from app.contracts.analysis import AnalysisPlan

def detect_anomalies(df: pd.DataFrame, plan: AnalysisPlan) -> list[dict]:
    """Detect anomalies in the dataframe using IQR method."""
    findings = []
    
    if len(df) == 0:
        return findings
        
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    target_cols = [m.column for m in plan.metrics] if plan.metrics else numeric_cols
    cols_to_check = [c for c in target_cols if c in numeric_cols and not c.lower().endswith("_id")]
    
    for col in cols_to_check:
        if df[col].count() < 10:
            continue
            
        q1 = df[col].quantile(0.25)
        q3 = df[col].quantile(0.75)
        iqr = q3 - q1
        
        if iqr == 0:
            continue
            
        lower_bound = q1 - 1.5 * iqr
        upper_bound = q3 + 1.5 * iqr
        
        anomalies = df[(df[col] < lower_bound) | (df[col] > upper_bound)]
        
        for idx, row in anomalies.iterrows():
            context_parts = []
            for dim in plan.dimensions:
                if dim in df.columns:
                    context_parts.append(f"{dim}={row[dim]}")
                    
            context_str = f" ({', '.join(context_parts)})" if context_parts else ""
            
            # Bug 7 Fix: Safe float conversion to handle numpy types and edge cases
            # Bug 14 Fix: Convert numpy types to native Python types for JSON serialization
            val = float(row[col])
            lb = float(lower_bound)
            ub = float(upper_bound)
            
            findings.append({
                "type": "outlier",
                "column": col,
                "value": val,
                "expected_range": f"[{lb:.2f}, {ub:.2f}]",
                "description": f"Found anomalous {col} of {val:.2f}{context_str}. Expected range was {lb:.2f} to {ub:.2f}.",
                "row_index": int(idx)
            })
            
            if len(findings) >= 5:
                break
        if len(findings) >= 5:
            break
            
    return findings
