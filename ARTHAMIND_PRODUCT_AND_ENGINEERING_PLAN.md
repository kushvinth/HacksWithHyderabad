# ArthaMind — Product & Engineering Plan (HackWithHyderabad 4.0)

> **Working Name:** ArthaMind (*"The CFO that learns with your business"*) — companion specification to `CFO-Memory` in [`cfo-memory/`](./cfo-memory).  
> **Snapshot:** 17 December 2026 • Market sources refreshed for this document.  
> **Scope:** Decision support for owner-managed Indian B2B MSMEs (accountant/CA as reviewer). Does **not** execute payments, provide regulated investment/tax advice, or submit filings.

---

## Product Thesis & Central Differentiator

| Product Thesis | Hackathon Focus |
| --- | --- |
| An affordable AI CFO that learns the context, reasoning, and verified consequences of business decisions. | Prevent avoidable cash shortages and repeated working-capital mistakes in owner-managed B2B businesses. |
| Target user: business owner; accountant as reviewer. | One persona, one workflow, one measurable value proposition. |
| Financial ledger = source of truth. Hindsight = experiential intelligence. | Show measurable improvement over **stateless** and **retrieval-only** baselines. |

**The Central Differentiator:**  
Accounting software records what happened. Forecasting tools estimate what could happen. **ArthaMind** remembers *why* decisions were made, checks what actually happened afterwards, and uses those verified experiences to improve the next decision.

---

## 01. Executive Summary & MVP Acceptance Standard

**ArthaMind** is a memory-first working-capital co-pilot. It imports financial records, detects upcoming liquidity risks, evaluates alternative business actions, and keeps a structured Decision Journal. After an action, it reconciles the actual outcome and retains the experience in **Hindsight**.

### Product Promise
- **Early warning:** Detect a potential reserve breach before payroll or supplier commitments become due.
- **Better choices:** Compare purchases, collections, and payment scheduling using deterministic `Decimal` scenario calculations.
- **Learning:** Retain verified outcomes, failed interventions, and owner/accountant corrections.
- **Trust:** Cite financial evidence, display uncertainty, and keep humans in control.

### MVP Acceptance Standard
A judge can import a fictional business dataset, compare a purchase decision with **memory disabled vs. enabled**, inspect the retrieved experience, approve a simulated action, advance business time, verify the outcome, and then see a **changed recommendation in a new session**. All displayed calculations reconcile with the dataset.

> **Design rule:** If a feature does not improve this closed-loop workflow, defer it until after the core demo works.

---

## 02. Market Research & Current Pain

| Evidence | Finding & Interpretation |
| --- | --- |
| **₹8.1 lakh crore** [1] | Estimated MSME funds tied up in delayed payments (March 2026 parliamentary committee). Establishes scale of pain, not addressable recovery. |
| **10.27 crore** [2] | Udyam & Udyam Assist registrations in Nov 2026 (reported 16 Dec 2026, up from 9.16 crore in Aug [3]). |
| **31.1% / 35.4% / 48.58%** [1] | MSME share of GDP, manufacturing output, and exports respectively. |
| **94% / 64% / 58%** [4] | Indian respondents reporting late payments, at least one default, and expecting conditions to worsen (Coface APAC Survey, Mar–Apr 2026, n=511). |
| **98% / 88%** [4] | Relationships influence tolerance of late payment, and relationship concerns can outweigh financial signals. |
| **42% / 80%** [5] | Indian small firms (<20 employees) citing rising costs as #1 challenge and seeking external finance (n=513). |
| **51%** [6] | US employer firms reporting uneven cash flow (2025 Federal Reserve report; separate geography). |
| **₹19,999/month** [7] | Example starting virtual CFO service fee excl. GST with limited advisory hours. |

---

## 03. Problem Statement, Personas & Scope

- **Primary Persona:** Owner of B2B MSME (small manufacturers, distributors, wholesalers with 5–50 employees, recurring credit sales, and organized books — starting with fictional digital twin **Vardhan Precision Components**).
- **Reviewer Persona:** Accountant / Chartered Accountant (CA) validating figures, correcting assumptions, and reviewing policies.
- **In Scope (Hackathon):** CSV imports, single business, 30-to-90 day cash forecast (`13-week` in `cfo-memory`), receivables intelligence, inventory purchase Decision Lab (`now / split / defer`), Hindsight memory loop, outcome verification, copilot dashboard, and fair baseline benchmark.
- **Deferred / Not Supported:** Full ERP/accounting replacement, GST/tax filing, fundraising, investment advice, autonomous bank transfers, or lending origination.

---

## 04. Competitive Landscape & Positioning

| Solution | Advertised Capabilities | ArthaMind Wedge |
| --- | --- | --- |
| **Numbro** [8] | Tally-based AI CFO, daily cash & dues briefings, WhatsApp, calculated metrics. | Verified decision-to-outcome loop, failed-advice memory, and context revision. |
| **AskMyCFO** [9] | Financial diagnostics, forward planning, recommended actions. | Longitudinal experience, case-linked lessons, replayable decisions. |
| **Clockwork** [10] | 52-week cash forecasting, financial models, scenarios, learned tx patterns. | MSME relationship context and historical decision rationale beyond numeric patterns. |
| **CredFlow** [11] | Receivable tracking, behavioral collection prioritization, reminders. | Cross-decision trade-offs across receivables, inventory procurement, and liquidity. |
| **Agicap / Kolleno / Truewind / Centime** | Enterprise/mid-market liquidity, AR chasing, GL close, or ERP AP automation. | Experiential owner memory + India MSME affordability + human approval gates. |
| **Zoho Books** [12] | Accounting reports and cash flow forecasts. | Complements the ledger with experiential memory and verified outcomes. |
| **Human Virtual CFO** [7] | Professional judgement, reporting, planning. | Continuous software decision support (not a replacement for regulated human advice). |

---

## 05–06. Feature Catalogue (P0 Core, P1 Enhancements & 8 UVPs)

### Core Modules (`P0` Essential Workflow)
- **F01 · Onboarding:** CSV imports (`transactions`, `invoices`, `bills`, `commitments`), schema mapping, duplicate detection, opening balance reconciliation.
- **F02 · Cash-Flow Engine:** Deterministic rolling balance + customer-adjusted receivables + reserve breach detection + explanation (`30-day` / `13-week`).
- **F03 · Receivables Intelligence:** Aging, observed settlement delays, partial payments, dispute queue separation, and past effective collection tactics.
- **F04 · Decision Lab:** Compare `buy now` vs `split` vs `defer` (plus `early-pay discount` vs `supplier stretch`) showing minimum cash, first breach date, and assumptions.
- **F05 · Decision Journal:** Stable decision IDs capturing recommendation, alternatives, owner choice, rationale, prediction, and rejected options.
- **F06 · Outcome Loop:** Advance simulated time / import new transactions, match actual results to predictions, distinguish `unresolved` / `verified` / `disputed` outcomes.
- **F07 · Memory Explorer:** Surface real Hindsight recall results, memory IDs, mental models, timestamps, and superseded beliefs.
- **F08 · Evaluation:** Fair comparison of **Baseline A (Stateless)** vs. **Baseline B (Retrieval-Only)** vs. **Candidate C (Hindsight)** via reproducible chronological replay.

### Key P1/P2 Enhancements & UVPs
- **Financial Déjà Vu:** Warn when a proposed inventory/spend decision mirrors an earlier costly liquidity mistake.
- **Belief Revision (`CONSOLIDATE`):** Detect changed customer payment behavior while preserving historical evidence (`fact_key` superseding).
- **VoIP / Local-Language Action Playbooks (P2):** Approval-gated Hindi/English/Tamil/Telugu collection & morning cash brief workflows.
- **8 UVPs:** Decision intelligence · Financial Déjà Vu · Learning from rejected advice · Counterfactual reasoning · Belief revision · Evidence-backed recommendations · Owner–accountant collaboration · Business-specific institutional memory.

---

## 07–09. Hindsight Memory, Learning Loop & Worked Financial Example

### Hindsight Operations & Boundaries
- **One authorized bank per tenant** (`cfo-memory-{tenant_id}`).
- **Operations:** `RETAIN` (sanitized, idempotent, attributed with source/decision IDs) -> `RECALL` -> `REFLECT` -> `CONSOLIDATE` (mental models for business profile, owner constraints, customer patterns, liquidity vulnerabilities, supplier dependencies).
- **Two Stores:** PostgreSQL holds exact balances, invoices, commitments, and audit records; Hindsight holds experiential lessons. A remembered balance never overrides the ledger.

### Worked Decision Lab Example (`Section 09`, INR Lakhs)
- **Inputs:** Opening cash `₹6.5L` · Day 5 receipt `₹2.5L` · Day 10 contractual receipt `₹4.0L` (Hindsight recalls buyer settles Day 30 pending delivery acknowledgement) · Day 15 payroll `₹3.0L` · Day 20 supplier bill `₹2.0L` · Day 25 obligation `₹1.0L` · Minimum reserve `₹1.5L` · Proposed Day 8 purchase `₹4.0L`.
- **Counterfactual Comparison:**
  - `Buy 4.0L now` (on-time Day 10 assumption): min balance **`₹3.0L`** -> looks safe.
  - `Buy 4.0L now` (Hindsight Day 30 receipt): min balance **`-₹1.0L`** -> reserve breach Day 20, negative Day 25.
  - `Split 2.0L Day 8 + 2.0L Day 30`: min balance **`+₹1.0L`** -> cash stays positive; minor reserve dip Day 25.
  - `Defer until Day 30 receipt clears`: min balance **`+₹3.0L`** -> reserve maintained.

---

## 10–17. Synthetic Digital Twin, Evaluation & Architecture Integration

- **Digital Twin:** *Vardhan Precision Components* (`₹2.4 crore` annual sales, `18` employees, `12` buyers, `8` suppliers, `12` months synthetic data, `20–30` historical decisions, partial payments, disputes, changed buyer process).
- **Modular Execution Delegation:** See [`ARCHITECTURE_AND_EXECUTION_PLAN.md`](./ARCHITECTURE_AND_EXECUTION_PLAN.md) for the decoupled multi-agent implementation tracks (`Track A` Storage & Hindsight, `Track B` Playbooks/VoIP/API & Replay Evals, `Track C` Interactive Copilot Dashboard, `Track D` Next Milestone: Decision Lab `now/split/defer` + Retrieval-Only Baseline B + Daily Cash Engine).
- **Organizer Mandates:** Hindsight required (Cloud promo `MEMHACK1218` or OSS) + Band AI Desktop (`https://www.band.ai`) + clean GitHub repo, demo video, live demo, Hindsight writeup, and individual content deliverables (article, social post, video).
- **Research Register:** Citations `[1]`–`[16]` (PIB Mar/Aug/Dec 2026, Coface Oct 2026, CPA Australia, US Fed 2025, Frequent Research, Numbro, AskMyCFO, Clockwork, CredFlow, Zoho Books, Hindsight docs, HackWithHyderabad 4.0 PS).
