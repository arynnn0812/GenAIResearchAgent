# Product Requirements Document — GenAI Research Agent

## 1. Problem
Research questions are rarely answered by one source. A student or analyst
reading a paper wants to ask things like *"How does the accuracy reported in
this paper compare to the current state of the art, and by how much?"* Answering
that needs three different skills: **look inside my documents**, **look on the
web**, and **do arithmetic**, then combine them **with sources** so the answer
can be trusted.

Plain chatbots hallucinate and don't cite. Plain RAG apps (like RAGStudentQA)
can only search the uploaded files, in one fixed step.

## 2. Solution
An **agent**: an LLM that is given tools and decides, step by step, which tool to
call next, until it can answer. Every claim in the final answer points to a
document page or a web URL.

## 3. Target users
- **Students and researchers** reading papers and lecture material.
- **Analysts** who mix private reports with public information.
- Primary persona: a final-year CS student preparing a literature review.

## 4. Features

### Essential (MVP)
| # | Feature | Acceptance criteria |
|---|---|---|
| F1 | Register / login | Passwords hashed with bcrypt; JWT protects every non-auth route |
| F2 | Upload PDF | Text extracted page by page; scanned PDFs (no text) rejected with a clear error |
| F3 | Document search | Semantic retrieval + reranking returns the most relevant passages with page numbers |
| F4 | Agent chat | Agent chooses among 5 tools, can make several calls, and stops within a step limit |
| F5 | Citations | Every answer lists document pages and/or web URLs it used |
| F6 | User isolation | A user can never retrieve another user's documents or memory |
| F7 | Conversations | Chats are saved; follow-up questions use history |

### Advanced
| # | Feature |
|---|---|
| A1 | `memory_search` tool: find conclusions from past conversations |
| A2 | Custom MCP server exposing document tools to any MCP client (e.g. Claude Desktop) |
| A3 | Integration of an existing MCP server (fetch) as extra agent tools |
| A4 | Streaming of agent steps to the UI |
| A5 | RAGAS evaluation with an ablation table |
| A6 | Web UI showing the answer, sources and the tool-call trace |

### Out of scope
OCR for scanned PDFs, non-PDF formats, multi-tenant organisations, billing,
fine-tuning models.

## 5. Non-functional requirements
- **Grounding:** the agent must cite; uncited claims are a bug.
- **Safety:** calculator never uses `eval`; user id comes only from the JWT, never from the LLM.
- **Cost control:** maximum agent steps per question; small Gemini model for development.
- **Testability:** test suite runs offline (LLM, embeddings and web search stubbed).
- **Reproducibility:** `docker compose up` brings up everything.
- **Secrets:** only in `.env`, never committed.

## 6. Success metrics
- Multi-step demo questions answered correctly with sources.
- RAGAS faithfulness and context precision measured and reported (Phase 11).
- Reranking measurably improves context precision over plain vector search.

## 7. Milestones
See [`../PLAN.md`](../PLAN.md): phases 0–13.

## 8. Existing solutions (for reference)
Perplexity (web-only research with citations), NotebookLM (documents-only
grounding), ChatGPT with file upload. This project combines document and web
grounding with a visible reasoning trace, and is self-hostable.
