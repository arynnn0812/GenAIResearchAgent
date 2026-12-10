# Setup

## Prerequisites
| Tool | Version used | Check |
|---|---|---|
| Python | 3.12 | `python3 --version` |
| uv | 0.8+ | `uv --version` (install: `curl -LsSf https://astral.sh/uv/install.sh \| sh`) |
| Docker Desktop | 29+ | `docker info` must work (the app must be **running**) |
| Git | any | `git --version` |

> **Don't keep this project in an iCloud/Dropbox/OneDrive-synced folder**
> (on macOS that includes Desktop and Documents when "Desktop & Documents
> Folders" sync is on). With "Optimize Mac Storage", files get offloaded and
> Python hangs reading them. Use e.g. `~/Projects`, and back up with git.

## Steps
```bash
# 1. Secrets
cp .env.example .env
#    Edit .env: choose a POSTGRES_PASSWORD and put the SAME password in DATABASE_URL.

# 2. Infrastructure
docker compose up -d
docker compose ps        # wait until both show "healthy"

# 3. Python dependencies (creates .venv from uv.lock)
uv sync

# 4. Run the API
uv run uvicorn app.main:app --reload
```
Check:
- http://localhost:8000/health → `{"status":"ok",...}`
- http://localhost:8000/health/ready → `{"status":"ready",...}`
- http://localhost:8000/docs → interactive API docs
- http://localhost:6333/dashboard → Qdrant dashboard

## Embedding model
The first run of anything that embeds text (e.g. `uv run pytest -m slow`)
downloads `BAAI/bge-base-en-v1.5` (~440 MB) to `~/.cache/huggingface`. After
that, you can stop the update check on every load:
```bash
export HF_HUB_OFFLINE=1
```

## Troubleshooting
| Symptom | Cause | Fix |
|---|---|---|
| `Cannot connect to the Docker daemon` | Docker Desktop isn't running | Start Docker Desktop, then wait for `docker info` to work |
| `set POSTGRES_USER in .env` from compose | No `.env` file | `cp .env.example .env` |
| `/health/ready` shows `postgres: error: OperationalError` | Wrong password in `DATABASE_URL`, or Postgres not up | Compare `.env` values; `docker compose ps`; `docker compose logs postgres` |
| Password changed in `.env` but login still fails | Postgres only reads `POSTGRES_PASSWORD` the **first** time the volume is created | `docker compose down -v` (**deletes DB data**), then `up -d` |
| `research_agent_test` database missing | Same reason: init scripts only run on a fresh volume | `docker compose down -v && docker compose up -d` |
| Port 5432 already in use | A local Postgres is running | Stop it, or change the left side of `"5432:5432"` and `DATABASE_URL` |
| `ValidationError ... database_url Field required` | `DATABASE_URL` missing from `.env` | Add it (see `.env.example`) |
| Tests or imports hang with no output | Project inside an iCloud-synced folder; files offloaded (`ls -lO` shows `dataless`) | Move the project out of the synced folder, `rm -rf .venv && uv sync` |
| Model download seems stuck | Large file, slow network | `uv run python -c "from huggingface_hub import snapshot_download as s; s('BAAI/bge-base-en-v1.5')"` shows progress |
