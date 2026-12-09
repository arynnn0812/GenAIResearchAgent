"""PostgreSQL connection (SQLAlchemy engine).

The *engine* owns a pool of database connections. Creating one is expensive,
so we create it once (lru_cache) and share it. Sessions and ORM models are
added in Phase 2, when the first tables exist.

`pool_pre_ping=True` tests a pooled connection before using it, so a database
restart doesn't produce "connection closed" errors on the next request.
"""

from functools import lru_cache

from sqlalchemy import Engine, create_engine, text

from .config import get_settings


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        # psycopg option: give up connecting after N seconds instead of hanging.
        connect_args={"connect_timeout": settings.dependency_timeout_seconds},
    )


def check_database() -> None:
    """Raise an exception if PostgreSQL is not reachable."""
    with get_engine().connect() as conn:
        conn.execute(text("SELECT 1"))
