from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
import uuid
import os
import tempfile
from pathlib import Path
from sqlalchemy.orm import Session
from sqlalchemy import text
import duckdb
import json
from google.cloud import storage
from app.core.database import get_db
from app.core.config import settings

router = APIRouter()

@router.post("/{session_id}/upload")
def upload_dataset(session_id: str, file: UploadFile = File(...), db: Session = Depends(get_db)):
    # Verify session exists
    session = db.execute(text("SELECT * FROM sessions WHERE session_id = :sid"), {"sid": session_id}).mappings().fetchone()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    file_count = db.execute(
        text("SELECT COUNT(*) FROM datasets WHERE session_id = :sid"), {"sid": session_id}
    ).scalar()
    if file_count >= settings.MAX_FILES_PER_SESSION:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum of {settings.MAX_FILES_PER_SESSION} files per session reached.",
        )

    dataset_id = str(uuid.uuid4())
    bucket_name = settings.DATASET_BUCKET
    original_filename = os.path.basename(file.filename or "dataset.csv")
    file_content = None
    
    max_bytes = settings.MAX_FILE_SIZE_MB * 1024 * 1024
    bytes_written = 0
    
    fd, temp_path = tempfile.mkstemp(suffix=".csv")
    try:
        with os.fdopen(fd, "wb") as buffer:
            for chunk in iter(lambda: file.file.read(1024 * 1024), b""):
                bytes_written += len(chunk)
                if bytes_written > max_bytes:
                    buffer.close()
                    raise HTTPException(
                        status_code=400,
                        detail=f"File exceeds the maximum allowed size of {settings.MAX_FILE_SIZE_MB}MB.",
                    )
                buffer.write(chunk)
                
        # Basic DuckDB profiling
        conn = None
        try:
            safe_path = temp_path.replace("'", "''")
            conn = duckdb.connect(database=':memory:')
            preview_df = conn.execute(f"SELECT * FROM read_csv_auto('{safe_path}') LIMIT 5").fetchdf()
            schema_info = [{"name": col, "type": str(dtype)} for col, dtype in preview_df.dtypes.items()]
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to process CSV: {str(e)}")
        finally:
            if conn is not None:
                conn.close()
                
        # Upload to GCS if configured
        if bucket_name:
            try:
                storage_client = storage.Client()
                bucket = storage_client.bucket(bucket_name)
                blob_name = f"{session_id}/{dataset_id}.csv"
                blob = bucket.blob(blob_name)
                blob.upload_from_filename(temp_path)
                storage_object_path = f"gs://{bucket_name}/{blob_name}"
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Failed to upload to GCS: {str(e)}")
        else:
            # Persist the upload in the database when object storage is not
            # configured. Render instances have ephemeral filesystems, so a
            # local-only path would break every dataset after a restart.
            file_content = Path(temp_path).read_bytes()
            storage_object_path = f"db://{dataset_id}"
            
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)
            
    # Store in DB
    db.execute(
        text("""INSERT INTO datasets
           (dataset_id, session_id, original_filename, storage_object_path, size_bytes, schema_json, profile_json, file_content)
           VALUES (:did, :sid, :name, :path, :size, :schema, :prof, :content)"""),
        {
            "did": dataset_id,
            "sid": session_id,
            "name": original_filename,
            "path": storage_object_path,
            "size": bytes_written,
            "schema": json.dumps(schema_info),
            "prof": "{}",
            "content": file_content,
        }
    )
    db.commit()
    
    return {
        "dataset_id": dataset_id,
        "original_filename": original_filename,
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
