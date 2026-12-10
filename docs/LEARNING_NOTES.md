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

### How a professional would debug "/health/ready returns 503" (Phase 0)
1. Read the response: which check failed, and with what exception type?
2. Read the server log: it holds the full error (e.g. `Connection refused` vs `password authentication failed`).
3. `docker compose ps`: is the container running and healthy?
4. `docker compose logs postgres`: what does the database itself say?
5. Compare `.env` `DATABASE_URL` with `POSTGRES_*`.

---

## Phase 1 — Parsing and semantic chunking

### 1. What a PDF really contains — `app/ingestion/parser.py`
A PDF is not a document of paragraphs; it is instructions to draw characters at
positions. "Lines" are visual. So extraction gives you:
- running headers and footers on every page,
- words split by hyphens at line ends,
- ligatures (one glyph "ﬁ" for "fi"),
- no text at all for scanned pages (they're images).

Our cleaning, in order: blocks in reading order → remove repeated top/bottom
blocks (only on documents with 3+ pages, only if they repeat on 60%+ of pages,
digits ignored so "Page 3" = "Page 4") → repair line-break hyphens → NFKC normalise.

**The hyphen problem shows why you test on real data.** The first rule ("always
join") passed every synthetic test, but on a real report it produced
"vectorsearch". The fix uses the *document itself* as evidence (`Vocabulary`):
is "vector-search" or "vectorsearch" written elsewhere? Are "vector" and
"search" both real words here? This is a common NLP trick: use corpus
statistics instead of a dictionary.

### 2. Custom exceptions — `app/ingestion/errors.py`
`IngestionError` is the parent; `InvalidPDFError`, `EncryptedPDFError`,
`NoTextLayerError` and `TooManyPagesError` are children. Callers can catch
the parent to handle every ingestion failure in one place (Phase 2 will turn it
into an HTTP 4xx), or a specific child when they need to. `raise ... from exc`
keeps the original error attached for debugging.

### 3. `with doc:` — resource management
PyMuPDF holds C memory. `with` guarantees `doc.close()` runs even if an
exception is raised inside the block. Same idea as `with open(...)`.

### 4. Embeddings — `app/rag/embedder.py`
- A model turns text into a vector (768 numbers for BGE-base). Similar meaning → similar direction.
- **Cosine similarity** = cos of the angle between vectors. After **L2-normalising** (length 1), it's just the dot product `a @ b`. That's why we normalise.
- **Tokens ≠ words.** Models read sub-word tokens ("embeddings" → "em", "##bed", "##ding", "##s"). BGE reads at most 512, and the rest is *silently truncated*. So we count with the model's own tokenizer and cap chunks at 400.
- **Query prefix:** BGE was trained with an instruction in front of short queries. Queries get it; documents don't.
- **Lazy import:** `import torch` takes seconds, so it's imported inside `BGEEmbedder.__init__`, not at module top.

### 5. Protocols and test doubles
`class Embedder(Protocol)` says "anything with `embed_documents`,
`embed_query`, `count_tokens` and `dimension`". `BGEEmbedder` and the test's
`KeywordEmbedder` both fit, without inheriting from anything. This is
**structural typing** ("duck typing", checked by type checkers). The fake makes
vectors from topic keywords, so tests know *exactly* where topics change. A real
model can't give that certainty, and needs 440 MB and seconds per test.

### 6. Semantic chunking — `app/ingestion/chunker.py`
1. Embed each sentence with one neighbour on each side (`buffer_size=1`): single short sentences are noisy.
2. `distance[i] = 1 - similarity(i, i+1)`: how much the topic moves between neighbours.
3. Cut where the distance is above the **90th percentile** *of this document*. A fixed threshold (e.g. 0.3) would cut too much in one document and too little in another; a percentile adapts.
4. Too big? Recursively split at the largest internal shift (**recursion**: the function calls itself on each half until every piece fits).
5. Too small? Merge into the neighbour with the smaller boundary distance (the more similar one), but only if it still fits.

Fixed-size chunking with overlap is the baseline. In Phase 11 we'll measure
whether semantic chunking actually retrieves better. That's a claim to prove, not assume.

### 7. Test layers in this phase
| Layer | Example | Speed |
|---|---|---|
| Pure function | `clean_block`, `split_sentences` | microseconds |
| Component with fake | `SemanticChunker` + `KeywordEmbedder` | milliseconds |
| Generated real input | PDFs built in memory with PyMuPDF | milliseconds |
| Real model (`-m slow`) | BGE dimension, similarity, real chunking | ~20 s |
| Manual inspection | `scripts/inspect_chunks.py` on a real PDF | found 2 bugs the tests missed |

### 8. Debugging a hang (what happened this session)
Symptom: tests froze with no output. Steps:
1. A hang with no CPU use means *waiting*, not looping. `ps` showed state `S` (sleeping).
2. `sample <pid>` (macOS stack sampler) showed `read()` inside a Python `import`.
3. `lsof -p <pid>` showed *which* file: a pytest file inside `.venv`.
4. `ls -lO` showed the flag `dataless`: iCloud had offloaded it.
5. Root cause: project inside iCloud-synced Desktop with "Optimize Storage". Fix: move the project out of iCloud.
Lesson: keep code in a non-synced folder and back it up with git/GitHub, not with a file-sync service.
