# Testing Strategy

## Levels
| Level | Folder | Needs Docker? | What it covers |
|---|---|---|---|
| Unit | `tests/unit/` | No | Pure logic: config, chunker, calculator, citation formatting, prompt building, tool output shapes |
| Integration | `tests/integration/` | Yes (Postgres + Qdrant) | API routes, DB repositories, vector store, the agent graph with a fake LLM |
| Evaluation | `eval/` | Yes + Gemini key | RAGAS quality metrics (not pass/fail tests; Phase 11) |

Integration tests are marked `@pytest.mark.integration` and **skip
automatically** (with a reason) if Postgres or Qdrant aren't reachable, so the
unit suite always runs anywhere.

## What is stubbed and why
| Real thing | In tests | Why |
|---|---|---|
| Gemini | Fake chat model with scripted replies | Deterministic, free, offline |
| BGE embedder | Small deterministic fake vectors | Avoids a ~440 MB model download in CI |
| BGE reranker | Fake scores | Same |
| Tavily web search | Mocked HTTP | No key, no network flakiness |
| Postgres / Qdrant | **Real** (Docker) | DB bugs only show up against the real thing |

Real models are exercised by small, explicitly marked `slow` tests and by the evaluation.

## Commands
```bash
uv run pytest                       # everything (integration skips if Docker is down)
uv run pytest -m "not integration"  # unit only
uv run pytest -m integration        # integration only
uv run pytest --cov=app             # with coverage
```

## Results log
| Date | Phase | Passed | Failed | Skipped | Notes |
|---|---|---|---|---|---|
| 2026-12-09 | 0 | 10 | 0 | 3 | No `.env`, Docker down: integration tests skipped as designed |
| 2026-12-09 | 0 | 13 | 0 | 0 | Docker up; coverage 96% (lifespan lines run only under a real server, which was checked manually) |
| 2026-12-10 | 1 | 66 | 0 | 0 | Default run (63 unit + 3 integration), 2.7 s |
| 2026-12-10 | 1 | 6 | 0 | 0 | `-m slow`, real BGE model, ~20 s. All 72 together: coverage 97% |

### Slow tests
Tests in `tests/slow/` load the real BGE model and are **excluded by default**
(`addopts = -m 'not slow'`). Run them with `uv run pytest -m slow`. The first
run downloads the model (~440 MB).

### Manual check
`uv run python -m scripts.inspect_chunks <file.pdf> [--strategy fixed] [--show N]`
prints chunk statistics and text. Reading real chunks found two bugs that the
synthetic tests had missed (see DEVELOPMENT_LOG, 2026-12-10).
