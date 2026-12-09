# Learning Notes

Concepts explained in plain language, each tied to a file in this project.
New sections are added as each phase is built.

---

## Phase 0 — Project foundations

### 1. Why `uv` and `pyproject.toml`?
`pyproject.toml` lists the packages we **want** (`fastapi>=0.166`). `uv.lock`
records the **exact** versions that were installed, including dependencies of
dependencies. Anyone who runs `uv sync` gets the same versions, so "works on my
machine" problems go away. `uv run <cmd>` runs a command inside the project's
virtual environment (`.venv`) without activating it.

Dev dependencies (`pytest`, `httpx2`) are in a separate group, because the
production server doesn't need test tools.

### 2. Configuration and secrets — `app/core/config.py`
- **12-factor principle:** config lives in the environment, not in code. The same code runs locally, in tests and in production with different `.env` values.
- `Settings(BaseSettings)` reads environment variables whose names match the fields (`DATABASE_URL` → `database_url`) and **validates** them. `environment: Literal["development","test","production"]` rejects `"staging"`; `AnyHttpUrl` rejects `localhost:6333` without `http://`.
- **Fail fast:** `database_url` has no default, so starting without it crashes immediately with a clear error. That beats crashing on the first request an hour later.
- `@lru_cache` on `get_settings()` means "build it once, then return the same object", so `.env` isn't re-read on every request.
- `.env` is in `.gitignore`. `.env.example` (no real secrets) is committed as a template.

### 3. FastAPI basics — `app/main.py`, `app/api/routes/health.py`
- A **route** maps an HTTP method and path to a Python function: `@router.get("/health")`.
- **`response_model`** declares the response shape (a Pydantic model). FastAPI validates the output and documents it at `/docs` automatically.
- **Routers** (`APIRouter`) group related routes in their own file; `main.py` plugs them in with `include_router`. That keeps `main.py` small.
- **Application factory** (`create_app()`): a function that builds the app. Tests call it to get a fresh app each time.
- **Lifespan:** code before `yield` runs at startup, code after it at shutdown. Later phases will load the embedding model there, once.

### 4. Dependency injection with `Depends`
```python
def ready(response: Response, checks = Depends(get_dependency_checks)): ...
```
FastAPI calls `get_dependency_checks()` for us and passes in the result. The
benefit shows in tests: `app.dependency_overrides[get_dependency_checks] = lambda: {...fakes...}`
replaces the real Postgres/Qdrant checks with fake functions, so the 503 path
is tested without breaking a real database. Later phases inject the database
session and the current user the same way.

### 5. Liveness vs readiness
| | `/health` (liveness) | `/health/ready` (readiness) |
|---|---|---|
| Question | Is the process alive? | Can it serve real requests? |
| Touches DB? | No | Yes |
| If it fails, the platform… | restarts the container | stops sending traffic until it recovers |

Why separate them? If Postgres is down, restarting the API won't fix it. Readiness
reports "not ready" and recovers on its own, which the outage drill showed.

### 6. Connection pooling — `app/core/database.py`
Opening a Postgres connection takes a network round trip and authentication.
The SQLAlchemy **engine** keeps a **pool** of open connections and lends them out.
`pool_pre_ping=True` checks a connection is still alive before lending it.
`connect_timeout=3` makes a down database fail in 3 seconds instead of hanging.

### 7. CORS
Browsers block JavaScript on `http://localhost:5173` (React) from reading
responses from `http://localhost:8000` (API), because they're different
**origins**. The API opts in by sending `Access-Control-Allow-Origin`. We
verified this with an `OPTIONS` "preflight" request. CORS is enforced by
**browsers only**; `curl` ignores it, so it is not a security boundary for the API.

### 8. Docker Compose — `docker-compose.yml`
- **Image** = a packaged program (Postgres 17). **Container** = a running instance of it.
- **Ports** `"5432:5432"` = host port : container port.
- **Named volumes** (`postgres-data`) keep data when containers are removed. `docker compose down -v` deletes them.
- **Health checks** let `docker compose ps` show `healthy`, and later let the API container wait for the database.
- `/docker-entrypoint-initdb.d` scripts run **only on the first start** with an empty volume. That's why changing the password later needs `down -v`.
- Pinned image versions (`qdrant:v1.20.0`, not `latest`) keep the setup reproducible.

### 9. Testing — `tests/`
- **Fixtures** (`client`, `app` in `conftest.py`) are reusable setup, requested by naming them as test parameters.
- `TestClient` calls the app in-process, with no real server or port.
- **Unit vs integration:** unit tests fake the outside world and run anywhere in about a second. Integration tests use the real Postgres and Qdrant, and skip themselves if those aren't running.
- **Markers:** `pytest -m "not integration"` selects tests by tag.
- A test that checks the error message does **not** contain `secret-host` is a security test. It guards against leaking internal details.

### How a request flows (Phase 0)
`curl /health/ready` → uvicorn (the ASGI server) receives the HTTP request →
CORS middleware → FastAPI matches the route → resolves `Depends(get_dependency_checks)` →
runs `ready()` → `check_database()` borrows a pooled connection and runs `SELECT 1`,
then `check_qdrant()` makes an HTTP call to `GET /collections` → the result is
validated against `ReadinessResponse` → JSON is sent with status 200 or 503.

### How a professional would debug "/health/ready returns 503"
1. Read the response: which check failed, and with what exception type?
2. Read the server log: it holds the full error (e.g. `Connection refused` vs `password authentication failed`).
3. `docker compose ps`: is the container running and healthy?
4. `docker compose logs postgres`: what does the database itself say?
5. Compare `.env` `DATABASE_URL` with `POSTGRES_*`.
