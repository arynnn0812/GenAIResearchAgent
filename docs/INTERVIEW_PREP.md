# Interview Preparation — GenAI Research Agent

Answers are written the way you'd say them out loud. Practise explaining them
without reading. New sections are added as each phase is built.

## The 30-second pitch (final version, once the project is complete)
"I built an agentic research assistant. You upload PDFs and ask multi-step
questions. A LangGraph agent running on Gemini decides which tool to use:
searching your documents (BGE embeddings in Qdrant plus a cross-encoder
reranker), searching the web, a calculator, or its memory of past chats in
Postgres. It cites every source. I also exposed the document tools through my
own MCP server, and measured answer quality with RAGAS. For example,
reranking improved context precision from X to Y."
*(Fill in X and Y after Phase 11. Only say what's built.)*

---

## Phase 0 — Foundations

**Q: Why FastAPI over Flask or Django?**
FastAPI uses Python type hints to validate requests and responses automatically
and generates interactive API docs. Flask needs extra libraries for that, and
Django brings an ORM, admin and templates I didn't need for an API.

**Q: How do you manage secrets?**
In environment variables, loaded through a `.env` file that is git-ignored. A
`.env.example` with fake values is committed as a template. Settings are
validated at startup with pydantic-settings, and the database URL has no
default, so the app refuses to start without it rather than guessing.

**Q: What's the difference between liveness and readiness checks?**
Liveness answers "is the process alive?" and never touches dependencies; if it
fails, the platform restarts the container. Readiness answers "can I serve
traffic?" by checking Postgres and Qdrant; if it fails, traffic is held back
until it recovers. I tested this by stopping Qdrant: readiness went to 503, and
came back to 200 when Qdrant restarted, without restarting the API.

**Q: Why not show the full error message in the readiness response?**
Database errors can contain hostnames, usernames or connection details. The
client only gets the exception type; the full message goes to the server log.
A unit test checks that nothing leaks.

**Q: What is dependency injection and where did you use it?**
Instead of a function creating what it needs, it's handed in from outside.
FastAPI's `Depends` does this. My readiness endpoint receives its list of checks
through `Depends`, so tests can replace them with fakes and cover the failure
path without breaking a real database.

**Q: Why two databases (Postgres and Qdrant)?**
They do different jobs. Postgres stores relational data (users, documents,
conversations) with constraints and transactions. Qdrant is built for
nearest-neighbour search over vectors, with payload filtering, which I use for
per-user isolation. pgvector could do both, but a dedicated vector DB scales
the search side independently.

**Q: Why did you use sync SQLAlchemy when FastAPI supports async?**
FastAPI runs normal `def` endpoints in a thread pool, so sync database code
doesn't block other requests. Sync is simpler to write, test and debug. I'd
switch to async if profiling showed the thread pool was the bottleneck at high
concurrency.

**Q: What's a connection pool?**
A set of already-open database connections that requests borrow and return,
which avoids the cost of connecting on every request. `pool_pre_ping` checks a
connection still works before using it, so the app survives a database restart.

**Q: How do your tests work without a database?**
Two levels. Unit tests replace external services with fakes through dependency
overrides and run in about a second anywhere. Integration tests run against
real Postgres and Qdrant in Docker, and skip with a clear message if those
aren't running.

## Scenario questions
**"Your API returns 503 in production. Walk me through it."**
Look at which check failed in the readiness response, then the full error in the
server logs (connection refused points to the database being down or the network;
authentication failed points to config). Then check the container status and the
database's own logs. Fix the cause, and confirm readiness goes back to 200.

**"A teammate committed the .env file. What do you do?"**
Treat the secrets as leaked: rotate the passwords and keys first. Then remove the
file from the repo and from git history, and make sure `.gitignore` covers it.
Deleting it in a new commit is not enough, because it stays in history.

---

## Phase 1 — Parsing and chunking

**Q: Why PyMuPDF instead of pypdf?**
It's much faster (C library) and gives text *blocks* with positions. I use
those to keep paragraph boundaries and to detect running headers and footers
at the top and bottom of pages.

**Q: What is semantic chunking and why use it?**
Instead of cutting every N tokens, I embed each sentence and cut where the
similarity between neighbouring sentences drops sharply, i.e. where the topic
changes. The cut-off is a percentile of that document's own distances, so it
adapts to each document. Chunks then hold one idea each, which should make
retrieval more precise. I verify that claim with a fixed-size baseline in the
RAGAS evaluation instead of assuming it.

**Q: How do you keep chunks within the embedding model's limit?**
BGE truncates input after 512 tokens without any error. I count tokens with
the model's own tokenizer and cap chunks at 400. Oversized groups are split
recursively at their biggest internal topic shift, and one giant "sentence"
(like a table) is split into word windows.

**Q: Why normalise embeddings?**
After L2-normalisation every vector has length 1, so cosine similarity equals
the dot product. That's cheaper, and it's what Qdrant's cosine distance expects.

**Q: Tell me about a bug you found.**
Two from testing on a real PDF, which unit tests had missed:
1. My parser joined every line-break hyphen, which turned "vector-search" into "vectorsearch". I changed it to use the document's own vocabulary as evidence (is the hyphenated or joined form used elsewhere? are both halves real words?) and added a rule for hyphen chains like "retrieve-then-generate".
2. Sentences that crossed a page break were cut in two, because I split each page separately. Now an unfinished sentence is rejoined when the next page starts in lowercase.

**Q: How do you test code that depends on a 440 MB model?**
The chunker depends on an `Embedder` protocol, not on BGE directly. Unit tests
use a fake whose vectors come from topic keywords, so I know exactly where the
cuts should be. A separate set of tests marked `slow` loads the real model to
check its dimension, normalisation, similarity behaviour and token counts.

## Scenario
**"Your test suite hangs with no output. What do you do?"**
Check whether the process is using CPU (an infinite loop) or sleeping (waiting
on I/O or a lock). Then take a stack sample (`py-spy dump` or macOS `sample`)
and check open files with `lsof`. In my case it was blocked reading a file that
iCloud had offloaded from the synced Desktop folder. I moved the project out of
the synced folder.
