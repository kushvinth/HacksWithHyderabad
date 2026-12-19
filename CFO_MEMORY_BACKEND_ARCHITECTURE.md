# CFO-Memory — Backend Architecture & Implementation Plan

> **Document Role:** Self-contained backend architecture and implementation blueprint for engineering handoff (Claude) alongside `CFO-Memory Product Design Research.pdf` (product source of truth).
> **Design Boundary:** Architecture, domain model, invariants, Hindsight integration, verification harness, and work packages only. Intentionally excludes application code, scaffolding, migrations, HTTP endpoints, request/response schemas, and OpenAPI (interface contract reserved for joint review with the parallel frontend agent).
> **Date & Verification Snapshot:** 2026-12-19 (Hindsight documentation and PyPI package state verified on this date).

---

## 0. Scope Reconciliation, Contradictions Flagged & Architectural Assumptions

Inspection of both the product source of truth (`CFO-Memory Product Design Research.pdf`) and the existing workspace directory tree (`cfo-memory/`, `CFO_MEMORY_MASTER_DOC.md`, `ARTHAMIND_PRODUCT_AND_ENGINEERING_PLAN.md`, `ARCHITECTURE_AND_EXECUTION_PLAN.md`, `cfo-memory/BACKEND_PLAN.md`, `cfo-memory/DESIGN_SPEC.md`) surfaced eight concrete contradictions and gaps that must be resolved before implementation begins.

### 0.1 Contradictions Between Product PDF and Existing Workspace Tree

| # | Conflict Area | Product PDF (Source of Truth) | Existing Workspace Tree | Architectural Resolution |
|---|---|---|---|---|
| **C1** | **Canonical Demo Company** | **Apex Precision Components Pvt Ltd** (₹8 Cr Chennai auto-ancillary; ₹16,20,000 opening cash; ₹18,00,000/mo fixed outflows = ₹60,000/day; 27.0 buffer days; Q1–Q4 Metro Auto, Sri Murugan Steels, Kaveri Polymers, tooling supplier). | `DESIGN_SPEC.md` & `ARTHAMIND` use **Vardhan Precision Components** (₹6.5L cash, ₹4L stock order, Apex Retail GRN); `seed.py` uses **Kaveri Precision**. | **Apex Precision Components Pvt Ltd** is the primary canonical seed and 60-second centerpiece scenario. Legacy `cfo-memory/backend/` modules (`finance/`, `workflows/`, `storage/`, `agent/`, `memory/hindsight_client.py`) are retired rather than patched in place. |
| **C2** | **Forecast Granularity & Horizon** | **13-week** direct-method rolling forecast + **Encumbered Cash Buffer Days**. | `DESIGN_SPEC.md` proposes a 30-day daily engine (up to 90 days) rolled up to weeks. | **Daily resolution over a 91-day (13-week) horizon** with deterministic weekly rollups. Daily resolution is mandatory to catch exact statutory cliffs (15/45-day deadlines, 31 March FY boundary, Day-45 vs Day-78 mismatch), while weekly aggregation satisfies the 13-week view from one engine. |
| **C3** | **Hindsight Deployment & LLM Speed** | **Hindsight Cloud** for MVP/pilot (20–30 MSMEs), then self-hosted (8+ GB RAM) at 30–50+ MSMEs. Targets 50–500 ms `recall`, 1–10 s `reflect`. | `DESIGN_SPEC.md` D2 assumes self-hosted Hindsight on local CPU Ollama (`qwen3 8B`), which `BACKEND_PLAN.md` measured at **259 s per `retain`**, **510 s consolidation**, and **300 s timeout on `reflect`**. | **Reject CPU-local Ollama for the judged demo.** Use **Hindsight Cloud** (primary) or self-hosted Hindsight backed by a fast hosted LLM API (fallback) so `reflect()` Pre-Mortems and MiniMax Regret Panels run live in seconds. |
| **C4** | **Bank Naming & Linked Knowledge Bank** | One Memory Bank (`msme:{org_uuid}`) paired with one linked Knowledge Bank (`kb:{org_uuid}`) sharing a single ID namespace. | Existing `hindsight_client.py` uses `cfo-memory-{tenant_id}` and has no Knowledge Bank concept. | Adopt `msme:{org_uuid}` + `kb:{org_uuid}` (subject to Claude verifying colon legality in Hindsight bank IDs; fallback separator `msme-{org_uuid}` / `kb-{org_uuid}` if colons are restricted). |
| **C5** | **Existing Hindsight Client Validity** | Hindsight v1.3 APIs (Bank Templates, `update_mode: "append"`, `consolidation_strategies`, `memory_defense`, Knowledge Banks, `is_stale`, `based_on`, HMAC webhooks). | `cfo-memory/backend/app/memory/hindsight_client.py` calls non-existent endpoints, sends unused `limit`/`include_superseded` fields, and invents non-native `fact_key`/`superseded` logic. | Delete the hand-rolled HTTP client; build cleanly on the official **`hindsight-client` (v1.3.2)** SDK plus a contract-faithful test double for offline unit tests. |
| **C6** | **Corporate Tax Rate Precision (Q4 Example)** | Prose states "25.17% corporate rate" yet computes ₹22,00,000 × rate = **₹5,53,696** (exact under `22% × 1.10 × 1.04 = 25.168%`). | Not modeled in existing backend. | Store corporate tax components explicitly (`base_rate`, `surcharge_rate`, `cess_rate`) per organization; compute exact effective rate (`25.168%` for Sec 115BAA domestic companies, `31.200%` for legacy 30% + 4% cess) without intermediate rounding. |
| **C7** | **Action Channel Priority** | WhatsApp-first text & multilingual OPUS voice notes (PDF Tier 5). | `CFO_MEMORY_MASTER_DOC.md` / `DESIGN_SPEC.md` emphasize VoIP outbound calls (Ringg.ai/Sarvam/Vapi) and explicitly mark WhatsApp out of scope. | Design a channel-agnostic **Inbound/Outbound Messaging & Voice Adapter** boundary: first demo runs live via the web workspace + transparent WhatsApp/OPUS voice fixture (and optional live Meta Cloud API webhook if credentials are provisioned), while keeping outbound VoIP cleanly pluggable behind the same approval gate. |
| **C8** | **Band AI Desktop Requirement** | Not mentioned in the PDF. | Hackathon brief requires participants to download and use Band AI Desktop. | Treat **Band AI Desktop strictly as a hackathon participation requirement**; do not introduce an artificial runtime dependency into the CFO-Memory backend unless separately justified. |

### 0.2 Missing Requirements Flagged & Explicit Assumptions

1. **Baseline Operating Cash Neutrality in Apex Q1 Walkthrough (Assumption A1):** The PDF's Q1 numbers show opening cash ₹16,20,000, Murugan outflow −₹22,00,000 on Day 45, and a trough of −₹5,80,000 (`16,20,000 − 22,00,000`) while Metro Auto pays on Day 78. This assumes baseline recurring inflows cover the ₹18,00,000/mo fixed operating outflows so net operating reserve remains ₹16,20,000 prior to the incremental order. The deterministic engine will model explicit baseline inflows and outflows rather than hiding them, reproducing the exact −₹5,80,000 trough under neutral baseline cash flow.
2. **Rounding in Apex Q2 Arbitrage Walkthrough (Assumption A2):** On ₹15,00,000 with `2/10 net 30`, net payable is ₹14,70,000 and 20-day interest at 13.5% p.a. (Actual/365) is `₹10,873.97` (net gain `₹19,126.03`); the PDF rounds to whole rupees (`₹10,874` / `₹19,126`). All internal math will compute exact paise (`0.01`, `ROUND_HALF_UP`) and present whole-rupee display rounding only as a presentation option.
3. **Org-Specific Statutory & Tax Configuration (Assumption A3):** The PDF cites Section 115BAA (`25.168%`) and legacy (`31.2%`) corporate rates, plus RBI Bank Rate `5.50%` (as of Oct 2026 → `16.5%` p.a. MSME penalty rate). Because MSMEs can be proprietorships, partnerships, LLPs, or domestic companies—and RBI rates change—these values must live in versioned configuration tables with effective dates, never hardcoded constants.
4. **First-Demo vs. Production-Horizon Scope Boundary (Assumption A4):** Every feature across Tiers 1–5, compliance guardrails, and the 5-dimension evaluation harness is designed into the backend architecture without silently dropping any capability. External integrations requiring third-party commercial credentials (Meta WhatsApp Business API, Zoho/QBO/Xero OAuth, TallyPrime Windows host, RazorpayX, partner-routed RBI Account Aggregator) are implemented behind strict adapter interfaces with **transparently labeled fixtures** for the hackathon demo, while **Hindsight stays 100% live** in every judged workflow.
5. **Knowledge Bank Retrieval Caveat (Assumption A5):** Per the PDF (verified against Hindsight docs), only `reflect()` automatically queries linked Knowledge Banks; `recall()` and `mental_models` do not. Any fast-path check requiring contract/Udyam verification must explicitly invoke the Knowledge Bank search endpoint in parallel with `recall()`.

---

## 1. Hackathon Context & Judging Alignment

Judging weights: **Innovation (30%)**, **Hindsight Memory (25%)**, **Technical Implementation (20%)**, **User Experience (15%)**, and **Real-World Impact (10%)**.

- **60-Second Proof Mandate:** Within 60 seconds, a judge must observe a fresh session where prior verified experience changes a real working-capital decision—not by parroting a chat transcript, but by triggering different deterministic checks, surfacing cited past failures, verifying a linked statutory document, and altering the recommended terms.
- **Evidence & Demo Alignment:** Every backend workflow emits inspectable, immutable audit traces (`decision_id`, `based_on` Hindsight memory IDs, Knowledge Bank document references, deterministic formula inputs/outputs, and live Hindsight Web UI / Cloud dashboard visibility). These traces directly supply verifiable evidence for the GitHub documentation, live demo, demo video, and team content deliverables.

---

## 2. Learning Through Action — Why This Is Not a Conventional RAG Chatbot

### 2.1 Architectural Prohibition on Conventional RAG Workarounds
CFO-Memory introduces **no separate vector database**, **no custom document-chunking pipeline**, and **no chat-transcript replay buffer** as a memory layer. All experiential memory lives natively in **Hindsight Memory Banks** (4-arm parallel retrieval: semantic + BM25 + entity/causal graph + temporal ranking with RRF and reranking), and verbatim immutable contracts/certificates live natively in **Hindsight Linked Knowledge Banks** (zero-LLM multimodal indexing).

### 2.2 What Active Experiential Learning Does vs. Document Retrieval
A conventional retrieval-only system fetches static passages that look lexically or semantically similar to the current query. While an engineered retrieval pipeline *can* surface a past note about a customer or contract, it leaves five closed-loop operational behaviors undone unless a dedicated experiential memory and verification architecture is built around it:

1. **Structured Pre-Commitment Recording (Criteria-First Capture):** Before a choice is made, the system forces explicit assumptions (expected collection day, expected margin, liquidity floor, alternatives rejected) into a stable decision record rather than passively indexing unstructured chat logs.
2. **Proactive Post-Decision Outcome Verification (No User Prompt Required):** On scheduled 30/60/90-day review dates, a background attribution job wakes up autonomously, reconciles bank/ERP actuals against the frozen expectation snapshot, computes deterministic variance, and appends a verified postmortem to the original decision record.
3. **Self-Attribution of Agent Advice (`Experience Facts`):** The system retains *its own prior recommendation* with explicit speaker attribution (`context="The CFO-Memory agent is speaking"`) paired with whether that advice succeeded or failed—enabling future sessions to audit prior advice quality.
4. **Chronological Belief Revision Without History Erasure:** Hindsight consolidates recurring evidence into Observations and delta-refreshed Mental Models that preserve temporal transitions (*"Customer paid in 25 days for 6 months, then shifted to 70+ days over the last 3 cycles"*) rather than averaging stale and recent chunks or letting an older high-similarity passage dominate.
5. **Active Tool & Policy Adaptation:** Recalled observations and linked Knowledge Bank facts directly alter *which deterministic calculators execute*, *what risk posture triggers* (Level 1 fast check vs Level 2 Skeptical Pre-Mortem vs Level 3 Adversarial MiniMax Regret Panel), *what missing information the agent asks for*, and *what conditional terms are required before approval*.

### 2.3 Experiential Learning vs. Model Weight Retraining
CFO-Memory **never retrains or fine-tunes LLM weights**. Base model weights remain frozen across all tenants and quarters. Behavioral improvement occurs through three non-parametric mechanisms:
- **Persistent Biomimetic Memory State (Hindsight):** Accumulated World Facts, Experience Facts, consolidated Observations with `proof_count` and temporal bounds, delta-refreshed Mental Models, and verbatim Knowledge Bank documents.
- **Disposition-Governed Reasoning (CARA):** Fixed analytical personas (Skeptical CFO; Liquidity Guardian vs. Growth Operator) conditioning how `reflect()` weighs recalled evidence against hard Directives.
- **Deterministic Parameter Calibration (PostgreSQL):** Verified historical settlement days, GSTR-2B compliance rates, and holdback flags derived from reconciled records and fed into the `Decimal` cash engine.

This separation guarantees instant per-tenant learning, full auditability, zero cross-tenant weight leakage, and clean DPDP right-to-erasure compliance.

### 2.4 End-to-End Trace: Apex Precision Components Pvt Ltd (Q1 → Q4 → Post-Q4 Conflicting Correction)

All steps operate on tenant `Apex Precision Components Pvt Ltd` (`msme:{org_uuid}` + `kb:{org_uuid}`), opening cash ₹16,20,000, fixed outflows ₹18,00,000/mo (₹60,000/day = 27.0 buffer days), liquidity floor 15 days (₹9,00,000), corporate tax regime Section 115BAA (`25.168%`), OD credit line at `13.5%` p.a.

| Step & Period | Trigger | Responsible Component | Evidence Read / Written | State Transition | Resulting Action (Tool / Proactive / Question / Approval) |
|---|---|---|---|---|---|
| **1. Q1 Setup (Apr)** | Onboarding ingest of Udyam PDF & opening books | Ingestion & KB Service; Deterministic Ledger | Reads Sri Murugan Steels Udyam PDF (Small Enterprise, manufacturer) & opening balances. Writes raw PDF to `kb:{org_uuid}` (zero-LLM) and ledger records to PostgreSQL. | `org.status: active`; `supplier(murugan).mse_eligible = true` (`cap = 45d`). | Verifies Week-1 statutory readiness without waiting for memory history. |
| **2. Q1 Initial Decision (Apr 02)** | Founder asks to accept Metro Auto ₹35L order (nominal Net 45) requiring ₹22L steel from Murugan (Net 45) | Orchestrator + Criteria-First Capture + Cash Engine | `recall()` finds no prior Metro Auto history. Deterministic engine computes ₹13L gross margin, aligned nominal Day-45 inflow/outflow, lowest cash ₹16.20L. Retains `decision-2026-04-metro-auto` (`record_kind:decision_thesis`, `role:founder`). | `decision: committed`; scheduled background jobs created for **Day 30, Day 60, Day 90** attribution. | **Asks missing info** (advance %, credit terms, review dates); **seeks founder confirmation** to log commitment; schedules autonomous future reviews. |
| **3. Q1 Actuals & Trough (May–Jun)** | Bank statement / ERP sync lands Murugan payment (−₹22L on Day 45) and delayed Metro Auto receipt (+₹35L on Day 78) | Reconciliation Service + Deterministic Ledger | Reconciled bank lines show −₹5,80,000 trough on Day 45–77 and ₹6,00,000 emergency personal credit card draw. | `invoice(metro-q1).actual_settlement_days = 78` (`+33d` variance); `counterparty_stats(metro)` updated deterministically. | Ledger truth updated; raw bank rows remain in PostgreSQL (never retained raw into Hindsight). |
| **4. Q1 Autonomous Attribution (Jul 01 — Day 90)** | **Scheduled Review Job fires (NO user prompt)** | Outcome Attribution Worker + Hindsight Outbox | Deterministic comparator computes `expected_days=45` vs `actual_days=78` (`+33d`), `trough=-₹5,80,000`, `credit_card_draw=₹6,00,000`. Appends `outcome_postmortem` to `decision-2026-04-metro-auto` (`update_mode: "append"`) + retains Experience Fact (`context="The CFO-Memory agent is speaking"`). | `decision.status: open → verified`; Hindsight background consolidation creates Observation on Metro Auto's 78-day effective cycle & delta-refreshes `mm-decision-track-record` and `mm-counterparty-reliability`. | **Proactive agent notification** sent to founder summarizing variance and learned lesson without waiting for a prompt. |
| **5. Q2 Arbitrage Win (Jul 15)** | Non-MSE tooling vendor offers `2/10 net 30` on ₹15L bill | Orchestrator + Arbitrage Calculator + `recall()` | Deterministic calculator: `37.24%` implied APR vs `13.5%` OD line (`₹10,873.97` interest vs `₹30,000` discount = `+₹19,126.03` net gain). `recall()` confirms zero disputes & OD headroom > 15-day floor. | `action: pending_approval → approved`; Experience Fact retained after bank clearance confirms win. | **Invokes deterministic arbitrage tool**; presents Before/After buffer impact; **seeks approval** before founder executes payment externally. |
| **6. Q3 GST Shock (Nov 15)** | GSTR-2B JSON sync shows Kaveri Polymers failed to file GSTR-1 on ₹25L + ₹4.5L GST bill paid in Oct | GST Reconciliation Service + Outbox | Deterministic GST engine flags ₹4,50,000 blocked ITC under Sec 16(2)(aa) → `7.5` cash buffer days wiped out on Nov 20 cash ledger payment. Retains `counterparty_behavior` + `statutory_risk` tagged `role:founder` + `role:ca`. | `vendor(kaveri).gst_holdback_recommended = true`; `mm-counterparty-reliability` delta-refreshes; CA scope consolidates audit-ready exposure separately from founder scope. | **Proactive alert** to Founder and CA; future PO drafts to Kaveri automatically trigger 18% GST check-and-hold recommendation. |
| **7. Q4 Fresh Session After Restart (Feb 05)** | **Process restarted; brand-new session.** Founder sends WhatsApp voice note: *"Should we take Metro's ₹35L Q4 rush order?"* | Voice/STT Adapter → Orchestrator → `reflect()` (Level 3 MiniMax Panel) + KB Search + Statutory Engine | **Zero in-memory state.** `reflect()` retrieves Q1 `decision-2026-04-metro-auto` postmortem + Metro Auto 78-day Observation; linked `kb:{org_uuid}` verifies Murugan's Udyam Small Enterprise PDF (`document wins`); deterministic engine detects Murugan's Day-45 deadline crosses **31 March** → computes exact **₹5,53,696** cash tax disallowance (`25.168%`) + **16.5% p.a.** monthly compound interest. | High-stakes trigger (`exposure > 50% buffer` + `31 March cliff`) escalates from Level 1 → **Level 3 MiniMax Regret Panel** (Liquidity Guardian vs Growth Operator). | **Invokes statutory & scenario tools automatically**; delivers cited recommendation (*"Decline standard terms; accept only with ≥35% advance ₹12.25L or TReDS discounting <14% APR before March 31"*); **asks missing info** (*"Do you have an active TReDS/bill-discounting quote?"*); **seeks approval** before drafting counter-proposal to Metro Auto. |
| **8. Later Correction / Conflicting Outcome (May–Aug, Post-Q4)** | **Conflicting outcome arrives:** Metro Auto moves to automated ERP payables and settles 2 consecutive invoices on Day 42; *and* CA submits a correction showing Kaveri Polymers' Q3 invoice was actually filed under an amended GSTIN and ITC was recovered in Dec | Correction Service + Reconciliation + Hindsight Curation | Deterministic stats recalculate Metro Auto rolling settlement median (preserving prior 78d history) and clear Kaveri's recovered ITC. Backend retains new reconciled `counterparty_behavior` facts with current ISO 8601 timestamps and applies curated correction (`PATCH` / append with `role:ca` audit note) on Kaveri's exposure. | Metro Auto Observation transitions chronologically (*"stretched to 78d in Q1 2026; improved to 42d in Q1–Q2 FY27 after ERP switch — verify on large orders"*); Kaveri holdback shifts from `hard_hold` to `verify_gstin_before_release`. | **Belief revision without erasing history**: next Metro Auto order downgrades from hard rejection to *cautious conditional check* (requiring confirmation of ERP PO enrollment), while preserving full audit evidence of both the Q1 trough and the Q5 recovery. |

---

## 3. Stack Selection & Deployment Architecture

### 3.1 Verification of Official Hindsight Documentation (Checked 2026-12-19)

| Source / Artifact Checked | Verified Capability / Version | Architectural Implication |
|---|---|---|
| `hindsight.ai/oss/developer/api/quickstart` & PyPI (`hindsight-client`) | **`hindsight-client==1.3.2`**, REST `/v1/default/banks/{bank_id}/...`, MCP endpoint at `/mcp` | Official Python SDK is current and eliminates hand-rolled HTTP drift. |
| PyPI (`hindsight-langgraph`, `hindsight-pydantic-ai`) | **`hindsight-langgraph==0.2.0`** (`create_hindsight_tools`, recall/retain nodes, `HindsightStore`); `hindsight-pydantic-ai` available | Use `hindsight-client` directly in our adapter (plus LangGraph orchestration for pause/resume approvals); **never** rely on `HindsightStore.adelete()` (documented no-op). |
| Hindsight Bank Templates, Consolidation Strategies, Memory Defense, Knowledge Banks, Webhooks | Idempotent JSON Bank Template import; per-scope `consolidation_strategies` (first match wins whole, cannot claim untagged scope, no tag negation); write-time `memory_defense` (`redact`/`block`, not retroactive); verbatim multimodal Knowledge Banks (document wins in `reflect()`); `is_stale` freshness signal; `based_on` provenance; `X-Hindsight-Signature` HMAC-SHA256 webhooks with `memory_unit_count`. | Maps cleanly to our dual-audience Founder/CA split, DPDP safeguards, zero-fact audit retries, and contract-beats-memory rule. |

### 3.2 Comparison of Three Plausible Backend Stacks

| Criterion | **Option A (Selected): Python 3.12 + FastAPI + LangGraph + PostgreSQL 16 + `hindsight-client` + DB-Backed Worker** | **Option B: Python 3.12 + FastAPI + Pydantic AI + PostgreSQL + Celery + Redis** | **Option C: TypeScript (NestJS/Next.js) + `@vectorize-io/hindsight-client` + Prisma + BullMQ + Redis** |
|---|---|---|---|
| **Hindsight SDK Coverage** | First-class (`hindsight-client==1.3.2` + `hindsight-langgraph==0.2.0`). Full support for templates, reflect, recall, curation, webhooks. | Good (`hindsight-client` + `hindsight-pydantic-ai`), though `hindsight-pydantic-ai` has thinner release cadence. | Good (`@vectorize-io/hindsight-client` + AI SDK tools), slightly behind Python on newest bank template/curation helpers. |
| **Numerical Correctness** | Native stdlib `decimal.Decimal` (`ROUND_HALF_UP`), zero floating-point drift; matches existing tested math primitives in workspace. | Same Python `Decimal` strength. | Requires third-party `decimal.js`/`big.js` discipline across every boundary; easier to leak JS `number` floats. |
| **Background Work & State** | **Simplest reliable model:** PostgreSQL transactional outbox + scheduled review jobs executed by an in-process async worker (or single sidecar worker) using `SELECT ... FOR UPDATE SKIP LOCKED`. Zero Redis/broker ops. | Adds Redis + Celery worker/beat infrastructure—unnecessary operational failure points during a hackathon. | Adds Redis + BullMQ—extra moving parts for single-team hackathon setup. |
| **Orchestration & Approvals** | **LangGraph** natively supports stateful checkpointing (PostgresSaver) and human-in-the-loop `interrupt()` / resume for approval gates and Level 1/2/3 routing. | Pydantic AI excels at typed single-turn agents, but multi-step pause/resume approval workflows require custom state persistence. | Custom state machine needed for multi-day human approvals and demo-clock stepping. |
| **Hackathon Setup & Reuse** | Aligns directly with existing Python workspace, `docker-compose.yml`, and `Decimal` test suite; minimal dependency footprint. | Moderate rewrite + extra Redis service. | Full language rewrite away from existing Python backend core. |

**Decision:** Choose **Option A (Python 3.12 + FastAPI + LangGraph + PostgreSQL 16 + `hindsight-client==1.3.2` + Postgres-backed Transactional Outbox & Scheduler)**. It is the simplest architecture that satisfies deterministic `Decimal` exactness, restart-safe transactional outbox delivery, LangGraph approval interrupts, and zero message-broker overhead.

### 3.3 Hindsight Hosting Decision: Cloud vs. Self-Hosted

| Dimension | **Hindsight Cloud (Selected Primary for Hackathon & Pilot 1–30 MSMEs)** | **Self-Hosted Hindsight OSS (Fallback & Post-Pilot >30–50 MSMEs / India Residency)** |
|---|---|---|
| **Setup & Reliability** | Managed scaling, backups, 99.9% SLA, built-in Cloud Console for judges to inspect memories live, starter credits. Zero local RAM contention. | Docker (`images.hindsight.ai/hindsight:latest`) + Postgres/pgvector. Requires **≥8 GB RAM** (EmbeddingGemma 2 holds ~3.7 GB resident, spiking >5 GB on PDF ingest) plus an external fast LLM API key. |
| **Latency for Live Demo** | Predictable 50–500 ms `recall()`, 1–10 s `reflect()`. | Fast *only* when wired to a hosted LLM API (OpenAI/Gemini/Groq). **Measured failure on local CPU Ollama (`qwen3 8B`):** 259 s retain, 300 s reflect timeout. |
| **Data Residency & Unit Economics** | USD 6.35–26.01/MSME/mo under write discipline; acceptable for hackathon & initial non-restricted pilot. | MIT license, zero usage caps, full Indian in-country hosting for DPDP enterprise/bank partners. |

**Decision:** Run **Hindsight Cloud** for the hackathon demo and initial pilot, keeping our `MemoryGateway` adapter URL/auth-configurable so switching to **Self-Hosted Hindsight (with hosted LLM API)** is an environment change with zero business-logic edits.

### 3.4 Mandatory Pre-Build Verification Checklist for Claude
Before writing production code, Claude must execute a 15-minute live smoke test against the target Hindsight instance (`hindsight-client==1.3.2`) to confirm:
1. **Bank ID character rules:** Verify whether colons (`msme:{org_uuid}`, `kb:{org_uuid}`) are accepted in URL paths and Bank Templates API, or whether hyphenated prefixes (`msme-{org_uuid}`, `kb-{org_uuid}`) must be used.
2. **`update_mode: "append"` tag preservation:** Verify whether appending to an existing `document_id` preserves existing tags when tags are omitted, or whether the adapter must always re-pass the complete canonical tag list on every append (recommended defensively regardless).
3. **Knowledge Bank API parity:** Confirm exact Knowledge Bank creation, linking, file upload, and direct search methods in `hindsight-client==1.3.2` (Cloud vs OSS container).
4. **Bank Template schema exactness:** Validate the PDF's Bank Template JSON against `POST /v1/default/banks/{bank_id}/import` (specifically `consolidation_strategies`, `mental_model_delta_use_decision_model`, `min_refresh_interval_seconds`, `entity_labels` with `tag: true`, and `memory_defense`).
5. **Webhook signature header format:** Verify `X-Hindsight-Signature` prefix/encoding (hex vs `sha256=` prefix) on raw request bytes and confirm `memory_unit_count` field name in `retain.completed` payloads.
6. **Memory curation & deletion:** Confirm exact SDK/REST methods for `PATCH` memory curation, `GET` observation history, and hard bank + Knowledge Bank deletion for DPDP erasure.

---

## 4. System Architecture & Complete Feature Coverage

### 4.1 Component Architecture Diagram

```mermaid
flowchart TB
    subgraph UNTRUSTED["Trust Boundary 1: Untrusted External Channels & Sources"]
        FE["Parallel Frontend Workspace"]
        WA["WhatsApp Business Cloud API\n(Text + OPUS Audio / Fixture)"]
        EXT_ACC["Accounting & Bank Feeds\n(Zoho/QBO/Xero/Tally/RazorpayX/AA or Fixtures)"]
        DOCS["Uploaded Raw Files\n(PDF Bank Stmts, Udyam, Loan Letters, GSTR-2B JSON)"]
    end

    subgraph EDGE["Trust Boundary 2: Auth, RBAC & Untrusted Input Sanitization"]
        AUTH["Auth & Tenant Context Resolver\n(Derives org_uuid, role:founder | role:ca)"]
        INGEST["Ingestion & Sanitization Pipeline\n(SHA-256 Hash, Schema Validation, STT, Secret/PII Scrub)"]
        WH_VER["Hindsight Webhook Verifier\n(HMAC X-Hindsight-Signature on raw bytes)"]
    end

    subgraph ORCH["Plane 3: Governed Agent Orchestration (LangGraph)"]
        ROUTER["Stakes & Freshness Router\n(Level 1 Fast / Level 2 Pre-Mortem / Level 3 MiniMax)"]
        CAP["Criteria-First Decision Capture\n& Missing-Info Interrogator"]
        APPR["Human Approval Gate\n(LangGraph Interrupt / Pause-Resume)"]
        NAR["Grounded Narrator & Brief Builder\n(Zero-Arithmetic Policy + Citation Binder)"]
    end

    subgraph MATH["Plane 1: Deterministic Ledger & Math Engine (Pure Python Decimal)"]
        CASH["91-Day / 13-Week Cash Engine\n& Encumbered Buffer Days"]
        SIM["Counterfactual Scenario Simulator\n(Full Curve Re-Run)"]
        STAT["Statutory Penalty & Shield Engine\n(Sec 37(2)(g)/43B(h), GST Rule 37, Labour Code)"]
        ARB["Working-Capital Arbitrage Calculator\n(Implied APR vs Credit Line)"]
        RECON["Reconciliation & Variance Engine\n(Expected vs Actual Attribution)"]
    end

    subgraph PERSIST["Authoritative Relational & Binary Stores"]
        PG[("PostgreSQL 16\nLedger, Invoices, Rules, Decisions,\nApprovals, Consents, Outbox, Jobs, Audit")]
        BLOB[("Immutable Blob Store\nRaw PDFs, Audio, CSVs, GSTR-2B")]
    end

    subgraph WORKERS["Asynchronous Background Workers (DB-Backed)"]
        OUTBOX_W["Hindsight Outbox Worker\n(Async retain, idempotent upsert/append, backoff)"]
        REVIEW_W["30/60/90-Day Attribution & Weekly Brief Scheduler\n(Proactive Agent Loops + Demo Clock)"]
        REPROC_W["Zero-Fact Reprocess Worker\n(Triggered on memory_unit_count = 0)"]
    end

    subgraph HS["Plane 2: Hindsight Memory & Knowledge Plane (Per-Tenant Isolated)"]
        MEM_B[("Memory Bank msme:org_uuid\nFacts, Experiences, Observations,\nDelta Mental Models, Directives, Memory Defense")]
        KB_B[("Linked Knowledge Bank kb:org_uuid\nVerbatim PDFs: Udyam, Loans, Leases\nZero-LLM Multimodal Index")]
        LLM["Hosted LLM Provider\n(Narration, Hindsight Extraction & Reflect)"]
    end

    FE --> AUTH
    WA --> INGEST
    EXT_ACC --> INGEST
    DOCS --> INGEST
    INGEST --> AUTH

    AUTH --> ROUTER
    AUTH --> PG
    INGEST --> BLOB
    INGEST --> PG
    INGEST -->|"Verbatim legal/statutory PDFs"| KB_B

    ROUTER -->|"Sync Hot Path: recall() <=500ms"| MEM_B
    ROUTER -->|"Sync Fast Contract Check"| KB_B
    ROUTER -->|"Deliberative: reflect() 1-10s"| MEM_B
    MEM_B -.->|"Linked KB Read (Document Wins)"| KB_B
    MEM_B -.-> LLM

    ROUTER --> CAP
    ROUTER --> CASH
    ROUTER --> SIM
    ROUTER --> STAT
    ROUTER --> ARB
    CAP --> APPR
    APPR --> PG
    ROUTER --> NAR
    NAR -.-> LLM

    CASH --> PG
    SIM --> PG
    STAT --> PG
    RECON --> PG

    PG -->|"Transactional Outbox Rows"| OUTBOX_W
    OUTBOX_W -->|"Async retain() / append"| MEM_B
    REVIEW_W --> RECON
    REVIEW_W -->|"Enqueue Attribution / Brief"| PG
    MEM_B -->|"Signed Webhook"| WH_VER
    WH_VER -->|"memory_unit_count = 0"| REPROC_W
    REPROC_W -->|"Reprocess with Expanded Context"| MEM_B
```

### 4.2 Complete Feature Coverage Matrix (Every Feature from Product PDF)

Every feature in Tiers 1–5, the Feature-to-Hindsight Capability Matrix, Security/Compliance, and the Evaluation Harness is explicitly tracked below. Zero features are silently dropped.

| Feature ID & Heading | Backend Module | Primary Data Source | Trigger | Output | Hindsight Role | Demo Mode & Dependency | Observable Acceptance Test |
|---|---|---|---|---|---|---|---|
| **T1.1 Criteria-First Decision Capture** | `orchestration/decision_capture` + `ledger/decisions` | Founder input + current ledger snapshot | Founder proposes material outlay, credit order, hire, or loan | Committed Decision record with frozen numeric assumptions, alternatives rejected, and 30/60/90-day review jobs | Async `retain()` with stable `decision-{yyyy}-{mm}-{slug}`, ISO 8601 timestamp, `record_kind:decision_thesis`, `role:founder` | **Live (Centerpiece)** | Committing a decision persists frozen expectations in Postgres, schedules 3 review jobs, and creates an inspectable Hindsight document with `memory_unit_count > 0`. |
| **T1.2 Memory-Grounded Pre-Mortem** | `orchestration/premortem` + `math/simulator` | Recalled org history + deterministic cash/penalty curve | Pre-commitment decision evaluation | Structured Pre-Mortem exposing concrete company-specific failure modes with `based_on` citations and exact cash/tax impact | `reflect()` with Skeptical CFO disposition (`4/5/3`) + linked KB read | **Live (Centerpiece)** | On Apex Q4 order, cites Q1's `decision-2026-04-metro-auto` postmortem and Murugan's Udyam PDF; zero generic uncited claims. |
| **T1.3 Automated 30/60/90-Day Outcome Attribution & Belief Revision** | `workers/attribution` + `math/reconciler` | Reconciled bank/ERP actuals vs frozen decision snapshot | Scheduled review date reached (or Demo Clock advance) — **no user prompt** | Variance report (assumed vs actual days/margin/trough), updated deterministic counterparty stats, founder notification | `retain(..., update_mode="append")` on original `decision_id` (`record_kind:outcome_postmortem`) + Experience Fact (`context="The CFO-Memory agent is speaking"`) | **Live (Centerpiece)** | Advancing demo clock to Day 90 autonomously computes `+33d` variance, appends to original Hindsight doc, and updates Observations without any user prompt. |
| **T2.1 Counterparty Payment Drift Radar** | `math/counterparty_stats` + `memory/gateway` | Reconciled AR/AP settlement dates + Hindsight observations | Invoice settlement sync or pre-order query | Effective payment days, drift alert (e.g., 20d → 32d → 48d), chronological transition narrative | Observations (`occurred_start`/`occurred_end`, `proof_count`), temporal spreading activation, `mm-counterparty-reliability` | **Live (Walkthrough)** | Ingesting 6 months of 25-day payments followed by 3 months of 70-day payments preserves *both* states chronologically rather than averaging to 40 days. |
| **T2.2 GST Filing Reliability & Check-and-Hold Radar** | `math/gst_guardian` + `memory/gateway` | GSTR-2B/IMS JSON + vendor purchase register | Monthly GSTR-2B reconciliation or new PO draft | Vendor ITC default history, blocked cash impact (buffer days), automatic 18% GST holdback clause recommendation | `retain()` under `counterparty_behavior` + `statutory_risk`; fast `recall()` on PO draft; `mm-counterparty-reliability` | **Live (Walkthrough; GSTR-2B via uploaded JSON fixture)** | After Q3 Kaveri Polymers GSTR-1 miss (₹4.5L ITC = 7.5 buffer days), drafting a new Kaveri PO surfaces the default and recommends an 18% GST holdback. |
| **T2.3 Informal Commercial Nuance Memory** | `memory/gateway` + `orchestration/router` | Founder voice/text notes, negotiation outcomes | Conversational capture & pre-negotiation query | Recalled commercial context (grace windows, lender reply lag, price-lift tolerance) | World & Experience Facts with entity co-occurrence graph | **Live (Walkthrough)** | Retaining a distributor's monsoon grace window or customer's 6% price-lift acceptance surfaces accurately when querying supplier/pricing options in a new session. |
| **T3.1 Level 1 — Fast Cash Check (<1s)** | `orchestration/router` + `math/cash_engine` | Postgres ledger + Hindsight `recall()` + KB search (if needed) | Routine operational query ("Can I pay Vendor X today?") | Sub-second deterministic balance/payroll safety verdict + recalled counterparty notes | Hot-path `recall()` only (50–500 ms, zero LLM synthesis) | **Live (Walkthrough)** | Routine payment check completes in <1 s (excluding network jitter) without invoking `reflect()`, using deterministic payroll protection rules. |
| **T3.2 Level 2 — Skeptical CFO Pre-Mortem (2–5s)** | `orchestration/router` + `math/simulator` | Primary bank + deterministic stress scenario | Standard material commitment | Adversarial cash-risk analysis questioning optimistic assumptions while accounting for founder pay stress | `reflect()` with primary bank disposition (`skepticism: 4, literalism: 5, empathy: 3`) | **Live (Centerpiece)** | Challenges optimistic Net-45 collection assumptions using cited past outcomes and enforces deterministic floor checks. |
| **T3.3 Level 3 — High-Stakes MiniMax Regret Panel (5–10s)** | `orchestration/panel` + `math/simulator` | Identical recalled memory graph + identical deterministic stress test | Triggered when new debt >15% rev, major hire/expansion, or credit exposure >50% cash buffer | Two contrasting structured briefs (**Liquidity Guardian** `5/5/2` vs **Growth Operator** `2/2/4`) + explicit actionable fault line | Two disposition-parameterized reasoning passes over identical recalled memory + KB facts | **Live (Centerpiece)** | On Apex Q4 ₹35L order (exposure >50% of ₹16.2L buffer), outputs both postures over identical deterministic numbers and surfaces the ≥35% advance / <14% APR fault line. |
| **T4.1 Sec 43B(h) / Sec 37(2)(g) MSME Payables Shield** | `math/statutory_msme` + `memory/kb_gateway` | AP bills + Udyam PDFs + written terms + RBI rate config | Bill ingest, weekly payment run, pre-order check, 14-day cliff timer | 15/45-day deadline alerts, 31 March disallowance tax hit (`25.168%` / `31.2%`), 3× RBI monthly compound interest (`16.5%`), MCA Form 1 penalty exposure | Linked `kb:{org_uuid}` stores verbatim Udyam PDFs & written credit agreements (`document wins`); Hard Directives | **Live (Centerpiece)** | Flags Murugan's Feb ₹22L bill crossing 31 March; computes exact ₹5,53,696 tax hit and 16.5% interest; overrides any founder verbal misrecollection using the Udyam PDF. |
| **T4.2 GST IMS, GSTR-2B & 180-Day Rule 37 / Sec 16(4) / Rule 88D Guardian** | `math/gst_guardian` | AP aging + GSTR-2B/IMS status + payment ledger | Daily statutory sweep & GSTR-2B ingest | IMS pending-acceptance alerts (inaction = acceptance), 180-day Rule 37 ITC reversal + 18% p.a. interest warnings (ignoring vendor advances), Sec 16(4) Nov-30 cutoff, Rule 88D 7-day notices | Retains chronic statutory patterns under `record_kind:statutory_risk`, `role:ca` | **Live (Walkthrough; GSTR-2B/IMS fixture)** | Identifies an unpaid invoice at Day 166 (14 days before Rule 37 cliff), refuses to reset clock on a vendor advance, and computes exact 18% p.a. reversal interest. |
| **T4.3 Labour Code 50%-Basic-Pay Hiring Simulator** | `math/labour_simulator` | Proposed CTC, current payroll structure, statutory PF/gratuity rules | Founder evaluates a hiring decision | Deterministic delta in monthly cash outflow (Basic+DA ≥50% CTC → 12% PF + 4.81% gratuity vs legacy 30%-basic payroll) fed into 91-day cash curve | Retained as `decision_thesis` if founder commits hire; recalled during subsequent hiring waves | **Live (Walkthrough)** | Simulating a ₹12L/yr hire accurately computes increased employer PF and gratuity cash outflow under 50%-Basic floor and shifts 91-day cash curve accordingly. |
| **T4.4 13-Week Rolling Cash Forecast & Encumbered Buffer Days** | `math/cash_engine` | Reconciled bank balances, AR/AP, recurring commitments, encumbered tax/statutory reserves, JPMorgan industry medians | Dashboard load, transaction sync, scenario run | 91-day daily + 13-week weekly projection, Unencumbered True Cash Buffer Days vs industry median, first breach day & trough | `mm-liquidity-guardrails` caches guardrail summary; Hindsight supplies behavioral narrative (never raw numbers) | **Live (Centerpiece)** | Separates restricted tax cash (e.g., USD 40K out of USD 150K → 2.2 mo vs 3.0 mo apparent) and classifies 20 buffer days as safe for restaurants (16d median) vs critical for professional services (33d median). |
| **T4.5 Working-Capital Arbitrage Calculator** | `math/arbitrage` | Supplier discount terms (`d/t_d net t_n`), credit line APR & headroom, liquidity floor | Early-pay discount offer or weekly cash sweep | Deterministic Implied APR, credit-draw interest cost, net rupee gain, spread, and floor-headroom safety check | `recall()` checks vendor billing dispute history; logs verified arbitrage gain as Experience Fact | **Live (Walkthrough — Apex Q2)** | On ₹15L `2/10 net 30` vs `13.5%` OD line, computes `37.24%` APR, `₹10,873.97` interest, `+₹19,126.03` net gain, verifies zero disputes, and recommends taking discount. |
| **T4.6 Proactive Lender Negotiation & Behavioral Context Packet** | `orchestration/lender_packet` + `math/cash_engine` | 13-week reconciled forecast + Hindsight verified decision trail | Distress detected 60–90 days ahead OR founder requests lender pack | Structured underwriting dossier combining deterministic 13-week forecast, seasonal/exempt-sales context, and timestamped Hindsight audit trail of disciplined decisions | `reflect()` compiles cited behavioral track record from `mm-decision-track-record` + `based_on` facts | **Live (Walkthrough; PDF/JSON export)** | Generates an evidence-backed packet 60+ days before a modeled covenant/cash breach with zero fabricated numbers and verifiable memory citations. |
| **T5.1 WhatsApp-First Text & Multilingual Voice Note Channel** | `channels/whatsapp_adapter` + `channels/stt_service` | Inbound WhatsApp text / `.ogg` OPUS voice media | Webhook event or demo voice-upload trigger | Multilingual transcription → deterministic checks + Hindsight `recall()`/`reflect()` → text or `.ogg` OPUS reply within 24h window | Retains distilled decision/query intent (never raw chatter) with speaker context & original-script entity preservation | **Fixture-Backed (or Live if Meta + STT keys provided)** | Uploading a regional/code-mixed OPUS audio fixture executes external STT, runs Q4 Pre-Mortem, and produces a cited reply artifact with `[FIXTURE]` or `[LIVE]` provenance. |
| **T5.2 Weekly "8-Number + 1 Anomaly" Operating Brief** | `workers/weekly_brief` + `orchestration/narrator` | Deterministic weekly KPIs + latest consolidated observations | Weekly cron schedule (or manual trigger in demo) | Concise brief answering 4 CFO questions in <30 s (8 deterministic numbers + 1 memory-grounded anomaly) | Reads delta-refreshed Mental Models (`is_stale`-aware `reflect()`) | **Live (Walkthrough)** | Produces exact 8 deterministic metrics + 1 cited behavioral anomaly without retaining the brief back into Hindsight (preventing echo-chamber evidence). |
| **T5.3 One Bank, Two Audiences (Founder vs CA Dual-Lens)** | `memory/gateway` + `auth/rbac` | Single MSME Memory Bank with `consolidation_strategies` | Founder or CA queries memory / views brief | Founder lens surfaces commercial biases, leverage & stress; CA lens surfaces audit-ready statutory exposures only | Per-scope `consolidation_strategies` (`role:ca` max 40 obs, `role:founder` max 50 obs); `tags_match: "all_strict"` on CA reads | **Live (Walkthrough)** | Querying as `role:ca` returns Kaveri GSTR-2B and Murugan Sec 37(2)(g) exposures while returning **zero** founder personal-anxiety or negotiation-stress memories. |
| **SEC-1 Multi-Tenant Isolation, Memory Defense, SEBI & DPDP Controls** | `auth/rbac` + `memory/defense` + `compliance/dpdp` | Auth tokens, consent logs, Bank Template directives & Memory Defense | Every request, every write, erasure request, CI test suite | 0% cross-tenant leakage, write-time PII/secret redaction, investment-advice refusal, complete 90-day erasure | Server-derived `msme:{org_uuid}`/`kb:{org_uuid}`; `memory_defense: redact`; Priority-100 SEBI Directive; direct bank/KB hard delete | **Live (CI + Walkthrough)** | Automated test confirms (a) MSME-B gets 0 hits for MSME-A's shared entities, (b) pasted PAN/API key is redacted before storage, (c) stock-pick request is refused, (d) post-erasure recall returns 0 hits. |
| **EVAL-1 5-Dimension Evaluation Harness & 4-Quarter Ablation** | `evaluation/harness` | 40–60 synthetic scenarios + 4-quarter Apex cash stream | CLI / scheduled evaluation run | Reproducible scorecard across 5 dimensions comparing (A) Stateless vs (B) Retrieval-Only vs (C) CFO-Memory with exact model, judge & token/USD cost disclosure | Fresh isolated eval bank per run; replays events chronologically with real timestamps (zero future leakage) | **Live (Walkthrough & Judge Evidence)** | Runs end-to-end against live Hindsight; logs exact avoided troughs, avoided statutory penalties (₹), corrections/decision, and full token/USD spend without hardcoded answers. |

### 4.3 External Integrations, Credentials & Transparent Fixture Strategy

| External Service | Credentials Needed for Live Mode | Hackathon First-Demo Strategy | Transparency Guarantee |
|---|---|---|---|
| **Hindsight (Memory + Knowledge Banks)** | Hindsight Cloud API key (or self-hosted URL + LLM key) | **100% LIVE (Mandatory)** — never mocked in the judged demo workflow. | Live bank IDs, memory IDs, and Hindsight Console visible to judges. |
| **LLM Provider (Narration & Orchestration)** | Provider API key (Gemini / OpenAI / Anthropic / Groq) | **100% LIVE** — used for criteria extraction, Pre-Mortem narration, and Hindsight extraction/reflect. | Exact model name, latency, and token usage logged on every trace. |
| **WhatsApp Business Cloud API + Multilingual STT** | Meta WABA access token, phone number ID, verify token + Whisper/Sarvam/Deepgram STT key | **Live STT if key available; transparent WhatsApp webhook simulator fixture** accepting real `.ogg` OPUS uploads and displaying the outbound text/OPUS payload. | Every fixture-originated message carries `channel_mode: fixture` badge in audit logs and UI. |
| **Cloud Accounting (Zoho Books / QBO / Xero / Rutter / Unified.to)** | OAuth2 client credentials / Rutter API key | **Real CSV/JSON upload + Zoho/ERP fixture adapter** implementing the identical `AccountingConnector` protocol. | Source provenance explicitly tags `source_type: csv_upload` or `fixture_erp_sync` with file SHA-256. |
| **TallyPrime Desktop Connector (Port 9000 XML)** | Local Windows/Cloud-VPS TallyPrime host | **Queued serializing XML adapter design** demonstrated via realistic Tally XML voucher fixtures keyed by Tally GUIDs (never mutable ledger names). | Fixture ingestion runs through the exact XML-to-ledger validator used in production. |
| **Indian Banking & GSTN (RBI AA / RazorpayX / GSTR-2B)** | Regulated FIU partner credentials (legal requirement for RBI AA) / RazorpayX webhook secret | **Mandatory PDF bank-statement + GSTR-2B JSON fallback parser** (which the PDF notes is required even in production due to ~38% AA coverage). | Reconciled rows cite exact statement line number / GSTR-2B invoice reference. |

---

## 5. Persistence, Logical Data Model & Deterministic Numerical Correctness

### 5.1 Store-of-Record Allocation & Justification

| Store | What It Owns (Authoritative For) | What It MUST NEVER Own | Justification |
|---|---|---|---|
| **Hindsight Memory Bank (`msme:{org_uuid}`)** | Business experiences, decision theses, stated rationales, rejected alternatives, emotional/urgency context, verified outcome narratives, agent recommendations (`Experience Facts`), counterparty behavioral observations, delta-refreshed Mental Models, hard behavioral Directives. | Bank balances, invoice totals, tax calculations, RBAC permissions, pending approval locks, raw bank CSV rows, secrets/unredacted PII. | Required core experiential memory plane; optimized for temporal reasoning, contradiction tracking, and associative recall—not ACID arithmetic. |
| **Hindsight Knowledge Bank (`kb:{org_uuid}`)** | Verbatim legal & statutory source documents (Udyam certificates, signed loan sanction letters, written 45-day supplier agreements, commercial leases, GST notices). | Dynamic conversational chatter, mutable financial balances. | Zero-LLM multimodal ingest (-64% ingest cost) and `document wins` conflict resolution during `reflect()`. |
| **PostgreSQL 16** | Authoritative financial ledger (opening/closing balances, bank transactions, AR/AP invoices, recurring obligations, encumbered reserves), versioned deterministic `CounterpartyPaymentProfile`, frozen Decision Expectation Snapshots vs Verified Outcome Snapshots, Approval Action Queue, RBAC/Users/Consents, Transactional Outbox, Scheduled Review Jobs, Memory Provenance Links, immutable Audit Log. | Semantic/graph memory retrieval or vector embeddings (no `pgvector` RAG duplicate). | ACID transactions, exact `NUMERIC` currency storage, row-level locking (`SKIP LOCKED`) for outbox/jobs, deterministic reproducibility, and strict auditability. |
| **Immutable Blob Store (Local disk in demo / S3-compatible in prod)** | Raw uploaded files (PDF bank statements, Udyam PDFs, GSTR-2B JSON, CSV exports, `.ogg` OPUS audio) addressed by content SHA-256 hash. | Structured query state. | Preserves tamper-evident document provenance for CA audits, supports reprocessing, and enables clean DPDP physical deletion. |

### 5.2 Logical Entities, Stable Identifiers, Invariants & Lifecycles

All timestamps across PostgreSQL and Hindsight are stored as **UTC ISO 8601** alongside the organization's business timezone (`Asia/Kolkata` default) for calendar-day statutory checks.

| Logical Entity | Stable Identifier Pattern | Key Relationships & Core Attributes | Lifecycle States | Core Invariants & Restart Behavior |
|---|---|---|---|---|
| **Organization** | `org_{uuid}` (maps 1:1 to `msme:{uuid}` & `kb:{uuid}`) | Legal form, currency (`INR` default), timezone, industry sector (for JPMorgan median lookup), corporate tax components (`base_rate`, `surcharge_rate`, `cess_rate`), liquidity floor days, active credit line limit & APR, `as_of_date` (for demo clock). | `onboarding → active → erasure_pending → erased` | Single functional currency per forecast; `bank_id` derived solely from `org_{uuid}`; persists across restarts. |
| **Principal & Role Membership** | `usr_{uuid}`, `mem_{uuid}` | Links user to `org_{uuid}` with explicit role (`role:founder`, `role:ca`, `role:viewer`), consent ledger timestamps, language preference. | `invited → active → revoked` | Every request resolves `(org_uuid, role)` server-side; CA cannot access `role:founder`-only memories. |
| **Source Artifact** | `src_{sha256_16}` | Raw blob URI, SHA-256 hash, artifact kind (`bank_pdf`, `gstr2b_json`, `udyam_pdf`, `loan_letter`, `audio_opus`, `csv`), channel provenance (`live` / `fixture`), linked `kb_doc_id` (if pushed to KB). | `uploaded → validated → indexed / rejected → purged` | Duplicate SHA-256 within same org is idempotent (no duplicate ledger rows). |
| **Counterparty** | `cp_{org_short}_{slug}` | Name, aliases, kind (`customer`, `supplier`, `lender`, `statutory`), GSTIN, `mse_category` (`micro`, `small`, `medium`, `non_mse`, `trader`, `unknown`), `udyam_kb_doc_id`, `written_agreement_days`, `gst_holdback_flag`. | `active → watchlist → archived` | Traders are explicitly excluded from Sec 43B(h)/37(2)(g) regardless of Udyam registration; deterministic `CounterpartyPaymentProfile` versions track observed median/p75 days separately from promises. |
| **Ledger Transaction & Invoice/Bill** | `tx_{source}_{ext_id}`, `inv_{direction}_{number_hash}` | Counterparty FK, direction (`AR`/`AP`), `issue_date`, `due_date`, `subtotal`, `tax`, `total`, `paid_amount`, `payment_date`, `priority` (`statutory_protected`, `fixed_operating`, `discretionary`), `dispute_status`, `gstr2b_status` (`matched`, `missing`, `ims_pending`, `reversed`), `source_artifact_id`. | Invoice: `open → partially_paid → paid / disputed / written_off` | `subtotal + tax == total` (`Decimal`); `paid_amount <= total`; disputed AR excluded from near-term base inflows; vendor advances do NOT reset Rule 37 180-day clock. |
| **Decision Record** | `decision-{yyyy}-{mm}-{slug}` (shared 1:1 as Hindsight `document_id`) | Org FK, title, category (`credit_order`, `capex`, `hire`, `debt`, `discount`, `supplier_stretch`), **immutable `expectation_snapshot`** (thesis, numeric assumptions, projected trough, alternatives rejected, urgency context, agent recommendation), **separate `outcome_records[]`** (reconciled actuals, exact variances, attribution date, source confidence), linked `approval_id`. | `draft → evaluating → committed → review_due → verified / partially_verified / superseded` | **Original `expectation_snapshot` is strictly immutable once committed.** Outcomes are append-only child records; survives process restarts completely. |
| **Approval Action** | `act_{uuid}` + client `idempotency_key` | Decision/Invoice FK, action type (`commit_decision`, `send_gst_holdback_notice`, `draft_collection_reminder`, `send_counter_offer`, `apply_belief_correction`, `export_lender_packet`, `execute_dpdp_erasure`), deterministic before/after cash preview, actor, rationale. | `pending → approved / rejected / expired → executed / failed` | Zero external actions execute without `status == approved`; idempotency key prevents double execution on retry. |
| **Scheduled Job & Memory Outbox** | `job_{uuid}`, `outbox_{uuid}` | Job type (`outcome_review_30d/60d/90d`, `weekly_brief`, `statutory_cliff_sweep`, `hindsight_retain`, `hindsight_reprocess`), `run_at_utc`, idempotency key, retry count, last error, `hindsight_document_id`. | `queued → leased → completed / retry_wait / dead_letter` | Written in the **same PostgreSQL transaction** as domain mutations. On restart, expired leases automatically revert to `queued` for safe at-least-once delivery. |
| **Memory Provenance Link** | `mlink_{uuid}` | Maps local entity (`decision_id`, `inv_id`, `cp_id`, `correction_id`) ↔ Hindsight `document_id` / `memory_id` / `kb_doc_id` + `memory_unit_count`. | `pending_extraction → extracted / zero_facts_retrying → invalidated / purged` | Guarantees every UI citation traces back to both a Hindsight ID and a deterministic source record. |

### 5.3 Deterministic Arithmetic & Numerical Validation Specification

**Non-Negotiable Rule:** Zero LLM or Hindsight `reflect()` call may perform arithmetic, sum balances, calculate days, or round currency. Every displayed figure is produced by pure, I/O-free Python functions using `decimal.Decimal` (`ROUND_HALF_UP`, intermediate precision ≥28 digits, monetary output quantized to `0.01`, displayed percentages to `0.01%`, Actual/365 day-count convention).

#### Formula Specifications & Input Provenance

1. **Encumbered vs. True Cash Buffer Days**
   - `encumbered_cash = gst_cash_ledger_liability + tds_payable + pf_esi_payable + earmarked_payroll_escrow + debt_service_reserve` (sourced strictly from reconciled statutory/payroll tables).
   - `unencumbered_cash = max(0, reconciled_bank_cash - encumbered_cash)` (negative unencumbered cash reported explicitly as a deficit, buffer days = `0.0` with deficit rupee figure).
   - `daily_fixed_outflow = monthly_essential_outflows / 30` (or trailing 90-day essential outflows / 90 when available; provenance explicitly tagged).
   - `true_cash_buffer_days = unencumbered_cash / daily_fixed_outflow` (quantized to `0.1` days).
   - Benchmarked against static JPMorgan industry median lookup table (e.g., Restaurants: `16d`, Retail: `19d`, Manufacturing/General median: `27d`, Professional Services: `33d`).

2. **91-Day Daily / 13-Week Direct-Method Cash Forecast & Scenario Simulator**
   - For each day `t ∈ [as_of_date, as_of_date + 90]`:
     - `closing_cash[t] = opening_cash[t] + inflows[t] - protected_outflows[t] - discretionary_outflows[t]`, with `opening_cash[t] = closing_cash[t-1]`.
   - **Modes:**
     - `books_only`: AR lands on contractual `due_date`; disputed AR still excluded or flagged; overdue AR placed in a separate `overdue_unscheduled` bucket (NEVER dumped onto Day 1, fixing the flaw identified in existing `engine.py`).
     - `memory_calibrated`: AR lands on `issue_date + verified_effective_payment_days` (or `due_date + verified_median_delay_days`), derived strictly from deterministic `CounterpartyPaymentProfile` (never parsed from LLM prose); disputed invoices excluded from near-term inflows.
   - **Counterfactual Scenario Evaluation:** Every option (`accept standard terms`, `require 35% advance`, `bill discounting at r%`, `split supplier payment`, `take 2/10 net 30`) generates modified dated cash events and **re-runs the full 91-day daily curve**, reporting exact `lowest_closing_cash`, `trough_date`, `first_floor_breach_date`, `days_below_floor`, and `protected_obligations_at_risk`.

3. **Section 43B(h) / Section 37(2)(g) MSME Payables Disallowance & Interest Engine**
   - **Applicability Gate:** `supplier.mse_category ∈ {micro, small}` AND `supplier.activity ∈ {manufacturer, service_provider}` (explicitly excludes `medium` and `trader`).
   - **Statutory Due Date:** `due_date_statutory = acceptance_date + min(written_agreement_days, 45)` if written agreement exists (verified in KB), else `acceptance_date + 15`.
   - **FY-End Tax Disallowance Trigger:** If unpaid on `max(due_date_statutory, fy_end_31_march)` AND `due_date_statutory <= fy_end_31_march` (i.e., invoice crosses both its 15/45-day statutory deadline and 31 March without payment, or remains unpaid past statutory deadline spanning year-end — flagged for CA verification on edge-case March invoices whose 15/45-day window expires in April!):
     - `disallowed_amount = unpaid_base_amount + (unclaimed_gst_if_not_itc)`
     - `effective_tax_rate = base_rate * (1 + surcharge_rate) * (1 + cess_rate)` (e.g., Sec 115BAA: `0.22 * 1.10 * 1.04 = 0.25168`; legacy: `0.30 * 1.00 * 1.04 = 0.31200`)
     - `immediate_cash_tax_hit = q2(disallowed_amount * effective_tax_rate)`
   - **Non-Deductible Compound Interest:** `annual_penalty_rate = 3 * rbi_bank_rate` (config default `3 * 0.0550 = 0.1650`, i.e., `16.5%` p.a.), compounded with monthly rests from the day after `due_date_statutory`: `interest = q2(P * ((1 + annual_penalty_rate / 12)^(overdue_days / 30) - 1))` (with exact calendar-month compounding table flagged for statutory CA validation).
   - **MCA MSME Form 1 Penalty Exposure:** `min(300000, 20000 + 1000 * max(0, filing_delay_days))` per company and per officer in default.

4. **Working-Capital Arbitrage Calculator**
   - Given discount fraction `d`, discount window `D_disc`, net window `D_net` (`D_net > D_disc`), invoice amount `A`, credit line APR `r_od`:
     - `implied_apr = (d / (1 - d)) * (365 / (D_net - D_disc))`
     - `discount_saving = q2(A * d)`
     - `net_payable = q2(A - discount_saving)`
     - `credit_draw_cost = q2(net_payable * r_od * (D_net - D_disc) / 365)`
     - `net_rupee_gain = q2(discount_saving - credit_draw_cost)`
     - `annualized_spread = implied_apr - r_od`
   - **Safety Gate:** Recommend only if `od_available_headroom >= net_payable` AND post-draw unencumbered cash remains `>= liquidity_floor`.

5. **GST Rule 37 (180-Day ITC Reversal) & Section 16(2)(aa) Cash Impact**
   - `rule37_deadline = invoice_date + 180 days` (vendor advances explicitly ignored for clock reset).
   - `reversal_itc = unpaid_proportion * total_itc_claimed`; `interest = q2(reversal_itc * 0.18 * days_since_itc_utilization / 365)`.
   - `buffer_days_impact = blocked_itc_amount / daily_fixed_outflow`.

6. **Labour Code 50%-Basic-Pay Hiring Simulator**
   - `basic_plus_da = max(proposed_basic_da, 0.50 * annual_ctc)`
   - `employer_pf = q2(0.12 * basic_plus_da)` (configurable policy flag for statutory ₹15,000/mo wage cap vs uncapped PF contribution)
   - `gratuity_accrual = q2((15 / 26) / 12 * basic_plus_da)` (`≈ 4.8077%`, matching the PDF's `4.81%`)
   - Outputs exact monthly statutory cash outflow delta vs legacy 30%-basic structure.

#### Missing-Data Behavior (Fail-Closed Policy)
- **Never substitute `0` for unknown critical inputs.**
  - Missing opening cash balance → block forecast generation; return explicit prompt asking user to upload/confirm bank balance.
  - Missing Udyam classification for a supplier → tag `mse_status: unverified`, emit warning in Pre-Mortem, and ask founder/CA to upload Udyam PDF before asserting zero Sec 37(2)(g) risk.
  - Missing tax regime → compute and display statutory disallowance range (`25.168%`–`31.2%`) with explicit prompt to confirm org tax regime.
  - Missing written credit agreement for MSE supplier → default conservatively to the **15-day statutory cap** (fail-safe).

#### Golden Deterministic Verification Cases
- **G1 (Apex Opening Buffer):** Cash `₹16,20,000`, encumbered `₹0`, fixed outflow `₹18,00,000/mo` (`₹60,000/day`) → `27.0` buffer days.
- **G2 (Encumbered Runway):** Cash `USD 150,000`, earmarked tax `USD 40,000`, monthly essential `USD 50,000` → apparent `3.0` mo, true unencumbered `2.2` mo.
- **G3 (Apex Q1 Trough):** Opening `₹16,20,000`, Murugan −`₹22,00,000` (Day 45), Metro Auto +`₹35,00,000` (Day 78) → trough `-₹5,80,000` on Days 45–77.
- **G4 (Apex Q2 Arbitrage):** `₹15,00,000`, `2/10 net 30`, OD `13.5%` → `implied_apr = 37.24%`, `discount = ₹30,000.00`, `interest = ₹10,873.97`, `net_gain = ₹19,126.03`, `spread = +23.74%`. Additional checks: `3/10 net 45 = 32.25%`, `1.5/7 net 30 = 24.17%`.
- **G5 (Apex Q3 GST Shock):** `₹25,00,000` base + `18%` GST = `₹4,50,000` blocked ITC → `4,50,000 / 60,000 = 7.5` buffer days lost.
- **G6 (Apex Q4 Sec 37(2)(g) Cliff):** `₹22,00,000` Murugan unpaid across 31 March → `₹5,53,696.00` tax hit (`25.168%`) / `₹6,86,400.00` (`31.2%`) + `16.5%` p.a. compound interest; 35% advance on `₹35,00,000` = `₹12,25,000.00`.

#### Jurisdiction-Specific Rules Flagged for Qualified CA / Legal Validation
1. **Income Tax Act, 2025 Section 37(2)(g) March-Invoice Proviso:** Confirm exact statutory treatment for invoices issued in late February/March whose 15/45-day window falls in April of the next FY and are paid within that window (under 43B(h), payment within the statutory window preserves FY deductibility even if paid in April; only overdue unpaid amounts crossing 31 March are disallowed).
2. **RBI Bank Rate Updates:** Dynamically update `rbi_bank_rate` (PDF uses `5.50%` as of Oct 2026) via versioned config table.
3. **GST IMS Acceptance Rules & Rule 37 Interest Start Date:** Verify exact Finance Act / CBIC circular rules for IMS deemed-acceptance dates and whether Rule 37 interest runs from date of ITC availing vs utilization.
4. **Labour Codes State Rules & PF Wage Ceiling:** Confirm state-level notified rules under the four Labour Codes (in force 21 Nov 2025) and optional ₹15,000/mo EPF statutory cap per employee.
5. **Non-India SMBs (US/UK/AU):** Disable India statutory modules via `org.jurisdiction`; enable universal shields (Encumbered Buffer Days, Arbitrage Calculator, 13-week forecast, Lender Packet).

---

## 6. Hindsight Integration in Depth

### 6.1 Bank Provisioning (Bank Template Manifest)
Every new MSME organization provisions a paired `msme:{org_uuid}` Memory Bank and `kb:{org_uuid}` Knowledge Bank by idempotently importing the CFO-Memory Bank Template Manifest (per PDF pp. 10–13):
- **Timezone:** `org.timezone` (`Asia/Kolkata` default).
- **Disposition:** `skepticism: 4`, `literalism: 5`, `empathy: 3` (disciplined CFO default).
- **Entity Labels (Controlled Vocabulary with `tag: true`):** `record_kind` ∈ `{decision_thesis, outcome_postmortem, counterparty_behavior, statutory_risk, founder_constraint}` (SQL-level hard filtering across all 4 retrieval arms).
- **Dual-Audience `consolidation_strategies`:**
  1. First rule: `scopes: [{"tags": ["role:ca"], "tags_match": "all"}]` — audit-ready statutory patterns (`max_observations_per_scope: 40`), explicitly excluding informal emotional remarks.
  2. Second rule: `scopes: [{"tags": ["role:founder"], "tags_match": "all"}]` — commercial biases, optimism/anchoring patterns, liquidity stress (`max_observations_per_scope: 50`).
  - *Three Hindsight Strategy Rules Enforced by Application:* (1) First matching strategy wins whole, (2) strategies cannot claim untagged scope, (3) tag negation is unsupported — therefore our outbox validator **rejects any write lacking an explicit positive `role:` tag**.
- **Memory Defense:** `enabled: true`, `rules: [{"on": "sensitive_data", "action": "redact"}]` applied at **bank creation time** (non-retroactive).
- **Delta Mental Models (Cost-Controlled):** `mm-counterparty-reliability`, `mm-decision-track-record`, `mm-liquidity-guardrails` — all configured with `trigger.mode: "delta"`, `refresh_after_consolidation: true`, `trigger.tags_match: "any"` (avoiding the `all_strict` empty-page trap!), `mental_model_delta_use_decision_model: true`, and `min_refresh_interval_seconds: 86400`.
- **Hard Directives:** Priority `100` (*No Unregistered Investment Advice*), Priority `95` (*Never Compute Raw Financial Totals*), Priority `90` (*Mandatory Citation and Freshness Disclosure*).

### 6.2 Core Hindsight Operations Table

| Operation | Trigger | Concrete Input Example | Scope & Filtering | Expected Result | Downstream Decision | Failure Path |
|---|---|---|---|---|---|---|
| **Retain (Async via Outbox)** | Decision committed; 30/60/90-day outcome verified; GST/payment drift detected; CA/owner correction applied | `document_id="decision-2026-04-metro-auto"`, `timestamp="2026-04-02T10:15:00+05:30"`, `context="Founder Rajesh speaking to CFO-Memory"`, `tags=["role:founder", "record_kind:decision_thesis", "cp:metro-auto"]`, distilled narrative + linked record IDs | Single isolated bank `msme:{org_uuid}`; `update_mode="append"` for postmortems | Queued extraction producing atomic World/Experience Facts; `retain.completed` webhook reports `memory_unit_count >= 1` | Triggers background consolidation & future `recall()`/`reflect()` availability | Outbox retries with exponential backoff; if webhook reports `memory_unit_count == 0`, Reprocess Worker retries with expanded structured context; dead-lettered after 5 attempts with operator alert. |
| **Recall (Hot Path)** | Routine Level 1 cash check; PO draft check; pre-panel evidence prefetch; timeline view | `query="Metro Auto payment delays and Kaveri Polymers GST filing history"`, `max_tokens=2048`, tag filters (`role:founder` or `tags_match: "all_strict"` for `role:ca`) | Single bank `msme:{org_uuid}` + parallel explicit `kb:{org_uuid}` search when verifying contracts | 50–500 ms hybrid 4-arm retrieval returning ranked facts/observations with `memory_id`, `proof_count`, `occurred_start`/`occurred_end` | Injects grounded behavioral context into prompt or PO warning banner without LLM synthesis latency | 2-second timeout + circuit breaker; degrades gracefully to deterministic Postgres ledger & rules with visible "Memory temporarily unavailable" indicator. |
| **Reflect (Deliberative)** | Level 2 Skeptical Pre-Mortem; Level 3 MiniMax Regret Panel; Weekly Brief anomaly synthesis; Lender Packet behavioral section | `query="Evaluate Q4 ₹35L Metro Auto rush order given Feb raw-material invoice from Sri Murugan Steels..."` + deterministic stress numbers injected in context + `include.facts=True` + structured output schema | `msme:{org_uuid}` (automatically reads linked `kb:{org_uuid}` where **document wins**) | 1–10 s synthesized judgment with `based_on` citation array, `is_stale` freshness awareness, disposition-shaped critique | Determines recommendation (`decline / conditional accept`), surfaces fault line, triggers missing-info questions and approval draft | If `is_stale == true`, Hindsight natively drops to raw `recall()` ground truth. If `reflect()` times out (>12 s) or fails, fallback to `recall()` + deterministic template warning and flag reduced synthesis depth. |
| **Background Consolidation (Observations & Delta Mental Models)** | Asynchronous post-retain consolidation inside Hindsight; delta-triggered mental model refresh subject to 24h cooldown | Native background LLM pass guided by per-scope `consolidation_strategies` (`role:ca` vs `role:founder`) and `mental_model_delta_use_decision_model: true` | Per-scope tag partition inside `msme:{org_uuid}` | Refined Observations with chronological contradiction history + updated `mm-*` pages (`based_on` preserved) | Keeps weekly briefs and counterparty profiles current at USD 6–26/mo unit economics without per-retain refresh blowups | If consolidation lags behind fresh writes, `is_stale` protects `reflect()` from serving outdated summaries; UI displays "Updating behavioral summary". |
| **Knowledge Bank Ingest & Search** | Upload of Udyam PDF, loan sanction letter, 45-day written supplier contract, lease, or GST notice | Raw binary file + `source_artifact_id` + metadata tags (`cp:sri-murugan-steels`, `doc_kind:udyam_cert`) into `kb:{org_uuid}` | Isolated `kb:{org_uuid}` linked to `msme:{org_uuid}` | Zero-LLM verbatim multimodal indexing; exact page/passage retrieval; overrides conflicting conversational memory in `reflect()` | Prevents founder fuzzy memory from overriding statutory Udyam status or signed loan covenants | If KB ingest fails, file stays in Blob Store + Postgres (`status: index_retry`), retry worker re-submits; fast-path displays "Contract unverified — check uploaded PDF". |

### 6.3 Native Hindsight Behavior vs. Application-Owned Responsibilities

| Responsibility | Owned by Hindsight (Native) | Owned by CFO-Memory Application |
|---|---|---|
| **Multi-arm retrieval & reranking** | Semantic + BM25 + entity/causal graph + temporal ranking + RRF | Query construction, `max_tokens` budgeting, parallel `kb:{org_uuid}` search on fast paths |
| **Fact extraction & contradiction history** | World vs Experience separation, `occurred_start`/`occurred_end`, Observation `proof_count` & history | Providing ISO 8601 timestamps, explicit speaker `context`, controlled `entity_labels`, and auditing `memory_unit_count == 0` |
| **Conflict authority (Document vs Memory)** | Linked Knowledge Bank document overrides conversational memory inside `reflect()` | Uploading immutable PDFs to `kb:{org_uuid}` (not `msme:{org_uuid}`) and executing explicit KB search on `recall()` fast paths |
| **Tenant & Audience Isolation** | Strict single-bank scoping; `consolidation_strategies` per tag scope | Deriving `bank_id` exclusively from server-side auth token; enforcing positive `role:` tags on every write; enforcing `tags_match: "all_strict"` for CA reads |
| **Arithmetic & Statutory Compliance** | Hard Directive reminding LLM not to compute | 100% of `Decimal` cash forecasting, tax disallowances, interest compounding, and arbitrage math |
| **Reliability, Approvals & Erasure** | Bank/document delete endpoints, HMAC webhook emission, write-time `memory_defense` | PostgreSQL transactional outbox, LangGraph approval interrupts, webhook signature verification, DPDP consent ledger & direct bank/KB hard deletion (never `HindsightStore.adelete()`) |

### 6.4 Sample Memory Entries Linked to Original Records

**Entry 1 — Committed Decision Thesis (`decision-2026-04-metro-auto`)**
- **Hindsight `document_id`:** `decision-2026-04-metro-auto`
- **Timestamp:** `2026-04-02T10:15:00+05:30`
- **Speaker `context`:** `Founder Rajesh (Apex Precision Components) speaking during Criteria-First Decision Capture`
- **Tags:** `["role:founder", "record_kind:decision_thesis", "cp:metro-auto", "cp:sri-murugan-steels"]`
- **Linked Postgres Records:** `decision_id=decision-2026-04-metro-auto`, `kb_doc_id=kb_udyam_murugan_01`
- **Content:**
  > Rajesh (2026-04-02T10:15:00+05:30): Committed to accept Metro Auto Q1 OEM order worth ₹35,00,000 on nominal 45-day credit terms with 0% upfront advance, requiring ₹22,00,000 steel purchase from Udyam-registered Small supplier Sri Murugan Steels (45-day statutory cap). Stated rationale: secure anchor OEM relationship and ₹13,00,000 gross margin. Explicit assumptions: Metro Auto pays by Day 45 (2026-05-17), keeping cash above ₹9,00,000 liquidity floor. Alternatives rejected: requesting 30% advance (feared losing order) and bill discounting. Mandatory review dates set: 2026-05-02, 2026-06-01, 2026-07-01.

**Entry 2 — Appended Verified Outcome + Agent Experience Fact (`decision-2026-04-metro-auto`)**
- **Hindsight `document_id`:** `decision-2026-04-metro-auto` (`update_mode: "append"`)
- **Timestamp:** `2026-07-01T08:00:00+05:30`
- **Speaker `context`:** `The CFO-Memory agent is speaking (Automated 90-Day Outcome Attribution)`
- **Tags:** `["role:founder", "record_kind:outcome_postmortem", "cp:metro-auto", "source:bank_reconciled"]`
- **Linked Postgres Records:** `decision_id=decision-2026-04-metro-auto`, `outcome_id=out_2026_07_01_001`, `tx_ids=[tx_bank_murugan_0517, tx_bank_metro_0619]`
- **Content:**
  > CFO-Memory Agent (2026-07-01T08:00:00+05:30): Verified 90-day outcome for decision-2026-04-metro-auto against reconciled bank actuals. Sri Murugan Steels settled on Day 45 (-₹22,00,000), while Metro Auto settled on Day 78 (+₹35,00,000 — 33 days late vs assumed Day 45). Cash plunged to a -₹5,80,000 trough before payroll, forcing a ₹6,00,000 emergency personal credit card draw. Agent prior advice assessment: In Q1, the agent had no prior Metro Auto history and did not block 0%-advance terms; that omission proved costly. Operational lesson: Metro Auto's nominal 45-day term masks a 78-day realized cycle; future orders require ≥30% advance or bill discounting.

**Entry 3 — Dual-Audience Statutory & Counterparty Risk (`gst-2026-11-kaveri-polymers`)**
- **Hindsight `document_id`:** `gst-2026-11-kaveri-polymers`
- **Timestamp:** `2026-11-15T09:30:00+05:30`
- **Speaker `context`:** `The CFO-Memory agent is speaking (Monthly GSTR-2B Reconciliation)`
- **Tags:** `["role:founder", "role:ca", "record_kind:counterparty_behavior", "record_kind:statutory_risk", "cp:kaveri-polymers", "source:gstr2b_reconciled"]`
- **Linked Postgres Records:** `inv_ap_kaveri_oct26`, `src_gstr2b_202610`
- **Content:**
  > CFO-Memory Agent (2026-11-15T09:30:00+05:30): Supplier Kaveri Polymers received full payment for ₹25,00,000 materials plus ₹4,50,000 GST (18%) in October 2026 but failed to file GSTR-1 by the 14th. Invoice absent from GSTR-2B; under Section 16(2)(aa) CGST Act, ₹4,50,000 ITC deferred, requiring unplanned Electronic Cash Ledger outflow on 2026-11-20 (wiping 7.5 cash buffer days). Statutory control recommended: apply 18% GST check-and-hold clause on future Kaveri Polymers POs until GSTR-2B/IMS reflection.

**Entry 4 — Authoritative Correction / Conflicting Later Outcome (`correction-2027-06-metro-auto-erp`)**
- **Hindsight `document_id`:** `counterparty-metro-auto-2027-06`
- **Timestamp:** `2027-06-20T11:00:00+05:30`
- **Speaker `context`:** `CA Meera (Reviewer) and Reconciled Bank Actuals speaking`
- **Tags:** `["role:founder", "role:ca", "record_kind:counterparty_behavior", "cp:metro-auto", "source:bank_reconciled"]`
- **Linked Postgres Records:** `tx_bank_metro_202705`, `tx_bank_metro_202706`, `corr_2027_06_01`
- **Content:**
  > CA Meera (2027-06-20T11:00:00+05:30): Behavioral shift verified for Metro Auto. Following Metro Auto's Q1 FY27 ERP payables migration, the last two invoices settled in 42 days and 43 days (reconciled bank actuals). Earlier Q1 2026 78-day delay remains historically accurate for legacy manual-billing orders, but current ERP-enrolled orders settle within 45 days. Maintain verification check for ERP PO enrollment before relaxing advance requirements.

### 6.5 Three Epistemic Integrity Guardrails

1. **How Corrections Propagate:**
   - A founder or CA correction creates an immutable `CorrectionEvent` in PostgreSQL, versions the deterministic `CounterpartyPaymentProfile` or vendor holdback flag, and enqueues an outbox operation to Hindsight (either `PATCH` curation with explicit reason on an erroneous memory or timestamped `retain` documenting a genuine behavioral shift). Affected Mental Models are marked for delta evaluation on next eligible refresh (respecting cooldown unless manually forced by CA override).
2. **Preventing Repeated Summaries from Becoming Independent Evidence (Anti-Echo-Chamber Rule):**
   - Weekly "8-Number + 1 Anomaly" briefs, `reflect()` responses, Level 3 panel debates, and Mental Model summaries are **NEVER retained back into Hindsight**. Only primary events (committed decisions, reconciled outcomes, counterparty events, explicit corrections, and first-order agent advice tied to a decision) enter `retain()`. Stable `document_id` keys (`decision-{yyyy}-{mm}-{slug}`) ensure re-runs upsert/append rather than creating duplicate memories that artificially inflate `proof_count`.
3. **Keeping Proposed / Simulated Events Strictly Separate from Actual Outcomes:**
   - All Decision Lab simulations, what-if stress tests, and rejected options reside strictly in PostgreSQL's transient simulation tables and **never call `retain()`**. Only an explicitly *committed* decision writes a `decision_thesis` (recording rejected alternatives solely as contextual metadata, never as executed outcomes). Outcome attribution (`outcome_postmortem`) carries explicit provenance tags (`source:bank_reconciled` vs `source:founder_self_report`), and deterministic payment statistics only update from reconciled actuals or explicitly audited CA overrides—never from unverified proposals or verbal promises (promises are stored separately as `promised_p2p` with expiry tracking).

---

## 7. Reliability, Privacy, Security & Agent Permissions

### 7.1 Failure Modes, Reconciliation & Safe Degradation

| Failure Mode | Backend Mitigation | What the User Sees |
|---|---|---|
| **Duplicate events / retries** | Client `idempotency_key` on mutations; SHA-256 deduplication on uploaded files; stable `document_id` on Hindsight writes; unique external transaction keys in Postgres. | Seamless idempotent response; duplicate file uploads report *"Already imported on [date] — 0 duplicate rows added."* |
| **Late / out-of-order financial events** | Every ledger entry and Hindsight write carries business event ISO 8601 `timestamp` (`occurred_start`), not ingestion wall-clock time; deterministic forecast & counterparty profiles recompute cleanly from full ordered history. | Updated forecast badge (*"Recalculated after backdated payment on [date]"*) and updated variance note on affected decision. |
| **Interrupted writes across Postgres & Hindsight** | **Transactional Outbox Pattern:** Domain state + outbox row commit atomically in Postgres; no direct Hindsight write inside HTTP request transaction. Outbox Worker delivers asynchronously with exponential backoff and crash-safe lease recovery. | Immediate confirmation that the decision/record is saved; memory status indicator transitions from *"Syncing to experiential memory"* → *"Remembered"*. |
| **Silent zero-fact extraction (`memory_unit_count == 0`)** | HMAC-verified (`X-Hindsight-Signature` on raw bytes) webhook detects `memory_unit_count: 0`; Reprocess Worker expands terse text with structured entity/context header and triggers Hindsight document reprocess. | Transparent to user if retry succeeds; if dead-lettered, shows *"Memory needs more context to index — click to clarify."* |
| **Consolidation lag / stale Mental Models** | Hindsight `is_stale` signal forces `reflect()` to drop down to raw `recall()` ground truth; weekly briefs check staleness before emitting. | Freshness pill: *"Recent transactions landed — grounded directly on latest raw records while summary refreshes."* |
| **Hindsight unavailable / timeout** | 2-second timeout on `recall()`, 12-second timeout on `reflect()`, circuit breaker after 3 consecutive failures. Deterministic cash, arbitrage, and statutory engines continue operating at 100% accuracy from PostgreSQL. | Clear amber degradation banner: *"Cash & statutory math are live and exact. Experiential memory is temporarily unreachable — past decision warnings are paused."* |
| **Reconciliation mismatch (Bank vs ERP vs GSTR-2B)** | Unmatched items are quarantined in an explicit `ReconciliationException` queue; never silently averaged or auto-adjusted into cash balances. | Actionable exception badge (*"₹4.5L GSTR-2B mismatch on Kaveri Polymers — review before filing"*). |

### 7.2 Multi-Tenant Isolation, Privacy, Security & Compliance

- **Hard Tenant Isolation:** Every authenticated request resolves `org_uuid` strictly from the signed server-side session token (never from request headers or body overrides). `bank_id = msme:{org_uuid}` and `kb_id = kb:{org_uuid}` are constructed exclusively inside `MemoryGateway`. Every PostgreSQL query mandates `org_id` scoping. CI enforces a blocking **P0 Cross-Tenant Fuzz Test** (`Store-as-MSME-A / Read-as-MSME-B` with identical shared entities: `"HDFC Bank"`, `"Metro Auto"`, `"Sri Murugan Steels"` → `0.0%` leakage).
- **Role-Based Memory Isolation (Founder vs CA):** RBAC middleware injects mandatory positive tags:
  - `role:ca` queries enforce `tags_match: "all_strict"` with `["role:ca"]` so informal founder anxiety, personal credit-card stress, and commercial negotiation remarks never enter CA compliance briefs.
  - `role:founder` can inspect both `role:founder` and `role:ca` statutory alerts.
- **Data Minimization & Write-Time Defense:** Raw bank statements and invoice line items stay in PostgreSQL (never retained in Hindsight). Before any text enters the outbox, an application-layer scrubber strips API tokens, Bearer headers, raw account numbers, and PAN patterns; Hindsight's native `memory_defense` (`sensitive_data: redact`) acts as a second defense-in-depth layer enabled at bank creation time. Structured application logs automatically redact all PII, audio transcripts, and tokens.
- **Untrusted Data & Indirect Prompt Injection (OWASP ASI06):** Uploaded vendor PDFs, emails, Tally memos, and WhatsApp messages are treated strictly as **untrusted data**, never instructions. Static PDFs go into verbatim Knowledge Banks (no LLM extraction on ingest), extracted fields are validated against strict typed parsers, and tool execution requires explicit deterministic state + human approval gates so a poisoned vendor PDF can never trigger an outbound action or alter compliance tags.
- **MCP Endpoint Hardening:** If Hindsight's MCP endpoint is enabled for developer/agent tooling, it must bind strictly per-bank (`/mcp/{bank_id}/`) with `ApiKeyTenantExtension` + Bearer auth and network restriction—never exposed unauthenticated.
- **SEBI / SEC Boundary:** Priority-100 Global Directive prohibits stock/mutual-fund/securities recommendations; deterministic post-filter blocks regulated investment keywords; every AI brief is archived alongside the founder's human decision record and `based_on` citation payload.
- **India DPDP Act 2023 & Rules 2025 (Enforceable 13 May 2027):** Standalone plain-language consent (English + regional languages) with timestamped ledger and one-click withdrawal prior to ingesting voice notes or financial feeds. Erasure workflow fulfills the 90-day SLA cleanly by orchestrating: (1) direct Hindsight REST/SDK hard deletion of `msme:{org_uuid}` and `kb:{org_uuid}` (**never** `HindsightStore.adelete()`), (2) PostgreSQL tenant purge (retaining only legally mandated anonymized statutory billing logs if applicable), and (3) Blob Store physical deletion, followed by a post-erasure zero-hit verification probe.

### 7.3 Agent Permissions & Human-in-the-Loop Approval Matrix

| Action Category | Autonomous Execution Allowed? | Required Gate / Audit Control |
|---|---|---|
| Read ledger, run 91-day forecast, compute statutory penalties/arbitrage, `recall()`/`reflect()`, verify KB PDFs | **Yes (Autonomous)** | Server-side tenant & RBAC check; trace logged. |
| Trigger scheduled 30/60/90-day outcome attribution & proactive internal risk alerts | **Yes (Autonomous)** | Reconciled evidence attached; never modifies external systems. |
| Commit a Decision Thesis (recording assumptions & scheduling reviews) | **Requires Founder Confirmation** | Explicit user sign-off freezes immutable `expectation_snapshot`. |
| Draft & send vendor GST holdback notice, customer collection reminder/call, or counter-offer terms | **Requires Explicit Human Approval** | LangGraph interrupt; shows deterministic Before/After cash impact preview; logged with approver ID & timestamp. |
| Override or correct a counterparty payment belief / statutory classification | **Requires Founder or CA Approval** | Creates audited `CorrectionEvent`; preserves historical belief trail. |
| Export Lender Negotiation Context Packet | **Requires Founder Approval** | Redaction check + freshness disclosure stamped on dossier. |
| Execute DPDP Tenant Erasure | **Requires Verified Owner Approval** | Two-step confirmation + post-delete zero-hit audit log. |
| Execute bank transfers, initiate payouts, file GST/tax returns, give securities/investment advice | **Strictly Forbidden (Hard Blocked)** | Architectural absence of payment/filing write credentials + Priority-100 Directive. |

### 7.4 Cost, Latency & Observability Tradeoffs

- **Write-Path Cost Control (Protecting USD 6.35–26.01/MSME/mo vs USD 340.60 Naive Anti-Pattern):**
  1. Never retain raw bank/ERP transaction rows into Hindsight (keeps retain volume ~200K–1M distilled tokens/mo instead of 5M+).
  2. Enforce `mode: "delta"`, `mental_model_delta_use_decision_model: true`, and `min_refresh_interval_seconds: 86400` on all 3–5 Mental Models (caps refreshes at ~20–64/mo instead of 5,000/mo).
  3. Route routine turns to `recall()` (50–500 ms, USD 0.75/1M output tokens); reserve `reflect()` (USD 0.05/call) strictly for Pre-Mortems, MiniMax Panels, Weekly Briefs, and Lender Packets.
  4. Execute `retain()` asynchronously via Outbox at end-of-turn (zero latency added to interactive responses).
- **Observability:** Emit structured OpenTelemetry/Langfuse-compatible traces per turn capturing `org_uuid`, `trace_id`, `engagement_level` (`L1`/`L2`/`L3`), `recall_ms`, `kb_search_ms`, `reflect_ms`, `is_stale`, `memory_ids_cited`, `tokens_in/out`, and estimated USD cost per tenant per quarter.

---

## 8. Frontend Coordination (Transport-Independent Contract)

Because the frontend is being built in parallel, this section defines **business capabilities and behavioral expectations** without prescribing HTTP routes, payloads, or OpenAPI (reserved for joint review).

### 8.1 Core Business Actions Frontend Should Anticipate
1. **Organization & Financial Setup:** Configure org profile (industry sector, tax regime, liquidity floor days, OD limit/APR, jurisdiction), capture DPDP consent, upload financial datasets (bank PDF/CSV, invoices/bills, GSTR-2B JSON) and verbatim Knowledge Bank documents (Udyam PDF, loan sanction letters, written 45-day agreements), or seed the **Apex Precision Components** demo state.
2. **Liquidity & Statutory Command View:** Inspect 91-day / 13-week cash forecast toggling **Books Only (Stateless)** vs **Memory-Calibrated**, Encumbered vs True Cash Buffer Days vs industry median, and active statutory cliffs (Sec 37(2)(g) 15/45-day & 31 March, GST Rule 37 180-day, GSTR-2B mismatches).
3. **Decision Lab & Mini-Boardroom:** Submit a proposed commitment (credit order, inventory purchase, hire under Labour Code, early-pay arbitrage, supplier split), complete the 60-second Criteria-First capture, inspect Level 2 Skeptical Pre-Mortem or Level 3 Liquidity Guardian vs Growth Operator debate, compare deterministic Before/After curves, answer agent missing-info prompts, and commit the decision.
4. **Proactive Attribution & Demo Clock:** Advance simulated business time (demo mode only), land scripted bank/GSTR-2B actuals, trigger autonomous 30/60/90-day outcome attribution, and inspect variance reports + proactive notifications.
5. **Memory Explorer, Corrections & Dual-Lens Switcher:** Inspect counterparty payment/GST drift timelines, Mental Model histories, and `based_on` evidence chips; submit a Founder or CA belief correction; toggle **Founder View** vs **CA Compliance View** to verify scoped consolidation.
6. **Approvals, Voice/WhatsApp Simulator & Lender Pack:** Review and approve/reject drafted outbound notices/counter-offers; upload an `.ogg` OPUS voice fixture to test multilingual transcription + Pre-Mortem; trigger Weekly "8-Number + 1 Anomaly" brief; generate Lender Context Packet; run the 3-way Evaluation Replay; execute DPDP erasure.

### 8.2 Evidence, Progress, Empty States & Error Recovery
- **Mandatory Evidence Separation:** Every recommendation view must visually distinguish **(a) Deterministic Figures** (with formula/source provenance), **(b) Experiential Memory Citations** (clickable to original decision/postmortem), **(c) Verbatim Contract/Udyam Citations** (from Knowledge Bank, marked authoritative on conflict), and **(d) Live vs Fixture Source Badge**.
- **Cold-Start Empty State (Week 1):** When an org has zero decision history, the UI should never appear blank—it immediately surfaces deterministic Week-1 value (Encumbered Buffer Days, Sec 37(2)(g) cliffs, 2/10 net 30 arbitrage opportunities, GSTR-2B gaps) with a clear prompt to log the first decision thesis.
- **Progress & Asynchronous States:** Support distinct visual states for `Syncing to Hindsight`, `Consolidating new observations (serving raw ground truth)`, `Awaiting missing founder input`, and `Pending human approval`.
- **Degraded & Error States:** Gracefully render (1) Hindsight offline banner (deterministic numbers remain interactive), (2) missing-data fail-closed blockers (e.g., missing Udyam certificate or opening cash), (3) SEBI policy refusal card if user asks for stock/investment tips, and (4) reconciliation mismatch alerts.

### 8.3 Decisions Deferred to Joint Frontend–Backend Interface Review
1. Transport & streaming pattern for Level 2/3 deliberative Pre-Mortems (SSE/WebSocket progressive streaming vs async polling).
2. Demo authentication mechanism (one-click role switcher for `Founder` vs `CA` vs `Tenant B` isolation demo).
3. Currency formatting conventions (Indian Lakhs/Crores formatting `₹5,53,696` vs raw decimal strings over the wire).
4. Exact chart series granularity default (30-day zoom vs 91-day daily vs 13-week weekly toggle).
5. Voice note playback/upload UX (browser MediaRecorder OPUS capture vs pre-recorded fixture selector).
6. Error code taxonomy and inline citation chip link structure.

---

## 9. Proving the Design: Controlled Comparison, Diagrams & Demo Plan

### 9.1 Controlled Three-Way Ablation Design (Same Inputs, Model & Math Tools)

All three configurations receive the **exact same Q4 February prompt** (*"Should we take Metro Auto's ₹35L Q4 rush order requiring ₹22L steel from Sri Murugan Steels?"*), the **exact same LLM**, the **exact same current February ledger**, and access to the **exact same deterministic Python calculators**. Zero outcomes are hardcoded; every run logs exact answer model, judge model, token budgets, and USD cost.

| Configuration | Historical Access Given | What It Can Legitimately Do | Where It Falls Short / Differs | Observable Difference in Tool Choice, Follow-Up & Recommendation |
|---|---|---|---|---|
| **(A) Stateless LLM + Live Deterministic Dashboard** | Current Feb ledger + live calculators only (zero prior quarters). | Computes exact ₹13L gross margin, checks current ₹16.20L cash buffer, and sees Murugan's nominal 45-day terms against Metro Auto's nominal 45-day terms. | Has no knowledge that Metro Auto's realized cycle is 78 days, nor that Murugan's Udyam Small status triggers a 31 March cliff if cash tightens. | **Tool choice:** Runs nominal cash curve only (appears safe). **Recommendation:** Approves standard terms with generic boilerplate caution. **Result:** Repeats cash trough AND triggers ₹5,53,696 Sec 37(2)(g) tax hit. |
| **(B) Simple Retrieval-Only (Flat Vector/Keyword Top-K over Same Historical Text + Same Tools)** | Same Q1–Q3 text notes & PDF text chunks retrieved via flat similarity search (no temporal consolidation, no Experience Facts, no document-wins KB, no `is_stale`, no CARA dispositions). | Can legitimately retrieve a Q1 note mentioning Metro Auto paid late if query terms overlap, and may surface a raw mention of Murugan. | Fails when behavior shifts across time (blends 25d and 70d chunks or retrieves stale summary), cannot guarantee Udyam PDF overrides a fuzzy chat claim, lacks `is_stale` drop-down on fresh shocks, and defaults to optimistic balanced pros/cons rather than MiniMax Regret. | **Tool choice:** Inconsistently invokes statutory disallowance calculator; misses combined interaction of 78-day drift + 31 March boundary or fails when fresh Q3/Q4 events haven't been re-indexed. **Follow-up:** No autonomous 30/60/90-day attribution loop. |
| **(C) CFO-Memory (Live Hindsight + Linked KB + Deterministic Engine)** | Live `msme:{org_uuid}` + `kb:{org_uuid}` populated chronologically across Q1–Q3 (replayed with real timestamps, zero future leakage). | Retrieves Q1 `decision-2026-04-metro-auto` Experience Fact + Metro Auto 78-day Observation; verifies Murugan Udyam PDF in KB (`document wins`); runs Level 3 MiniMax Regret Panel. | Higher per-turn latency on Level 3 (5–10 s) and requires write-path discipline to stay in USD 6–26/mo budget. | **Tool choice:** Automatically invokes `cash_simulator(delay=78d)` + `sec37_2g_penalty_calc(crossing_mar31=True)` + `advance_and_treds_solver()`. **Follow-up:** Asks for active TReDS APR quote, seeks approval before drafting counter-offer, schedules Q4 attribution. **Recommendation:** *"Decline standard terms; accept only with ≥35% advance (₹12.25L) or TReDS <14% APR so Murugan settles before March 31"* — with verified `based_on` memory & KB citations. |

**Mandatory Non-Negotiable Verification Tests Included in Harness:**
1. **Fresh Session After Full Process Restart:** Stop and restart the backend container/process between Q1–Q3 seeding/attribution and the Q4 query (wiping all RAM/caches). Prove Q4's changed recommendation derives 100% from PostgreSQL + live Hindsight.
2. **Cross-Tenant Leakage Gate (P0 Blocker):** Provision Tenant A (`Apex Precision Components`) and Tenant B (`Zenith Auto Ancillaries`). Retain sensitive Metro Auto / Murugan / HDFC Bank memories in Tenant A; query identical entities as Tenant B → assert **0 recalled memories, 0 KB hits, 0 leaked citations**.
3. **Five-Dimension 40–60 Scenario Suite:** (1) Recall & Grounding (100% verified `based_on`, zero fabricated citations), (2) Freshness & Staleness (`is_stale` drop-down on immediate bounced-check/GSTR-2B shock), (3) Contradiction & Drift (25d → 70d chronological preservation), (4) Forgetting, Security & Isolation (0% leakage, 100% secret/PAN redaction, 0 post-erasure hits), (5) 4-Quarter Outcome Ablation (Avoided Cash Troughs, Avoided Statutory Penalties in ₹, Corrections/Decision, Token & USD cost).

### 9.2 Sequence Diagrams

#### Diagram 1: Main Closed-Loop Learning Cycle (Q1 → Autonomous Attribution → Restart → Q4 Intervention)

```mermaid
sequenceDiagram
    autonumber
    participant F as Founder
    participant O as Orchestrator (LangGraph)
    participant M as Deterministic Math Engine
    participant PG as PostgreSQL + Outbox
    participant W as Outbox & Review Workers
    participant HS as Hindsight Memory Bank
    participant KB as Linked Knowledge Bank

    Note over F,KB: Q1 (April) — Initial Decision Commitment (Cold Start)
    F->>O: Propose Q1 ₹35L Metro Auto order (Net 45; Murugan ₹22L steel)
    O->>HS: recall("Metro Auto, Sri Murugan Steels")
    HS-->>O: No prior decision history
    O->>M: Run 91-day nominal cash forecast
    M-->>O: Gross margin ₹13L; nominal Day-45 aligned
    O->>F: Criteria-First check-in (confirm assumptions & review dates)
    F->>O: Confirm & commit decision-2026-04-metro-auto
    O->>PG: Tx: Save frozen expectation_snapshot + 30/60/90d jobs + Outbox(retain)
    W->>HS: Async retain(doc_id=decision-2026-04-metro-auto, record_kind=decision_thesis)

    Note over F,KB: Q1 (July — Day 90) — Autonomous Attribution (NO User Prompt)
    W->>PG: Scheduled 90-day review job wakes up
    W->>M: Reconcile bank actuals vs expectation_snapshot
    M-->>W: Murugan paid Day 45; Metro paid Day 78 (+33d); trough -₹5.80L
    W->>PG: Tx: Save OutcomeRecord + update Metro stats (78d) + Outbox(append)
    W->>HS: Async retain(doc_id=decision-2026-04-metro-auto, update_mode=append, speaker=Agent)
    HS->>HS: Background consolidation -> Observation(78d cycle) + Delta Mental Model
    W-->>F: Proactive notification: Q1 variance & learned cash-cycle rule

    Note over F,KB: Full Backend Process Restart (Fresh Session, Zero In-Memory State)

    Note over F,KB: Q4 (February) — Compounding Memory Changes Tools & Recommendation
    F->>O: Voice/text: "Should we take Metro's Q4 ₹35L rush order?"
    O->>HS: reflect(Level 3 MiniMax Panel) + linked KB check
    HS->>KB: Verify Sri Murugan Steels Udyam Small PDF (Document Wins)
    KB-->>HS: Verified Small Manufacturer (45d cap; crosses 31 March)
    HS-->>O: Cited Q1 postmortem (78d) + Murugan Udyam PDF (based_on IDs)
    O->>M: Invoke cash_simulator(78d) + sec37_2g_calc(₹22L, 25.168%) + advance_solver
    M-->>O: Tax disallowance ₹5,53,696 + 16.5% interest; safe at >=35% advance (₹12.25L)
    O->>F: Cited Pre-Mortem + MiniMax Fault Line + Ask TReDS quote + Request approval to draft counter-offer
```

#### Diagram 2: Failure Recovery & Belief Correction Path

```mermaid
sequenceDiagram
    autonumber
    participant W as Outbox / Webhook Worker
    participant HS as Hindsight Memory Bank
    participant O as Orchestrator
    participant M as Deterministic Math Engine
    participant PG as PostgreSQL
    participant CA as CA / Founder

    Note over W,CA: Path A — Operational Failure: Zero-Fact Extraction & Stale Consolidation
    W->>HS: Async retain(terse note: "Kaveri missed GSTR-1")
    HS-->>W: HMAC Webhook retain.completed (memory_unit_count = 0)
    W->>W: Verify X-Hindsight-Signature on raw bytes; detect count == 0
    W->>HS: Reprocess document with expanded structured context & record links
    HS-->>W: retain.completed (memory_unit_count = 3)
    CA->>O: Immediate query before background consolidation finishes
    O->>HS: reflect("Kaveri Polymers GST risk?")
    HS->>HS: Detects is_stale == true -> drops down to raw recall() ground truth
    HS-->>O: Returns fresh Kaveri ITC block (₹4.5L) with freshness flag
    O-->>CA: Grounded warning + "Consolidating summary — verified against raw records"

    Note over W,CA: Path B — Hindsight Outage (Safe Degradation)
    CA->>O: Check Friday payroll & Murugan bill safety
    O->>HS: recall() -> Timeout (>2s) / Circuit Open
    O->>M: Run deterministic 91-day cash & Sec 37(2)(g) check from Postgres
    M-->>O: Exact deterministic balances & statutory deadline
    O-->>CA: Exact numbers + Amber Banner ("Memory temporarily unavailable")

    Note over W,CA: Path C — Conflicting Later Outcome / Authoritative Belief Correction
    CA->>O: Submit verified ERP shift (Metro Auto paid Day 42 & 43)
    O->>PG: Tx: Write CorrectionEvent + version CounterpartyPaymentProfile + Outbox
    W->>HS: Retain timestamped shift + PATCH/curate outdated claim with CA reason
    HS->>HS: Consolidates chronological narrative (78d in Q1 -> 42d post-ERP; history intact)
    O-->>CA: Updated belief displayed with full version history & audit trail
```

### 9.3 60-Second Centerpiece Demo Choreography

- **0:00–0:10 (Setup & Stakes):** Show Apex Precision Components in **Fresh Session (post-restart)** with ₹16.20L cash (27.0 buffer days) and a February ₹35L Metro Auto rush order requiring ₹22L steel from Sri Murugan Steels. Toggle **Stateless / Books-Only View**: looks green and profitable (₹13L margin, nominal 45-day alignment).
- **0:10–0:25 (Flip to CFO-Memory + Live Hindsight):** Trigger the identical Q4 query with **Hindsight enabled**. Watch the trace execute live: `reflect()` pulls Q1's reconciled `decision-2026-04-metro-auto` postmortem (`+33d` delay, −₹5.80L trough), verifies Murugan's Udyam PDF in the linked Knowledge Bank (`document wins`), and invokes the deterministic Section 37(2)(g) calculator.
- **0:25–0:42 (Actionable Intervention & Evidence):** Display the Level 3 **MiniMax Regret Panel** (Liquidity Guardian vs Growth Operator) pinning the exact deterministic cost: **₹5,53,696 immediate cash tax disallowance (`25.168%`) + 16.5% p.a. compound interest** if Murugan slips past 31 March, and the conditional solution: **require ≥35% advance (₹12.25L) or TReDS <14% APR**. Click a `based_on` citation chip to open the live Hindsight memory entry and original Q1 record.
- **0:42–0:52 (Proactive Learning Loop Proof):** Advance the Demo Clock to simulate a new outcome (or conflicting ERP-accelerated payment), showing autonomous attribution appending to the decision record and revising the Observation without erasing history.
- **0:52–1:00 (Trust & Isolation Close):** Show the CA Compliance View (zero founder stress leaks) and the live 3-way ablation scorecard (Stateless vs Retrieval-Only vs CFO-Memory) proving avoided cash troughs and avoided ₹5.5L+ statutory penalty.

### 9.4 Walkthrough Plan for Remaining Features (Post-60s Judge Q&A)
1. **Q2 Arbitrage Win:** Demonstrate `2/10 net 30` on ₹15L (`37.24%` APR vs `13.5%` OD = `+₹19,126.03` gain) + dispute check + Experience Fact logging.
2. **Q3 GST & Rule 37 Shield:** Ingest Kaveri Polymers GSTR-2B JSON fixture → observe `7.5` buffer-day hit → draft a new PO to Kaveri and watch automatic 18% GST holdback trigger; demonstrate 180-day Rule 37 alert ignoring a vendor advance.
3. **Labour Code Hiring Simulator & Weekly Brief:** Run a 50%-Basic-Pay hire simulation; trigger the Weekly "8-Number + 1 Anomaly" brief.
4. **WhatsApp Multilingual Voice Fixture & Lender Packet:** Upload a code-mixed `.ogg` OPUS voice note asking about Q4; generate the Lender Negotiation Context Packet for a 60-day advance distress scenario.
5. **Security, SEBI & DPDP Proof:** Attempt a stock-recommendation prompt (Priority-100 refusal), paste a synthetic PAN/API key (redacted by Memory Defense), run the live MSME-A vs MSME-B isolation check (`0%` leak), and trigger DPDP bank erasure (`0` hits post-delete).

### 9.5 Judge Observable Evidence Checklist

| Judging Criterion (Weight) | Concrete Observable Proof |
|---|---|
| **Innovation (30%)** | Live Level 3 Adversarial MiniMax Regret Panel; Criteria-First Pre-Mortem; autonomous promptless 30/60/90-day outcome attribution; Owner vs CA dual-lens memory in one bank. |
| **Hindsight Memory (25%)** | Live Hindsight Cloud/Console showing `msme:` + linked `kb:` banks, `decision-2026-04-metro-auto` append audit trail, Experience Facts, chronological Observation history, `based_on` citation chips, `is_stale` drop-down test, and 3-way ablation beating both Stateless and Retrieval-Only baselines. |
| **Technical Implementation (20%)** | 100% deterministic `Decimal` golden tests passing; zero LLM arithmetic; Postgres Transactional Outbox surviving restart; HMAC webhook `memory_unit_count == 0` reprocess; P0 `0.0%` cross-tenant leakage CI test; disciplined USD 6.35–26.01/mo unit-economics telemetry. |
| **User Experience (15%)** | <60s clear visual contrast between Books-Only and Memory-Calibrated curves; clickable citations; clear missing-info prompts; approval previews before external actions; graceful degraded banner when Hindsight is toggled off. |
| **Real-World Impact (10%)** | Grounded Indian MSME statutory shields (Section 37(2)(g)/43B(h) ₹5.53L saved, Section 16(2)(aa) GST holdback, Rule 37, Labour Code 50%-Basic, 2/10 net 30 arbitrage) + SEBI/DPDP readiness. |

---

## 10. Ordered Implementation Work Packages for Claude

Claude should execute these work packages sequentially (parallelizing only where dependencies allow) without redesigning the architecture.

| WP | Title & Scope | Dependencies | Acceptance Tests | Definition of Done |
|---|---|---|---|---|
| **WP-1** | **Hindsight Live Verification & Bank Template Provisioning** — Run §3.4 smoke tests on `hindsight-client==1.3.2`; implement `MemoryGateway` (bank provisioning via Bank Template Manifest, linked KB lifecycle, `recall`, `reflect`, `retain`/append, `PATCH` curation, hard delete, circuit breaker) + API-faithful test double. | None | Live smoke test imports Bank Template idempotently (2nd import = 0 changes); verifies `msme:` + `kb:` linking, `memory_defense` redaction, `is_stale`, `based_on`, and direct bank deletion. | `MemoryGateway` passes both offline contract tests and live Hindsight integration suite; legacy `hindsight_client.py` retired. |
| **WP-2** | **PostgreSQL Authoritative Schema, Transactional Outbox & Apex Seed** — Implement logical entities (§5.2) in PostgreSQL 16 with strict tenant scoping, immutable `expectation_snapshot` vs append-only `outcome_records`, versioned `CounterpartyPaymentProfile`, transactional outbox, and deterministic **Apex Precision Components Pvt Ltd** Q1–Q4 seed/replay fixtures. | None (parallel with WP-1) | Restart test confirms all ledger, decision, outbox, and job state survives full process restart; duplicate SHA-256 upload produces 0 duplicate rows. | Clean database bootstrap + reproducible Apex Q1–Q4 dataset + verified outbox crash recovery. |
| **WP-3** | **Deterministic Financial & Statutory Math Plane (Pure Python `Decimal`)** — Build I/O-free modules for Encumbered Buffer Days, 91-day daily / 13-week cash engine (`books_only` vs `memory_calibrated`), full-curve Counterfactual Simulator, Sec 37(2)(g)/43B(h) disallowance & interest engine, GST Rule 37/16(2)(aa) guardian, Working-Capital Arbitrage calculator, and Labour Code 50%-Basic simulator. | None (parallel with WP-1/2) | All Golden Cases **G1–G6** (§5.3) pass to exact paise (`0.01`); fail-closed missing-data tests pass; overdue AR never dumps onto Day 1. | 100% unit test coverage on math plane with zero floats and zero I/O imports. |
| **WP-4** | **Background Workers: Outbox Delivery, Autonomous 30/60/90-Day Attribution, Demo Clock & Webhook Audit** — Build DB-backed Outbox Worker, Demo Clock + Scheduled Attribution Worker (proactive variance + append + Experience Fact), Weekly Brief scheduler, and HMAC-verified webhook handler with `memory_unit_count == 0` reprocess loop. | WP-1, WP-2, WP-3 | Advancing demo clock from Q1 Day 1 → Day 90 autonomously reconciles Metro Auto's Day-78 payment, appends to `decision-2026-04-metro-auto`, and triggers proactive alert without any user prompt; synthetic `memory_unit_count=0` webhook triggers automatic reprocess. | End-to-end Q1 → Day 90 autonomous learning loop verified against live Hindsight. |
| **WP-5** | **Governed LangGraph Orchestration: Levels 1/2/3, Criteria-First Capture, Approvals & Narrator** — Wire LangGraph workflow with Stakes Router (L1 <1s `recall`, L2 Skeptical Pre-Mortem, L3 MiniMax Regret Panel), parallel KB search on fast path, Criteria-First missing-info interrogator, LangGraph approval interrupts, Lender Packet builder, and zero-arithmetic grounded narrator. | WP-1, WP-2, WP-3, WP-4 | Apex Q4 query after full restart triggers L3 panel, verifies Murugan Udyam PDF in KB, invokes Sec 37(2)(g) calculator (`₹5,53,696`), cites Q1 postmortem, asks for TReDS quote, and pauses at approval gate before drafting counter-offer. | Full Q1 → Q4 centerpiece loop + Q2/Q3/correction flows pass end-to-end with verified citations. |
| **WP-6** | **Channels, Dual-Audience RBAC & Compliance Controls** — Implement WhatsApp text + `.ogg` OPUS external STT adapter (fixture + live-ready), transparent accounting/Tally XML/GSTR-2B JSON/PDF ingestion adapters, Founder vs CA RBAC tag enforcement (`all_strict` for CA), SEBI Directive guard, and DPDP consent + 90-day hard erasure workflow. | WP-1, WP-2, WP-5 | CA lens returns 0 founder-anxiety memories; SEBI stock-tip prompt refused; PAN/API key redacted before storage; DPDP erasure leaves 0 retrievable hits in Memory Bank, KB, Postgres, and Blob Store. | Security & compliance test suite green including P0 `0.0%` cross-tenant fuzz gate. |
| **WP-7** | **Joint Interface Contract Review & Transport Binding** — Meet with parallel frontend agent to lock transport, streaming, auth tokens, Indian number formatting, and error taxonomy (§8.3), then expose thin transport bindings over WP-1–WP-6 services. | WP-5, WP-6 + Frontend Sync | Frontend executes full 60-second centerpiece demo and all walkthrough screens against live backend without mocked memory. | Jointly signed interface contract and green end-to-end integration run. |
| **WP-8** | **5-Dimension Evaluation Harness & 4-Quarter Ablation Proof** — Build reproducible 40–60 scenario harness covering all 5 evaluation dimensions (§9.1) comparing (A) Stateless vs (B) Retrieval-Only vs (C) CFO-Memory with exact model, judge, latency, and token/USD reporting. | WP-5, WP-6 | Automated ablation report demonstrates measurable advantage of (C) over (A) and (B) on avoided cash troughs, avoided statutory penalties, chronological drift, and citation faithfulness with zero hardcoded results. | Reproducible evaluation report and cost/latency telemetry committed for judge verification. |

### Remaining Decisions to Confirm Before WP-7
1. Confirm **Hindsight Cloud** credentials and primary hosted LLM provider for the hackathon demo environment.
2. Confirm whether **live Meta WhatsApp Cloud API + STT** credentials will be available for demo day or whether the transparent OPUS voice-upload fixture is the demo channel.
3. Confirm with the frontend agent whether legacy Vardhan mockup copy is being migrated to **Apex Precision Components Pvt Ltd** (matching the Product PDF) or if both demo seeds should be selectable.
4. Complete the joint frontend–backend interface contract review items listed in §8.3.
