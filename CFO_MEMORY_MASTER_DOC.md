# CFO-Memory — Master Product, Architecture & Feature Document

> **Snapshot:** December 17, 2026  
> **Category:** Memory-powered 13-week cash-flow, working-capital & collections copilot for small businesses / Indian MSMEs (`2–15` person teams without a full-time CFO).  
> **Core Thesis:** Competitors predict numbers or automate bookkeeping; **CFO-Memory** closes the **experiential decision-memory loop** using Vectorize **Hindsight** (`retain`, `recall`, `reflect`), deterministic `Decimal` cash modeling, human-approved action playbooks, and Indian-language **VoIP / Voice AI** workflows.

---

## 1. Competitive Landscape & Differentiation

| Platform | Category | Core Features & What They Do Well | Where They Fall Short for Small MSMEs |
| --- | --- | --- | --- |
| **Clockwork** (`clockwork.ai`) | AI FP&A & Cash Forecasting | Connects to books/spreadsheets, builds a **52-week weekly cash flow forecast**, flags lowest cash week early, models hiring/pricing/expansion scenarios, includes AI analyst ("Mira") with drift alerts. | Purely quantitative FP&A—models numbers, does not execute collections or remember qualitative owner decisions/outcomes. |
| **Agicap** (`agicap.com`) | SME Cash Flow & Liquidity | Multi-bank connectivity, **13-week rolling cash planning**, scenario comparisons, scheduled payment visibility, top-down/bottom-up liquidity tracking. | Heavy European mid-market/scale-up tool; rule/forecast-centric rather than an interactive decision-memory agent. |
| **Kolleno / Chaser** | AI Accounts Receivable & Collections | Multi-channel automated invoice follow-ups (email/SMS/portals), **AI-powered payment-to-invoice matching**, dispute tracking, behavioral payment-date prediction, customer payment portals. | Narrowly focused on AR collections; does not weigh vendor payables, stock purchases, or holistic owner trade-offs. |
| **Truewind / Digits** | AI Bookkeeping & Month-End Close | **Truewind** turns statements/source docs into reconciliations and GL entries using deterministic logic ("AI reads and explains, logic does the accounting") with human sign-off. **Digits** offers AI-native ledger Q&A. | Focused on historical accounting accuracy and close speed, not forward-looking working-capital survival. |
| **Centime / Vic.ai** | Working Capital & AP Automation | **Centime** unifies AP, AR, cash forecasting, and credit/liquidity. **Vic.ai** automates invoice ingestion, duplicate/fraud detection, and approval routing. | Built for mid-market/enterprise ERPs (NetSuite, SAP); far too heavy for an MSME owner without a finance team. |

### Our Core Differentiation: Experiential Decision-Memory Loop
Almost every incumbent either **predicts numbers** (Clockwork, Agicap) or **automates back-office accounting/AR** (Truewind, Kolleno). None act as an **experiential decision-memory loop**:
1. Record *why* the owner took a specific cash-flow intervention (e.g., offering a `1.5%` early-pay discount, splitting a vendor bill, or pausing stock reorder).
2. Verify what actually happened to cash and customer behavior 14–30 days later.
3. Feed verified outcomes back into Hindsight so future recommendations, payment-date adjustments, and shortfall warnings adapt over time.

---

## 2. Core Product Features (MVP + High-Impact Borrowed Capabilities)

### 2.1 First Workflow (Strict MVP Scope)
**13-Week Cash Shortfall Prevention & Action Planning** for owner-operators or admin/finance managers with no full-time CFO.  
*Explicitly out of scope for MVP:* generic CFO suite, full ERP, tax filing, payroll execution, investment advice, lending origination, bookkeeping replacement, or autonomous bank transfers.

### 2.2 Signature Features
1. **13-Week Rolling Cash Trough Detector *(adapted from Agicap / Clockwork)***
   - Deterministic weekly projection (`opening_cash + expected_inflows - expected_outflows`) across **base**, **downside**, and **upside** scenarios.
   - Highlights the exact **first shortfall week** and **lowest cash week**, clearly separating **fixed obligations** (payroll, rent, GST/statutory taxes, EMIs) from **flexible/discretionary outflows**.
2. **Behavioral Payment-Date Adjustment *(adapted from Kolleno + Hindsight)***
   - Overrides nominal invoice due dates (e.g., Net-30) with each customer's actual **historical median payment delay** learned in Hindsight (e.g., *"ABC Traders averages +18 days late and always settles on the 15th"*).
3. **Dispute & Exception Queue *(adapted from Truewind / Kolleno)***
   - Separates **unpaid because disputed / missing PO / quality hold** from **unpaid because late**, holding disputed invoices out of near-term base cash inflows so the owner never burns relationship goodwill chasing a blocked bill.
4. **Pre-Approved Action Playbooks with Human Sign-Off *(adapted from Truewind)***
   - Every external action—VoIP collection call, WhatsApp/email payment link, or supplier extension request—enters an approval queue with a deterministic **"Before vs. After 13-Week Cash Impact"** preview.
5. **Early-Payment Discount & Supplier Stretch Simulator**
   - Lets the owner compare concrete working-capital levers side-by-side (e.g., *"Offer 1.5% discount to top 3 debtors vs. split discretionary supplier bill into two tranches"*) and records whether the chosen lever actually prevented the trough.

---

## 3. VoIP (Voice AI) & MSME Action Channels

Adding **VoIP / Voice AI** makes the product uniquely practical for Indian MSMEs when wired directly to **verified cash-flow events** rather than built as a generic call center:

- **Why Voice + WhatsApp Fit MSMEs:** Small business owners and their buyers/suppliers rarely run operations from formal dashboards or email threads—collections and supplier terms happen over phone calls and WhatsApp.
- **Recommended Indian Telephony Stack:** **Ringg.ai**, **Acefone**, or **Sarvam AI** + **Vapi** behind a provider-neutral `VoiceProvider` adapter (with deterministic mock mode for local demos).

### Three High-Value VoIP Workflows
1. **Outbound Payment-Reminder & Promise-to-Pay (P2P) Calls**
   - When the 13-week forecast flags an upcoming cash trough, CFO-Memory drafts a prioritized overdue call list (excluding disputed invoices).
   - After explicit owner approval, the voice agent calls the customer in Hindi/English/regional language, confirms invoice receipt, and captures a structured **Promise-to-Pay (P2P) date** or dispute reason directly into PostgreSQL + Hindsight.
2. **Inbound Owner "Morning Cash Brief" & Voice Approvals**
   - Busy shop/factory owners receive or dial into a 60-second voice summary: *"Cash dips below ₹2L in Week 4 because ABC Traders is 18 days late; press 1 or say 'approve' to send reminders and defer the non-urgent stock order."*
3. **Dispute & Term-Change Capture**
   - If a buyer says on a call, *"We only pay on the 15th of next month due to our billing cycle,"* Hindsight retains that customer-specific rule so future 13-week forecasts stop assuming Net-30 collection.

### End-to-End Hackathon VoIP Demo Flow
`Owner approves overdue collection call` → `Voice agent captures new P2P date / billing rule` → `Deterministic 13-week forecast updates live` → `Hindsight retains customer payment behavior & verifies outcome`

---

## 4. Technical Stack & Separation of Responsibilities

See [ARCHITECTURE_AND_EXECUTION_PLAN.md](./ARCHITECTURE_AND_EXECUTION_PLAN.md) for the revised **2-Ring Decoupled Architecture**, dependency diet, frozen REST API contract, and parallel **3-Track Multi-Agent Delegation Plan** (`Track A` Storage & Hindsight + `Track B` Playbooks, VoIP & Replay Evals + `Track C` Interactive Next.js Copilot Dashboard).

| Layer | Choice | Role |
| --- | --- | --- |
| **Backend & MCP Host** | Python + FastAPI | Typed API, tenant isolation, audit logs, multi-client MCP host |
| **Agent Orchestration** | **LangGraph** (only) | Stateful workflow, PostgreSQL checkpoints, pause/resume for human approval |
| **Experiential Memory** | **Hindsight** (`retain`, `recall`, `reflect`) | Long-term business memory isolated per tenant (`cfo-memory-{tenant_id}`) |
| **Financial Truth** | **PostgreSQL** | Transactions, invoices, AR/AP, forecasts, P2P dates, approvals, audit logs |
| **Tabular Processing** | **Polars** | CSV/XLSX normalization & validation |
| **Document Ingestion** | **Docling** (+ **PaddleOCR** fallback) | PDF/XLSX extraction with provenance; OCR only on scanned/image PDFs |
| **Forecasting** | Deterministic Python (`Decimal`) first | Explicit arithmetic + base/downside/upside bands; `StatsForecast` optional later |
| **Observability** | **Langfuse** | Trace agent runs, tool calls, prompts, cost, latency, evals |
| **Frontend** | Next.js / React | Import flow, 13-week chart, dispute queue, evidence trail, approvals |
| **Deployment** | Docker Compose | Reproducible local stack (`postgres`, `hindsight`, `backend`, `frontend`) |

### Strict Responsibility Boundaries
- **PostgreSQL** is the financial source of truth; **Hindsight** is experiential memory, never the ledger.
- **Deterministic Python (`decimal.Decimal`)** performs all arithmetic, aging, forecasts, and discount/stretch math. The LLM never invents or computes financial numbers.
- **Human Approval Gate** is mandatory before any external call, message, reminder, or accounting entry.

---

## 5. MCP Integration Layer

The **FastAPI backend acts as the MCP host** using maintained LangChain MCP support (`langchain.mcp` / `langchain[mcp]`, not the archived standalone `langchain-mcp-adapters`), managing isolated per-tenant client sessions:

- **P0 Connectors:** Zoho Books (`zoho-books-mcp`), Google Workspace (Gmail/Drive/Sheets), Slack (`mcp.slack.com/mcp`) — **read-only by default**.
- **P1 Connectors:** Razorpay (`razorpay/razorpay-mcp-server`, read-only payment/settlement lookup only — never payout/capture), **TallyPrime FastMCP adapter** (custom read-only wrapper over Tally XML-over-HTTP / ODBC), **VoIP Provider** (approval-gated outbound P2P calls + transcript ingestion).
- **P2 / Deferred:** GitHub (`github/github-mcp-server`, read-only allowlisted), Xero Remote MCP; defer LinkedIn unless formally approved.
- **Security Controls:** Encrypted per-tenant OAuth tokens (never in prompts/Hindsight/logs), explicit per-node tool allowlists, pagination, idempotency keys, audit logging, and untrusted-content sanitization against indirect prompt injection.

---

## 6. Finance, Safety & Evaluation Invariants

- **Currency Math:** `decimal.Decimal` quantized to 2 decimals (`ROUND_HALF_UP`); explicit currency codes; never mix currencies without dated FX rates.
- **Validation:** Verify `subtotal + tax == total`, valid dates, duplicate invoice/tx detection, opening-to-closing balance continuity, and raw file SHA-256 provenance.
- **Replay Evaluation (No Future Leakage):** 6–12 months synthetic Indian MSME data + `>= 20` sequential events comparing **Baseline A (Stateless LLM)** vs. **Baseline B (RAG)** vs. **Candidate (LangGraph + Deterministic Tools + Hindsight)** on arithmetic exactness (`100%`), forecast `MAE`/`WAPE`, warning lead time, driver recall, stale-fact correction, evidence %, and unapproved external actions (`0`).
