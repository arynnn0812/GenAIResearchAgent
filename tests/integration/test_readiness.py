"""Readiness against the real services."""

from app.core.database import get_engine
from sqlalchemy import text


def test_ready_with_real_services(client):
    response = client.get("/health/ready")
    assert response.status_code == 200, response.text
    assert response.json() == {"status": "ready", "checks": {"postgres": "ok", "qdrant": "ok"}}


def test_postgres_version_is_17():
    with get_engine().connect() as conn:
        version = conn.execute(text("SHOW server_version")).scalar_one()
    assert version.startswith("17")


def test_test_database_was_created_by_init_script():
    with get_engine().connect() as conn:
        names = conn.execute(text("SELECT datname FROM pg_database")).scalars().all()
    assert "research_agent_test" in names
