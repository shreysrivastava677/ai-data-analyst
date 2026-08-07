import pandas as pd
from app.contracts.analysis import AnalysisPlan

def generate_quality_report(df: pd.DataFrame, plan: AnalysisPlan) -> list[dict]:
    """Generates a data quality report outlining nulls and unique values."""
    findings = []
    
    if len(df) == 0:
        return findings
        
    for col in df.columns:
        null_count = int(df[col].isna().sum())
        null_pct = float(null_count / len(df) * 100)
        
        unique_count = int(df[col].nunique())
        unique_pct = float(unique_count / len(df) * 100)
        
        dtype = str(df[col].dtype)
        
        if null_pct > 0:
            findings.append({
                "type": "nulls",
                "column": col,
                "null_percentage": round(null_pct, 2),
                "description": f"Column '{col}' has {null_count} missing values ({null_pct:.2f}%)."
            })
            
        if unique_count == 1:
            findings.append({
                "type": "constant",
                "column": col,
                "description": f"Column '{col}' has only 1 unique value across all rows."
            })
            
        if dtype == 'object' and unique_pct < 5 and unique_count > 1:
            findings.append({
                "type": "categorical",
                "column": col,
                "description": f"Column '{col}' is highly categorical ({unique_count} distinct values)."
            })
            
    if not findings:
        findings.append({
            "type": "success",
            "description": "Data looks clean! No significant missing values or constant columns found."
        })
        
    return findings
