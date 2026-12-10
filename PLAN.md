# GenAI Research Agent — Build Plan

An agentic research assistant. It reasons over **uploaded documents** and **live
web results** to give **source-grounded answers** to multi-step research
questions.

This plan is ordered so that **every phase ends with something that runs and is
tested**. Each résumé bullet becomes true at a specific phase (see the table at
the end). Until a phase is done, don't claim it.

---

## Target stack

| Area | Choice | Notes |
|---|---|---|
| Language | Python 3.11+ | |
| API | FastAPI + Pydantic v2 | Typed requests and responses, docs at `/docs` |
| Agent | LangGraph | A graph with state, tool calling and a step limit |
| LLM | Google Gemini API (`langchain-google-genai`) | Model name set in config (a Flash model for dev, since it's cheap) |
| PDF parsing | PyMuPDF (`pymupdf`) | Keeps page numbers and handles layout better than pypdf |
| Embeddings | `BAAI/bge-base-en-v1.5` (768-dim) | Runs locally through sentence-transformers |
| Reranker | `BAAI/bge-reranker-base` (cross-encoder) | |
| Vector DB | Qdrant (Docker) | Payload filtering by `user_id` / `doc_id` |
| Memory store | PostgreSQL + SQLAlchemy 2.0 (+ Alembic) | Conversations, messages and memory notes |
| Web search | Tavily API (or DuckDuckGo as a free fallback) | |
| MCP | Official `mcp` Python SDK (FastMCP) + `langchain-mcp-adapters` | |
| Evaluation | RAGAS | Faithfulness, answer relevancy, context precision and recall |
| Testing | Pytest | LLM, embedder and web search stubbed for offline tests |
| Packaging | Docker + Docker Compose | api + qdrant + postgres (+ mcp server) |

**Reuse from RAGStudentQA:** config pattern (`pydantic-settings`), JWT auth,
the citation de-dup logic, test stubbing approach, and Docker layout. Don't
copy the pipeline itself: the parser, embedder, vector DB and LLM all change.

---

## Folder structure (created in Phase 0)

```
GenAIResearchAgent/
├── app/
│   ├── main.py                  # FastAPI app, routers, /health
│   ├── core/config.py           # all settings from .env
│   ├── api/routes/              # documents, chat, conversations
│   ├── ingestion/               # parser.py, chunker.py
│   ├── rag/                     # embedder.py, vector_store.py, reranker.py, retriever.py
│   ├── tools/                   # web_search, calculator, doc_search, doc_reader, memory_search
│   ├── agent/                   # state.py, graph.py, prompts.py
│   ├── memory/                  # models.py, repository.py, db.py
│   ├── mcp_server/              # custom MCP server (FastMCP)
│   └── schemas/                 # Pydantic request/response models
├── eval/                        # RAGAS dataset + run_eval.py + results/
├── tests/
├── alembic/
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
└── README.md
```

---

## Phase 0 — Project setup  *(½ day)*

**Goal:** an empty but runnable skeleton.

- `git init`, `.gitignore` (`.env`, `.venv`, `data/`, `__pycache__`), venv, `requirements.txt`
- `app/core/config.py` with all settings (Gemini key, Qdrant URL, Postgres URL, model names, chunk sizes, top-k)
- `app/main.py` with `/health`
- `docker-compose.yml` running **only Qdrant + Postgres** for now (the API runs locally)
- `pytest` set up with one test for `/health`

**Done when:** `uvicorn app.main:app` serves `/health`, `docker compose up` starts Qdrant (port 6333) and Postgres, and `pytest` passes.

---

## Phase 1 — PDF parsing + semantic chunking  *(1–2 days)*

**Goal:** turn a PDF into clean chunks with page metadata.

- `parser.py`: PyMuPDF reads each page and returns `[{page, text}]`. Strip repeated headers and footers, fix hyphenated line breaks, and reject PDFs with no text layer.
- `chunker.py`: **semantic chunking**.
  1. Split into sentences.
  2. Embed each sentence with BGE.
  3. Start a new chunk where the cosine similarity between neighbouring sentences drops below a threshold (or a percentile breakpoint).
  4. Enforce min and max chunk size (≤ ~400 tokens, because BGE reads at most 512).
- Each chunk keeps `doc_id`, `page_start`, `page_end`, `chunk_index` and `text`.
- Keep a simple fixed-size chunker as a **baseline**, for comparison in Phase 11.

**Tests:** page numbers preserved, no chunk over the max size, empty or scanned PDF rejected.
**Done when:** a sample paper turns into sensible chunks you can print and read.

---

## Phase 2 — Embeddings + Qdrant  *(1 day)*

**Goal:** store and search chunks by meaning.

- `embedder.py`: `BAAI/bge-base-en-v1.5`, normalized vectors, dimension 768. BGE recommends a query prefix, `"Represent this sentence for searching relevant passages: "`, on queries only.
- `vector_store.py`: create the collection (size 768, cosine distance), upsert chunks with their payload (`user_id`, `doc_id`, `filename`, `page`), search with a `user_id` filter, and delete by `doc_id`.
- `POST /documents` (upload → parse → chunk → embed → upsert), `GET /documents`, `DELETE /documents/{id}`.

**Tests:** run against a real Qdrant (Docker) or Qdrant's in-memory mode (`QdrantClient(":memory:")`), with a stubbed embedder.
**Done when:** you can upload a PDF and see the points in the Qdrant dashboard (`localhost:6333/dashboard`).

---

## Phase 3 — Retrieval + BGE cross-encoder reranking  *(1 day)*

**Goal:** high-precision document search. This becomes the `document_search` tool.

- `retriever.py`: embed the query → get the top 20 candidates from Qdrant → rerank with `bge-reranker-base` → keep the top 5.
- Return chunks with `score`, `filename` and `page` for citations.
- Relevance threshold: below it, return "no relevant documents" (the same idea as in RAGStudentQA).

**Tests:** the reranker reorders correctly (stubbed scores), user isolation holds, the threshold works.
**Done when:** a script prints the reranked top 5 for a question, and they visibly improve on the raw vector order.

---

## Phase 4 — Gemini + grounded answers (non-agent baseline)  *(1 day)*

**Goal:** a working plain RAG answer before adding the agent. It becomes your comparison baseline.

- `ChatGoogleGenerativeAI` via `langchain-google-genai`, with temperature 0.
- Grounded prompt: answer only from the numbered context and cite `[1]`, `[2]`.
- `POST /ask` (simple RAG): retrieve → rerank → Gemini → answer + citations.

**Tests:** prompt building and citation mapping, with the LLM mocked.
**Done when:** you get a correct, cited answer about your uploaded PDF.

---

## Phase 5 — The 5 tools  *(2 days)*

**Goal:** five standalone, individually tested functions, each wrapped as a LangChain `@tool` with a clear docstring (the LLM picks tools based on that text).

| Tool | What it does |
|---|---|
| `web_search(query)` | Tavily search; returns title, URL and snippet for each of the top N results |
| `calculator(expression)` | **Safe** math evaluation (an AST-based evaluator or `numexpr`, **never `eval`**) |
| `document_search(query)` | The Phase 3 retriever; returns reranked chunks with citations |
| `document_reader(doc_id, page_start, page_end)` | Returns full page text, for when the agent needs more than a chunk |
| `memory_search(query)` | Stub for now; implemented in Phase 7 |

- Every tool returns structured, size-limited output and **never raises into the agent**; errors come back as text.
- Every result carries a `source` field, so the final answer can cite web URLs and document pages alike.

**Tests:** each tool on its own (Tavily mocked), plus calculator injection attempts such as `__import__('os')`.
**Done when:** all 5 tools can be called directly from a Python shell.

---

## Phase 6 — LangGraph agent  *(3–4 days, the core phase)*

**Goal:** an agent that plans, chooses tools, loops, and answers with sources.

- `state.py`: `AgentState` with `messages`, `sources`, `step_count` and `user_id`.
- `graph.py`, start with the standard pattern:
  ```
  START → agent (Gemini with bound tools) ──tool calls?──► tools (ToolNode) ─┐
                 ▲                                                          │
                 └──────────────────────────────────────────────────────────┘
                 └── no tool calls ──► finalize (format answer + citations) → END
  ```
- System prompt: break the question into steps, prefer documents for questions about uploaded files, use web search for current or outside facts, use the calculator for any arithmetic, and **cite every claim**.
- Guardrails: a maximum number of steps (e.g. 8), per-tool timeouts, and pass `user_id` through the state (never let the LLM choose another user's ID).
- Optional upgrade: add a **plan node** first (Gemini writes a plan, and the executor follows it). This is good to talk about in interviews.
- `POST /chat` runs the graph. Return the answer, sources, and a **trace** of the tool calls (shows the reasoning; great for demos and debugging).

**Tests:** a scripted fake LLM that emits set tool calls, to check routing, loop termination, the step limit, and that sources are collected.
**Done when:** a multi-step query works end to end, for example *"Compare the accuracy reported in my uploaded paper with the current state of the art, and compute the difference."* That one uses document search, web search and the calculator.

---

## Phase 7 — Persistent memory (PostgreSQL + SQLAlchemy)  *(2 days)*

**Goal:** the agent remembers past conversations and can search them.

- Tables (SQLAlchemy 2.0 models, Alembic migrations): `users`, `conversations`, `messages (role, content, tool_calls, created_at)`, `memories (user_id, content, embedding?, created_at)`.
- Save every turn. `POST /chat` takes a `conversation_id` and loads recent history into the state.
- `memory_search` tool: search the user's past messages and memories. Start with Postgres full-text search (`tsvector`). Optionally store memory embeddings in a separate Qdrant collection for semantic search.
- Optional: a LangGraph Postgres checkpointer (`langgraph-checkpoint-postgres`) for resumable threads.
- Endpoints: `GET /conversations`, `GET /conversations/{id}`.

**Tests:** repository CRUD against a test Postgres, and a follow-up question that only makes sense with memory.
**Done when:** you ask *"what did we conclude about X last time?"* in a **new** conversation and the agent finds it with `memory_search`.

---

## Phase 8 — FastAPI hardening  *(1 day)*

- Pydantic schemas for every request and response, and consistent error responses.
- JWT auth (reuse from RAGStudentQA). `user_id` comes from the token and goes into the agent state.
- Upload validation (type and size), and request logging.
- Optional: stream agent steps over SSE (`/chat/stream`). This looks very good in a demo.

**Done when:** `/docs` shows a clean, fully typed API and auth is enforced everywhere.

---

## Phase 9 — MCP (Model Context Protocol)  *(2 days)*

**Goal:** two things, matching the résumé exactly.

**A. Build a custom MCP server** (`app/mcp_server/server.py`, using FastMCP):
- Expose `document_search`, `document_reader` and `list_documents` as MCP tools, calling the same code as Phase 5.
- Run it over stdio (and optionally streamable HTTP).
- Check it with the **MCP Inspector** (`npx @modelcontextprotocol/inspector`), and connect it to Claude Desktop as a demo.

**B. Integrate an existing MCP server** into the agent:
- Use `langchain-mcp-adapters` (`MultiServerMCPClient`) to load tools from an existing server, for example the official **fetch** server (reads full web pages from the URLs `web_search` returns) or a Tavily MCP server.
- Merge the MCP tools into the agent's tool list, behind a config flag.

**Done when:** the agent calls a tool served over MCP, and your own MCP server works in the Inspector.

---

## Phase 10 — Testing  *(1–2 days, plus ongoing)*

- Layout: `tests/unit/` (parser, chunker, tools, calculator) and `tests/integration/` (Qdrant, Postgres, API, agent with a fake LLM).
- Fixtures: a stub embedder and reranker, a fake Gemini, mocked Tavily, and a small sample PDF built in the test.
- `pytest --cov=app`, aiming for about 80% or more.
- Optional: a GitHub Actions workflow that runs the tests with Qdrant and Postgres service containers.

**Done when:** the suite runs offline in under a minute. Record the real test count for the README and résumé.

---

## Phase 11 — RAGAS evaluation  *(2 days)*

**Goal:** real, measured numbers, so the résumé can include a metric.

- Build `eval/dataset.jsonl` with about 30–50 questions on 3–5 public PDFs (arXiv papers work well): `question`, `ground_truth`, and optionally `reference_contexts`.
- `eval/run_eval.py`: run each question through the system, collect `answer` and `retrieved_contexts`, and score with RAGAS metrics (**faithfulness, answer relevancy, context precision, context recall**). Use Gemini as the judge LLM.
- **Ablations** (this is the impressive part):

  | Config | Faithfulness | Ctx precision | Ctx recall | Answer relevancy |
  |---|---|---|---|---|
  | Fixed chunks, no rerank | | | | |
  | Semantic chunks, no rerank | | | | |
  | Semantic chunks + BGE rerank | | | | |
  | Full agent | | | | |

- Save the results as CSV in `eval/results/` and put the table in the README.

**Done when:** the table is filled with real numbers. Then add one to the résumé, e.g. *"reranking improved context precision from X to Y."*

---

## Phase 12 — Docker + README  *(1 day)*

- `Dockerfile` for the API, with the HuggingFace model cache in a named volume.
- `docker-compose.yml`: `api`, `qdrant`, `postgres`, and optionally `mcp-server`, with health checks and `depends_on`.
- README: architecture diagram, setup, `.env` variables, API table, a demo GIF, the RAGAS results table, and limitations.

**Done when:** `docker compose up --build` on a clean machine gives a working system.

---

## Phase 13 (optional) — Frontend + deploy  *(2–3 days)*

- A minimal React or Streamlit chat UI that shows the **tool-call trace** and the citations.
- Deploy to AWS EC2 (this matches your AWS skills line) with Docker Compose.

---

## Timeline (about 4 weeks part-time)

| Week | Phases |
|---|---|
| 1 | 0, 1, 2, 3 — ingestion and retrieval |
| 2 | 4, 5, 6 — the agent |
| 3 | 7, 8, 9 — memory, API, MCP |
| 4 | 10, 11, 12 — tests, evaluation, Docker and docs |

---

## Résumé bullet → phase that makes it true

| Résumé bullet | Phase |
|---|---|
| Agentic research assistant with LangGraph + Gemini over documents and web | 4, 6 |
| PyMuPDF, semantic chunking, 768-dim BGE-Base, Qdrant, BGE cross-encoder reranking | 1, 2, 3 |
| Autonomous tool-calling across 5 tools | 5, 6 |
| Custom MCP server + integrating an existing one | 9 |
| Persistent memory with PostgreSQL + SQLAlchemy as a searchable tool | 7 |
| FastAPI + Pydantic, Docker, Pytest, RAGAS evaluation | 8, 10, 11, 12 |

Keep the résumé's **"In Progress"** label until Phase 12 is done, and update the
bullets with real numbers (test count, RAGAS scores) as they come in.

---

## Progress checklist

- [x] Phase 0 — Setup *(done 2026-12-09: 13 tests passing)*
- [x] Phase 1 — PyMuPDF + semantic chunking *(done 2026-12-10: 66 + 6 slow tests passing)*
- [ ] Phase 2 — BGE embeddings + Qdrant
- [ ] Phase 3 — Retrieval + BGE reranker
- [ ] Phase 4 — Gemini grounded RAG baseline
- [ ] Phase 5 — 5 tools
- [ ] Phase 6 — LangGraph agent
- [ ] Phase 7 — PostgreSQL memory
- [ ] Phase 8 — FastAPI hardening
- [ ] Phase 9 — MCP (custom + existing)
- [ ] Phase 10 — Testing
- [ ] Phase 11 — RAGAS evaluation
- [ ] Phase 12 — Docker + README
- [ ] Phase 13 — Frontend + deploy (optional)
