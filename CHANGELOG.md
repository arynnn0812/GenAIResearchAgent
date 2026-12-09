# Changelog

Format based on [Keep a Changelog](https://keepachangelog.com/).

## [0.1.0] — 2026-12-09 — Phase 0: Foundations
### Added
- Design documents: PRD, architecture, database schema, API design, testing strategy.
- FastAPI app with an application factory, lifespan, CORS and logging.
- Typed settings from environment variables (pydantic-settings).
- `GET /health` (liveness) and `GET /health/ready` (Postgres + Qdrant readiness).
- Docker Compose: PostgreSQL 17 and Qdrant v1.20.0 with health checks; test database init script.
- Test suite: 10 unit and 3 integration tests.
