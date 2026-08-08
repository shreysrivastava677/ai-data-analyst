"""Shared fixtures for the current SQLAlchemy/Alembic backend."""

import os
import tempfile
from pathlib import Path

import pytest


TEST_ROOT = Path(tempfile.mkdtemp(prefix="ai-data-analyst-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_ROOT / 'metadata.db'}"
os.environ["UPLOAD_DIR"] = str(TEST_ROOT / "uploads")
os.environ["ARTIFACT_DIR"] = str(TEST_ROOT / "artifacts")
os.environ["DATASET_BUCKET"] = ""
os.environ["APP_API_KEY"] = ""
os.environ["SERVICE_API_KEY"] = ""


@pytest.fixture(autouse=True, scope="session")
def migrated_database():
    from alembic import command
    from alembic.config import Config
    from app.core.database import engine

    backend_dir = Path(__file__).resolve().parents[1]
    alembic_config = Config(str(backend_dir / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(backend_dir / "alembic"))
    command.upgrade(alembic_config, "head")
    yield
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_database(migrated_database):
    from sqlalchemy import text
    from app.core.database import engine

    with engine.begin() as connection:
        connection.execute(text("DELETE FROM datasets"))
        connection.execute(text("DELETE FROM sessions"))
    yield
