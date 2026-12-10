# GenAI Research Agent

An agentic RAG research assistant. It answers multi-step research questions by
reasoning over **your uploaded PDFs** and **live web results**, choosing among
tools (document search, document reader, web search, calculator, memory
search), and citing every source.

**Stack:** Python · FastAPI · LangGraph · Google Gemini · Qdrant · BAAI BGE
embeddings + reranker · PostgreSQL + SQLAlchemy · MCP · RAGAS · Docker · Pytest

> **Status: in progress.** Phases 0–1 of 13 are complete: project skeleton,
> health checks, Postgres + Qdrant in Docker, PDF parsing and semantic chunking
> with BGE embeddings. See [PLAN.md](PLAN.md).

## Quick start
```bash
cp .env.example .env          # then set POSTGRES_PASSWORD and DATABASE_URL to match
docker compose up -d          # Postgres + Qdrant
uv sync                       # install Python dependencies
uv run uvicorn app.main:app --reload
```
Open http://localhost:8000/docs and http://localhost:8000/health/ready.
Full instructions: [docs/SETUP.md](docs/SETUP.md).

## Tests
```bash
uv run pytest            # 66 tests (integration tests skip if Docker is down)
uv run pytest -m slow    # 6 tests with the real BGE model (~440 MB download once)
```

## Try the chunker
```bash
uv run python -m scripts.inspect_chunks path/to/paper.pdf --show 5
```

## Documentation
| Document | Contents |
|---|---|
| [PLAN.md](PLAN.md) | Phase-by-phase roadmap and progress checklist |
| [docs/PRD.md](docs/PRD.md) | Problem, users, features, success metrics |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design, request flows, technology decisions |
| [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md) | PostgreSQL tables and the Qdrant collection |
| [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) | Endpoints and their status |
| [docs/SETUP.md](docs/SETUP.md) | Installation and troubleshooting |
| [docs/TESTING.md](docs/TESTING.md) | Test strategy and results |
| [docs/DEVELOPMENT_LOG.md](docs/DEVELOPMENT_LOG.md) | What was done each session, and the problems hit |
| [docs/LEARNING_NOTES.md](docs/LEARNING_NOTES.md) | Concepts explained, tied to this codebase |
| [docs/INTERVIEW_PREP.md](docs/INTERVIEW_PREP.md) | Interview questions and answers about this project |
| [CHANGELOG.md](CHANGELOG.md) | Version history |
