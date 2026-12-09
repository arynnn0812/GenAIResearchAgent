"""Shared pytest setup.

pytest loads conftest.py automatically before any test. Fixtures defined here
are available to every test by just naming them as a parameter.
"""

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Unit tests must run on a fresh clone with no .env file. DATABASE_URL is a
# required setting, so give it a harmless placeholder in that case only
# (port 1: nothing listens there, so nothing can be touched by accident).
if "DATABASE_URL" not in os.environ and not (PROJECT_ROOT / ".env").exists():
    os.environ["DATABASE_URL"] = "postgresql+psycopg://placeholder:x@127.0.0.1:1/placeholder"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Tag every test under tests/integration/ with the `integration` marker,
    so `pytest -m "not integration"` runs only the unit tests."""
    for item in items:
        if "integration" in item.path.parts:
            item.add_marker(pytest.mark.integration)


@pytest.fixture
def app():
    from app.main import create_app

    application = create_app()
    yield application
    application.dependency_overrides.clear()


@pytest.fixture
def client(app) -> TestClient:
    """An HTTP client that calls the app in-process (no real server needed)."""
    return TestClient(app)
