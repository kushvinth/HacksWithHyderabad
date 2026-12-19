# Backend Plan (branch `backend-core`)

> **Superseded for building by [`DESIGN_SPEC.md`](./DESIGN_SPEC.md).** This file keeps the analysis behind it: screens, problems in the current code, Hindsight findings and measurements.

Draft for team review. Built from four sources: the backend code on `main` (`a6d27d0`), the four planning docs (`CFO_AGENT_PROMPT.md`, `CFO_MEMORY_MASTER_DOC.md`, `ARTHAMIND_PRODUCT_AND_ENGINEERING_PLAN.md`, `ARCHITECTURE_AND_EXECUTION_PLAN.md`), the MANI phone demo on `landing-lab` (`mockups/index.html`, `app-screens.html`), and the ten design directions in `mockups/01–10`.

The product loop everything serves: **decide → track the outcome → remember → warn next time.** Cash maths is deterministic `Decimal`. The LLM only explains and cites; it never produces a number. Nothing moves money; every outbound action waits for the owner's approval.

---

## 1. Where the backend is today

| Area | State | Keep / change |
|---|---|---|
| `finance/engine.py` — 13-week weekly forecast, base/downside/upside, AR aging, dispute split, invoice validation | Works, tested | **Rework** into a daily engine (see §4). Keep `q2`, validation, record types |
| `workflows/playbooks.py` — memory-adjusted forecast, 3 survival playbooks, VoIP promise-to-pay flow | Works on seed data | Keep the ideas. Replace the impact maths (see §3) |
| `memory/hindsight_client.py` — in-memory client with `fact_key` superseding; HTTP client | In-memory works. **The HTTP client does not match the real Hindsight API** (see §5) | **Rewrite** on the official `hindsight-client` SDK (see §5) |
| `storage/` — `InMemoryTenantStore`, seed "Kaveri Precision" | Works; lost on restart | Replace with SQLAlchemy (SQLite default, Postgres by env). Reseed as Vardhan |
| `db/models.py` — 6 SQLAlchemy tables | Defined, never used | Rewrite to the data model in §5 |
| `agent/tools.py` — "11 narrow tools" | Not called by anything | Fold into the service layer; delete the duplicate |
| `mcp/host.py` — allowlists, blocked write tools, untrusted-text tagging | Pure Python, mocks only | Keep as the safety layer for connectors |
| `workflows/eval_replay.py` | Runs | **Rework** (see §3) |
| `main.py` — 9 endpoints, no auth | Works | Keep the current 5 frozen-contract endpoints working until the frontend moves |

## 2. What the screens need (MANI demo → backend)

| Screen | Backend capability |
|---|---|
| Welcome · "Use sample books" | Seed a demo org |
| Sign-in (Google / Apple / email / phone code) | Auth. Demo: one-tap demo login; real sign-in later |
| Onboarding — 11 questions | Org profile (name, company, sells, stage, team size, cash, monthly spend, monthly revenue, payment terms, cash floor, worries) and a runway calculation |
| Connect your tools (56 providers, 8 categories) | Connector catalogue, per-org connection status (connecting / synced / disconnected), sync counts. Demo: mock sync. Real: CSV import |
| Your organisation | Members, invite link and email invite, roles (Owner / Admin / Finance / Viewer / Custom) with access tags (Cash, Bank, Invoices, Payroll, Investors, Decisions) |
| Home — 5 agent cards, "Needs you", cash tile | Agent state (status, doing now, next, done), pending-actions queue, 30-day lowest-cash summary |
| Today — "Books only" vs "With memory", 30-day chart, team feed | Daily forecast in both modes with lowest point, day, days under floor, and a reason line; activity feed |
| Decision chat — buy now / split / wait, memory citations, CSV export | Option evaluation, memory citations (`memory · customer:Apex Retail:payment_rule`), LLM chat grounded on books and memory, CSV of the plan |
| Decision journal — chosen, why, expected, check on | Decision entity with a scheduled outcome check, plus a learning timeline per customer |
| Collections — expected date, risk, hold, Hindi/English call draft, approve | Receivables with memory-predicted dates, hold / do-not-chase flag, call drafts gated by approval, promise-to-pay capture |
| Memory — beliefs, replaced belief kept in history, "Correct a belief" | Belief entity with versions; correction by owner or CA, audited |
| CA Review — monthly plan: Not sent → Waiting → Signed off | Monthly plan entity, send, review with edits, sign-off |
| Inbox / alerts | Notifications ("Cash dips to ₹0.0L on Day 20 if you buy now") |
| Earlier directions (01–10) | Repeat-mistake warning ("Financial Déjà Vu"), what-if levers (early-pay discount with fee, partial payment, split supplier pay), morning audio brief in English/Hinglish |

## 3. Problems in the current code to fix while rebuilding

1. **Action impact is added, not simulated.** `simulate_discount_vs_stretch` and `simulate_cash_action` add the full amount to the lowest balance, ignoring when the money lands. A payment arriving after the low point changes nothing, but the code says it does. Fix: every option re-runs the forecast with modified events.
2. **Overdue receivables all land on day one.** `expected_date = max(as_of, due + delay)` books every overdue invoice into week 1, which makes forecasts look safer than they are.
3. **Memory is parsed from strings.** The forecast reads delays by splitting `fact_key` text and reading `metadata["delay_days"]` strings. A customer has one delay number and no history, and a promise is stored as if it were observed behaviour.
4. **The evaluation proves its own assumption.** "Stateless" always predicts zero delay, so it can never catch a late payment. "100% arithmetic exactness" compares a sum with itself. The retrieval-only baseline (B) required by the docs is missing.
5. **Hard-coded IDs** (`act_voip_101`, the `msme_demo` tenant), **no authentication**: anyone who knows a tenant ID can read it.
6. **Two parallel tool layers** (`agent/tools.py` and `workflows/`), with the first unused.

## 4. Key design decisions (proposed)

1. **Daily engine, horizon 30–90 days.** The mockups, the ArthaMind plan and its worked example are all by day ("−₹1.0L on Day 25"). The 13-week view becomes a weekly roll-up of the same daily series. One engine, one set of tests.
2. **Numbers come from our database; understanding comes from Hindsight.** The forecast needs exact, structured payment rules (Apex: Day 10 with a signed GRN, otherwise Day 30). Those are **calculated** from the customer's real payment history, plus promises and owner/CA corrections, and stored with versions in our `payment_rules` table. Hindsight is the memory: every decision, its reasoning, its outcome, call results and corrections are retained there, and Hindsight's own observations, mental models and reflect power the Memory screen, the citations, and "have we been here before?". Details in §5.
3. **Options are generic.** "Buy now / split / wait", "accept this order", "offer a 1.5% early-pay discount" and "split a supplier bill" are all the same thing: a set of extra or moved cash events, re-run through the engine. That makes the ₹35L late-payer order and the ₹4L stock order the same feature.
4. **One demo company: Vardhan Precision Components.** It matches the mockups and the ArthaMind plan. Its numbers become the golden test:
   - Opening ₹6.5L, floor ₹1.5L. Metro Mart +₹2.5L on Day 5, Apex +₹4.0L due Day 10 (memory says Day 30), payroll −₹3.0L on Day 15, cloud GPU −₹2.0L on Day 20, GST −₹1.0L on Day 25. Proposed stock order −₹4.0L on Day 8.
   - Expected lowest cash: buy now with Apex on time ₹3.0L; buy now with Apex on Day 30 −₹1.0L (under the floor from Day 20); split 2 + 2 (Day 8 / Day 30) +₹1.0L; wait ₹3.0L.
5. **Persistence.** SQLAlchemy over SQLite by default, so the demo survives restarts with no setup; Postgres via `DATABASE_URL`, which the existing compose file already provides.
6. **The LLM is a narrator.** It turns engine output and cited memories into plain English or Hinglish, and parses free-text questions into an option to evaluate. It never computes a figure. Provider to be agreed (`.env.example` lists OpenAI, Anthropic and Groq).
7. **A demo clock.** `POST /clock/advance` moves business time forward, lands scripted payments, runs due outcome checks and updates beliefs. This is how the loop is shown live: the decision is made, time passes, Apex pays late, a belief changes, and the next recommendation is different.

## 5. Hindsight: what it gives us and how we use it

Source: `references/p0-core/hindsight` (submodule at `cf9bf63`, API and Python client version 1.3.2, MIT licence). Fetch it with `git submodule update --init --depth 1 references/p0-core/hindsight`.

**What Hindsight is.** A memory server. Memories live in isolated **banks** (one per org). It has three operations:
- **retain** — send text with a timestamp, tags, metadata and a document ID. An LLM extracts facts, entities and time.
- **recall** — semantic, keyword, graph and time search run in parallel, then reranked.
- **reflect** — an LLM answers a question from memory and can return the evidence it used (`include.facts`).

On top of that it builds:
- **Observations** — consolidated beliefs with a proof count. They are *refined, not overwritten*, and keep a history (`GET .../memories/{id}/history`).
- **Mental models** — a standing question ("How and when does Apex Retail pay, and why?") whose answer Hindsight rewrites as the bank learns, with history.
- **Directives** — rules injected into reflect ("Payroll and GST are never deferred").
- **Curation** — `PATCH .../memories/{id}` edits or invalidates a memory with a reason. Hindsight keeps the old version.
- **Memory Defense** — an opt-in scan for secrets and personal data on every retain.

It needs its own LLM (provider set by `HINDSIGHT_API_LLM_PROVIDER`: OpenAI, Anthropic, Groq, Gemini, Ollama and others). It ships a web UI on port 9999, which is useful in the demo to show the memory live.

**Our current client does not match the real API.** It has only ever run against our in-memory fake.
- `reflect` calls `/memories/reflect`. The real path is `/v1/default/banks/{bank_id}/reflect`, so it would return 404.
- `recall` sends `limit` and `include_superseded`. Neither field exists, so both are silently ignored.
- Our `fact_key` / `superseded` mechanism does not exist in Hindsight. Against a real server, "replace the old belief" silently does nothing.
- Results come back as `results[].text` with `proof_count`, `tags` and `occurred_start`, not our `content` / `source_record_ids` shape.
- `docker-compose.yml` uses `ghcr.io/vectorize-io/hindsight:latest`. The docs now use `images.hindsight.ai/hindsight:latest`, and the compose file passes no LLM provider.

**How we use it.**

| Need | Hindsight feature |
|---|---|
| One memory per business | One bank per org, `cfo-memory-{org_id}`, with a `reflect_mission` set in the bank config |
| Store decisions, outcomes, call results, corrections | `retain` with `timestamp` = business date, `document_id` = our record ID, and tags such as `counterparty:apex-retail`, `kind:decision`, `decision:D-0042` |
| Memory screen: "What it believes about Apex" | A **mental model** per key counterparty. Its history drives the "replaced, kept in history" line |
| "Correct a belief" (owner or CA) | `PATCH .../memories/{id}` with a reason, plus our own audit entry |
| Owner policies (protect payroll and GST) | **Directives** |
| Citations in Decision chat, déjà vu warnings | `reflect` with `include.facts`. We show the returned memory IDs as citation chips |
| Secrets never stored | Memory Defense on the bank (replaces our regex) |
| Fair replay evaluation | A fresh bank per replay run, retaining events in date order with their real timestamps |

**Rule: Hindsight never supplies a number to the forecast.** Its answers are LLM text. Payment rules used in the cash maths are calculated in our database from the actual invoice and payment history, and stored with versions. When an outcome changes a rule, we update the rule *and* retain the episode, so the mental model catches up. The seed sets both up consistently.

**Measured locally (19 Dec, self-hosted, Ollama `qwen3 8B` on CPU, no GPU, about 4 tokens/s).** Run with `docker compose -f docker-compose.yml -f docker-compose.ollama.yml up -d hindsight`.

| Operation | Uses the LLM? | Time |
|---|---|---|
| retain, one short memory | yes (≈3.1k input tokens) | **259 s** (fails at the default 120 s timeout) |
| background consolidation, 2 memories | yes | 510 s |
| recall | no | **0.35 s**, and it returned both Apex facts correctly |
| reflect | yes, several calls | **timed out at 300 s**, queued behind consolidation |

So on a laptop CPU, Hindsight with Ollama works but is far too slow for anything the user waits on. Either way, the app should:
- read with **recall** and **mental models**, which are fast database reads;
- **retain asynchronously** (`async=true`), so the UI never waits;
- load the demo memories well ahead of time;
- keep reflect out of request paths unless the LLM is fast.

**Practicalities.**
- `retain` runs LLM extraction and takes seconds per item. Use `async=true` for bulk, and seed the demo bank once ahead of time (bank export/import templates exist for this).
- Use the official `hindsight-client` Python SDK instead of our hand-written HTTP client.
- Keep an in-memory fake that follows the *real* API shape, so tests run with no server.
- Hindsight's own test suite has a stub LLM provider; worth reusing for an integration test.
- Ready-made integrations exist for LangGraph (`hindsight-langgraph`) and for Vapi voice calls (`hindsight-vapi`: recalls memory at call start, retains the transcript at the end). Both fit our plans.

## 6. Data model

- **Org** — name, profile answers (§2), currency, cash floor, as-of date.
- **User, Member, Invite** — role, access tags, invite token.
- **Counterparty** — name, kind (customer / supplier / statutory), flags (do-not-chase).
- **CashEvent** — dated inflow or outflow: source (bank, invoice, bill, payroll, recurring, decision option), amount, nominal date, priority (protected: payroll, GST, loan EMI; or flexible), status (expected / landed / on hold).
- **Invoice / Bill** — number, counterparty, amount, subtotal, tax, issue and due dates, paid amount, dispute or hold reason, documents (e.g. GRN received yes/no).
- **PaymentRule** (the numbers the forecast uses) — counterparty, structured value (e.g. `{"with_grn_day": 10, "without_grn_day": 30}`), how it was derived (calculated from N invoices / promised on a call / set by owner / corrected by CA), evidence record IDs, status (active / replaced), replaces → rule ID, timestamps. The wording, history and citations shown to the user come from Hindsight (§5).
- **MemoryLink** — our record ID ↔ Hindsight memory or mental-model ID, so citations can open the decision, invoice or call behind them.
- **Decision** — question, options (each with its cash events and computed result), chosen option, why, expected outcome (lowest cash, day, key assumption), check-on date, status (open / verified / disputed), actual outcome, variance.
- **Action** — kind (call, reminder, discount offer, send to CA), payload, status (pending / approved / rejected / edited / done), approver, idempotency key.
- **CallDraft / CallResult** — language, script, schedule, promised date or payment rule captured.
- **Plan** (CA review) — month, items, status (not sent / waiting / signed off), CA changes.
- **AgentState, FeedItem, Notification.**
- **Connection, ImportFile** — provider, status, last sync, record counts; file hash and row provenance.
- **AuditLog** — actor, action, summary, time.

## 7. API (v1)

Everything sits under `/api/v1/orgs/{org_id}` unless noted. Money is returned as strings. **P0** = needed for the demo loop, **P1** = shown in the mockups, **P2** = later.

**Setup and onboarding**
- P0 `POST /api/v1/demo/seed` → creates the Vardhan demo org, returns `org_id`
- P1 `POST /api/v1/orgs` (onboarding answers) · `GET/PATCH /profile` · `GET /runway`
- P1 `GET /members` · `POST /invites` · `PATCH /members/{id}` (role, tags)
- P2 real sign-in (Google, Apple, email/phone code); P0 uses a demo token

**Data in**
- P1 `GET /api/v1/connectors` (catalogue) · `GET /connections` · `POST/DELETE /connections/{provider}` (mock sync)
- P1 `POST /imports` — CSV upload for bank lines, invoices and bills, with validation (totals, dates, duplicates, opening balance) and provenance

**Cash**
- P0 `GET /cash/forecast?days=30&mode=books|memory` → daily series, lowest amount and day, days under floor, protected payments at risk, reason line, events used
- P0 `GET /cash/compare?days=30` → both modes side by side, plus the memory facts that caused the difference
- P0 `GET /home` → cash today, floor, 30-day low, "Needs you" list, agent cards, latest feed items

**Decisions**
- P0 `POST /decisions/evaluate` — input: a decision type (purchase, accept order, hire, discount, supplier split…) and the options or parameters. Output per option: lowest cash, breach day, days under floor, which protected payments fail, memory citations, and any matching past mistake ("déjà vu")
- P0 `POST /decisions` (save the chosen option, why, expected outcome, check-on date) · `GET /decisions` · `GET /decisions/{id}`
- P0 `POST /decisions/{id}/outcome` — record what actually happened; computes the variance against the expectation and creates or replaces beliefs
- P1 `GET /decisions/{id}/plan.csv`

**Collections**
- P0 `GET /receivables` → expected date from memory, risk label, hold flag, reason
- P1 `POST /receivables/{invoice_id}/hold`
- P1 `POST /receivables/{invoice_id}/call-drafts` (`language`: hi / en) → script, as an Action pending approval
- P0 `POST /calls/{id}/result` → promised date or payment rule; updates the forecast and records a *promised* belief (replaces today's `voip/simulate-p2p`)

**Memory**
- P0 `GET /beliefs?counterparty=` → the Hindsight mental model for that counterparty (statement and history) next to the payment rule the forecast uses
- P1 `PATCH /beliefs/{id}` → owner or CA correction: curates the Hindsight memory, versions the payment rule, writes an audit entry
- P1 `GET /counterparties/{id}/timeline` → "How it learned about Apex", from Hindsight recall filtered by the counterparty tag
- P1 `POST /memory/reflect` → Hindsight reflect with cited memories

**Approvals, CA, agents**
- P0 `GET /actions` · `POST /actions/{id}/decide` (approve / reject / edit)
- P1 `GET /plans` · `POST /plans` (build the month's plan) · `POST /plans/{id}/send` · `POST /plans/{id}/review` (changes, sign-off)
- P1 `GET /agents` · `GET /feed` · `GET /notifications`

**Chat and demo**
- P1 `POST /chat` → grounded answer with citations; may return an option set for the Decision Lab
- P0 `POST /clock/advance` (`days`) → lands scripted events, runs due outcome checks, updates beliefs and the feed
- P1 `GET /eval/replay` → three-way comparison (stateless / retrieval-only / with memory) with fair, time-masked data
- P2 `GET /brief/audio` (morning brief, English/Hinglish), real voice calls

## 8. Build order

1. **Engine and data** — daily engine, generic options, golden tests from the Vardhan numbers; SQLAlchemy models; Vardhan seed. Keep the five current endpoints working on top.
2. **Memory loop** — get a real Hindsight running on day one (cloud or the compose file), replace our client with the official SDK plus an API-shaped fake for tests, create the bank, mental models and directives, version payment rules, then the decision journal, outcome check and demo clock. *Milestone: the full loop runs through the API against a real Hindsight.*
3. **Decision Lab and collections** — `/decisions/evaluate` with citations and déjà vu, receivables with memory dates, call drafts, approvals, promise capture.
4. **Home and team** — `/home`, agents, feed, notifications, CA plan.
5. **Chat** — LLM narration and question parsing, CSV export.
6. **Onboarding and data in** — org profile, runway, members and invites, connector catalogue (mock), CSV import.
7. **Evaluation** — the three-way replay done fairly.

Steps 1 and 2 are the critical path. Steps 4–6 can run in parallel once the step-1 models are merged.

## 9. Decisions the team needs to make

1. **Hero story:** the mockups' ₹4L stock order with Apex's missing GRN, or the ₹35L order from a late payer? The backend handles both; the seed and the demo script need one.
2. **Horizon:** 30-day daily view as the default (mockups), with 13 weeks as a roll-up?
3. **LLM provider** for chat and narration.
4. **Hindsight:** ~~cloud or self-hosted~~ **Self-hosted (leaning, 19 Dec).** `docker-compose.yml` now runs `images.hindsight.ai/hindsight` with its API on :8888, the web UI on :9999, and a volume so memories survive restarts. **Still open: which LLM Hindsight uses.** Set it in `.env` (`HINDSIGHT_API_LLM_PROVIDER`, `HINDSIGHT_API_LLM_API_KEY`). A hosted provider is recommended: every retain runs several LLM calls, and a local model on a laptop without a GPU will be slow. Ollama works through `HINDSIGHT_API_LLM_BASE_URL=http://host.docker.internal:11434/v1`.
5. **Sign-in for demo day:** demo token only, or real Google sign-in?
6. **Name:** MANI (latest mockups), CFO-Memory (code) or ArthaMind (plans). Affects API titles, seed text and the Hindsight bank prefix (`cfo-memory-…`).
