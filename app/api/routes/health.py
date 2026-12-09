"""Health endpoints.

- /health        LIVENESS:  is the process running? Never touches a database.
- /health/ready  READINESS: can it do real work? Checks Postgres and Qdrant.

Orchestrators (Docker, Kubernetes, load balancers) use the two differently:
a failed liveness check means "restart me"; a failed readiness check means
"don't send me traffic yet".
"""

import logging
from collections.abc import Callable

from fastapi import APIRouter, Depends, Response, status

from ...core.config import Settings, get_settings
from ...core.database import check_database
from ...core.vector_db import check_qdrant
from ...schemas.health import HealthResponse, ReadinessResponse

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])

DependencyChecks = dict[str, Callable[[], None]]


def get_dependency_checks() -> DependencyChecks:
    """Which dependencies /health/ready checks.

    Provided through FastAPI's dependency injection (Depends) so tests can
    swap in fake checks with `app.dependency_overrides`, without a database.
    """
    return {"postgres": check_database, "qdrant": check_qdrant}


@router.get("/health", response_model=HealthResponse)
def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    return HealthResponse(status="ok", app=settings.app_name, environment=settings.environment)


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    responses={503: {"model": ReadinessResponse}},
)
def ready(
    response: Response,
    checks: DependencyChecks = Depends(get_dependency_checks),
) -> ReadinessResponse:
    results: dict[str, str] = {}
    for name, check in checks.items():
        try:
            check()
            results[name] = "ok"
        except Exception as exc:  # any failure means "not ready"
            # Full details go to the server log only. The HTTP response shows
            # just the exception type: error messages can contain hostnames or
            # connection strings that shouldn't be exposed publicly.
            logger.warning("Readiness check %s failed: %r", name, exc)
            results[name] = f"error: {type(exc).__name__}"

    all_ok = all(value == "ok" for value in results.values())
    if not all_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(status="ready" if all_ok else "not_ready", checks=results)
