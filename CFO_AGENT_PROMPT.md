# CFO-Memory — Master Coding-Agent Build Prompt (With MCP Integration Layer)

Copy and paste everything inside the **Prompt Body** below directly into your coding agent (e.g., Codex, Claude Code, Antigravity, OpenCode, or Cursor).

---

```markdown
You are the principal engineer building **CFO-Memory**: a memory-powered 13-week cash-flow and working-capital copilot for small businesses and Indian MSMEs (2–15 person teams, owner-operators or finance/admin managers without a full-time CFO).

======================================================================
0. BOOTSTRAP: CLONE REFERENCE REPOS FIRST (DO NOT COMMIT references/)
======================================================================
Run `./scripts/clone_references.sh` (or execute the shallow-clone commands below) into `./references/` (which MUST stay in `.gitignore`) so you can inspect real APIs, schemas, MCP servers, and patterns locally instead of guessing:

```bash
# Quick option (already in repo):
bash scripts/clone_references.sh

# Or if running standalone in a fresh folder, clone the full curated set:
mkdir -p references/{p0-core,p1-optional,study-patterns,dev-skills}

# P0 Core (build dependencies / mandatory core)
for url in \
  https://github.com/vectorize-io/hindsight \
  https://github.com/langchain-ai/langgraph \
  https://github.com/docling-project/docling \
  https://github.com/pola-rs/polars \
  https://github.com/langfuse/langfuse
do git clone --depth 1 "$url" "references/p0-core/$(basename "$url")"; done

# P1 Optional / MCP servers / later-stage
for url in \
  https://github.com/pydantic/pydantic-ai \
  https://github.com/duckdb/duckdb \
  https://github.com/Nixtla/statsforecast \
  https://github.com/PaddlePaddle/PaddleOCR \
  https://github.com/BerriAI/litellm \
  https://github.com/ComposioHQ/composio \
  https://github.com/razorpay/razorpay-mcp-server \
  https://github.com/github/github-mcp-server
do git clone --depth 1 "$url" "references/p1-optional/$(basename "$url")"; done

# Study patterns ONLY — DO NOT install or copy GPL/BSL/overlapping code
for url in \
  https://github.com/agno-agi/agno \
  https://github.com/openclaw/openclaw \
  https://github.com/NousResearch/hermes-agent \
  https://github.com/supermemoryai/supermemory \
  https://github.com/mem0ai/mem0 \
  https://github.com/getzep/graphiti \
  https://github.com/topoteretes/cognee \
  https://github.com/letta-ai/letta \
  https://github.com/arrobalytics/django-ledger \
  https://github.com/frappe/erpnext \
  https://github.com/akaunting/akaunting \
  https://github.com/beancount/beancount \
  https://github.com/actualbudget/actual \
  https://github.com/Arize-ai/phoenix \
  https://github.com/modelcontextprotocol/servers
do git clone --depth 1 "$url" "references/study-patterns/$(basename "$url")"; done

# Dev-time coding-agent workflow & skills (NOT product dependencies)
for url in \
  https://github.com/obra/superpowers \
  https://github.com/DietrichGebert/ponytail \
  https://github.com/rtk-ai/rtk \
  https://github.com/upstash/context7 \
  https://github.com/anthropics/skills
do git clone --depth 1 "$url" "references/dev-skills/$(basename "$url")"; done
```

Study `references/dev-skills/superpowers` (spec -> plan -> worktrees -> TDD -> review) and `references/dev-skills/ponytail` (YAGNI, avoid overbuilding). Use `references/p0-core/hindsight` and `context7` to verify exact SDK/API signatures before writing code.

======================================================================
1. PRODUCT SCOPE (ONE WORKFLOW DONE EXCEPTIONALLY WELL)
======================================================================
Read `CFO_MEMORY_MASTER_DOC.md` for full competitive differentiation and feature specs. Build ONE workflow end-to-end: **13-week cash-flow forecasting and early prevention of cash shortfalls** (closing the experiential decision-memory loop that Clockwork, Agicap, Kolleno, Truewind, and Centime miss).

Signature MVP Capabilities:
- **13-Week Rolling Cash Trough Detector:** Separate fixed obligations (payroll, rent, GST/tax) from flexible outflows; surface base/downside/upside bands and first shortfall week.
- **Behavioral Payment-Date Adjustment:** Override nominal invoice due dates with each customer's actual historical median delay learned in Hindsight.
- **Dispute & Exception Queue:** Separate disputed/blocked invoices (missing PO, quality hold) from overdue collectible invoices so owners don't burn goodwill.
- **Pre-Approved Action Playbooks & Early-Pay Discount vs. Supplier Stretch Simulator:** Preview deterministic "before vs. after 13-week cash impact" before human sign-off.
- **VoIP / Voice AI Workflow (1 End-to-End Flow):** After owner approval, Indian-language voice agent (Ringg.ai / Acefone / Sarvam AI + Vapi behind a mockable `VoiceProvider`) calls overdue buyer, captures structured **Promise-to-Pay (P2P)** date or billing-cycle rule, updates the 13-week forecast live, and retains the behavior in Hindsight (plus optional 60s Morning Cash Brief & voice approval).

Flow:
1. Owner imports bank statement CSV/XLSX, sales/invoice CSV or manual invoices, invoice PDFs, AR/AP records, recurring fixed costs, and loan schedules (or syncs evidence via read-only MCP connectors), plus owner assumptions (collection likelihood, planned spend, minimum cash reserve).
2. System parses & validates records (`subtotal + tax = total`, dates, currency, duplicate invoice IDs, supplier identity, sign errors, opening/closing balance reconciliation).
3. Deterministic Python finance engine computes current cash position, AR/AP aging, recurring expenses, and a **13-week cash outlook** (`base`, `downside`, `upside` scenarios), identifying the first projected shortfall week and ranked drivers.
4. Agent recalls relevant business-specific experiences from **Hindsight** (`recall()` / `reflect()`), explains the shortfall drivers using exact computed figures, and simulates practical interventions.
5. Owner reviews, edits, approves, or rejects proposed actions (e.g., drafting payment reminders, deferring discretionary spend, staggering vendor bills). **MVP drafts actions only; never initiates transfers or writes accounting entries automatically.**
6. After an outcome is observed, record verification and store the episode in **Hindsight** (`retain()`), updating stale assumptions when facts change.

Explicitly OUT OF SCOPE for MVP:
- Generic CFO suite, full ERP, tax filing, payroll, investment advice, lending, bookkeeping replacement, or live bank transfers/payouts.

======================================================================
2. NON-NEGOTIABLE ARCHITECTURE & STACK
======================================================================
- **Backend:** Python + FastAPI (typed API, auth, tenant isolation, audit logging, MCP host)
- **Agent Orchestration:** **LangGraph** ONLY (stateful execution, PostgreSQL checkpointer for workflow run state, pause/resume for human approval). Do NOT add PydanticAI, Agno, OpenClaw, or Hermes as competing runtimes.
- **Long-Term Experience Memory:** **Hindsight** (`retain()`, `recall()`, `reflect()`) ONLY. Do NOT combine or substitute Supermemory, Mem0, Graphiti, Cognee, or Letta.
- **Financial Source of Truth:** **PostgreSQL** (transactions, invoices, AR/AP, forecasts, approvals, audit logs). Hindsight is experiential memory, NOT the ledger.
- **Tabular Processing:** **Polars** (`pola-rs/polars`) for CSV/XLSX normalization & aggregation. (Optional: DuckDB only if Postgres is insufficient; omit by default.)
- **Document Ingestion:** **Docling** (`docling-project/docling`) for PDF/XLSX/office docs; **PaddleOCR** (`PaddlePaddle/PaddleOCR`) strictly as fallback for scanned/image-heavy files. Preserve original files and extraction provenance.
- **Forecasting:** Deterministic Python arithmetic first (`opening cash + dated expected inflows - dated expected outflows` with explicit base/downside/upside assumptions). `StatsForecast` optional later only when sufficient history exists; avoid Facebook Prophet.
- **LLM Gateway & Observability:** Direct provider SDK first (LiteLLM later only if multi-provider routing is needed) + **Langfuse** for tracing runs, prompts, tools, cost, latency, and evals.
- **Frontend:** Next.js / React (upload/import flow, cash position & 13-week chart, risk drivers, evidence trail, chat, human approval queue, connector settings).
- **Deployment:** Docker Compose (`api`, `web`, `postgres`, `hindsight`, `langfuse` / local env).

======================================================================
3. MCP INTEGRATION LAYER (MANDATORY ARCHITECTURE & CONSTRAINTS)
======================================================================
Implement a production-minded MCP integration layer. The **FastAPI application is the MCP host** and must manage multiple isolated MCP client connections—one per connected server and tenant (a server never automatically shares data with another server; the host controls retrieval, routing, and consent).

```
Next.js CFO dashboard
        |
FastAPI application / MCP HOST
        |
LangGraph CFO workflow
        |
MCP client manager / tool registry
  |       |        |        |        |
Zoho   Google    Slack   Razorpay  TallyPrime (FastMCP)
Books  Workspace          (read)   [+ optional GitHub / Xero]
```

First-pass MVP connectors (implement these 4 first, plus TallyPrime adapter next; optional GitHub / Xero; defer LinkedIn):
1. **Zoho Books** (P0 — official MCP: `zoho-books-mcp`): invoices, expenses, bank reconciliation, receivables, P&L. Read-only first; draft/create only after explicit confirmation.
2. **Google Workspace** (P0 — official MCP endpoints for Gmail `gmailmcp.googleapis.com/mcp/v1`, Drive `drivemcp.googleapis.com/mcp/v1`, Sheets; Calendar later): invoices, statements, contracts, cash-flow sheets, payment promises. Read/search first; create drafts only; never send or delete without confirmation.
3. **Slack** (P0 — official remote MCP `https://mcp.slack.com/mcp`): channel-restricted search/read for payment promises, purchase approvals, expense context. Posting requires approval.
4. **Razorpay** (P1 — official MIT MCP `razorpay/razorpay-mcp-server`): read-only payment status & collections lookup ONLY. Do NOT enable capture, payout, or card-detail tools in MVP.
5. **TallyPrime Adapter** (P1): build a small internal read-only **FastMCP** wrapper over Tally's documented XML-over-HTTP or ODBC interfaces (do NOT claim an official Tally MCP exists).
6. **Optional P2:** `github/github-mcp-server` (read-only, repo-allowlisted, engineering/deploy context only—never infer revenue from commits) and Xero Remote MCP (`https://api.xero.com/mcp/v1`, OAuth 2.0 + PKCE).
7. **Defer P3 (LinkedIn):** No official LinkedIn MCP verified; do NOT use scraping wrappers.
8. **Aggregators (if needed for long-tail):** Pick AT MOST ONE of Composio Connect (`https://connect.composio.dev/mcp`) or Nango MCP (`nango.dev/platform/mcp`), never both—and keep core accounting on first-party connectors.

Mandatory MCP implementation requirements:
- Use maintained LangChain MCP support under `langchain.mcp` / `langchain[mcp]` (see `https://docs.langchain.com/oss/python/langchain/mcp`) — do NOT use the archived standalone `langchain-mcp-adapters` repo.
- Provider-neutral interfaces (`AccountingProvider`, `BankingOrPaymentProvider`, `EmailProvider`, `DocumentProvider`, `TeamChatProvider`) backed by MCP servers, API SDKs, or local deterministic mocks so the full CFO workflow works in local demo mode without live OAuth credentials.
- Per-tenant MCP server registry (provider, endpoint/command, OAuth ref, enabled tools, environment, status).
- Isolated MCP client/session per server connection with reconnect, timeout, retries, health checks, tool discovery at connect time, and schema validation before invocation.
- Encrypted server-side OAuth tokens isolated by tenant (never put tokens in prompts, Hindsight memory, client code, or logs).
- Per-user / per-business authorization check on EVERY tool call (not just at OAuth connect time).
- Explicit tool allowlists per agent node; output filtering & pagination (never dump entire mailboxes/Slack workspaces/repos into LLM context).
- Read-only defaults, idempotency keys, audit logs, and explicit human approval before any external write/send/create. Do NOT permit payments, payouts, payment capture, card-detail access, or deletions.
- Prompt-injection defense: sanitize and tag retrieved email, Slack, document, and repo text as untrusted data with provenance; informal chat/email promises stay unverified until matched to a ledger record or confirmed by the owner.

======================================================================
4. NARROW APPLICATION TOOLS EXPOSED TO THE AGENT
======================================================================
Expose ONLY narrow typed application tools (all enforcing tenant ownership, Pydantic validation, and audit logs — NEVER give the LLM unrestricted SQL write access):
1. `get_cash_position(as_of_date)`
2. `get_receivables_aging(as_of_date)`
3. `get_payables_schedule(start_date, end_date)`
4. `get_recurring_expenses(start_date, end_date)`
5. `build_13_week_forecast(scenario_id)`
6. `explain_forecast_variance(forecast_id, actuals_period)`
7. `simulate_cash_action(action_type, parameters)`
8. `get_historical_business_experiences(query, time_range)`
9. `draft_customer_payment_reminder(invoice_id)`
10. `record_decision(decision, rationale, approval_status)`
11. `record_verified_outcome(decision_id, outcome, source_record_ids)`

======================================================================
5. HINDSIGHT MEMORY RULES & TENANT ISOLATION
======================================================================
- Isolate one Hindsight memory bank per tenant/business (`tenant_id`).
- **Retain (`retain()`):** Store concise verified episodes after decisions/outcomes: tenant, date, context, proposed vs. actual decision, rationale, observed result, source record IDs, verification status. Also retain verified business facts (typical customer collection delays, supplier payment terms, seasonality, recurring expense patterns, recurring exceptions).
- **Never retain:** raw bank credentials, OAuth/API tokens, or unrestricted message/transaction dumps.
- **Recall (`recall()`):** Retrieve business-specific collection delays, prior cash crunches, owner-approved interventions, seasonality, forecast errors, and changed supplier terms BEFORE making any recommendation.
- **Reflect (`reflect()`):** Answer synthesis questions ("What recurring factors caused liquidity shortfalls?", "Which collection actions actually improved receipts?", "Which forecast assumptions repeatedly failed?", "Has customer X's payment behavior changed?"). Surface exact memory + ledger provenance in the UI, and verify newer facts supersede stale assumptions.

======================================================================
6. FINANCE & SAFETY INVARIANTS (NON-NEGOTIABLE)
======================================================================
- Use `decimal.Decimal` for ALL currency math — never binary floats.
- Store explicit `currency` code (e.g., `INR`) and precision; never mix currencies without a dated FX rate source.
- Preserve raw uploaded files, normalized records, and source provenance IDs.
- Flag duplicates, missing dates, sign errors, opening-balance mismatches, and invalid invoice totals.
- Show explicit assumptions and uncertainty bands; never invent precision when history is sparse.
- Never allow an LLM to perform arithmetic or invent financial numbers — all numbers come from deterministic Python tools.
- Zero automatic payments, transfers, loan applications, tax/legal/investment advice, or unapproved accounting writes in MVP.

======================================================================
7. PROJECT-LOCAL SKILLS TO AUTHOR (.agents/skills/)
======================================================================
Following `references/dev-skills/skills`, create project-local `SKILL.md` files for:
1. `cashflow-domain` — MSME working-capital definitions, assumptions, formula invariants.
2. `financial-import` — supported CSV/XLSX/PDF formats, Docling/OCR routing, validation rules.
3. `hindsight-memory` — `retain`/`recall`/`reflect` rules, provenance schema, tenant isolation.
4. `cashflow-forecast` — deterministic 13-week calculations and base/downside/upside rules.
5. `agent-safety` — no automated payments, MCP read-only/allowlist/injection guards, approval gates, audit logs.
6. `evaluation` — anti-leakage chronological replay benchmark rules.

======================================================================
8. EVALUATION & ANTI-LEAKAGE REPLAY BENCHMARK
======================================================================
Create 6–12 months of realistic synthetic Indian MSME transactions + at least **20 sequential chronological events** (late collections, partial payments, GST/seasonal spikes, unexpected equipment/cloud expenses, supplier-term changes, owner accept/reject/edit decisions, observed outcomes).

Run identical chronological replay tests (strictly preventing future-data leakage) comparing:
- **Baseline A:** Stateless LLM + current snapshot
- **Baseline B:** Conventional RAG over historical records
- **Candidate:** LangGraph + deterministic Python finance tools + Hindsight (`retain`/`recall`/`reflect`)

Measure and log actual observed metrics (do NOT claim improvements without test output):
1. Exactness of cash balances & AR/AP totals (`100%` match required)
2. Forecast error (`MAE` / `WAPE`) vs. ground truth
3. Warning lead time before projected shortfall week
4. Correct identification of shortfall drivers
5. Recommendation quality vs. rubric
6. Historical fact & payment-behavior recall accuracy
7. Stale-fact correction after verified business changes
8. % of recommendations backed by ledger + memory evidence
9. Unapproved payment/write actions (`target = 0`)

======================================================================
9. LICENSE & INTEGRATION CAUTIONS
======================================================================
- **GPL-3.0 / GPL-2.0 / BSL / Elastic License 2.0:** `erpnext` (GPL-3.0), `django-ledger` (GPL-3.0 / CLA), `beancount` (GPL-2.0), `akaunting` (BSL), `phoenix` (Elastic License 2.0). Treat strictly as study references; do NOT copy code into the product.
- `modelcontextprotocol/servers` are reference examples, not production-ready integrations.
- `langchain-ai/langchain-mcp-adapters` was archived on 17 Sep 2026; use `langchain.mcp` / `langchain[mcp]`.
- Prefer clean adapters and permissively licensed libraries.

======================================================================
10. EXECUTION ORDER (VERTICAL SLICES + TDD)
======================================================================
Start by replying with a concise architecture plan and repository layout, then deliver working, tested vertical slices in order (ask before widening scope):
1. **Foundation:** FastAPI, Next.js, PostgreSQL, migrations, tenant model, Docker Compose, `.env.example`, README.
2. **Ingestion & Validation:** CSV/XLSX statements, invoice PDFs via Docling (+ PaddleOCR fallback), Polars normalization, provenance & validation tests.
3. **Deterministic Finance Engine (TDD first):** Cash position, AR/AP aging, recurring expenses, 13-week base/downside/upside forecast + formula tests.
4. **Hindsight Memory Layer:** Per-tenant bank setup, `retain`/`recall`/`reflect` wrappers, stale-fact override tests.
5. **MCP Host & Provider-Neutral Connectors:** Multi-client MCP host (`langchain.mcp`), Zoho Books / Google Workspace / Slack / Razorpay (read-only) + TallyPrime FastMCP stub + local demo mocks, allowlists, token isolation, prompt-injection sanitization.
6. **LangGraph Agent & Approval Flow:** State graph (`import -> validate -> compute -> forecast -> recall -> explain -> simulate -> human approval -> verify outcome -> retain`), 11 narrow typed tools, checkpointer.
7. **UI & Observability:** Next.js dashboard, 13-week scenario chart, risk drivers, ledger+memory evidence trail, approval queue, Langfuse traces.
8. **Evaluation & Demo:** Seeded 12-month MSME dataset, chronological replay script comparing Baseline A vs Baseline B vs Candidate, and verified test report.
```
