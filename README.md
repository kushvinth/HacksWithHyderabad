# HacksWithHyderabad

Hackathon repository for **CFO-Memory** (`cfo-memory/`), the master coding-agent build prompt (`CFO_AGENT_PROMPT.md`), reference cloner (`scripts/clone_references.sh`), and pitch videos (`burnwise-video/`, `my-video/`).

## Contents
- [`CFO_MEMORY_MASTER_DOC.md`](./CFO_MEMORY_MASTER_DOC.md) — **Master Product, Competitive & Feature Document** (Clockwork/Agicap/Kolleno/Truewind/Centime differentiation, VoIP/Voice AI MSME workflows, behavioral payment-date adjustment, dispute queue, discount-vs-stretch simulator, MCP host, safety & evals).
- [`cfo-memory/`](./cfo-memory) — Bootstrapped foundation for **CFO-Memory**:
  - `backend/`: FastAPI MCP host, PostgreSQL/SQLAlchemy models, deterministic `Decimal` 13-week finance engine (`base`/`downside`/`upside`), per-tenant Hindsight adapter (`retain`/`recall`/`reflect`), 11 narrow typed tools, and unit tests.
  - `frontend/`: Next.js starter dashboard.
  - `.agents/skills/`: 6 project-local `SKILL.md` skills (`cashflow-domain`, `financial-import`, `hindsight-memory`, `cashflow-forecast`, `agent-safety`, `evaluation`).
  - `docker-compose.yml` & `.env.example` for Postgres + Hindsight + FastAPI + Next.js.
- [`CFO_AGENT_PROMPT.md`](./CFO_AGENT_PROMPT.md) — Complete coding-agent prompt with architecture, MCP host rules, invariants, and 8-slice vertical build plan.
- [`scripts/clone_references.sh`](./scripts/clone_references.sh) — Shallow-clones all 32 curated reference repositories into `./references/` (gitignored).
- [`burnwise-video/`](./burnwise-video) & [`my-video/`](./my-video) — Remotion pitch video projects (`Pitch`, `TeamPitch`, `CouncilOfMindsPitch`, `StartupFinOpsPitch`).

## Quick Start
```bash
# 1. Run backend unit tests
cd cfo-memory/backend && PYTHONPATH=. python3 -m unittest discover -s tests -v

# 2. Clone reference repos locally (optional, gitignored)
./scripts/clone_references.sh
```
