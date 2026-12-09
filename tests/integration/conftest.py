"""Integration tests talk to the real Postgres and Qdrant from docker compose.

If they aren't running, every integration test is SKIPPED with a reason,
instead of failing with a confusing connection error.
"""

import pytest

from app.core.database import check_database
from app.core.vector_db import check_qdrant


@pytest.fixture(scope="session", autouse=True)
def require_services() -> None:
    for name, check in (("Postgres", check_database), ("Qdrant", check_qdrant)):
        try:
            check()
        except Exception as exc:
            pytest.skip(f"{name} not reachable ({type(exc).__name__}). Run: docker compose up -d")
