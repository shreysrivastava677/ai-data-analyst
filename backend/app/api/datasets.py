from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
import uuid
import os
from sqlalchemy.orm import Session
from sqlalchemy import text
import duckdb
import json
from app.core.database import get_db
from app.core.config import settings

router = APIRouter()

@router.post("/{session_id}/upload")
def upload_dataset(session_id: str, file: UploadFile = File(...), db: Session = Depends(get_db)):
    # Verify session exists
    session = db.execute(text("SELECT * FROM sessions WHERE session_id = :sid"), {"sid": session_id}).mappings().fetchone()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # --- Bug 5 Fix: Enforce MAX_FILES_PER_SESSION on the backend ---
    file_count = db.execute(
        text("SELECT COUNT(*) FROM datasets WHERE session_id = :sid"), {"sid": session_id}
    ).scalar()
    if file_count >= settings.MAX_FILES_PER_SESSION:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum of {settings.MAX_FILES_PER_SESSION} files per session reached.",
        )

    dataset_id = str(uuid.uuid4())
    session_dir = os.path.join(settings.upload_dir, session_id)
    if not os.path.exists(session_dir):
        os.makedirs(session_dir, exist_ok=True)
        
    file_path = os.path.join(session_dir, f"{dataset_id}.csv")
    
    # --- Bug 4 Fix: Enforce MAX_FILE_SIZE_MB during streaming ---
    max_bytes = settings.MAX_FILE_SIZE_MB * 1024 * 1024
    bytes_written = 0

    try:
        with open(file_path, "wb") as buffer:
            for chunk in iter(lambda: file.file.read(1024 * 1024), b""):
                bytes_written += len(chunk)
                if bytes_written > max_bytes:
                    buffer.close()
                    os.remove(file_path)
                    raise HTTPException(
                        status_code=400,
                        detail=f"File exceeds the maximum allowed size of {settings.MAX_FILE_SIZE_MB}MB.",
                    )
                buffer.write(chunk)
    except HTTPException:
        raise
    except Exception as e:
        if os.path.exists(file_path):
            os.remove(file_path)
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")

    # Basic DuckDB profiling
    # --- Bug 3 Fix: Escape single quotes in file_path ---
    # --- Bug 9 Fix: Properly close DuckDB connection ---
    conn = None
    try:
        safe_path = file_path.replace("'", "''")
        conn = duckdb.connect(database=':memory:')
        preview_df = conn.execute(f"SELECT * FROM read_csv_auto('{safe_path}') LIMIT 5").fetchdf()
        schema_info = [{"name": col, "type": str(dtype)} for col, dtype in preview_df.dtypes.items()]
    except Exception as e:
        os.remove(file_path)
        raise HTTPException(status_code=400, detail=f"Failed to process CSV: {str(e)}")
    finally:
        if conn is not None:
            conn.close()
        
    # Store in DB
    db.execute(
        text("""INSERT INTO datasets 
           (dataset_id, session_id, original_filename, file_path, schema_json, profile_json) 
           VALUES (:did, :sid, :name, :path, :schema, :prof)"""),
        {
            "did": dataset_id,
            "sid": session_id,
            "name": file.filename,
            "path": file_path,
            "schema": json.dumps(schema_info),
            "prof": "{}"
        }
    )
    db.commit()
    
    return {
        "dataset_id": dataset_id,
        "original_filename": file.filename,
        "schema": schema_info
    }

@router.get("/{session_id}")
def list_datasets(session_id: str, db: Session = Depends(get_db)):
    # Verify session exists
    session = db.execute(text("SELECT * FROM sessions WHERE session_id = :sid"), {"sid": session_id}).mappings().fetchone()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
        
    datasets = db.execute(text("SELECT dataset_id, original_filename, schema_json FROM datasets WHERE session_id = :sid"), {"sid": session_id}).mappings().fetchall()
    
    result = []
    for d in datasets:
        result.append({
            "dataset_id": d["dataset_id"],
            "original_filename": d["original_filename"],
            "schema": json.loads(d["schema_json"])
        })
    return {"datasets": result}
