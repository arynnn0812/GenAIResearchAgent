# Architecture & System Design

## 1. Big picture

```
                         ┌──────────────────────────────────────────────┐
  Browser (React UI) ───►│ FastAPI  (app/main.py)                        │
  or curl / MCP client   │  ├─ auth routes      JWT, bcrypt              │
                         │  ├─ documents routes upload / list / delete   │
                         │  └─ chat routes ─────► LangGraph agent         │
                         └───────────┬───────────────┬──────────────────┘
                                     │               │
            ┌────────────────────────┘               │ tool calls
            ▼                                        ▼
   ┌─────────────────┐   ┌────────────────────────────────────────────────┐
   │ Ingestion        │   │ Tools                                          │
   │ PyMuPDF → pages  │   │  document_search ─► retriever ─► Qdrant + BGE  │
   │ semantic chunker │   │  document_reader ─► Postgres (page text)       │
   │ BGE embeddings   │   │  memory_search   ─► Postgres (messages)        │
   └───────┬─────────┘   │  web_search      ─► Tavily API                 │
           │             │  calculator      ─► safe AST evaluator         │
           ▼             │  (MCP tools)     ─► fetch MCP server           │
   ┌──────────────┐      └────────────────────────────────────────────────┘
   │ Qdrant        │ vectors + payload (user_id, doc_id, page)
   └──────────────┘
   ┌──────────────┐
   │ PostgreSQL    │ users, documents, pages, conversations, messages
   └──────────────┘
                 Gemini API ◄── agent node (reasoning + tool choice)

   Separate process: app/mcp_server  (exposes document tools over MCP)
```

## 2. Request flows

### Upload (`POST /documents`)
1. JWT verified → `user_id`.
2. File checked (type, size) and saved.
3. PyMuPDF extracts text per page → stored in `document_pages`.
4. Semantic chunker splits text into chunks that keep page ranges.
5. BGE embeds each chunk (768 numbers each).
6. Chunks are upserted into Qdrant with payload `{user_id, doc_id, page_start, page_end, text}`.
7. `documents.status` = `ready`.

### Chat (`POST /chat`)
1. JWT → `user_id`. Load the conversation history from Postgres.
2. Run the LangGraph graph:
   - **agent node**: Gemini sees the question, history and tool descriptions, and replies with either tool calls or a final answer.
   - **tools node**: runs the requested tools; results (with sources) go back into the state.
   - Loop until there are no tool calls or the step limit is hit.
   - **finalize node**: attach collected sources and format citations.
3. Save the user message, tool calls and answer to Postgres.
4. Return `{answer, sources, trace}`.

## 3. Key design decisions

| Decision | Choice | Why | Alternative rejected |
|---|---|---|---|
| Web framework | FastAPI | Typed, async-capable, auto OpenAPI docs, industry standard for Python ML APIs | Flask (no typing/validation built in), Django (too heavy) |
| Agent framework | LangGraph | Explicit graph = explainable control flow, step limits, checkpointing | Plain LangChain AgentExecutor (legacy, less control); hand-written loop (fine but reinvents state handling) |
| LLM | Gemini | Generous free tier, good tool calling, résumé requirement | OpenAI (paid only) |
| Embeddings | BGE-base, local | Free, strong retrieval quality, 768-dim, no API cost per chunk | Gemini embeddings API (rate limits, cost) |
| Vector DB | Qdrant | Fast, payload filtering for user isolation, runs in Docker, has a dashboard | Chroma (simpler but less production-like), pgvector (fine, but one DB doing two jobs) |
| Relational DB | PostgreSQL + SQLAlchemy 2.0 | Real relationships (users → conversations → messages), full-text search, migrations with Alembic | SQLite (no concurrent writes, weaker full-text), MongoDB (data is relational) |
| DB access style | **Sync** SQLAlchemy + psycopg 3 | Simpler to learn and test; FastAPI runs `def` endpoints in a thread pool so the server still handles concurrent requests | Async SQLAlchemy (more moving parts; worth it only at high concurrency) |
| Package manager | uv + `pyproject.toml` | Very fast installs, lockfile for reproducible builds | pip + requirements.txt (no lockfile) |
| Config | pydantic-settings | Settings validated and typed at startup; fails fast on bad config | `os.getenv` scattered around the code |

## 4. Module boundaries (who may import whom)

```
api/routes  ──► services (ingestion, rag, agent, memory)  ──► core (config, logging, db)
tools       ──► rag, memory                                ──► core
agent       ──► tools                                      ──► core
mcp_server  ──► tools
```
Routes never talk to Qdrant or SQL directly; they call a service. This keeps
HTTP concerns (status codes, auth) separate from business logic, and makes
services testable without HTTP.

## 5. Security model
- Identity only from a verified JWT. `user_id` is injected into tools by code, **never** taken from LLM output.
- Every Qdrant search has a `user_id` filter; every SQL query filters by `user_id`.
- Calculator uses an AST whitelist (numbers and arithmetic operators only).
- Tool outputs are size-limited to protect the LLM context and cost.
- Web content is treated as untrusted text (prompt-injection risk is documented in the interview prep notes).

## 6. Phase status
See the checklist in [`../PLAN.md`](../PLAN.md).
