import pandas as pd
import numpy as np
from app.contracts.analysis import AnalysisPlan

def is_unsuitable_dimension(series: pd.Series, column_name: str) -> bool:
    name = str(column_name).lower()
    blocked_names = {"id", "url", "link", "image", "poster", "post", "transaction_id"}
    if any(word in name for word in blocked_names):
        return True
    
    non_null = series.dropna()
    if non_null.empty:
        return True
        
    uniqueness_ratio = non_null.nunique() / len(non_null)
    if uniqueness_ratio > 0.80:
        return True
        
    sample = non_null.astype(str).head(20)
    if sample.str.startswith(("http://", "https://")).mean() > 0.50:
        return True
        
    return False

def generate_insights(df: pd.DataFrame, plan: AnalysisPlan) -> list[dict]:
    """Deterministically generate business insights from the dataframe."""
    insights = []
    
    if len(df) == 0:
        return insights
        
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    target_cols = [m.column for m in plan.metrics] if plan.metrics else numeric_cols
    cols_to_check = [c for c in target_cols if c in numeric_cols and not c.lower().endswith("_id")]
    
    categorical_cols = df.select_dtypes(exclude=[np.number]).columns.tolist()
    
    valid_dims = []
    for col in categorical_cols:
        if not is_unsuitable_dimension(df[col], col):
            valid_dims.append(col)
            
    dims_to_check = [d for d in plan.dimensions if d in valid_dims] if plan.dimensions else valid_dims
    
    # Insight 1: Missingness
    for col in df.columns:
        null_count = df[col].isna().sum()
        if null_count > 0:
            pct = (null_count / len(df)) * 100
            if pct > 10:
                insights.append({
                    "type": "data_quality",
                    "description": f"Column '{col}' has {null_count} missing values ({pct:.1f}% of data)."
                })
                
    # Insight 2: Top / Bottom categories
    if dims_to_check and cols_to_check:
        dim = dims_to_check[0]
        metric = cols_to_check[0]
        
        if dim in df.columns and metric in df.columns and dim != metric:
            agg_df = df.groupby(dim)[metric].sum().reset_index()
            if len(agg_df) > 1:
                agg_df = agg_df.sort_values(by=metric, ascending=False)
                top = agg_df.iloc[0]
                bottom = agg_df.iloc[-1]
                
                total = agg_df[metric].sum()
                if total > 0:
                    top_pct = float((top[metric] / total) * 100)
                    insights.append({
                        "type": "concentration",
                        "description": f"Top {dim} is '{top[dim]}' with {metric} of {float(top[metric]):.2f} ({top_pct:.1f}% of total)."
                    })
                    
                insights.append({
                    "type": "extremes",
                    "description": f"Bottom {dim} is '{bottom[dim]}' with {metric} of {float(bottom[metric]):.2f}."
                })
                
    return insights[:5]
