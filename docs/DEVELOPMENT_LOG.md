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

---

## 2026-12-10 — Session 2: Phase 1 (parsing + semantic chunking)

**Done**
- `app/ingestion/parser.py`: PyMuPDF text blocks per page, header/footer removal, line-break hyphen repair decided by document vocabulary, NFKC normalisation, and clear errors for invalid, encrypted, scanned and too-long PDFs.
- `app/ingestion/sentences.py`: rule-based sentence splitter (abbreviations, decimals, initials) that rejoins sentences split by page breaks.
- `app/rag/embedder.py`: `BGEEmbedder` (BAAI/bge-base-en-v1.5, 768-dim, normalised, query prefix, real token counts), plus an `Embedder` Protocol so tests can use a fake.
- `app/ingestion/chunker.py`: `SemanticChunker` (percentile breakpoints, max split at the largest shift, merge of small chunks into the most similar neighbour) and the `FixedSizeChunker` baseline.
- `app/ingestion/pipeline.py`: `prepare_document()` ties it together.
- `scripts/inspect_chunks.py`: prints stats and chunks for any PDF.
- **Moved the project from ~/Desktop to ~/Projects** (see below).

**Verified**
- 66 tests in the default run (63 unit + 3 integration) and 6 slow tests with the real BGE model: all pass. Coverage 97%.
- Real 17-page report: semantic = 36 chunks (median 148 tokens, max 337, limit 400); fixed = 20 chunks (median 336). No chunk over the limit, no chunk starting mid-sentence, compound words intact.

**Problems and fixes**
| Problem | Root cause | Fix |
|---|---|---|
| Tests and the model load hung forever, sleeping in `read()` | Desktop is in iCloud with "Optimize Mac Storage": macOS had offloaded 2,858 venv files, plus git objects and source files ("dataless"); reading them blocked on iCloud | Diagnosed with `sample` (stack) and `lsof` (open file), then `ls -lO` showed the `dataless` flag. With the user's approval, fetched all files, then moved the project to `~/Projects` (not synced) and rebuilt the venv. Docker volumes were unaffected |
| PyMuPDF's `TEXT_DEHYPHENATE` flag did nothing in "blocks" mode | Flag only applies to some extraction modes | Wrote our own repair, checked by probing the API before relying on it |
| `test_merge_never_exceeds_max_tokens` failed | The test's own setup let the tiny chunk merge legally (10+1 ≤ 20) | Fixed the test so neither neighbour has room |
| Real PDF: "vector-search" became "vectorsearch" | Always joining line-break hyphens breaks real compounds (common in Word exports) | Vocabulary-based decision, plus the "continues a hyphen chain" rule |
| Real PDF: a sentence was cut across pages 9 and 10 | Sentences were split page by page | `document_sentences` rejoins an unfinished sentence when the next page starts in lowercase |
| SWIG `DeprecationWarning`s in test output | PyMuPDF's C bindings | Filtered those exact messages in `pyproject.toml` |

**Known limitations (accepted)**
- A few chunks can end slightly under `chunk_min_tokens` (55 vs 60): the span size is estimated, and a merge is skipped when it would exceed the max.
- Section boundaries are sometimes off by one line (e.g. a signature line joins the next section).
- Tables and the table of contents become plain text chunks. Fine for search, not structured.

**Next:** Phase 2, store chunks: Postgres tables (users, documents, document_pages) with Alembic, the Qdrant collection, and the upload/list/delete endpoints.
