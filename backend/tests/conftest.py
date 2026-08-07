"""Shared test fixtures — initializes an isolated test database."""

import pytest
from pathlib import Path
from app.core import database, config


@pytest.fixture(autouse=True, scope="session")
def test_environment(tmp_path_factory):
    """Set up isolated test database and session directories.

    The FastAPI `on_event("startup")` handler that calls `init_db()` does NOT
    fire when using a bare `TestClient(app)` (only fires inside a
    `with TestClient(app)` context manager).  Rather than restructuring every
    test, we explicitly initialise the DB here in a session-scoped fixture.

    We also redirect DATA_DIR / SESSIONS_DIR to temp directories so tests
    never touch the dev database.
    """
    test_data_dir = tmp_path_factory.mktemp("data")
    test_sessions_dir = tmp_path_factory.mktemp("sessions")

    # Redirect storage to temp dirs
    config.settings.DATA_DIR = str(test_data_dir)
    config.settings.SESSIONS_DIR = str(test_sessions_dir)

    # Point the database module at the temp path and create tables
    database.db_path = test_data_dir / "metadata.db"
    database.init_db()

    yield
