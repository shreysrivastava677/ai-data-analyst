from pydantic import BaseModel, Field
from typing import Literal
from datetime import datetime

class ColumnSchema(BaseModel):
    name: str
    logical_type: Literal[
        "string", "integer", "float", "boolean", "date", "datetime", "unknown"
    ]
    nullable: bool

class ResultArtifact(BaseModel):
    artifact_id: str
    session_id: str
    source_dataset_ids: list[str]
    operation_type: str
    query_hash: str
    schema_info: list[ColumnSchema]
    row_count: int
    preview_rows: list[dict]
    result_location: str | None = None
    truncated: bool = False
    created_at: datetime
    expires_at: datetime
