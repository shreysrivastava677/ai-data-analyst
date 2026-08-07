import os
from pathlib import Path
from app.core.config import settings
import json
import logging
from datetime import datetime, timezone, timedelta
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session

db_url = settings.database_url
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://")

connect_args = {"check_same_thread": False} if "sqlite" in db_url else {}

engine = create_engine(
    db_url, 
    connect_args=connect_args,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=2,
    pool_recycle=300,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)



def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def delete_expired_sessions():
    """Deletes sessions, datasets, and CSV files older than TTL."""
    try:
        ttl_hours = settings.SESSION_TTL_HOURS
        cutoff = datetime.now(timezone.utc) - timedelta(hours=ttl_hours)
        
        with engine.begin() as conn:
            # Select old datasets to delete their files
            old_datasets = conn.execute(
                text("SELECT storage_object_path FROM datasets WHERE created_at < :cutoff"),
                {"cutoff": cutoff.isoformat()}
            ).mappings().fetchall()
            
            deleted_files = 0
            storage_client = None
            
            for row in old_datasets:
                file_path = row.get("storage_object_path")
                if file_path:
                    try:
                        if file_path.startswith("gs://"):
                            if not storage_client:
                                from google.cloud import storage
                                storage_client = storage.Client()
                            parts = file_path[5:].split("/", 1)
                            bucket_name = parts[0]
                            blob_name = parts[1]
                            bucket = storage_client.bucket(bucket_name)
                            blob = bucket.blob(blob_name)
                            if blob.exists():
                                blob.delete()
                                deleted_files += 1
                        elif os.path.exists(file_path):
                            os.remove(file_path)
                            deleted_files += 1
                    except Exception as e:
                        logging.warning(f"Could not delete old file {file_path}: {e}")
                        
            # Delete from datasets table
            result_ds = conn.execute(
                text("DELETE FROM datasets WHERE created_at < :cutoff"),
                {"cutoff": cutoff.isoformat()}
            )
            deleted_datasets = result_ds.rowcount
            
            # Delete from sessions table
            result_ses = conn.execute(
                text("DELETE FROM sessions WHERE created_at < :cutoff"),
                {"cutoff": cutoff.isoformat()}
            )
            deleted_sessions = result_ses.rowcount
            
        if deleted_files > 0 or deleted_sessions > 0:
            logging.info(f"Cleanup task complete: Removed {deleted_sessions} sessions, {deleted_datasets} dataset records, and {deleted_files} physical CSV files.")
            
    except Exception as e:
        logging.error(f"Error during cleanup task: {e}")
