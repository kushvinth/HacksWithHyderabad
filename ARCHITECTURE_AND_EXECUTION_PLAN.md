# CFO-Memory — Revised Product Architecture, Scope Reduction & Agent Execution Plan

> **Revision Date:** December 17, 2026  
> **Role:** Senior Product Architect Redesign & Multi-Agent Delegation Blueprint  
> **Companion Product Spec:** [`ARTHAMIND_PRODUCT_AND_ENGINEERING_PLAN.md`](./ARTHAMIND_PRODUCT_AND_ENGINEERING_PLAN.md) (*ArthaMind — The CFO that learns with your business*)  
> **Repository:** [`kushvinth/HacksWithHyderabad`](https://github.com/kushvinth/HacksWithHyderabad)

---

## 1. Honest Audit of Previous Design & Root Causes of Tight Coupling

Inspection of the current `cfo-memory/` codebase and original `CFO_AGENT_PROMPT.md` revealed five concrete architectural bottlenecks:

1. **Monolithic Scope Overreach:** Asking one agent to simultaneously ship `docling`, `polars`, `paddleocr`, `langgraph`, `langfuse`, 5+ MCP servers (`Zoho Books`, `Google Workspace`, `Slack`, `Razorpay`, `TallyPrime`, `Xero`, `GitHub`), VoIP telephony, Next.js UI, and replay benchmarks forces every vertical slice into a single context window and stalls core value delivery.
2. **Heavyweight Core Dependencies:** `cfo-memory/backend/pyproject.toml` listed `docling>=2.8.0`, `polars>=1.14.0`, `langchain[mcp]>=0.3.0`, `langfuse>=2.55.0`, and `psycopg[binary]>=3.2.3` as hard startup dependencies, blocking lightweight local execution and fast test iteration.
3. **Dead Schema & Global State Coupling:** `app/db/models.py` defines 6 SQLAlchemy tables (`Tenant`, `SourceFile`, `LedgerTransaction`, `Invoice`, `ApprovalAction`, `AuditLog`), yet `app/main.py` bypasses `db/models.py` completely with a hardcoded global `_demo_ctx` (`msme_demo`). Meanwhile, `Invoice` in `models.py` drifted out of sync with `engine.py` (missing `discretionary`, `disputed`, `dispute_reason`, `behavioral_delay_days`).
4. **Placeholder Memory & Static UI:** `app/memory/hindsight_client.py` only had naive bag-of-words token overlap (`InMemoryHindsightClient`) with no HTTP Hindsight server client and no **stale-fact superseding**. `frontend/src/app/page.tsx` was a static 3-card endpoint directory rather than a live copilot interface.
5. **Hidden Value Proposition:** The biggest differentiator—how **Hindsight memory transforms a false-positive "safe" forecast into an actionable early warning**—was buried in an offline evaluation script instead of being interactive in the core product.

---

## 2. Product Improvements: From "Chatbot + CSV" to Survival Copilot

To make **CFO-Memory** genuinely exceptional rather than a checkbox implementation:

1. **Live "Day-1 vs. Day-30" (Stateless vs. With Hindsight) Toggle in the Product:**
   - Every forecast view runs `build_13_week_forecast` both **without behavioral memory** (nominal Net-30 due dates) and **with Hindsight memory** (applying recalled customer payment delays, billing-cycle rules, and dispute exclusions), surfacing the exact week shift and memory evidence side-by-side.
2. **Auto-Ranked Counterfactual Survival Playbooks:**
   - Whenever a cash trough (`closing_cash < min_cash_reserve`) is detected, the backend automatically ranks 3 concrete, `Decimal`-verified playbooks:
     1. **VoIP Promise-to-Pay (P2P) Collection Call** on highest-impact non-disputed overdue AR.
     2. **Early-Payment Discount (`1.5%`)** on collectible overdue AR.
     3. **Discretionary Payables Stretch** (splitting non-statutory vendor bills such as idle GPU infra).
   - Each card previews exact `"Before vs. After Lowest Closing Cash"` and past Hindsight acceptance context before human sign-off.
3. **Closed-Loop Outcome Verification & Stale-Fact Superseding:**
   - When a human approves a VoIP call or payment deferral and an outcome arrives (e.g., customer states *"We only pay on the 15th"*), Hindsight stores a new episode keyed by `fact_key` (e.g., `customer:Apex Retail:payment_rule`) that **automatically marks older episodes with the same `fact_key` as `superseded=True`**, keeping full audit history while preventing stale assumptions from polluting forecasts.
4. **Two-Ring Decoupled Architecture:**
   - **Ring 1 (Core Survival Loop — Must Be Rock-Solid):** Seeded/PostgreSQL Store ↔ Deterministic `Decimal` Engine ↔ Hindsight (`retain`/`recall`/`reflect` + `fact_key` superseding) ↔ Counterfactual Playbooks & Approval Gate ↔ Interactive Next.js Dashboard. Runs locally in milliseconds with zero cloud keys required.
   - **Ring 2 (Pluggable Action & ERP Adapters — Independently Swappable):** Heavy ingestion (`docling`, `polars`, `paddleocr`), live MCP clients (`Zoho`, `Google Workspace`, `Slack`, `Razorpay`, `TallyPrime FastMCP`), real VoIP (`Ringg.ai` / `Sarvam AI` + `Vapi`), and `Langfuse` tracing live behind `Protocol` interfaces and optional `pyproject.toml` extras.

---

## 3. Scope Reduction & Dependency Diet

| Area | Old Plan (Overloaded) | Revised Plan (Pragmatic & Modular) |
| --- | --- | --- |
| **Python Packaging** | Everything mandatory upfront | Core API/Engine/Memory lightweight; `[ingestion]`, `[mcp]`, `[observability]`, `[ocr]`, `[postgres]` as optional extras |
| **Ingestion** | Require Docling + PaddleOCR on Day 1 | Clean `IngestionParser` boundary; normalized JSON/CSV in Core, heavy PDF/OCR in optional plugin |
| **Connectors / MCP** | Build 5+ live OAuth MCP integrations at once | Keep `MCPHostRegistry` security boundary + deterministic mocks (`zoho-demo`, `voip-demo`) first; wire live MCP servers incrementally |
| **VoIP** | Full multi-provider telephony + TTS/ASR ops | Single clean `VoiceProvider` contract + end-to-end **Approve Call → Capture P2P/Rule → Live Forecast Shift → Hindsight Retain** flow |
| **UI** | Mentioned in Slice 7 after backend monolith | Developed in parallel in Track C against a frozen REST JSON schema |

---

## 4. Multi-Agent Delegation Matrix & Dependencies

Execution is split across **1 Primary Architect** and **3 Specialized Subagents** with strictly **disjoint file ownership** so independent tracks execute in parallel without merge conflicts.

```
[Primary Architect]
   ├─ Frozen Docs + Contracts + pyproject.toml + Git Submodules (33 repos)
   │
   ├──▶ [Subagent 1: Track A] Core Storage, Schema Sync & Hindsight Client  (Parallel Wave 1)
   └──▶ [Subagent 3: Track C] Interactive Next.js Copilot Dashboard         (Parallel Wave 1)
            │
            ▼ (after Track A finishes)
        [Subagent 2: Track B] Playbook Ranker, VoIP P2P Flow, API & Replay Eval (Wave 2)
            │
            ▼
[Primary Architect] End-to-End Test Verification, Submodule Push -> HacksWithHyderabad (Wave 3)
```

### Track Ownership, Boundaries & Acceptance Criteria

| Track & Owner | Bounded File Scope (Exclusive Write Ownership) | Core Deliverables | Acceptance Criteria |
| --- | --- | --- | --- |
| **Architect (Primary)** | `ARCHITECTURE_AND_EXECUTION_PLAN.md`, `CFO_MEMORY_MASTER_DOC.md`, `CFO_AGENT_PROMPT.md`, `README.md`, `cfo-memory/backend/pyproject.toml`, `.gitignore`, `.gitmodules`, `references/` | Freeze API contracts, thin core dependencies, register 33 reference submodules, integrate & push | Docs reflect revised plan; `git submodule status` healthy; all tests green on push |
| **Track A (`backend-data-memory-architect`)** | `cfo-memory/backend/app/db/models.py`, `cfo-memory/backend/app/storage/__init__.py`, `cfo-memory/backend/app/storage/repository.py`, `cfo-memory/backend/app/storage/seed.py`, `cfo-memory/backend/app/memory/hindsight_client.py`, `cfo-memory/backend/tests/test_memory_and_store.py` | 1. Align `Invoice` & `ApprovalAction` ORM columns with `engine.py`.<br>2. Add `TenantStore` protocol + `InMemoryTenantStore` + 12-month Indian MSME seed (`>=20` chronological events across `2026-01`..`2026-12`).<br>3. Upgrade `HindsightAdapter` (`fact_key`, `superseded`, stale-fact override) + `HttpHindsightClient` (stdlib `urllib` / optional `httpx`). | Stdlib `unittest` passes for tenant isolation, secret blocking, stale-fact superseding, HTTP client payload/mocking, and `>=20` seeded events. Zero edits to `engine.py` or `main.py`. |
| **Track B (`workflow-playbook-engineer`)** | `cfo-memory/backend/app/workflows/__init__.py`, `cfo-memory/backend/app/workflows/playbooks.py`, `cfo-memory/backend/app/workflows/eval_replay.py`, `cfo-memory/backend/app/api/__init__.py`, `cfo-memory/backend/app/api/service.py`, `cfo-memory/backend/app/main.py`, `cfo-memory/backend/tests/test_workflows_and_replay.py` | 1. `CFOService` + FastAPI routes matching Frozen API Contract (§5).<br>2. `compute_forecast_comparison` (`without_memory` vs `with_memory`).<br>3. Counterfactual `generate_survival_playbooks` + approval state transitions.<br>4. End-to-end `process_voip_p2p_event` + anti-leakage chronological `eval_replay`. | All arithmetic uses `Decimal`; 0 unapproved external writes; VoIP P2P call live-shifts forecast and retains overriding Hindsight fact; replay metric shows candidate > stateless baseline; `unittest` passes even without external DB/Hindsight server. |
| **Track C (`frontend-copilot-builder`)** | `cfo-memory/frontend/src/app/layout.tsx`, `cfo-memory/frontend/src/app/page.tsx`, `cfo-memory/frontend/src/app/globals.css`, `cfo-memory/frontend/src/components/*.tsx`, `cfo-memory/frontend/src/lib/types.ts` | 1. Dark-mode Copilot Dashboard (`#0A0A0A` / `#141414`, monospace `tabular-nums`).<br>2. Interactive **"Without Hindsight vs. With Hindsight"** 13-week SVG trough chart.<br>3. Collectible vs. Disputed AR table.<br>4. Ranked Playbook & Approval Queue + **"Simulate VoIP P2P Call"** demo action + Memory Evidence Trail.<br>5. Graceful offline demo fallback matching exact API JSON schema. | TypeScript compiles (`npx tsc --noEmit`) and all interactive panels render cleanly from live FastAPI JSON or built-in deterministic fallback state. |

---

## 5. Frozen REST & Service JSON Contract (Shared Between Track B & Track C)

Base URL: `http://localhost:8000` (overridable via `NEXT_PUBLIC_API_BASE_URL`).

1. **`GET /api/v1/tenants/{tenant_id}/compare`** (also `GET /api/v1/tenants/{tenant_id}/forecast` kept backwards-compatible):
   ```json
   {
     "tenant_id": "msme_demo",
     "as_of_date": "2026-12-17",
     "currency": "INR",
     "cash_position": "382980.00",
     "ar_aging": {"current": "0.00", "1_30_days": "118000.00", "31_60_days": "85000.00", "61_plus_days": "0.00", "total": "203000.00"},
     "without_memory": {
       "first_shortfall_week": null,
       "lowest_closing_cash": "165980.00",
       "weeks": [{"week": 1, "week_start": "2026-12-17", "week_end": "2026-12-23", "opening_cash": "382980.00", "inflows": "0.00", "outflows": "0.00", "net_change": "0.00", "closing_cash": "382980.00"}]
     },
     "with_memory": {
       "first_shortfall_week": 3,
       "lowest_closing_cash": "47980.00",
       "weeks": []
     },
     "dispute_queue": [{"invoice_id": "INV-104", "counterparty": "Zenith Logistics", "outstanding": "85000.00", "dispute_reason": "Missing PO / quality hold"}],
     "overdue_collectible": [{"invoice_id": "INV-101", "counterparty": "Apex Retail", "outstanding": "118000.00", "behavioral_delay_days": 18, "due_date": "2026-12-07"}],
     "memory_evidence": [{"content": "...", "source_record_ids": ["INV-088"], "fact_key": "customer:Apex Retail:delay", "superseded": false}]
   }
   ```
2. **`GET /api/v1/tenants/{tenant_id}/playbooks`**:
   - Returns `{ "tenant_id": "msme_demo", "baseline_lowest_cash": "...", "playbooks": [{ "action_id": "act_voip_101", "kind": "voip_p2p_call" | "early_pay_discount" | "stretch_discretionary_ap", "title": "...", "rationale": "...", "expected_impact": "118000.00", "projected_lowest_cash": "165980.00", "status": "pending_approval" | "approved" | "rejected", "requires_human_approval": true, "memory_note": "..." }] }`.
3. **`POST /api/v1/tenants/{tenant_id}/approvals/{action_id}/decide`**:
   - Body: `{ "decision": "approved" | "rejected", "rationale": "..." }`
   - Updates `ApprovalAction`, audits, and retains human decision in Hindsight (`retain()`).
4. **`POST /api/v1/tenants/{tenant_id}/voip/simulate-p2p`**:
   - Body: `{ "invoice_id": "INV-101", "promised_date": "2026-12-28", "payment_rule": "Apex Retail pays on 28th post-GST billing", "approved_by_human": true }`
   - Enforces `approved_by_human == true` (HTTP `403` otherwise!), updates invoice expected timing / rule, retains superseding Hindsight episode, and returns updated `compare` + retained episode.
5. **`GET /api/v1/tenants/{tenant_id}/eval/replay`**:
   - Returns anti-leakage chronological benchmark results comparing `stateless_baseline` vs. `hindsight_candidate` across the `>= 20` chronological events.

---

## 6. Key Architectural Decisions Log

| Decision | Choice | Rationale |
| --- | --- | --- |
| Framework-independent `CFOService` | `app/api/service.py` + thin FastAPI wrapper `app/main.py` | Keeps unit tests runnable in milliseconds via stdlib `unittest` even without uvicorn/postgres running, while serving full typed HTTP JSON in FastAPI. |
| Optional heavy deps | Split `pyproject.toml` extras (`[ingestion]`, `[mcp]`, `[observability]`, `[postgres]`, `[ocr]`) | Eliminates multi-GB wheel install barriers from local dev/demo loops. |
| Stale-fact superseding via `fact_key` | `fact_key` + `superseded: bool` on `MemoryEpisode` | Satisfies Hindsight evaluation criterion #7 ("stale-fact correction after verified business changes") cleanly without mutating audit history. |
| Submodule tracking for `references/` | `.gitmodules` for all 33 reference repos | Avoids GitHub 100 MB/2 GB limits and keeps GPL/BSL/BSL-like study repos cleanly isolated from product code. |
