"""Shared fixtures for the current SQLAlchemy-based persistence layer."""

from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core import config, database


@pytest.fixture(autouse=True, scope="session")
def test_environment(tmp_path_factory):
    """Use an isolated SQLite database and upload directory for tests."""
    test_root = tmp_path_factory.mktemp("ai-data-analyst")
    database_path = test_root / "analyst.db"
    upload_dir = test_root / "uploads"
    artifact_dir = test_root / "artifacts"
    upload_dir.mkdir()
    artifact_dir.mkdir()

    database_url = f"sqlite:///{database_path}"
    config.settings.database_url = database_url
    config.settings.upload_dir = Path(upload_dir)
    config.settings.artifact_dir = Path(artifact_dir)
    config.settings.DATASET_BUCKET = ""
    config.settings.APP_API_KEY = ""

    database.engine.dispose()
    test_engine = create_engine(
        database_url,
        connect_args={"check_same_thread": False},
    )
    database.engine = test_engine
    database.SessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
    )

    with test_engine.begin() as connection:
        connection.execute(
            text(
                """
                CREATE TABLE sessions (
                    session_id VARCHAR(36) PRIMARY KEY,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    expires_at DATETIME
                )
                """
            )
        )
        connection.execute(
            text(
                """
                CREATE TABLE datasets (
                    dataset_id VARCHAR(36) PRIMARY KEY,
                    session_id VARCHAR(36),
                    original_filename VARCHAR(255),
                    storage_object_path TEXT,
                    size_bytes BIGINT,
                    schema_json TEXT,
                    profile_json TEXT,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(session_id) REFERENCES sessions(session_id)
                )
                """
            )
        )

    yield

    test_engine.dispose()


@pytest.fixture(autouse=True)
def clean_database():
    """Prevent records created by one test from leaking into another."""
    with database.engine.begin() as connection:
        connection.execute(text("DELETE FROM datasets"))
        connection.execute(text("DELETE FROM sessions"))
    yield
