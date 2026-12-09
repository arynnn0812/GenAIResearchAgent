# API Documentation

Interactive docs are generated automatically at `http://localhost:8000/docs`
once the server runs. This file is the design reference and the status tracker.

All routes except `/health*` and `/auth/*` require `Authorization: Bearer <token>`.

| Method | Path | Purpose | Phase | Status |
|---|---|---|---|---|
| GET | `/health` | Liveness: the process is up | 0 | ✅ implemented |
| GET | `/health/ready` | Readiness: Postgres and Qdrant reachable | 0 | ✅ implemented |
| POST | `/auth/register` | Create account → token | 8 | planned |
| POST | `/auth/login` | Log in → token | 8 | planned |
| POST | `/documents` | Upload a PDF (multipart `file`) | 2 | planned |
| GET | `/documents` | List my documents | 2 | planned |
| DELETE | `/documents/{id}` | Delete document, pages and vectors | 2 | planned |
| POST | `/ask` | Simple RAG answer (baseline, no agent) | 4 | planned |
| POST | `/chat` | Agent answer `{answer, sources, trace, conversation_id}` | 6 | planned |
| POST | `/chat/stream` | Agent steps as Server-Sent Events | 8 | planned |
| GET | `/conversations` | List my conversations | 7 | planned |
| GET | `/conversations/{id}` | Messages of one conversation | 7 | planned |

## Implemented

### `GET /health`
Returns `200 {"status": "ok", "app": "GenAI Research Agent", "environment": "development"}`.
Never touches a database, so load balancers can call it cheaply.

### `GET /health/ready`
Checks each dependency and reports it.
- `200 {"status": "ready", "checks": {"postgres": "ok", "qdrant": "ok"}}`
- `503 {"status": "not_ready", "checks": {"postgres": "error: ...", "qdrant": "ok"}}`

## Error format
FastAPI's default: `{"detail": "<message>"}`, plus a status code
(400 bad input, 401 not logged in, 404 not found or not yours, 413 file too large,
415 wrong file type, 422 validation error, 503 dependency down).
