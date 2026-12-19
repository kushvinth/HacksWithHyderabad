# CFO-Memory Backend — Design Spec (v2, reconciled)

**Status:** Draft v2 for team review · **Branch:** `backend-core` · **Date:** 19 Dec 2026

v2 merges four sources into one build reference:
- **`CFO-Memory Product Design Research.pdf`** — product source of truth: features, the Apex scenario, the Hindsight template.
- **`CFO_MEMORY_BACKEND_ARCHITECTURE.md`** — nitilvijay's architecture plan, produced with Gemini from the PDF.
- **v1 of this spec** — engine, API, seed and demo design.
- **[`BACKEND_PLAN.md`](./BACKEND_PLAN.md)** — screen analysis, code review, Hindsight measurements.

Every disagreement between them is listed in §0 with the choice made. Where this spec and the other documents differ, this spec wins until the team changes it.

**Contents**
0. Reconciliation log
1. Product loop and principles
2. Feature scope
3. Decisions and assumptions
4. Architecture
5. Code layout
6. Data model
7. Cash engine
8. Statutory and working-capital calculators
9. Payment profiles and drift
10. Decisions: capture, evaluation, review and outcomes
11. Memory (Hindsight)
12. Collections, approvals and channels
13. CA review and the two-audience memory
14. Agents, feed, alerts and the weekly brief
15. Demo clock and seed scenario (Apex Precision Components)
16. Onboarding, organisation, connectors and imports
17. Narration, deep reviews and chat
18. Auth, access, privacy and compliance
19. API (draft for the joint frontend review)
20. Safety invariants
21. Golden tests
22. Evaluation
23. Testing
24. Configuration and running
25. Milestones
26. Open questions

---

## 0. Reconciliation log

**Sources:** P = product PDF · A = architecture doc (nitilvijay) · S1 = this spec, v1 · M = mockups (MANI, `landing-lab`) · U = decision by the user in the build session.

| # | Topic | Conflict | Resolution in v2 | Status |
|---|---|---|---|---|
| R1 | Demo company and story | P/A: **Apex Precision Components Pvt Ltd** (₹8 Cr, Chennai), Q1–Q4. S1/M: Vardhan Precision (₹4L stock order, Apex Retail GRN) | **Apex Precision Components** is the seed and the centerpiece. Its Q1 story (₹35L order on 45-day terms, paid on Day 78) is the product-intent story. Vardhan stays only as an engine golden test (G9). The MANI mockup copy needs migrating — a frontend task | Chosen, **team to confirm** |
| R2 | Hindsight hosting and LLM | A rejects local CPU Ollama for the judged demo and picks Hindsight Cloud. U chose self-hosted Hindsight with local Ollama, designed around the slowness | **Self-hosted Hindsight with local Ollama (U).** Every judged fast path works without an LLM call (§11.6). Pre-mortem and regret-panel run as background "deep reviews" that finish in minutes on CPU. Switching Hindsight's LLM to a hosted provider is an env change that makes them finish in seconds | Decided (U); demo-day LLM is **open question Q1** |
| R3 | Forecast horizon | P/A: 13 weeks. S1: 30 days daily, up to 90 | **91 days daily** with a 13-week roll-up. The UI may show 30 / 60 / 91-day windows of the same series | Taken |
| R4 | Bank IDs | P/A: `msme:{org}` + `kb:{org}`. S1: `cfo-memory-{org}` | **`msme:{org_id}` and `kb:{org_id}`.** Colons verified to work on Hindsight 1.3.3 (19 Dec) | Taken, verified |
| R5 | Bank template field names | P/A manifest uses `timezone` and `min_refresh_interval_seconds` | **Both are silently ignored** by 1.3.3's import (verified: timezone stayed UTC, refresh floor stayed 0). Use `default_timezone` and `mental_model_min_refresh_interval_seconds`. Validate every template with `dry_run` before use | Taken, verified |
| R6 | Knowledge Banks | P/A: linked KB for Udyam PDFs, agreements, loan letters. S1: none | **Adopted.** Linked via bank config `knowledge_banks: ["kb:{org}"]`. Only `reflect` reads it automatically, so fast paths call KB search explicitly | Taken |
| R7 | Stores | A: Postgres 16 + blob store. S1: SQLite by default | **Postgres for run time and the demo** (already in compose). SQLite is allowed for unit tests only. Raw files go to a local content-addressed blob folder | Taken |
| R8 | Orchestration | A: LangGraph with interrupts for approvals. S1: none | **No LangGraph in the core.** Decisions, approvals, review jobs and the outbox are database state machines: restart-safe and testable. The conversational router (§10.6) is a small explicit module. LangGraph can wrap it later if it earns its place | **Team to confirm** |
| R9 | Decision record | A: frozen expectation snapshot + append-only outcomes, stable `decision-{yyyy}-{mm}-{slug}`, 30/60/90 jobs. S1: `expected` JSON + one `check_on` | **Adopted from A.** Immutable snapshot, append-only outcome records, three review jobs, stable ID shared with Hindsight `document_id` | Taken |
| R10 | Payment behaviour model | A: profile with median and p75. S1: rule with a document condition (GRN) | **Merged:** median, p75, optional document condition, version history, drift flag; promises stored separately with expiry | Taken |
| R11 | Memory tags | S1: `counterparty:`, `kind:`. P/A: `role:`, `record_kind:`, `cp:`, `source:` | **P/A vocabulary.** Every write carries at least one `role:` tag (required by consolidation strategies) | Taken |
| R12 | Mental models | S1: one per counterparty. P/A: three org-wide | **P/A's three.** Per-counterparty beliefs use native observations (they carry proof counts and history) instead of extra mental models, which keeps refresh cost down | Taken |
| R13 | Anti-echo rule | A: never retain briefs, reflect answers or simulations | **Adopted.** Only primary events are retained (§11.4) | Taken |
| R14 | Statutory calculators | P/A: Sec 37(2)(g)/43B(h), GST 16(2)(aa)/Rule 37, Labour Code, arbitrage, buffer days. S1: none | **Adopted** with A's formulas (re-verified numerically). Sec 37(2)(g) and buffer days are P0 (centerpiece); the rest P1/P2 | Taken |
| R15 | Reasoning levels | P/A: L1 fast check, L2 pre-mortem, L3 regret panel with two dispositions | **Adopted with one change:** Hindsight 1.3 has **no per-request disposition**. The bank disposition stays fixed (4/5/3), and the two L3 postures are expressed through the query framing and a response schema. Recorded in §11.7 | Taken, verified |
| R16 | Action channel | P: WhatsApp text and voice notes first. S1/M: outbound call drafts | **Channel-agnostic adapter.** Demo uses an uploaded voice note or text through a labelled fixture. Call drafts and reminders are outbound actions behind the same approval gate | Taken |
| R17 | Overdue receivables | A: books mode puts overdue AR in an unscheduled bucket. S1: as-of + known delay | **Both:** books mode lists them unscheduled; memory mode schedules them at as-of + remaining profile delay | Taken |
| R18 | API | A: none (deferred to a joint review). S1: full draft | **S1's draft, extended.** Marked "draft for joint review" | Taken |
| R19 | Evaluation | A: 5 dimensions + LLM ablation (40–60 scenarios). S1: deterministic payment-day replay | **Both, tiered:** deterministic replay and isolation/security tests are required; the LLM ablation is P2 because of local LLM time | Taken |
| R20 | Product name | MANI (M), ArthaMind, CFO-Memory (P/A/code) | Code and API use `cfo-memory`; display name is open | **Open question Q2** |

## 1. Product loop and principles

CFO-Memory is an **experiential decision layer** for cash-constrained Indian MSMEs. It runs on top of their existing books (Tally, Zoho, bank statements) and never replaces the ledger.

```
capture the decision (criteria first) ──► check it against numbers and memory
      ▲                                                  │
      │                                                  ▼
warn and adapt next time ◄── remember the verified outcome ◄── review at 30/60/90 days
```

**Principles**
1. **Neuro-symbolic split.** Deterministic Python `Decimal` code owns every rupee, day, rate and penalty. Hindsight owns behaviour, reasons, outcomes and beliefs. No LLM computes, edits or rounds a figure the user sees.
2. **Ledger in Postgres, experience in Hindsight.** Raw bank lines and invoices are never retained into Hindsight. Only distilled decisions, outcomes, behaviours and corrections are.
3. **Nothing moves money.** No payments, transfers, filings or accounting writes. Every outbound action waits for explicit approval.
4. **Every claim has evidence.** Figures trace to records and formulas; memory claims trace to Hindsight memory IDs or Knowledge Bank documents.
5. **Fast paths never wait on an LLM.** Screens and the 60-second demo run on the database, the engine, Hindsight recall and KB search. LLM work runs in the background (R2).
6. **No echo chamber.** Summaries, briefs, reflect answers and simulations are never written back into memory as evidence.

## 2. Feature scope

Feature IDs follow the architecture doc (from the PDF's five tiers). Priority: **P0** = needed for the centerpiece demo, **P1** = shown in the walkthrough, **P2** = designed, built if time allows.

| ID | Feature | P | Section | Demo mode |
|---|---|---|---|---|
| T1.1 | Criteria-first decision capture (thesis, numeric assumptions, alternatives rejected, urgency, review dates) | P0 | §10.1 | Live |
| T1.2 | Memory-grounded pre-mortem | P1 | §10.6, §17.2 | Background deep review |
| T1.3 | Automated 30/60/90-day outcome attribution and belief revision | P0 | §10.5 | Live via demo clock |
| T2.1 | Counterparty payment drift radar | P0 | §9 | Live |
| T2.2 | GST filing reliability and check-and-hold | P1 | §8.4 | Live with GSTR-2B fixture |
| T2.3 | Informal commercial nuance memory (grace windows, price tolerance) | P2 | §11.4 | Live |
| T3.1 | Level 1 fast cash check (< 1 s) | P0 | §10.6 | Live |
| T3.2 | Level 2 skeptical pre-mortem | P1 | §10.6 | Background deep review |
| T3.3 | Level 3 regret panel (Liquidity Guardian vs Growth Operator) | P1 | §10.6 | Background deep review |
| T4.1 | Sec 43B(h) / 37(2)(g) MSME payables shield | P0 | §8.2 | Live |
| T4.2 | GST IMS, GSTR-2B, Rule 37, Sec 16(4) guardian | P1 | §8.4 | Live with fixture |
| T4.3 | Labour Code 50%-basic hiring simulator | P2 | §8.5 | Live |
| T4.4 | 91-day / 13-week cash forecast and true buffer days | P0 | §7, §8.1 | Live |
| T4.5 | Working-capital arbitrage calculator | P1 | §8.3 | Live (Q2) |
| T4.6 | Lender negotiation context packet | P2 | §17.3 | Export |
| T5.1 | WhatsApp text and voice-note channel | P2 | §12.5 | Labelled fixture |
| T5.2 | Weekly "8 numbers + 1 anomaly" brief | P1 | §14.3 | Live |
| T5.3 | One bank, two audiences (founder vs CA) | P1 | §13 | Live |
| M-1 | Mockup screens: home agents, Today, collections, memory, CA plan, onboarding, connectors | P0–P1 | §12–§16 | Live |
| SEC-1 | Tenant isolation, Memory Defense, SEBI directive, DPDP erasure | P0 (isolation, directive) / P1 (erasure) | §18 | Live + CI |
| EVAL-1 | Evaluation harness | P1 / P2 | §22 | Report |

**Out of scope:** real bank, Account Aggregator or Tally connections (fixtures and CSV only); real WhatsApp or phone delivery; multi-currency; filing returns; payroll runs; lending; investment, tax or legal advice.

## 3. Decisions and assumptions

| # | Decision | Status |
|---|---|---|
| D1 | 91-day daily engine, 13-week roll-up | Taken (R3) |
| D2 | Self-hosted Hindsight 1.3.x on Docker; Hindsight's LLM is local Ollama `qwen3 8B` on CPU; design around the slowness | Taken by the user (R2) |
| D3 | Postgres for ledger, decisions, jobs, outbox, audit; Hindsight for experience; blob folder for raw files | Taken (R7) |
| D4 | Apex Precision Components as seed and centerpiece | Chosen; team to confirm (R1) |
| D5 | Database state machines, no LangGraph in the core | Chosen; team to confirm (R8) |
| D6 | Narration by deterministic templates; LLM text only from Hindsight reflect, shown with citations | Taken |
| D7 | Old `/api/v1/tenants/...` endpoints stay until the frontend moves, then are deleted | Taken |
| D8 | India jurisdiction only for statutory modules; `org.jurisdiction` switch reserved | Taken |

**Assumptions carried over from the PDF and the architecture doc** (CA to validate before any real use):
- **A1:** baseline recurring inflows cover fixed outflows in the Apex walkthrough, so the decision's own flows drive the trough. The engine still models baseline flows explicitly when they are seeded.
- **A2:** all maths uses exact paise; whole-rupee rounding is display only.
- **A3:** tax rates, the RBI bank rate (5.50%, Oct 2026) and statutory thresholds live in versioned configuration with effective dates, never constants.
- **A4:** the Sec 37(2)(g) March-invoice proviso, Rule 37 interest start date, PF wage ceiling and state Labour Code rules are flagged for CA validation (§8).

## 4. Architecture

Three planes (from the PDF), with trust boundaries:

```mermaid
flowchart TB
  subgraph EXT["Untrusted inputs"]
    APP["MANI app / Next.js dashboard"]
    FILES["Uploads: bank CSV/PDF, invoices, GSTR-2B JSON, Udyam PDFs, voice notes"]
  end
  subgraph EDGE["Edge: auth, tenant resolution, validation"]
    API["FastAPI routers"]
    ING["Ingestion: SHA-256, schema checks, PII scrub, STT (fixture)"]
  end
  subgraph CORE["Services (synchronous, < 300 ms)"]
    SVC["Cash · Decisions · Outcomes · Collections · Statutory · Memory · Plans · Agents · Clock"]
    ROUTER["Stakes router L1/L2/L3"]
  end
  subgraph MATH["Plane 1: deterministic engine (pure Decimal, no I/O)"]
    ENG["Cash engine · scenario simulator · statutory calculators · arbitrage · reconciliation"]
  end
  subgraph BG["Background (in-process workers)"]
    OUT["Memory outbox worker"]
    JOBS["Review-job and sweep scheduler"]
    DEEP["Deep-review worker (reflect)"]
  end
  subgraph STORE["Stores"]
    PG[("Postgres: ledger, profiles, decisions, jobs, outbox, audit")]
    BLOB[("Blob folder by SHA-256")]
  end
  subgraph MEM["Plane 2: Hindsight (self-hosted)"]
    MB["Memory bank msme:{org}"]
    KB["Knowledge bank kb:{org}"]
    OLL["Ollama qwen3 8B (CPU)"]
  end
  APP --> API --> SVC
  FILES --> ING --> PG & BLOB
  SVC --> ENG
  SVC --> PG
  SVC -- "recall, KB search (2 s timeout)" --> MB & KB
  SVC --> ROUTER --> DEEP
  PG --> OUT -- "retain async" --> MB
  BLOB --> OUT -- "KB ingest" --> KB
  JOBS --> SVC
  DEEP -- "reflect (minutes on CPU)" --> MB
  MB --> OLL
```

- **Plane 1, deterministic engine:** pure functions over frozen dataclasses. No database, network or LLM.
- **Plane 2, memory:** one memory bank and one linked knowledge bank per org. The memory adapter is the only code that talks to Hindsight.
- **Plane 3, orchestration:** services, the stakes router and background workers. All long or LLM-dependent work runs in workers. Every worker is restart-safe: it leases rows in Postgres and expired leases return to the queue.

**Performance budget:** every endpoint except deep reviews, chat and evaluation responds in under 300 ms with Hindsight up or down.

## 5. Code layout

```
backend/app/
  main.py                FastAPI app; lifespan starts DB and workers
  config.py              settings (§24)
  api/                   deps (auth, org, access tags), errors, routers/, schemas/, legacy.py
  engine/                money.py, cash.py, scenarios.py, profiles.py, statutory/{msme_payables,gst,labour}.py,
                         arbitrage.py, buffer.py, rollup.py, reconcile.py
  services/              one module per service in §4
  memory/                adapter.py, outbox.py, templates.py (retain content), bank_template.json, fake.py
  workers/               outbox_worker.py, scheduler.py (review jobs, sweeps, weekly brief), deep_review.py
  narrator/              templates.py (reason lines, scripts, brief)
  channels/              messaging.py (adapter), fixtures.py, stt.py (fixture)
  db/                    models.py, session.py, repository.py, migrations/ (Alembic)
  seed/                  apex.py, apex_bank_export.json, fixtures/ (GSTR-2B, Udyam PDF, voice note)
  eval/                  replay.py, security.py, ablation.py
  data/                  connectors.json, statutory_config.json
tests/
```

The legacy modules (`finance/`, `workflows/`, `storage/`, `agent/`, `memory/hindsight_client.py`) serve only `legacy.py` and are deleted with it.

## 6. Data model

All tables have `id`, `org_id` (except `orgs`, `users`), `created_at` and `updated_at`. Money is `Numeric(18,2)`. Business dates are `Date` in the org's timezone (`Asia/Kolkata`); instants are UTC timestamps.

### 6.1 Organisation, people, configuration

| Table | Key columns |
|---|---|
| `orgs` | `name`, `slug`, `legal_form` (`company` / `llp` / `partnership` / `proprietorship`), `jurisdiction` (`IN`), `sector` (for buffer-day medians), `currency` (`INR`), `timezone`, `business_date` (demo clock), `floor_days` (default 15), `fixed_monthly_outflow`, `credit_line_limit`, `credit_line_apr`, `tax_regime` (`sec115baa` / `legacy` / `unknown`), `profile` JSON (§16.1), `memory_bank_id`, `knowledge_bank_id`, `status` (`onboarding` / `active` / `erasure_pending` / `erased`) |
| `users`, `members`, `invites`, `sessions` | Members have `role` (`founder` / `admin` / `ca` / `viewer` / `custom`) and `access_tags` (§18.2) |
| `consents` | `user_id`, `purpose` (`financial_data`, `voice_notes`), `granted_at`, `withdrawn_at`, `text_version` |
| `config_values` | `key` (e.g. `rbi_bank_rate`, `tax.sec115baa.base`), `value`, `effective_from`, `source` |

### 6.2 Money records and documents

| Table | Key columns |
|---|---|
| `counterparties` | `name`, `aliases`, `tag` (e.g. `metro-auto`), `kind` (`customer` / `supplier` / `lender` / `statutory`), `gstin`, `mse_category` (`micro` / `small` / `medium` / `non_mse` / `unknown`), `activity` (`manufacturer` / `service_provider` / `trader` / `unknown`), `udyam_document_id`, `written_agreement_days`, `do_not_chase`, `gst_holdback` (`none` / `recommended` / `hard_hold` / `verify_gstin`) |
| `invoices` | `number`, `direction` (`AR` / `AP`), `counterparty_id`, `issue_date`, `acceptance_date` (AP), `due_date`, `subtotal`, `tax`, `total`, `paid_amount`, `paid_date`, `priority` (`statutory_protected` / `fixed_operating` / `discretionary`), `documents` JSON (`po`, `grn_signed`, ...), `dispute_status` (`none` / `on_hold` / `disputed`), `hold_reason`, `gstr2b_status` (`matched` / `missing` / `ims_pending` / `reversed` / `n_a`), `itc_claimed` |
| `cash_events` | Expected or landed movement: `label`, `amount` (signed), `nominal_date`, `category` (`receivable` / `payable` / `payroll` / `tax` / `loan` / `rent` / `recurring` / `purchase` / `other`), `protected`, `discretionary`, `counterparty_id`, `invoice_id`, `status` (`expected` / `landed` / `on_hold` / `cancelled`), `landed_date`, `landed_amount`, `origin` (`invoice` / `recurring` / `decision` / `manual` / `import`), `origin_ref` |
| `bank_lines` | `date`, `description`, `amount`, `balance_after`, `external_id` (unique per org), `matched_event_id`, `source_artifact_id` |
| `encumbrances` | `kind` (`gst_liability` / `tds` / `pf_esi` / `payroll_escrow` / `debt_reserve`), `amount`, `as_of`, `source` |
| `source_artifacts` | `sha256`, `kind` (`bank_csv` / `bank_pdf` / `invoices_csv` / `gstr2b_json` / `udyam_pdf` / `agreement_pdf` / `loan_letter` / `audio_opus`), `blob_path`, `channel_mode` (`live` / `fixture`), `kb_document_id`, `status` (`uploaded` / `validated` / `indexed` / `rejected` / `purged`), `errors` JSON |
| `reconciliation_exceptions` | `kind`, `ref`, `detail`, `status` (`open` / `resolved`) |

### 6.3 Learning, decisions, actions

| Table | Key columns |
|---|---|
| `payment_profiles` | `counterparty_id`, `version`, `status` (`active` / `replaced`), `replaces_id`, `median_delay_days`, `p75_delay_days`, `condition_document` (nullable), `delay_with_document`, `delay_without_document`, `sample` JSON (invoice IDs and delays), `drift` JSON (§9.3), `source` (`observed` / `owner_set` / `ca_corrected`), `statement`, `confidence` |
| `promises` | `counterparty_id`, `invoice_id`, `promised_date`, `source` (`call` / `message` / `owner`), `expires_on`, `status` (`open` / `kept` / `broken`) |
| `decisions` | `id` = `decision-{yyyy}-{mm}-{slug}` (also the Hindsight `document_id`), `category` (`credit_order` / `purchase` / `capex` / `hire` / `debt` / `discount` / `supplier_stretch`), `title`, `status` (`draft` / `evaluating` / `committed` / `review_due` / `verified` / `partially_verified` / `superseded` / `abandoned`), `stakes_level` (1–3), `evaluation` JSON (options and results), `chosen_option_id`, `committed_by`, `committed_at` |
| `decision_expectations` | **Immutable once committed:** `decision_id`, `thesis`, `assumptions` JSON (each `{key, value, unit, source}`), `alternatives_rejected`, `urgency_context`, `projected` JSON (lowest, trough day, breach day, statutory exposure), `agent_recommendation`, `review_dates` |
| `decision_outcomes` | **Append-only:** `decision_id`, `review_kind` (`d30` / `d60` / `d90` / `manual`), `actuals` JSON, `variances` JSON, `verdict` per assumption (`held` / `broken_late` / `broken_early` / `pending`), `summary`, `source` (`bank_reconciled` / `founder_self_report` / `ca_override`), `created_at` |
| `review_jobs` | `decision_id`, `kind`, `run_on` (business date), `status` (`queued` / `leased` / `done` / `retry_wait` / `dead`), `lease_until`, `attempts`, `idempotency_key` |
| `corrections` | `target_type`, `target_id`, `by_role`, `old`, `new`, `reason`, `hindsight_action` |
| `actions` | `kind` (`commit_decision` / `call` / `reminder` / `gst_holdback_notice` / `counter_offer` / `send_plan` / `belief_correction` / `lender_packet` / `dpdp_erasure`), `payload`, `preview` (before/after cash), `status` (`pending` / `approved` / `rejected` / `edited` / `executed` / `failed` / `expired`), `idempotency_key`, `decided_by`, `reason` |
| `deep_reviews` | `decision_id` or `question`, `level` (2 / 3), `status` (`queued` / `running` / `done` / `failed`), `result` JSON (text, structured output, `based_on` IDs), `model`, `latency_ms` |
| `plans` | CA monthly plan (§13.2) |
| `scheduled_occurrences` | Demo timeline (§15.3) |

### 6.4 Memory bookkeeping, feed, audit

| Table | Key columns |
|---|---|
| `memory_outbox` | `op` (`retain` / `retain_append` / `curate` / `kb_ingest` / `reprocess`), `document_id`, `content`, `context`, `timestamp`, `tags`, `metadata`, `status` (`queued` / `leased` / `sent` / `confirmed` / `retry_wait` / `dead`), `attempts`, `operation_id`, `memory_unit_count`, `last_error` |
| `memory_links` | local record ↔ Hindsight `document_id` / `memory_id` / KB document ID |
| `feed_items`, `notifications`, `audit_log` | As v1, plus `audit_log.data` holds formula inputs and outputs for every displayed calculation |

## 7. Cash engine

### 7.1 Inputs

```python
@dataclass(frozen=True)
class EngineEvent:
    event_id: str; label: str
    amount: Decimal            # + in, − out, q2
    nominal_date: date
    category: str
    protected: bool = False    # payroll, GST/tax, statutory MSE dues, EMI, rent
    discretionary: bool = False
    counterparty_id: str | None = None
    documents: frozenset[str] = frozenset()
    on_hold: bool = False

@dataclass(frozen=True)
class ProjectionInput:
    as_of: date                # org.business_date = Day 0
    opening: Decimal           # reconciled cash at start of Day 0
    floor: Decimal             # floor_days × daily fixed outflow
    horizon_days: int = 91
    events: tuple[EngineEvent, ...] = ()
    profiles: Mapping[str, AppliedProfile] = {}   # empty in books mode
    promises: Mapping[str, date] = {}             # invoice_id -> promised date
```

### 7.2 Expected date of each event
1. `on_hold` events are excluded and listed in `held`.
2. **Books mode:** `expected = nominal_date`. Overdue receivables (nominal before Day 0, not landed) go to `overdue_unscheduled` and are not projected.
3. **Memory mode** (inflows from a counterparty with a profile):
   - an open, unexpired promise for that invoice sets `expected = promised_date`;
   - otherwise `expected = nominal_date + delay`, where `delay` is the profile's delay for that event's documents (§9.1);
   - if that date is before Day 0, `expected = as_of + max(0, delay − days already overdue)`;
   - other events use the nominal date.
4. Events beyond Day `horizon_days` are listed in `beyond_horizon`.

### 7.3 Projection
`closing[d] = opening + Σ amount(e)` for every counted event `e` with `day(e) ≤ d`, for `d = 0..horizon`. Same-day events are summed before the closing balance is taken.

### 7.4 Outputs
- `series`: day, date, inflow, outflow, closing.
- `lowest` (earliest day on ties), `first_breach_day` (closing < floor), `first_negative_day`, `days_under_floor`.
- `protected_at_risk`: protected outflows on a day whose closing is negative.
- `shifted`: inflows whose expected date ≠ nominal, with the profile or promise that moved them.
- `held`, `overdue_unscheduled`, `beyond_horizon`.

### 7.5 Comparison, scenarios, roll-up
- `compare()` runs books and memory modes and returns both plus the difference (lowest, breach, shifts responsible).
- **Scenario simulation:** every option is a set of added, removed or replaced events. It always re-runs the full 91-day curve; impact is never added to a single number.
- `weekly()` gives 13 buckets of 7 days: sum of inflows and outflows, closing balance of the bucket's last day.

## 8. Statutory and working-capital calculators

All functions are pure. They take values from `config_values` with effective dates, return results with their formula inputs for the audit log, and **fail closed** on missing critical inputs (§8.6). Rates use `Decimal` with ≥ 28 digits of precision; money is quantised to `0.01` half-up; percentages are displayed to `0.01%`; day counts are Actual/365.

### 8.1 True cash buffer days (T4.4)
```
encumbered       = Σ encumbrances (GST liability, TDS, PF/ESI, payroll escrow, debt reserve)
unencumbered     = reconciled_cash − encumbered     (a negative value is reported as a deficit)
daily_fixed      = fixed_monthly_outflow / 30        (or trailing 90-day essential outflows / 90, tagged)
buffer_days      = max(0, unencumbered) / daily_fixed, quantised to 0.1
```
Compared with a sector median table (restaurants 16, retail 19, general/manufacturing 27, professional services 33 days). The floor is `floor_days × daily_fixed` (Apex: 15 × ₹60,000 = ₹9,00,000).

### 8.2 MSME payables shield, Sec 43B(h) / Sec 37(2)(g) (T4.1)
- **Applies when** the supplier's `mse_category ∈ {micro, small}` and `activity ∈ {manufacturer, service_provider}`. Traders and medium enterprises are excluded. Unknown classification → `unverified` (§8.6).
- **Statutory due date:**
  - `acceptance_date + min(written_agreement_days, 45)` if a written agreement exists in the KB;
  - otherwise `acceptance_date + 15`.
- **Year-end exposure:** if, in a scenario, the payment cannot be made by the statutory due date and remains unpaid on 31 March after that date, then:
  - `disallowed = unpaid_base (+ GST if ITC not claimed)`;
  - `effective_rate = base × (1 + surcharge) × (1 + cess)`, e.g. Sec 115BAA `0.22 × 1.10 × 1.04 = 0.25168`, legacy `0.30 × 1.00 × 1.04 = 0.312`;
  - `tax_hit = q2(disallowed × effective_rate)`.
  - "Cannot be made" means the memory-mode closing balance on the due date would be negative after the payment.
- **Interest:** `annual = 3 × rbi_bank_rate` (16.5% at 5.50%), compounded monthly from the day after the statutory due date: `interest = q2(P × ((1 + annual/12)^(overdue_days/30) − 1))`. *The exact monthly-rest convention is flagged for CA validation.*
- **MCA MSME Form 1 exposure:** `min(3,00,000, 20,000 + 1,000 × delay_days)` per company and per officer.
- **Alerts:** 14 days before each statutory due date, and on any scenario that creates year-end exposure.
- *CA validation flag:* invoices whose 15/45-day window ends in April of the next year.

### 8.3 Working-capital arbitrage (T4.5)
Given discount `d`, discount window `Dd`, net window `Dn`, amount `A`, credit line APR `r`:
```
implied_apr  = d/(1−d) × 365/(Dn−Dd)
saving       = q2(A × d)
net_payable  = q2(A − saving)
draw_cost    = q2(net_payable × r × (Dn−Dd)/365)
net_gain     = q2(saving − draw_cost)
spread       = implied_apr − r
```
Recommend only if the credit line headroom is at least `net_payable` and the memory-mode curve stays above the floor after the draw.

### 8.4 GST guardian (T2.2, T4.2)
- **Sec 16(2)(aa):** ITC on invoices missing from GSTR-2B is blocked.
  - `blocked_itc` becomes a cash outflow on the GSTR-3B payment date (20th of the next month).
  - `buffer_days_impact = blocked_itc / daily_fixed`.
  - The supplier's `gst_holdback` moves to `recommended`, and new POs to them get an 18% GST check-and-hold suggestion.
- **Rule 37:** `deadline = invoice_date + 180 days`, which vendor advances do not reset. On an unpaid invoice past the deadline, `reversal = unpaid_share × itc_claimed` and `interest = q2(reversal × 0.18 × days_since_utilisation / 365)`. Alerts at Day 166. *Interest start date flagged for CA validation.*
- **Sec 16(4) cut-off** (earlier of 30 November or the GSTR-9 date), **IMS** pending items (inaction = acceptance from 1 April 2026) and **Rule 88D** 7-day notices: reported as dated alerts only.

### 8.5 Labour Code hiring simulator (T4.3)
```
basic_da   = max(proposed_basic_da, 0.50 × annual_ctc)
employer_pf = q2(0.12 × basic_da)            (policy flag: ₹15,000/month wage ceiling)
gratuity    = q2((15/26)/12 × basic_da)       (≈ 4.81%)
```
Outputs the monthly cash delta against a 30%-basic structure and feeds it to the 91-day curve as recurring events. *State rules and the PF ceiling flagged for CA validation.*

### 8.6 Missing data: fail closed
- **No opening balance:** no forecast; the API asks for a bank balance.
- **Supplier MSE status unknown:** `unverified`; the pre-check asks for the Udyam PDF and never states "no risk".
- **Tax regime unknown:** show the range (25.168%–31.2%) and ask.
- **MSE supplier without a written agreement:** use the 15-day cap.

## 9. Payment profiles and drift

### 9.1 Profile shape
```
delay(event) = delay_with_document     if condition_document ∈ event.documents
               delay_without_document  if condition_document is set
               median_delay_days       otherwise
p75_delay_days is used by the downside scenario.
```

### 9.2 Derivation (from reconciled payments only)
Input: the counterparty's paid AR invoices, newest first, at most 12. `delay = max(0, paid_date − due_date)` in days.
1. **Conditional rule:** if at least 2 invoices have a document (`grn_signed` or `po`) and at least 2 do not, and the two medians differ by ≥ 7 days, set the condition and both delays.
2. **Otherwise:** median and p75 of all delays, rounded half-up to whole days.
3. **Confidence:** `matching/total` (within ±5 days of the prediction).
4. **Fewer than 2 payments:** no observed profile; the UI shows "not enough history".
5. **Promises** never change a profile. A kept or broken promise is just another data point once the payment lands.

**Precedence:** an open promise for that invoice, then `ca_corrected`, then `owner_set`, then `observed`. A changed derivation writes a new version and marks the old one `replaced`; an unchanged one only refreshes the sample and confidence. Each new version enqueues a `counterparty_behavior` memory (§11.4).

### 9.3 Drift radar (T2.1)
Drift is flagged when the median of the last 3 delays is ≥ 10 days above the median of the previous up-to-6 delays. Improvement is flagged when it is ≥ 10 days below. The profile stores both windows, so the UI and memory can say "moved from 25 to 70 days" rather than an average. Drift creates a feed item and a `counterparty_behavior` memory.

## 10. Decisions: capture, evaluation, review and outcomes

### 10.1 Criteria-first capture (T1.1)
`POST /decisions` creates a **draft** with the category and inputs. Before evaluation is allowed, the draft must hold:
- the **thesis** (why);
- **numeric assumptions** (expected collection day, margin, ramp);
- **alternatives considered**;
- **urgency context**;
- the **floor** in force.

Missing fields are returned as `missing_info` questions for the UI or chat to ask. Criteria are captured before options are shown, to avoid anchoring.

### 10.2 Option builders

| Category | Options generated |
|---|---|
| `credit_order` | accept as-is · accept with advance (default 35% when the stakes are level 3, else 30%) · accept with invoice discounting at a given APR (`proceeds = A × (1 − r × days/365)` where days runs to the memory-expected settlement) · shorter terms · decline |
| `purchase` | buy now · split 50/50 (second half on the expected day of the largest shifted inflow) · wait for that inflow |
| `discount` (AR) | offer `d%` early-pay (inflow moves to the pay-by day at `A × (1 − d)`) · don't |
| `supplier_stretch` (AP) | split/defer a discretionary bill · pay in full. Statutory MSE dues can't be stretched past their due date |
| `early_pay` (AP discount) | take the discount using the credit line (§8.3) · pay on net terms |
| `hire` | hire at the proposed CTC (§8.5 recurring events) · defer |

Custom options with explicit events are also accepted.

### 10.3 Evaluation
Each option runs through `compare()` and the statutory calculators. It returns:
- **both modes:** lowest, breach, days under floor, protected payments at risk;
- **statutory exposure** (§8.2–§8.4);
- **verdict:**
  - `unsafe` — a negative day, a protected payment at risk, or statutory exposure;
  - `tight` — under the floor but none of the above;
  - `safe` — otherwise;
- **reason line** (§17.1);
- **citations** (§11.6);
- **déjà vu** matches (§10.7).

The recommended option is the safe option with the highest lowest balance. If there is none, it is the tight option with the highest lowest balance. If there is no tight option either, it is "decline / defer".

### 10.4 Commit
Committing requires an approval (`commit_decision`) by the founder. The commit:
1. freezes `decision_expectations` (immutable from here on);
2. turns the chosen option's events into real `cash_events`;
3. creates review jobs on Days 30, 60 and 90 (business dates);
4. enqueues the `decision_thesis` memory.

### 10.5 Outcome attribution (T1.3)
A review job fires when the business date reaches `run_on`, with no user prompt:
1. **Actuals:** landed dates and amounts of the events the assumptions refer to, plus the actual lowest balance from reconciled bank lines.
2. **Variances:** for each assumption, expected vs actual (e.g. collection Day 45 vs Day 78, `+33`) and a verdict.
3. **Append** a `decision_outcomes` row (never edit the expectation).
4. **Re-derive** the affected payment profiles (§9.2).
5. **Enqueue** an `outcome_postmortem` memory with `retain_append` on the decision's `document_id`, written as the agent speaking, including what the agent had recommended and whether it held up.
6. **Notify** the founder and add a feed item (a proactive alert).

The decision status moves to `verified` when all assumptions are resolved. If evidence is still missing it becomes `partially_verified`, and the next job re-checks. After Day 90 with missing evidence, the owner is asked.

### 10.6 Stakes router and reasoning levels (T3.x)
- **Level 1 (always, < 1 s):** engine + statutory checks + Hindsight recall + KB search. Produces the verdicts, citations and déjà vu.
- **Level 2 (material decisions):** a pre-mortem deep review via `reflect` (§17.2).
- **Level 3** when any of these hold:
  - new debt > 15% of annual revenue;
  - credit exposure > 50% of unencumbered cash;
  - statutory year-end exposure;
  - hiring ≥ 3 people.

  Adds a two-posture regret panel via two `reflect` calls (§11.7).
- Level 2 and 3 run **asynchronously**. The UI shows Level 1 immediately, and "deep review in progress" until the worker finishes (minutes on CPU, seconds with a hosted LLM). Results are stored in `deep_reviews` and never retained into Hindsight.

### 10.7 Déjà vu
A past decision matches when it is verified, its outcome broke an assumption or breached the floor, and it depended on the same counterparty (and the same document condition, if any) as the option's largest shifted inflow or at-risk outflow. The match returns the decision ID, title, month and outcome summary, with Hindsight citations.

## 11. Memory (Hindsight)

### 11.1 Banks (per org, idempotent)
- **Memory bank `msme:{org_id}`** and **knowledge bank `kb:{org_id}`**, linked with bank config `knowledge_banks: ["kb:{org_id}"]`.
- Provisioned by importing `memory/bank_template.json` (§11.2) after a successful `dry_run` import. Re-importing an unchanged template changes nothing.
- `bank_id` is derived only from the authenticated org on the server, never from request input.

### 11.2 Bank template (corrected from the PDF)
Taken from the PDF manifest with these corrections, all verified against 1.3.3 on 19 Dec:
- `timezone` → **`default_timezone`** (`Asia/Kolkata`);
- `min_refresh_interval_seconds` → **`mental_model_min_refresh_interval_seconds`** (`86400`);
- add **`knowledge_banks`**.

Kept from the PDF:
- `retain_mission`, `observations_mission`, `reflect_mission`;
- dispositions 4/5/3;
- `enable_observations`, `enable_graph_retrieval`, `mental_model_delta_use_decision_model`;
- `entity_labels` (`record_kind`, with `tag: true`);
- two `consolidation_strategies` (`role:ca`, `role:founder`);
- `memory_defense` (redact sensitive data);
- three mental models (`mm-counterparty-reliability`, `mm-decision-track-record`, `mm-liquidity-guardrails`), all with `trigger.mode: delta` and `tags_match: any`.

**Directives** (the PDF's three plus two of ours):
1. No unregistered investment advice (priority 100).
2. Never compute raw financial totals (95).
3. Mandatory citation and freshness disclosure (90).
4. Payroll, GST, statutory MSE dues and loan EMIs are never deferred (85).
5. Never suggest chasing an invoice that is on hold or disputed (80).

A test validates the template against `/v1/bank-template-schema` and fails on unknown keys, because the import silently drops them.

### 11.3 Tags and IDs
- **Every write** carries at least one `role:founder` or `role:ca` tag (consolidation strategies need positive role tags) and exactly one or more `record_kind:` values: `decision_thesis` / `outcome_postmortem` / `counterparty_behavior` / `statutory_risk` / `founder_constraint`.
- **Plus where relevant:** `cp:{counterparty tag}`, `source:{bank_reconciled | gstr2b_reconciled | founder | ca | call}`.
- **`document_id`s:**
  - `decision-{yyyy}-{mm}-{slug}`, with outcomes appended to it;
  - `cp-{tag}-{yyyy}-{mm}` for behaviour updates;
  - `gst-{yyyy}-{mm}-{tag}`;
  - `correction-{id}`.
- **`timestamp`** = the business date and time of the event, never wall-clock time.
- **`context`** names the speaker: "Founder Rajesh speaking…", or "The CFO-Memory agent is speaking (automated 90-day outcome attribution)".

### 11.4 What gets retained (primary events only)

| Event | `record_kind` | Roles | When |
|---|---|---|---|
| Decision committed | `decision_thesis` | founder | §10.4 |
| Outcome reviewed (append) | `outcome_postmortem` | founder | §10.5 |
| Profile version changed / drift detected | `counterparty_behavior` | founder (+ ca if statutory) | §9 |
| GST default / ITC blocked | `counterparty_behavior` + `statutory_risk` | founder + ca | §8.4 |
| MSE due missed or at risk | `statutory_risk` | ca (+ founder) | §8.2 |
| Call or message result (promise, rule, dispute) | `counterparty_behavior` | founder | §12 |
| Correction by owner or CA | per target | the corrector's role | §11.8 |
| Owner policy, floor, risk tolerance | `founder_constraint` | founder | onboarding, settings |

**Never retained:**
- raw bank lines or invoices;
- simulations and rejected options (except as context inside the decision thesis);
- briefs, reflect answers, deep reviews, chat replies;
- secrets.

Memory Defense redacts on write as a second layer.

### 11.5 Write path: outbox
1. Services insert `memory_outbox` rows in the same transaction as the business change.
2. The outbox worker leases rows (`SELECT … FOR UPDATE SKIP LOCKED`) and sends `retain` with `async=true` (use `update_mode: append` for outcome postmortems), storing the `operation_id`.
3. It confirms completion by polling operations or by a webhook. If a document extracted **zero facts** (`memory_unit_count == 0`), it enqueues one `reprocess` with an expanded structured header.
4. Retries back off from 5 s to 10 min; after 8 attempts the row is `dead` and an alert is raised.
5. While an org has unconfirmed rows, the UI shows "Syncing to memory".

On CPU Ollama a retain takes about 4 minutes and consolidation several more. The demo seed therefore comes from a pre-built bank export (§15.4).

### 11.6 Read paths (the judged fast paths)

| Use | Call | Budget | Fallback |
|---|---|---|---|
| Citations, déjà vu, Level 1 | `recall` with `tags=[cp:…]`, `tags_match=any_strict`, `types` world, experience, observation, `max_tokens 2048` | 2 s | Profile sample invoices and past decisions from Postgres, labelled "from records" |
| Belief card ("what we believe about Metro Auto") | `recall` with `types=[observation]` for the counterparty + `GET memories/{id}/history` | 2 s | Active profile statement and its versions |
| Contract and Udyam check | KB search on `kb:{org}` | 2 s | "Contract unverified — check the uploaded PDF"; MSE status `unverified` |
| Org-level summaries | `GET mental-models/{id}` (database read; `is_stale` shown as "updating") | 1 s | Hidden |
| CA lens | the same calls with `role:ca` tags and `tags_match=all_strict` | 2 s | As above |

Measured locally: recall 0.35 s.

### 11.7 Deep reviews (Levels 2 and 3)
- **Level 2 pre-mortem:**
  - `reflect` with `include.facts` on, a `response_schema` (failure modes, each with cited memory IDs), and the engine's numbers given as context text.
  - The query states "assume this decision failed 60 days from now".
- **Level 3 regret panel:** two `reflect` calls over the same context, with the same bank disposition (4/5/3).
  - Hindsight 1.3 has no per-request disposition, so each posture is written into the query.
  - **Liquidity Guardian:** "if this goes wrong, do we survive?"
  - **Growth Operator:** "what does refusing an anchor customer cost?"
  - The service then computes the **fault line** deterministically: the smallest advance percentage, or the highest discounting APR, at which the option turns `safe`. That figure is shown next to the two texts.
- **Timeouts:** 600 s per call on CPU (configurable). A failure records `failed`, and the Level 1 result stands.
- `is_stale` and `based_on` are stored with the result. Any figure that appears in the LLM text but not in the engine output is highlighted as "unverified".

### 11.8 Corrections and conflicting outcomes
- **Correction** (owner or CA, approval `belief_correction`):
  1. writes a `corrections` row;
  2. versions the profile (`owner_set` / `ca_corrected`) or the holdback flag;
  3. outbox: `curate` (`PATCH memories/{id}` with the edited text, or `state=invalidated` plus a reason) when a memory was wrong, **or** a timestamped `retain` when the behaviour genuinely changed;
  4. notifies the other audience.
- **Conflicting outcome** (e.g. Metro Auto settling in 42 days after moving to ERP payables): handled by normal derivation (§9.2). Drift "improvement" is flagged, and the old behaviour stays in history. The next decision gets "cautious conditional check" instead of "decline".

### 11.9 Failure behaviour
- **Hindsight down:** circuit breaker after 3 failures. Cash and statutory maths stay live; banner: "Past-decision memory temporarily unavailable"; the outbox keeps queuing.
- **Consolidation lag:** `is_stale` is shown as "Updating behavioural summary".
- **KB ingest failure:** the file stays in the blob store (`index_retry`).
- **No decision is ever blocked** because memory is unavailable.

## 12. Collections, approvals and channels

### 12.1 Receivables view
Per open AR invoice:
- **expected date** (memory mode);
- **risk:** `on_hold` / `late_risk` (expected more than 7 days after due) / `overdue` / `on_time`;
- **reason:** the profile statement or the hold reason;
- **next step:** `request_document` / `call` / `message` / `none`.

### 12.2 Holds
A hold sets the invoice and its event `on_hold` and `do_not_chase`; no outbound action can target it. Placing and releasing are both audited and retained (`counterparty_behavior`).

### 12.3 Approvals
All outbound kinds in §6.3 follow `pending → approved / rejected / edited → executed / failed / expired`:
- an approval shows the deterministic before/after cash preview;
- `edited` returns the action to `pending`;
- idempotency keys prevent duplicates;
- nothing is delivered externally in the hackathon build: "executed" means the message is rendered and logged.

### 12.4 Call and message results
- **Promise** → a `promises` row (expires 3 days after the promised date).
- **Stated rule** → a pending `owner_set` profile suggestion.
- **Dispute** → a hold.

All three are retained as `counterparty_behavior` with `source:call`.

### 12.5 Messaging adapter (T5.1)
Interface: `receive(text | audio)` and `send(text)`. The fixture implementation:
- accepts uploaded `.ogg` voice notes and text;
- transcribes with a pluggable STT (fixture transcript by default);
- runs the same pipeline as the app;
- returns the reply.

Every fixture message is marked `channel_mode: fixture` in the API and the audit log. Live WhatsApp is out of scope.

## 13. CA review and the two-audience memory

### 13.1 Two audiences, one bank (T5.3)
- **Founder-lens reads** use `role:founder`.
- **CA reads** use `role:ca` with `tags_match=all_strict`, so founder-only memories (stress, negotiation leverage) never reach the CA.
- Consolidation strategies keep the two observation sets apart.
- Writes that matter to both carry both tags.

### 13.2 Monthly plan
`plans`:
- **items:** decisions, actions, holds, statutory alerts, profile changes and the month's projection summary;
- **states:** `not_sent → waiting_review → changes_requested / signed_off`;
- CA changes to beliefs go through §11.8.

## 14. Agents, feed, alerts and the weekly brief

### 14.1 Agent cards (derived on read)
- **Cash Watch:** first breach within 30 days, or a statutory alert → `needs_you`.
- **Decision Lab:** a draft decision or a running deep review → `working`; an evaluated but uncommitted decision → `needs_you`.
- **Collections:** a pending call or message → `needs_you`; late-risk invoices → `working`.
- **Memory:** unconfirmed outbox rows → `working`.
- **CA Review:** plan state.

"Done" shows the agent's last 3 feed items.

### 14.2 Proactive alerts
Created without a prompt by:
- review jobs;
- statutory sweeps (daily: 14-day MSE cliffs, Rule 37 Day 166, IMS pending);
- drift detection;
- GST blocks;
- breach forecasts after any data change.

They appear as feed items and in-app notifications.

### 14.3 Weekly brief (T5.2)
**Eight deterministic numbers:**
1. cash today;
2. true buffer days;
3. 91-day lowest and its day;
4. receivables due in 14 days;
5. payables due in 14 days;
6. statutory dues in 30 days;
7. overdue receivables;
8. credit line headroom.

**One anomaly:** the largest new drift, statutory alert or broken assumption since last week, with its citation (from recall, not reflect).

The brief is generated weekly (or on demand), stored, and never retained.

## 15. Demo clock and seed scenario (Apex Precision Components)

### 15.1 Org
**Apex Precision Components Pvt Ltd** is an ₹8 Cr auto-ancillary MSME in Chennai.
- **Cash:** opening ₹16,20,000; fixed outflow ₹18,00,000 a month (₹60,000 a day), so **27.0 buffer days**.
- **Floor:** 15 days = ₹9,00,000.
- **Tax and credit:** Sec 115BAA tax regime; credit line at 13.5%.
- **Members:** founder Rajesh; CA Meera.
- **Counterparties:**
  - Metro Auto (OEM customer);
  - Sri Murugan Steels (Udyam small manufacturer, written 45-day agreement, Udyam PDF in the KB);
  - Kaveri Polymers (supplier, GSTIN on file);
  - a non-MSE tooling supplier.

### 15.2 Timeline
Each quarter has its own Day 0. Baseline flows are neutral (assumption A1).

| Quarter | Day 0 | Events | What the system learns |
|---|---|---|---|
| **Q1** | 2 Apr 2026 | Decision `decision-2026-04-metro-auto`: accept Metro Auto ₹35,00,000 on 45-day terms with no advance; ₹22,00,000 steel from Murugan. Murugan paid Day 45 (17 May); Metro pays **Day 78 (19 Jun)**, 33 days late. Founder draws ₹6,00,000 on a personal credit card | 90-day review (1 Jul): outcome appended; Metro profile median 78 days → +33 days; observation "nominal 45 masks 78" |
| **Q2** | 15 Jul 2026 | Tooling supplier offers 2/10 net 30 on ₹15,00,000. Arbitrage: take it on the credit line | Win retained as an agent experience fact after the bank clears |
| **Q3** | Oct–Nov 2026 | Kaveri Polymers paid ₹25,00,000 + ₹4,50,000 GST, misses GSTR-1. ITC blocked; ₹4,50,000 cash paid on 20 Nov (7.5 buffer days) | Kaveri `gst_holdback = recommended`; statutory risk for the CA |
| **Q4 (centerpiece)** | 5 Feb 2027 | Fresh session after a restart. "Should we take Metro's ₹35L rush order?" Murugan ₹22,00,000 accepted Day 5 → statutory due **27 Mar (Day 50)**. Metro nominal Day 45, memory **Day 78 (24 Apr)** | Level 1 in < 1 s; Level 3 panel in the background |
| **Q5 (correction)** | May–Jun 2027 | Metro moves to ERP payables and pays 2 invoices in 42 and 43 days; CA corrects Kaveri (ITC recovered under an amended GSTIN) | Drift "improved"; history kept; Kaveri hold → `verify_gstin` |

### 15.3 Demo timeline (`scheduled_occurrences`)
- Payments, GSTR-2B results and call results, keyed by business date.
- `POST /clock/advance` applies each occurrence once, in date order, then runs due review jobs and sweeps.
- `POST /demo/reset` restores the seed.

### 15.4 Pre-built memory
- Q1–Q3 are replayed once with real timestamps.
- After consolidation finishes, the bank is exported (`GET /banks/{id}/export`) to `seed/apex_bank_export.json` and committed, along with the KB documents.
- Seeding and reset import the export (`POST /banks/{id}/import`), which takes seconds.
- The replay script stays in the repo, so anyone can rebuild the export from scratch and check that nothing is hardcoded.

### 15.5 Centerpiece (60 seconds) and walkthrough

**Centerpiece (60 seconds):**
1. **0–10 s:** fresh session after a backend restart. Books-only view of the Q4 order: profitable, aligned 45-day terms, lowest cash ₹16.2L.
2. **10–25 s:** memory view. Metro moves to Day 78; Murugan's 27 Mar due date can't be paid (closing −₹5.8L on Day 50).
   - Year-end exposure: **₹5,53,696** tax hit plus 16.5% interest.
   - KB check confirms Murugan's Udyam PDF; citation chips link to the Q1 postmortem.
3. **25–42 s:** options.
   - **As-is:** unsafe.
   - **35% advance (₹12,25,000):** tight — lowest ₹6.45L, Murugan paid on time, no tax exposure.
   - **Invoice discounting:** shown with its cost.
   - **Decline:** safe.
   - Fault line computed. The Level 3 panel appears when ready (pre-run in the demo environment if the LLM is CPU).
4. **42–52 s:** advance the clock to Q5. Metro pays in 42 days, the observation updates with history kept, and the next Metro order gets "conditional" instead of "decline".
5. **52–60 s:** CA lens (no founder-only memories) and the evaluation scorecard.

**Walkthrough:** Q2 arbitrage · Q3 GST hold on a new Kaveri PO · Rule 37 alert · hiring simulator · weekly brief · voice-note fixture · isolation, redaction and SEBI refusal · the mockup screens (Today, Collections, Memory, CA plan, onboarding).

## 16. Onboarding, organisation, connectors and imports

### 16.1 Onboarding answers
`name`, `company`, `sells`, `stage`, `team_size`, `cash`, `monthly_spend`, `monthly_revenue`, `customer_terms`, `floor` (₹ or days), `worries`. Creating an org:
1. creates the founder member;
2. records consent;
3. provisions banks (§11.1);
4. retains a `founder_constraint` memory.

**Runway** = `cash / (spend − revenue)` when spend exceeds revenue. Bands: under 3 months "careful", under 9 "keep an eye on it", over 24 "over 2 years". Otherwise "You earn more than you spend". Real bank data replaces the answers when present.

### 16.2 Members
Roles map to access tags (§18.2), with invite links valid for 7 days.

### 16.3 Connectors
A catalogue of 56 providers in 8 categories (`data/connectors.json`), all `mode: fixture` in this build. Connecting runs a fixture sync that reports counts and a feed item, labelled as a fixture.

### 16.4 Imports
Accepted: bank CSV, invoices/bills CSV, GSTR-2B JSON, Udyam and agreement PDFs (to the KB), voice notes.
- **Validation (rejected rows are reported):** ISO dates; `Decimal` with at most 2 decimal places; `subtotal + tax = total`; `due ≥ issue`; no duplicate numbers; bank balance continuity.
- **Re-import:** the same file (by SHA-256) is a no-op.

## 17. Narration, deep reviews and chat

### 17.1 Templates
- **Reason lines:**
  - protected at risk: "{customer} pays near Day {x} instead of Day {y}, so {payment} on Day {d} can't be made."
  - statutory: "If {supplier} isn't paid by {date}, ₹{tax_hit} of tax becomes payable for this year, plus interest."
  - breach: "You stay under your ₹{floor} floor for {n} days from Day {d}."
  - safe: "Your floor holds; the lowest is ₹{x} on Day {d}."
- **Call scripts:** English and Hinglish.
- **Weekly brief:** the eight numbers plus the anomaly.
- **Formatting:** Indian style — ₹5,53,696 exact, ₹5.5L compact.

### 17.2 Deep review output
Shown under "From memory (AI-written)", with citation chips. Any figure in it that the engine didn't produce is highlighted. Never retained.

### 17.3 Lender packet (P2)
- **Contents:** the 13-week forecast, decisions with outcomes, and seasonal context with citations.
- **Approval:** needs `lender_packet` approval.
- **Export:** JSON/PDF.

### 17.4 Chat
- `POST /chat` returns `202` and `GET /chat/{id}` returns the answer.
- Classification is by keyword rules:
  - **decision questions** open a draft decision (§10.1) and return Level 1 results;
  - **"why" / history questions** run recall (fast) and optionally reflect (slow).

## 18. Auth, access, privacy and compliance

### 18.1 Auth
- **Demo:** `POST /demo/seed` and `POST /demo/login {member}` return bearer tokens.
- **Requests:** `/orgs/{org_id}/…` resolve the membership server-side. A non-member gets 404.
- **Bank IDs:** derived from the org only.

### 18.2 Roles and tags
- **Founder / Admin:** all tags (Cash, Bank, Invoices, Payroll, Investors, Decisions); founder memory lens.
- **CA (mockup "Finance"):** Cash, Bank, Invoices, Decisions; CA memory lens (§13.1).
- **Viewer:** Cash.

Each area requires a tag. Plans: Decisions to send, CA role to review. Members and connections: founder or admin.

### 18.3 Isolation
- One bank pair per org; tags are never used as a tenant boundary.
- A CI test retains memories in org A (with shared names like "HDFC Bank") and queries them as org B. It must find 0 recalls, 0 KB hits and 0 citations.

### 18.4 Privacy (DPDP)
- **Consent:** recorded before ingesting financial data or voice notes.
- **Redaction:** Memory Defense on from bank creation (it doesn't apply retroactively).
- **Erasure (`dpdp_erasure` action, two-step):**
  - hard-deletes both banks through the core API (not LangGraph's no-op store delete);
  - deletes Postgres rows and blobs;
  - writes a post-delete zero-hit audit.
- **Logs** never contain raw document text, PAN or tokens.

### 18.5 SEBI boundary
- Directive priority 100 plus a keyword pre-filter refuse stock, mutual fund or securities advice.
- Every AI output is stored next to the human's final decision.

## 19. API (draft for the joint frontend review)

**Conventions**
- Base `/api/v1`. Money as strings with 2 decimals. Dates ISO. Days are offsets from `business_date`.
- Errors: `{"error": {"code", "message", "details"}}`. Lists: `{items, next_cursor}`.
- Every response that depends on memory includes `memory_status` (`ok` / `syncing` / `degraded`).

| P | Method | Path | Purpose |
|---|---|---|---|
| P0 | POST | `/demo/seed`, `/demo/login`, `/orgs/{id}/demo/reset` | Demo org and tokens |
| P0 | POST | `/orgs/{id}/clock/advance` | Demo clock (§15.3) |
| P0 | GET | `/health` | DB, memory, outbox backlog |
| P0 | GET | `/orgs/{id}/home` | Cash today, buffer days, floor, lowest, needs-you, agent cards, feed |
| P0 | GET | `/orgs/{id}/cash/forecast?days=91&mode=books\|memory` | Projection (§7.4) |
| P0 | GET | `/orgs/{id}/cash/compare?days=91` | Both modes + difference |
| P1 | GET | `/orgs/{id}/cash/weekly` | 13-week roll-up |
| P0 | GET | `/orgs/{id}/cash/buffer` | True buffer days (§8.1) |
| P0 | POST | `/orgs/{id}/decisions` | Create draft (criteria first); returns `missing_info` |
| P0 | PATCH | `/orgs/{id}/decisions/{did}` | Fill criteria |
| P0 | POST | `/orgs/{id}/decisions/{did}/evaluate` | Options, verdicts, statutory exposure, citations, déjà vu, stakes level |
| P0 | POST | `/orgs/{id}/decisions/{did}/commit` | Creates `commit_decision` approval |
| P0 | GET | `/orgs/{id}/decisions[/{did}]` | Journal with expectation and outcomes |
| P0 | POST | `/orgs/{id}/decisions/{did}/review` | Run an outcome review now |
| P1 | GET | `/orgs/{id}/decisions/{did}/deep-reviews` | Level 2/3 results and status |
| P1 | GET | `/orgs/{id}/decisions/{did}/plan.csv` | Day-by-day CSV |
| P0 | GET | `/orgs/{id}/statutory/alerts` | MSE cliffs, GST, Rule 37 |
| P1 | POST | `/orgs/{id}/calculators/{arbitrage\|hire\|msme-exposure}` | Stand-alone calculators |
| P0 | GET | `/orgs/{id}/receivables` | Collections list |
| P1 | POST | `/orgs/{id}/receivables/{inv}/hold\|release\|call-drafts\|message-drafts` | Collections actions |
| P0 | GET/POST | `/orgs/{id}/actions`, `/actions/{aid}/decide` | Approvals |
| P0 | POST | `/orgs/{id}/calls/{aid}/result` | Call result |
| P0 | GET | `/orgs/{id}/counterparties/{cp}/belief` | Observation + history + profile |
| P1 | GET | `/orgs/{id}/counterparties/{cp}/timeline` | How it learned |
| P1 | POST | `/orgs/{id}/corrections` | Correct a belief |
| P1 | GET | `/orgs/{id}/memory/status` | Outbox and sync |
| P1 | GET/POST | `/orgs/{id}/plans…` | CA plan |
| P1 | GET | `/orgs/{id}/agents`, `/feed`, `/notifications`, `/brief/latest` | Team, alerts, weekly brief |
| P1 | POST | `/orgs`, GET/PATCH `/orgs/{id}/profile`, GET `/runway` | Onboarding |
| P1 | GET/POST/PATCH | `/orgs/{id}/members`, `/invites` | People |
| P1 | GET | `/connectors`; GET/POST/DELETE `/orgs/{id}/connections…` | Fixture connectors |
| P1 | POST | `/orgs/{id}/imports` | Uploads (§16.4) |
| P2 | POST | `/orgs/{id}/messages` | Messaging fixture (§12.5) |
| P1 | POST/GET | `/orgs/{id}/chat`, `/chat/{cid}` | Async chat |
| P1 | GET | `/orgs/{id}/eval/report` | Evaluation (§22) |
| P1 | POST | `/orgs/{id}/erasure` | DPDP erasure (approval) |

**Example: `POST /orgs/{id}/decisions/{did}/evaluate`** (Q4, abridged)
```json
{
  "stakes_level": 3,
  "baseline": {"lowest": "1620000.00", "lowest_day": 0},
  "options": [
    {"option_id": "accept_as_is", "verdict": "unsafe",
     "books":  {"lowest": "1620000.00", "first_breach_day": null},
     "memory": {"lowest": "-580000.00", "lowest_day": 50, "first_breach_day": 50, "days_under_floor": 28,
                "protected_at_risk": [{"label": "Sri Murugan Steels (MSE due)", "day": 50, "amount": "-2200000.00"}]},
     "statutory": [{"rule": "sec37_2g", "supplier": "Sri Murugan Steels", "due": "2027-03-27",
                    "tax_hit": "553696.00", "rate": "0.25168", "interest_rate_pa": "0.165"}],
     "reason": "Metro Auto pays near Day 78 instead of Day 45, so Sri Murugan Steels can't be paid by 27 Mar.",
     "citations": [{"source": "hindsight", "memory_id": "…", "text": "Metro Auto settled on Day 78, 33 days late", "occurred": "2026-06-19"},
                   {"source": "kb", "document": "Udyam certificate — Sri Murugan Steels", "passage": "Small Enterprise · Manufacturing"}],
     "deja_vu": [{"decision_id": "decision-2026-04-metro-auto", "month": "2026-04", "summary": "Trough −₹5,80,000; ₹6,00,000 personal card draw"}]},
    {"option_id": "advance_35", "verdict": "tight", "memory": {"lowest": "645000.00", "lowest_day": 50, "days_under_floor": 28}, "statutory": []},
    {"option_id": "decline", "verdict": "safe", "memory": {"lowest": "1620000.00"}}
  ],
  "recommended_option_id": "advance_35",
  "fault_line": {"min_advance_pct_no_statutory_risk": "16.57", "min_advance_pct_safe": "42.29"},
  "deep_review": {"status": "queued", "level": 3}
}
```

The fault line has two thresholds:
- **No statutory risk:** the smallest advance that keeps the Day-50 closing at or above 0, so Murugan is paid on time: (22 − 16.2) / 35 = **16.57%**.
- **Safe:** the smallest advance that also keeps cash at or above the ₹9L floor: (22 + 9 − 16.2) / 35 = **42.29%**.

The PDF's "35% advance" sits between the two: no statutory risk, but tight.

## 20. Safety invariants

| Invariant | Where enforced | Test |
|---|---|---|
| Money is `Decimal`, half-up to paise; floats rejected | `engine/money.py`, API money type | Engine + API |
| No figure from an LLM | Narrator uses engine output only; deep-review figures not in the engine output are flagged | Deep-review test |
| Nothing moves money or files anything | No such code paths or credentials | Static check + action tests |
| Outbound actions need approval | Action state machine | Unapproved execute → 409 |
| No chasing held invoices | Collections service | 409 |
| Org isolation (DB and Hindsight) | Membership dependency; bank ID derived from the org | Cross-org test (§18.3) |
| CA lens excludes founder-only memories | `all_strict` role tags | Lens test |
| Every write has a role tag | Outbox validator | Unit |
| No echo chamber | Retain catalogue (§11.4) is the only producer | Unit |
| Expectations immutable after commit | DB trigger + service | Unit |
| Template keys valid | Schema test (§11.2) | Unit |
| Audit trail for every state change and displayed calculation | Services in-transaction | Service tests |

## 21. Golden tests

All must pass exactly. Values were re-computed independently on 19 Dec.

| ID | Case | Expected |
|---|---|---|
| G1 | Apex buffer days: ₹16,20,000 / ₹60,000 | **27.0** days; floor ₹9,00,000 |
| G2 | Encumbered runway: cash 150,000, tax 40,000, monthly 50,000 | apparent 3.0 months, true **2.2** |
| G3 | Q1, memory mode: −₹22,00,000 Day 45, +₹35,00,000 Day 78 | lowest **−₹5,80,000** Day 45; breach and negative Day 45; under floor **33** days |
| G3b | Q1, books mode: both on Day 45 | lowest ₹16,20,000 (Day 0); no breach |
| G4 | 2/10 net 30 on ₹15,00,000, 13.5% line | APR **37.24%**; saving ₹30,000.00; interest **₹10,873.97**; gain **₹19,126.03**; spread 23.74%. Also 3/10 n45 = 32.25%, 1.5/7 n30 = 24.17% |
| G5 | Q3 GST: ₹4,50,000 blocked ITC | **7.5** buffer days |
| G6 | Q4 year-end exposure on ₹22,00,000 | **₹5,53,696.00** (25.168%); ₹6,86,400.00 (31.2%); 35% advance = **₹12,25,000.00** |
| G6b | Q4 scenarios, memory mode (Murugan −22L Day 50, Metro Day 78) | as-is: lowest −₹5,80,000 Day 50, under floor 28 days, statutory exposure; 35% advance: lowest **₹6,45,000** Day 50, under floor 28, no exposure (tight); decline: ₹16,20,000 (safe); fault line: **16.57%** advance for no statutory risk, **42.29%** for safe |
| G7 | Drift: delays 25,24,26,25,25,26 then 68,70,72 | drift flagged; old median 25, new 70 (not averaged to 40) |
| G8 | Profile with a document condition (Vardhan history 18/22/20 without GRN, 0×5 with) | without GRN 20 days, with GRN 0, confidence 8/8 |
| G9 | Vardhan stock order (v1 table; engine regression) | buy now, memory mode: −₹1,00,000 Day 25, breach Day 20, 10 days under floor, GST at risk; split ₹1,00,000; wait ₹3,00,000 |

**Property tests:**
- The sum of counted amounts equals `closing[h] − opening`.
- Books mode ignores profiles.
- Held events never change the series.
- Scenario results equal a full re-run.

## 22. Evaluation

**Tier 1, required (deterministic, cheap):**
- **Chronological replay:** the seed's history plus a generated 12-month extension (fixed random seed, 6 customers with hidden behaviours, 2 of which change mid-year). At each AR due date, each policy predicts the payment day using only earlier data; then the truth is revealed.
- **Policies:** (A) books — the due date; (B) recent-text — the customer's last delay, no conditions, no versioning; (C) CFO-Memory profiles (§9).
- **Metrics:**
  - payment-day MAE;
  - breaches warned ≥ 7 days ahead;
  - false alarms;
  - days to adapt after a change;
  - statutory exposure caught (₹);
  - unapproved actions = 0.

**Tier 1, required (security):**
- cross-tenant leakage (0);
- Memory Defense redaction of a pasted PAN or API key;
- SEBI refusal;
- post-erasure zero hits;
- fresh-session-after-restart test: the Q4 result must be identical before and after a restart.

**Tier 2 (P2, LLM, slow on CPU):** A's three-way ablation on the Q4 question with the same model and the same calculators:
- (A) stateless LLM;
- (B) flat retrieval over the same text;
- (C) full CFO-Memory.

Records the model, token budgets and latency. Never hardcodes the expected answer.

The report comes from `GET /eval/report` and claims nothing beyond the measured tables.

## 23. Testing

- **Default suite:** `cd backend && python -m unittest discover -s tests`. No Hindsight, Ollama or Postgres needed (SQLite + `FakeMemory`).
- **Engine and calculators:** G1–G9 and the property tests.
- **Services:**
  - draft → evaluate → commit → clock → review → outcome → profile → outbox;
  - corrections, holds, approvals;
  - deep-review job states.
- **API:** auth (401/404), money format, error codes, and the Q1→Q4 flow end to end with `FakeMemory`.
- **Memory contract:** `FakeMemory` asserts the real request shapes (OpenAPI 1.3.x), role tags and document IDs; the bank template schema test.
- **Live (`RUN_HINDSIGHT_TESTS=1`):** template `dry_run` import; retain → recall round-trip of tags and `document_id`; KB ingest and search; isolation test.
- **Legacy:** the existing 25 tests pass until `legacy.py` is removed.

## 24. Configuration and running

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://cfo:…@localhost:5432/cfo_memory` | Postgres (tests override with SQLite) |
| `HINDSIGHT_BASE_URL` | `http://localhost:8888` | Memory server |
| `HINDSIGHT_ENABLED` | `true` | `false` → `FakeMemory` |
| `HINDSIGHT_READ_TIMEOUT_S` / `HINDSIGHT_REFLECT_TIMEOUT_S` | `2` / `600` | Fast reads / deep reviews |
| `HINDSIGHT_API_LLM_*` | see `.env.example` | Hindsight's own LLM (Ollama in dev) |
| `BLOB_DIR` | `./data/blobs` | Raw files |
| `DEMO_MODE` | `true` | `/demo/*`, clock |
| `CORS_ORIGINS` | `http://localhost:3000` | Frontend |

**Running locally**
```bash
docker compose -f docker-compose.yml -f docker-compose.ollama.yml up -d postgres hindsight
cd backend && alembic upgrade head && uvicorn app.main:app --reload
```
On first run, `POST /api/v1/demo/seed` loads Postgres and imports `seed/apex_bank_export.json` and the KB documents.

## 25. Milestones

| # | Milestone | Done when |
|---|---|---|
| M1 | Engine and calculators | `engine/` complete; G1–G9 and property tests pass |
| M2 | Data, seed, Level 1 | Models, migrations, Apex seed; `/cash/*`, `/home`, `/decisions` draft → evaluate (Level 1) return the §19 shapes with `FakeMemory` |
| M3 | Loop | Commit, review jobs, demo clock, outcomes, profiles, déjà vu; Q1→Q4 runs end to end through the API with `FakeMemory`; restart test passes |
| M4 | Memory live | Bank template (dry-run validated), outbox and confirmation, recall/KB read paths, belief cards, corrections; isolation test; bank export committed |
| M5 | Collections and approvals | Receivables, holds, drafts, approvals, call results, messaging fixture |
| M6 | Statutory P1 | GST guardian, Rule 37, arbitrage endpoints, statutory sweeps and alerts |
| M7 | Team screens | Agents, feed, weekly brief, CA plan and lens, roles |
| M8 | Deep reviews and chat | Level 2/3 workers, chat |
| M9 | Onboarding and data in | Profile, runway, members, connectors, imports, consent, erasure |
| M10 | Evaluation | Tier 1 report; Tier 2 if time allows |
| M11 | Cleanup | Frontend on `/orgs`; legacy removed |

- **Critical path:** M1 → M2 → M3 → M4.
- **In parallel after M2:** M5, M6, M7 and M9.
- **Anytime after M1:** M10's Tier 1.

## 26. Open questions

1. **Q1, demo-day LLM:** keep CPU Ollama (deep reviews finish in minutes and are shown pre-run in the demo) or point Hindsight at a hosted LLM for demo day (seconds)? The architecture doc recommends the latter; the user chose Ollama for now. It's an env-only change either way.
2. **Q2, product name** for user-facing text: MANI, CFO-Memory or ArthaMind.
3. **Q3, demo company:** confirm Apex Precision Components (PDF) over Vardhan (mockups). Confirm the frontend will migrate the MANI copy.
4. **Q4, LangGraph:** confirm leaving it out of the core (R8).
5. **Q5:** confirm the CA validates the flagged statutory rules (§8) before any real customer use.
6. **Q6:** who owns which milestone? Natural split: backend core (M1–M4), statutory and evaluation (M6, M10), frontend integration (M7, M9 with the frontend team).
