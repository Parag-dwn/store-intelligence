# PROMPT: Create shared pytest fixtures for testing the FastAPI endpoints with a temporary test database.
# CHANGES MADE: Implemented pytest fixtures in tests/conftest.py that dynamically patch DB_PATH, run database initialization, and clean up the test database file after the session.

import pytest
import asyncio
from pathlib import Path
from unittest.mock import patch

# Force test database path
TEST_DB_PATH = Path("test_store_intelligence.db")

@pytest.fixture(scope="session", autouse=True)
def mock_db_path():
    # Patch the database path at the module level
    with patch("app.database.DB_PATH", TEST_DB_PATH):
        yield

@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

@pytest.fixture(scope="function", autouse=True)
def setup_test_db():
    # Ensure a fresh db path
    with patch("app.database.DB_PATH", TEST_DB_PATH):
        from app.database import init_db
        # Initialize DB tables
        import asyncio
        asyncio.run(init_db())
        yield
        
        # Clean up database file after test
        if TEST_DB_PATH.exists():
            try:
                TEST_DB_PATH.unlink()
            except PermissionError:
                pass
