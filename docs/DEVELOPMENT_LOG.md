# Development Log

## 2026-12-09 — Session 1: Planning + Phase 0

**Done**
- Wrote the design documents: PRD, architecture, database schema, API design, testing strategy.
- Set up the project with uv (`pyproject.toml` + `uv.lock`), git, `.gitignore` and `.env.example`.
- Phase 0 code: typed settings (`app/core/config.py`), logging, Postgres engine, Qdrant client, `/health` and `/health/ready`, app factory with CORS.
- `docker-compose.yml`: Postgres 17 and Qdrant v1.20.0, both with health checks and named volumes. An init script creates the `research_agent_test` database.
- 13 tests: 10 unit and 3 integration.

**Verified by actually running it**
- Without `.env` or Docker: 10 passed, 3 integration tests skipped with a clear reason.
- With Docker: 13 passed, 96% coverage.
- Real server: `/health` 200, `/health/ready` 200, `/docs` 200, CORS header present.
- Outage drill: stopped Qdrant → `/health/ready` returned 503 with `qdrant: error: ResponseHandlingException`; restarted Qdrant → back to 200 without restarting the app.

**Problems and fixes**
| Problem | Root cause | Fix |
|---|---|---|
| Docker commands failed | Docker Desktop wasn't running | Started it (`open -a Docker`) |
| `touch tests/__init__.py` failed | Folder didn't exist yet | `mkdir -p` first |
| `StarletteDeprecationWarning: install httpx2` in tests | Starlette's test client moved to the `httpx2` package | Replaced the `httpx` dev dependency with `httpx2`; warning gone |
| Qdrant health check needed | The Qdrant image has no `curl` or `wget` | Health check uses bash's built-in `/dev/tcp` to call `/readyz` |
| Logs flooded with `httpx: HTTP Request ...` lines | The Qdrant client uses httpx, which logs each call at INFO | Raised the `httpx` logger to WARNING |

**Decisions**
- Sync SQLAlchemy (not async). Reason in ARCHITECTURE.md §3.
- `DATABASE_URL` has no default, so a missing secret fails at startup instead of silently using a guess.
- Readiness responses show only the exception type; full details go to the server log.

**Next:** Phase 1, PDF parsing with PyMuPDF and semantic chunking.
