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
engine = create_engine(db_url, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def init_db():
    with engine.begin() as conn:
        # Sessions
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS sessions (
            session_id TEXT PRIMARY KEY,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            expires_at TIMESTAMP
        )
        """))
        
        # Datasets
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS datasets (
            dataset_id TEXT PRIMARY KEY,
            session_id TEXT,
            original_filename TEXT,
            file_path TEXT,
            schema_json TEXT,
            profile_json TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """))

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
                text("SELECT file_path FROM datasets WHERE created_at < :cutoff"),
                {"cutoff": cutoff.isoformat()}
            ).mappings().fetchall()
            
            deleted_files = 0
            for row in old_datasets:
                file_path = row["file_path"]
                if file_path and os.path.exists(file_path):
                    try:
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
