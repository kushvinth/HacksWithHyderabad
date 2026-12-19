# CFO-Memory runbook

Commands assume you are in `cfo-memory/` and use the compose stack. Compose prefixes volume names with the project name (by default the directory, `cfo-memory`); check with `docker volume ls`.

## Deploy

```bash
cp .env.example .env            # first time only; fill in secrets
docker compose pull
docker compose up -d --build
docker compose ps               # postgres and hindsight should be "healthy"
curl -fsS localhost:8000/health
```

For staging and prod set `ENVIRONMENT=staging|prod`, `DEMO_MODE=false`, a real `CORS_ORIGINS`, and `WORKERS` for uvicorn processes. Keep `WORKERS_ENABLED=true` on one replica only.

## Migrate

- Automatic: `DB_AUTO_MIGRATE=true` runs `alembic upgrade head` at startup. Enable it on a single replica.
- Manual (release step): `docker compose run --rm backend alembic upgrade head`
- Current revision: `docker compose run --rm backend alembic current`
- Take a Postgres backup before any migration in prod.

## Rotate secrets

| Secret | Steps |
|---|---|
| `POSTGRES_PASSWORD` | `docker compose exec postgres psql -U cfo -d cfo_memory -c "ALTER USER cfo PASSWORD '<new>'"`, update `.env` (`POSTGRES_PASSWORD` and `DATABASE_URL`), then `docker compose up -d backend`. |
| `HINDSIGHT_API_LLM_API_KEY` | Create the new key at the provider, update `.env`, `docker compose up -d hindsight`, revoke the old key. |
| `HINDSIGHT_API_KEY` | Issue a new key on the Hindsight server, update `.env`, `docker compose up -d backend`. |
| User sessions | Sessions expire after `SESSION_TTL_HOURS`. To force everyone out: `UPDATE sessions SET revoked_at = now() WHERE revoked_at IS NULL;` |

## Back up

Back up all three together; they describe the same state.

```bash
# Postgres
docker compose exec -T postgres pg_dump -U cfo -d cfo_memory -Fc > backup/cfo_memory_$(date +%F).dump

# Hindsight volume (embedded Postgres at /home/hindsight/.pg0). Stop it for a consistent copy.
docker compose stop hindsight
docker run --rm -v cfo-memory_hindsight_data:/data -v "$PWD/backup":/backup alpine \
  tar czf /backup/hindsight_$(date +%F).tgz -C /data .
docker compose start hindsight

# Uploaded documents (BLOB_DIR, default ./data/blobs inside the backend)
docker compose cp backend:/app/data/blobs backup/blobs_$(date +%F)
```

Adjust the blob path if `BLOB_DIR` or the container workdir differ. Encrypt backups and expire them in line with your DPDP retention policy (erasure does not reach old backups).

## Restore

```bash
docker compose stop backend hindsight
docker compose exec -T postgres pg_restore -U cfo -d cfo_memory --clean --if-exists < backup/cfo_memory_<date>.dump
docker run --rm -v cfo-memory_hindsight_data:/data -v "$PWD/backup":/backup alpine \
  sh -c 'rm -rf /data/* && tar xzf /backup/hindsight_<date>.tgz -C /data'
docker compose start hindsight backend
curl -fsS localhost:8000/health
```

If Postgres and Hindsight backups are from different times, re-queue outbox rows created after the Hindsight snapshot (see "Dead outbox rows").

## Health and metrics

- `GET /health` returns `status`, `db`, `memory` (`ok` or `degraded`), `outbox_pending` and `router_errors` if any router failed to import.
- `GET /metrics` is Prometheus text. Alert on: rising `outbox_pending`, any dead outbox rows, 5xx rate, and request latency.
- `docker compose logs -f backend`; with `LOG_FORMAT=json` filter by `request_id` using the `X-Request-ID` a user reports.
- Hindsight: `curl localhost:8888/health`; browse memories at http://localhost:9999.

## Common failures

### Hindsight down
Symptoms: `/health` shows `memory: degraded`, the UI shows the degraded banner, `outbox_pending` climbs.
Impact: engine numbers, actions and approvals keep working. Recall and reflect return nothing; writes wait in `memory_outbox`.
Fix: `docker compose logs hindsight`, then `docker compose restart hindsight`. Check the LLM settings (`HINDSIGHT_API_LLM_*`). Once healthy, the outbox worker drains the backlog on its own; watch `outbox_pending` fall.

### Ollama slow
Symptoms: orgs stay on "Syncing to memory" for minutes; reflect calls time out.
Context: on CPU a retain takes about 4 minutes plus consolidation. That is expected, not a fault.
Fix: check `ollama ps`; use a smaller model via `HINDSIGHT_API_LLM_MODEL`; keep `HINDSIGHT_API_LLM_TIMEOUT=900` and `HINDSIGHT_API_LLM_OLLAMA_NUM_CTX=8192` (set by the Ollama override); raise `HINDSIGHT_REFLECT_TIMEOUT_S` if reflect times out; or switch to a hosted provider. For demos, seed from the pre-built bank export instead of live retains.

### Dead outbox rows
Retries back off from 5 s to 10 minutes. After 8 attempts a row becomes `dead` and an alert is raised.

```sql
-- inspect
SELECT id, org_id, op, attempts, last_error, updated_at FROM memory_outbox WHERE status = 'dead' ORDER BY updated_at DESC;
-- re-queue once the cause is fixed
UPDATE memory_outbox SET status = 'queued', attempts = 0, next_attempt_at = now() WHERE status = 'dead' AND id IN (...);
```

Column names follow `backend/app/db/models.py`; check them there if the query fails. Known cause: binary PDFs sent through `kb_ingest` go dead because only UTF-8 text is accepted.

### Workers not running
`outbox_pending` never falls and no briefs or reviews appear: check `WORKERS_ENABLED=true` on exactly one replica.

### Backend won't start
- `ENVIRONMENT=prod` with `DEMO_MODE=true` is refused by design. Set `DEMO_MODE=false`.
- Migration error with `DB_AUTO_MIGRATE=true`: run `alembic upgrade head` manually and read the error.
- `router_errors` in `/health`: a router module failed to import; the rest of the API still runs. Check the backend log.

## Demo reset

Only with `DEMO_MODE=true` (never in prod):

```bash
curl -X POST localhost:8000/api/v1/demo/seed                       # create the demo org, returns tokens
curl -X POST localhost:8000/api/v1/orgs/<org_id>/demo/reset -H "Authorization: Bearer <token>"
```

For a full wipe: `docker compose down -v` (deletes the Postgres and Hindsight volumes) then `docker compose up -d`.
