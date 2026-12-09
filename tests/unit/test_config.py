"""Settings validation: bad configuration must fail loudly at startup."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings

DB_URL = "postgresql+psycopg://u:p@localhost:5432/db"


def test_defaults_and_cors_parsing():
    settings = Settings(
        _env_file=None,
        database_url=DB_URL,
        cors_origins=" http://a.com , http://b.com ,",
    )
    assert settings.cors_origins_list == ["http://a.com", "http://b.com"]
    assert str(settings.qdrant_url) == "http://localhost:6333/"


def test_database_url_is_required(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValidationError, match="database_url"):
        Settings(_env_file=None)


def test_rejects_unknown_environment():
    with pytest.raises(ValidationError, match="environment"):
        Settings(_env_file=None, database_url=DB_URL, environment="staging")


def test_rejects_qdrant_url_without_scheme():
    with pytest.raises(ValidationError, match="qdrant_url"):
        Settings(_env_file=None, database_url=DB_URL, qdrant_url="localhost:6333")


def test_environment_variables_are_read(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    settings = Settings(_env_file=None)
    assert settings.log_level == "DEBUG"
    assert settings.database_url == DB_URL
