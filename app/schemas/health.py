"""Response models for the health endpoints.

Declaring `response_model=...` on a route makes FastAPI validate what we return
and document the exact shape at /docs.
"""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: Literal["ok"]
    app: str
    environment: str


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    checks: dict[str, str]  # dependency name -> "ok" or "error: <ExceptionType>"
