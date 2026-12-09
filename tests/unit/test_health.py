"""Health endpoints, with dependency checks replaced by fakes (no Docker needed)."""

from app.api.routes.health import get_dependency_checks


def _ok() -> None:
    return None


def _broken() -> None:
    raise ConnectionError("connection to secret-host.internal:5432 refused")


def test_liveness(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"] == "GenAI Research Agent"


def test_ready_when_all_dependencies_ok(app, client):
    app.dependency_overrides[get_dependency_checks] = lambda: {"postgres": _ok, "qdrant": _ok}
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"postgres": "ok", "qdrant": "ok"}}


def test_not_ready_returns_503_and_names_the_failure(app, client):
    app.dependency_overrides[get_dependency_checks] = lambda: {"postgres": _broken, "qdrant": _ok}
    response = client.get("/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"] == {"postgres": "error: ConnectionError", "qdrant": "ok"}


def test_failure_details_are_not_leaked_to_the_client(app, client):
    app.dependency_overrides[get_dependency_checks] = lambda: {"postgres": _broken}
    response = client.get("/health/ready")
    assert "secret-host" not in response.text


def test_openapi_docs_are_served(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    assert "/health/ready" in response.json()["paths"]
