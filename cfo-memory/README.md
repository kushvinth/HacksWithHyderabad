# CFO-Memory

CFO-Memory is a decision memory for Indian MSMEs. It sits on top of the books a business already keeps (bank lines, invoices, payables) and runs a deterministic 13-week cash engine over them: runway, collections, statutory exposure (MSME 45-day payables, GST Rule 37, labour dues) and scenario comparisons. It is an overlay, not a ledger. Every number comes from the `Decimal` engine in `backend/app/engine`; no LLM ever computes a figure.

What it adds is memory. When a founder or CA makes a decision (chase a late payer, stretch a vendor, draw on the credit line), CFO-Memory records the thesis, the evidence and the expected outcome, then reviews it when reality arrives. Those decisions and outcomes are retained in a per-org Hindsight memory bank, so the next time the same customer pays late the system can say what happened last time and what it cost. Nothing moves money or sends messages on its own: every outbound step is an `action` that a human approves.

## Architecture

```
  Browser
  cfo-memory/ui  (served at /app)
        |
        | HTTPS, Authorization: Bearer <session token>, X-Request-ID
        v
  +-----------------------------------------------+
  | FastAPI  (backend/app/main.py)                |
  |  /api/v1/orgs/{org_id}/...  /health  /metrics |
  |  auth + membership check -> routers -> services
  +------+----------------+-----------------+-----+
         |                |                 |
         v                v                 v
   app/engine        PostgreSQL        memory_outbox table
   (pure Decimal     (orgs, invoices,  (written in the same
    cash, statutory,  cash events,      transaction as the
    scenarios)        decisions,        business change)
                      actions, audit)         |
                                              | outbox worker (WORKERS_ENABLED)
                                              | lease, retry with backoff, dead after 8
                                              v
                                       Hindsight (retain / recall / reflect,
                                       one bank pair per org, own volume)
                                              |
                                              v
                                       LLM (Ollama locally, or OpenAI /
                                       Anthropic / Groq / Gemini via
                                       HINDSIGHT_API_LLM_*)
```

Reads that depend on memory return `memory_status: ok | syncing | degraded`. If Hindsight is down the API keeps serving engine numbers, the UI shows a degraded banner, and writes queue in the outbox until Hindsight returns.

## Quick start

### Option A: local venv, demo mode (no Docker, no LLM)

```bash
cd cfo-memory/backend
python3.12 -m venv .venv
. .venv/bin/activate
if [ -f requirements.txt ]; then pip install -r requirements.txt; \
else pip install fastapi uvicorn pydantic pydantic-settings sqlalchemy httpx python-multipart; fi

DEMO_MODE=true uvicorn app.main:app --reload --port 8000
```

This uses SQLite (`./cfo_memory.db`) and an in-process fake memory. Open http://localhost:8000/app and use the demo login, or call `POST /api/v1/demo/seed` then `POST /api/v1/demo/login`.

### Option B: docker compose (Postgres + Hindsight + backend)

```bash
cd cfo-memory
cp .env.example .env          # set HINDSIGHT_API_LLM_PROVIDER and its key
docker compose up -d --build
```

To run Hindsight against Ollama on the host (Linux) instead of a hosted LLM:

```bash
ollama pull huihui_ai/qwen3-abliterated:8b-v2    # or set HINDSIGHT_API_LLM_MODEL
docker compose -f docker-compose.yml -f docker-compose.ollama.yml up -d --build
```

The override puts Hindsight on the host network so it can reach Ollama on `127.0.0.1:11434`, and raises the LLM timeout and context size for CPU-only machines. Services: backend and UI on `:8000` (`/app`), Hindsight API on `:8888`, Hindsight web UI on `:9999`, Postgres on `:5432`.

## Configuration

All settings are environment variables. `cfo-memory/.env.example` lists them with safe defaults.

| Variable | Default | Purpose |
|---|---|---|
| `ENVIRONMENT` | `dev` | `dev`, `staging` or `prod`. In `prod` the app refuses to start with `DEMO_MODE=true`. |
| `DATABASE_URL` | `sqlite:///./cfo_memory.db` | SQLAlchemy URL. Use `postgresql+psycopg://...` outside local dev. |
| `DB_AUTO_MIGRATE` | `false` (code), `true` (Docker image and compose) | `true` runs `alembic upgrade head` on startup. |
| `DEMO_MODE` | `false` in code, `true` in compose | Enables demo seed, demo login, demo reset and the legacy playground. |
| `SESSION_TTL_HOURS` | `12` | Lifetime of a bearer session token. |
| `RATE_LIMIT_PER_MINUTE` | `120` | Per-client request limit. `0` disables it. |
| `CORS_ORIGINS` | `http://localhost:3000` | Comma-separated list of allowed browser origins. |
| `LOG_FORMAT` | `text` | `json` (one object per line, for log shippers) or `text`. Use `json` in production. |
| `WORKERS` | `1` | Number of uvicorn worker processes. |
| `UI_DIR` | `cfo-memory/ui` | Directory served at `/app`. Not mounted if missing. |
| `HINDSIGHT_ENABLED` | `false` in code, `true` in compose | Use the real Hindsight client. When false the app runs on in-process FakeMemory. |
| `HINDSIGHT_BASE_URL` | `http://localhost:8888` | Hindsight API URL. |
| `HINDSIGHT_API_KEY` | empty | Only for Hindsight Cloud or a server with auth on. |
| `HINDSIGHT_READ_TIMEOUT_S` | `2` | Recall timeout. Reads degrade instead of blocking. |
| `HINDSIGHT_REFLECT_TIMEOUT_S` | `600` | Reflect timeout (slow on CPU Ollama). |
| `HINDSIGHT_API_LLM_PROVIDER` | required by compose | LLM provider Hindsight uses: `openai`, `anthropic`, `groq`, `gemini`, `ollama`, ... |
| `HINDSIGHT_API_LLM_API_KEY` | empty | Key for that provider (not needed for Ollama). |
| `HINDSIGHT_API_LLM_MODEL` | provider default | Model name. |
| `HINDSIGHT_API_LLM_BASE_URL` | empty | For Ollama or an OpenAI-compatible server. |
| `WORKERS_ENABLED` | `false` in code, `true` in compose | Starts the outbox worker, scheduler and deep-review jobs in-process. |
| `OUTBOX_INTERVAL_S` | `5` | Outbox poll interval. |
| `BLOB_DIR` | `./data/blobs` | Uploaded source documents. Back this up with the database. |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `cfo` / dev password / `cfo_memory` | Used by the compose Postgres service. |
| `DEMO_MOCK_CONNECTORS`, `DEFAULT_CURRENCY` | `true`, `INR` | Legacy API only. |

With `WORKERS > 1`, run background workers in one process only (leave `WORKERS_ENABLED=true` on a single replica), since the outbox lease is the only coordination between them.

## API overview

Routes are listed in [`backend/CONTRACT.md`](backend/CONTRACT.md) (section "Final route list"), generated from the live OpenAPI schema. FastAPI also serves `/docs` and `/openapi.json`.

- Everything tenant-scoped lives under `/api/v1/orgs/{org_id}/...` and needs `Authorization: Bearer <token>`. A non-member gets `404`, not `403`, so org IDs cannot be probed.
- `POST /auth/logout` revokes the current session; `GET /auth/me` returns the user, org and member behind a token.
- `GET /health` returns `{status, db, memory, outbox_pending, ...}`; `GET /metrics` is Prometheus text format.
- Every response carries an `X-Request-ID` header; quote it when reporting a problem so the matching log lines can be found.
- Money is a 2-dp string (`"553696.00"`), dates are ISO strings, errors are `{code, message}` with a stable `code`.

## Testing

```bash
cd cfo-memory/backend
python -m unittest discover -s tests -p 'test_*.py'
```

About 258 tests. They use in-memory SQLite and FakeMemory, so they need no Postgres, Hindsight or Ollama. They include golden engine numbers, cross-tenant isolation, Memory Defense redaction, the SEBI refusal and post-erasure zero hits. CI (`.github/workflows/ci.yml`) runs them on Python 3.12, checks that `app.main` imports, runs `node --check` on `ui/api.js` and validates both compose files.

## Deployment notes

- Set `ENVIRONMENT=prod`, `DEMO_MODE=false`, a Postgres `DATABASE_URL`, a strict `CORS_ORIGINS`, and `HINDSIGHT_ENABLED=true`.
- Put the backend behind a TLS-terminating reverse proxy. Don't expose Postgres (`:5432`) or Hindsight (`:8888`, `:9999`) publicly; the compose file publishes them for local use only.
- Run migrations with `DB_AUTO_MIGRATE=true` on a single replica, or as a release step (`alembic upgrade head`).
- Scrape `/metrics` and alert on `outbox_pending` growth and dead outbox rows. See [`RUNBOOK.md`](RUNBOOK.md).
- Back up Postgres, the Hindsight volume and `BLOB_DIR` together; they describe the same state.

## Data and privacy

- Postgres holds the financial truth: invoices, cash events, bank lines, decisions, actions and an `audit_log` row for every write.
- Hindsight holds decision memory only: decision theses, outcomes and curated beliefs. Raw bank lines and invoices, simulations, briefs, chat replies and secrets are never retained. Memory Defense redacts PAN numbers and API keys on write as a second layer.
- Each org gets its own memory bank pair. Tags are never used as a tenant boundary.
- Consent is recorded before financial data or voice notes are ingested. DPDP erasure is a two-step approval that hard-deletes both memory banks, Postgres rows and blobs, then writes a zero-hit audit.
- CFO-Memory does not give stock, mutual fund or securities advice and does not move money.

See [`SECURITY.md`](SECURITY.md) for the threat model and [`RUNBOOK.md`](RUNBOOK.md) for operations. The full design is in [`DESIGN_SPEC.md`](DESIGN_SPEC.md).
