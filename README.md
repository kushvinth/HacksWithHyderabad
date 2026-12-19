# HacksWithHyderabad

Hackathon repository for **CFO-Memory** (`cfo-memory/`), the master coding-agent build prompt (`CFO_AGENT_PROMPT.md`), reference cloner (`scripts/clone_references.sh`), and pitch videos (`burnwise-video/`, `my-video/`).

## CFO-Memory (product)
The product lives in [`cfo-memory/`](./cfo-memory). Start with [`cfo-memory/README.md`](./cfo-memory/README.md) for setup, configuration and architecture; see [`cfo-memory/SECURITY.md`](./cfo-memory/SECURITY.md) and [`cfo-memory/RUNBOOK.md`](./cfo-memory/RUNBOOK.md) for security and operations. CI runs from [`.github/workflows/ci.yml`](./.github/workflows/ci.yml).

## Contents
- [`ARTHAMIND_PRODUCT_AND_ENGINEERING_PLAN.md`](./ARTHAMIND_PRODUCT_AND_ENGINEERING_PLAN.md) — **ArthaMind ("The CFO that learns with your business") Blueprint** (market research `[1]`–`[16]`, Indian B2B MSME personas, Numbro/AskMyCFO/CredFlow/Clockwork positioning, Vardhan Precision Components twin, ₹4.0L Decision Lab scenario, Baseline A/B/C benchmark).
- [`ARCHITECTURE_AND_EXECUTION_PLAN.md`](./ARCHITECTURE_AND_EXECUTION_PLAN.md) — **Revised 2-Ring Architecture, Scope Reduction & 3-Track Multi-Agent Plan** (frozen API contract, counterfactual survival playbooks, stale-fact superseding, Track A/B/C boundaries).
- [`CFO_MEMORY_MASTER_DOC.md`](./CFO_MEMORY_MASTER_DOC.md) — **Master Product, Competitive & Feature Document** (Clockwork/Agicap/Kolleno/Truewind/Centime differentiation, VoIP/Voice AI MSME workflows, behavioral payment-date adjustment, dispute queue, discount-vs-stretch simulator, MCP host, safety & evals).
- [`cfo-memory/`](./cfo-memory) — Bootstrapped foundation for **CFO-Memory**:
  - `backend/`: FastAPI MCP host, PostgreSQL/SQLAlchemy models, deterministic `Decimal` 13-week finance engine (`base`/`downside`/`upside`), per-tenant Hindsight adapter (`retain`/`recall`/`reflect`), 11 narrow typed tools, and unit tests.
  - `frontend/`: Next.js starter dashboard.
  - `.agents/skills/`: 6 project-local `SKILL.md` skills (`cashflow-domain`, `financial-import`, `hindsight-memory`, `cashflow-forecast`, `agent-safety`, `evaluation`).
  - `docker-compose.yml` & `.env.example` for Postgres + Hindsight + FastAPI + Next.js.
- [`CFO_AGENT_PROMPT.md`](./CFO_AGENT_PROMPT.md) — Complete coding-agent prompt with architecture, MCP host rules, invariants, and 8-slice vertical build plan.
- [`scripts/clone_references.sh`](./scripts/clone_references.sh) & `.gitmodules` — Shallow-clones and tracks all 33 curated reference repositories as submodules under `./references/`.
- [`mockups/index.html`](./mockups/index.html) — **Interactive 10-Concept iPhone UI Shotgun Review Board** (`01`–`10` self-contained interactive mobile app mockups grounded in local skills & iOS patterns).
- [`burnwise-video/`](./burnwise-video) & [`my-video/`](./my-video) — Remotion pitch video projects (`Pitch`, `TeamPitch`, `CouncilOfMindsPitch`, `StartupFinOpsPitch`).

## Quick Start
```bash
# 1. Run backend unit tests
cd cfo-memory/backend && PYTHONPATH=. python3 -m unittest discover -s tests -v

# 2. Clone reference repos locally (optional, gitignored)
./scripts/clone_references.sh
```
