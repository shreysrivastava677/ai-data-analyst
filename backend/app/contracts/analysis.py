from enum import Enum
from pydantic import BaseModel, Field
from typing import Literal

class Intent(str, Enum):
    summary = "summary"
    aggregate = "aggregate"
    trend = "trend"
    rank = "rank"
    compare = "compare"
    correlation = "correlation"
    anomaly = "anomaly"
    insights = "insights"
    visualize = "visualize"
    quality = "quality"

class Aggregation(str, Enum):
    sum = "sum"
    avg = "avg"
    minimum = "min"
    maximum = "max"
    count = "count"
    count_distinct = "count_distinct"

class MetricSpec(BaseModel):
    column: str
    aggregation: Aggregation
    alias: str = ""

class FilterSpec(BaseModel):
    column: str
    operator: str = "eq"
    value: str = ""

class SortSpec(BaseModel):
    field: str
    direction: Literal["asc", "desc"] = "desc"

class JoinSpec(BaseModel):
    dataset_id: str
    left_key: str
    right_key: str
    join_type: Literal["inner", "left"] = "inner"

class AnalysisPlan(BaseModel):
    intent: Intent
    dataset_ids: list[str] = Field(default_factory=list)
    joins: list[JoinSpec] = Field(default_factory=list)
    metrics: list[MetricSpec] = Field(default_factory=list)
    dimensions: list[str] = Field(default_factory=list)
    filters: list[FilterSpec] = Field(default_factory=list)
    time_column: str = ""
    time_grain: str = ""
    sort: list[SortSpec] = Field(default_factory=list)
    limit: int = Field(default=100, ge=1, le=1000)
    chart_preference: str | None = Field(default=None, description="Optional. The user's requested chart type, e.g., 'pie', 'bar', 'line', 'scatter'.")

class ChartSpec(BaseModel):
    chart_type: Literal["bar", "line", "pie", "scatter", "histogram"]
    x: str
    y: str | None = None
    color: str | None = None
    title: str
