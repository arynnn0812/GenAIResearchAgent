# Changelog

Format based on [Keep a Changelog](https://keepachangelog.com/).

## [0.2.0] — 2026-12-10 — Phase 1: Parsing and semantic chunking
### Added
- PDF parser (PyMuPDF): per-page text, header/footer removal, vocabulary-based hyphen repair, Unicode normalisation, typed ingestion errors.
- Rule-based sentence splitter that rejoins sentences split by page breaks.
- `BGEEmbedder` (BAAI/bge-base-en-v1.5, 768-dim) behind an `Embedder` protocol.
- `SemanticChunker` and the `FixedSizeChunker` baseline; `prepare_document()` pipeline.
- `scripts/inspect_chunks.py` for manual inspection.
- 53 new tests, plus 6 slow real-model tests (`pytest -m slow`).

### Changed
- Project moved from `~/Desktop` to `~/Projects` (iCloud offloading caused hangs).

## [0.1.0] — 2026-12-09 — Phase 0: Foundations
### Added
- Design documents: PRD, architecture, database schema, API design, testing strategy.
- FastAPI app with an application factory, lifespan, CORS and logging.
- Typed settings from environment variables (pydantic-settings).
- `GET /health` (liveness) and `GET /health/ready` (Postgres + Qdrant readiness).
- Docker Compose: PostgreSQL 17 and Qdrant v1.20.0 with health checks; test database init script.
- Test suite: 10 unit and 3 integration tests.
