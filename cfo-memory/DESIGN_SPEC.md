# CFO-Memory Backend — Design Spec

**Status:** Draft v1 for team review · **Branch:** `backend-core` · **Date:** 19 Dec 2026

This spec is the build reference for the backend. [`BACKEND_PLAN.md`](./BACKEND_PLAN.md) has the analysis behind it: what the screens need, problems in the current code, and Hindsight measurements. Where the two disagree, this spec wins.

**Contents**
1. Product loop and principles
2. Scope
3. Decisions taken and assumptions
4. Architecture
5. Code layout
6. Data model
7. Cash engine
8. Payment rules
9. Decisions, journal and outcomes
10. Memory (Hindsight)
11. Collections and approvals
12. CA review
13. Agents, feed and notifications
14. Demo clock
15. Onboarding, organisation and connectors
16. Narration and chat
17. Auth and access
18. API reference
19. Safety invariants
20. Seed data (Vardhan Precision)
21. Evaluation
22. Testing
23. Configuration and running
24. Milestones
25. Open questions

---

## 1. Product loop and principles

The product helps a small Indian business owner avoid repeating cash mistakes. Everything serves one loop:

```
decide ──► track the outcome ──► remember (why + what happened) ──► warn next time
```

**Principles**
1. **Numbers are deterministic.** All money maths is Python `Decimal` in the cash engine. No LLM ever produces, edits or rounds a figure shown to the user.
2. **Memory explains, rules calculate.** Hindsight stores the story: decisions, reasons, outcomes, corrections. Payment rules the engine uses are calculated from payment history and stored with versions in our database (§8).
3. **Nothing moves money.** No payments, transfers, payouts or accounting writes. Every outbound action (call, reminder, message to the CA) waits for explicit approval.
4. **Every warning has evidence.** Each figure traces to records (invoice, bank line, rule), and each memory claim to a Hindsight memory or our own evidence.
5. **Fast paths never wait on an LLM.** The LLM runs on a laptop CPU (§3). Every screen loads from the database and Hindsight recall only; LLM work happens in the background.

## 2. Scope

**In scope (hackathon build)**
- One business per org; INR only; 30-day daily view (up to 90 days); weekly roll-up.
- Demo org "Vardhan Precision Components" seeded with history from Sep to Dec 2026.
- Decision Lab for: purchase, accept order, early-pay discount, supplier split.
- Decision journal with outcome checks; payment rules learned from history.
- Collections: expected dates, holds, call drafts, promise capture.
- Memory screen, corrections, CA monthly plan, agent cards, feed.
- Onboarding answers, runway, members and roles, mock connectors, CSV import.
- Demo clock to show the loop live.
- Fair replay evaluation.

**Out of scope**
- Real bank, Tally or Zoho connections (mock and CSV only).
- Real phone calls (scripted call results).
- Push notifications, morning audio brief, WhatsApp bot.
- Multi-currency, GST filing, payroll runs, lending, investment or tax advice.
- Production-grade sign-in (demo token only; §17).

## 3. Decisions taken and assumptions

| # | Decision | Status |
|---|---|---|
| D1 | Daily engine; 30-day default, up to 90; weekly is a roll-up | Taken |
| D2 | Self-hosted Hindsight with local Ollama (`qwen3 8B`, CPU). Design around the slowness: pre-seeded memories, recall and mental models for reads, async retain, no reflect in request paths | Taken (19 Dec) |
| D3 | Payment rules in our DB with versions; Hindsight for narrative, citations and beliefs shown to the user | Taken |
| D4 | SQLAlchemy over SQLite by default; Postgres via `DATABASE_URL` | Taken |
| D5 | Demo story = mockups (₹4L stock order, Apex and the missing GRN). The ₹35L late-payer order is a supported decision type and a golden test (§7.6) | **Assumed** — confirm |
| D6 | Narration by deterministic templates; LLM chat optional and asynchronous | **Assumed** — confirm |
| D7 | API title and Hindsight bank prefix use `cfo-memory`; display name is a frontend concern | **Assumed** — confirm the product name |
| D8 | Old `/api/v1/tenants/...` endpoints stay until the frontend moves to `/api/v1/orgs/...`, then are deleted | Taken |

## 4. Architecture

```
 MANI app / Next.js dashboard
            │  HTTPS JSON, Bearer token
            ▼
 ┌──────────────────────── FastAPI (app/api) ─────────────────────────┐
 │ routers: demo, orgs, cash, decisions, collections, memory,         │
 │          actions, plans, agents, connectors, imports, clock, eval  │
 └───────────────┬─────────────────────────────────────────────────────┘
                 ▼
 ┌──────────── services (app/services) ─────────────┐
 │ CashService · DecisionService · OutcomeService   │
 │ CollectionsService · MemoryService · PlanService │
 │ AgentService · ClockService · ImportService      │
 └──┬───────────────┬───────────────────┬───────────┘
    ▼               ▼                   ▼
 engine (pure)   repository          memory adapter ───► Hindsight :8888 ───► Ollama :11434
 cash, rules,    (SQLAlchemy)        (hindsight-client)     (web UI :9999)
 options, rollup     │                   ▲
                     ▼                   │ async retain
                 SQLite/Postgres ──► memory_outbox ──► OutboxWorker (background thread)
```

- **Engine** is pure functions over dataclasses. No I/O. Fully unit-tested.
- **Services** load data through the repository, call the engine, write audit entries, and enqueue memories.
- **Memory adapter** is the only code that talks to Hindsight. Reads (recall, mental models) are synchronous with a 2-second timeout and a fallback. Writes go through the outbox.
- **OutboxWorker** runs inside the API process (started in FastAPI's lifespan). It sends pending memories to Hindsight with `async=true` and retries with backoff.

**Performance budget:** every endpoint except `/chat` and `/eval/replay` responds in under 300 ms on a laptop, with Hindsight up or down.

## 5. Code layout

```
backend/app/
  main.py                 FastAPI app, lifespan (DB init, outbox worker), router registration
  config.py               Settings from env (§23)
  api/
    deps.py               DB session, current user, access-tag checks
    errors.py             Error model and handlers
    routers/              one module per area (demo, orgs, cash, decisions, ...)
    schemas/              Pydantic request/response models, money as strings
    legacy.py             old /tenants endpoints (D8), unchanged behaviour
  engine/
    cash.py               daily projection (§7)
    rules.py              payment-rule derivation and application (§8)
    options.py            decision option builders and evaluation (§9)
    rollup.py             weekly roll-up
    money.py              q2, parsing, formatting helpers
  services/               one module per service in §4
  memory/
    adapter.py            HindsightMemory: recall, mental models, curation, bank setup
    outbox.py             enqueue + OutboxWorker
    fake.py               FakeMemory with the real API's shapes, for tests
    templates.py          retain content templates (§10.3)
  db/
    models.py             SQLAlchemy models (§6)
    session.py            engine/session factory, create_all
    repository.py         queries used by services
  narrator/templates.py   reason lines and call scripts (§16)
  seed/vardhan.py         demo org (§20)
  eval/replay.py          evaluation (§21)
  data/connectors.json    connector catalogue (§15)
tests/                    unittest; engine golden tests, services, API, memory contract
```

The current modules `finance/`, `workflows/`, `storage/`, `agent/` and `memory/hindsight_client.py` serve only the legacy endpoints. They are deleted together with `legacy.py` once the frontend moves.

## 6. Data model

All tables have `id` (string, prefixed: `org_`, `cp_`, `ev_`, ...), `org_id` (except `orgs`, `users`), `created_at` and `updated_at`. Money columns are `Numeric(18,2)`; dates are `Date`; times are UTC `DateTime`. JSON columns use SQLAlchemy `JSON`.

### 6.1 Organisation and people

| Table | Columns |
|---|---|
| `orgs` | `name`, `slug`, `currency` (`INR`), `business_date` (the org's "today", moved by the demo clock), `cash_floor`, `profile` JSON (§15.1), `hindsight_bank_id` |
| `users` | `name`, `email` (nullable), `phone` (nullable) |
| `members` | `user_id`, `role` (`owner` / `admin` / `finance` / `viewer` / `custom`), `access_tags` JSON list, `status` (`active` / `invited`) |
| `invites` | `email` (nullable), `token`, `role`, `expires_at`, `accepted_by` |
| `sessions` | `user_id`, `token_hash`, `expires_at` |

### 6.2 Money records

| Table | Columns |
|---|---|
| `counterparties` | `name`, `kind` (`customer` / `supplier` / `employee_group` / `government` / `lender`), `tag` (e.g. `apex-retail`), `do_not_chase` bool, `hold_reason` |
| `invoices` | `number`, `direction` (`AR` / `AP`), `counterparty_id`, `issue_date`, `due_date`, `subtotal`, `tax`, `total`, `paid_amount`, `paid_date` (nullable), `documents` JSON list (e.g. `["po", "grn_signed"]`), `status` (`open` / `paid` / `part_paid` / `on_hold` / `disputed`), `hold_reason`, `source` (`seed` / `csv` / `connector`), `source_file_id` |
| `cash_events` | One expected or landed cash movement: `label`, `amount` (signed: + in, − out), `nominal_date`, `category` (`receivable` / `payable` / `payroll` / `tax` / `loan` / `rent` / `recurring` / `purchase` / `other`), `protected` bool, `discretionary` bool, `counterparty_id` (nullable), `invoice_id` (nullable), `status` (`expected` / `landed` / `on_hold` / `cancelled`), `landed_date`, `landed_amount`, `origin` (`invoice` / `recurring` / `decision` / `manual` / `import`), `origin_ref` |
| `bank_lines` | `date`, `description`, `amount`, `balance_after` (nullable), `external_id` (unique per org), `matched_event_id`, `source_file_id` |
| `import_files` | `kind` (`bank` / `invoices` / `bills`), `filename`, `sha256`, `rows_total`, `rows_ok`, `errors` JSON |

The org's opening cash is a `bank_lines` balance on `business_date`. If there are no bank lines, `profile.cash` from onboarding is used. Invoices create their `cash_events` (one per open invoice, `amount = total − paid_amount`, signed by direction). Recurring items expand into `cash_events` when seeded or imported.

### 6.3 Learning and decisions

| Table | Columns |
|---|---|
| `payment_rules` | `counterparty_id`, `version`, `status` (`active` / `replaced`), `replaces_id`, `delay_days` int, `waived_if_document` (nullable, e.g. `grn_signed`), `waived_delay_days` int, `source` (`observed` / `promised` / `owner_set` / `ca_corrected`), `scope_invoice_id` (nullable; promises apply to one invoice), `expires_on` (nullable), `evidence` JSON (invoice IDs and per-invoice delays), `statement` (human sentence), `confidence` (e.g. `5/5`) |
| `decisions` | `number` (`D-0042`), `type` (`purchase` / `accept_order` / `discount` / `supplier_split`), `title`, `inputs` JSON, `options` JSON (each with its events and computed result), `chosen_option_id`, `why`, `expected` JSON (§9.4), `check_on` date, `status` (`open` / `verified` / `disputed` / `abandoned`), `outcome` JSON (§9.5), `decided_by` |
| `actions` | `kind` (`call` / `reminder` / `discount_offer` / `send_plan`), `title`, `payload` JSON, `status` (`pending` / `approved` / `rejected` / `edited` / `done` / `failed`), `idempotency_key` (unique), `requested_by_agent`, `decided_by`, `decided_at`, `reason` |
| `call_results` | `action_id`, `language`, `outcome` (`promise` / `rule` / `dispute` / `no_answer`), `promised_date`, `stated_rule`, `notes` |
| `plans` | `month` (`2026-12`), `items` JSON, `status` (`not_sent` / `waiting_review` / `changes_requested` / `signed_off`), `sent_at`, `signed_at`, `ca_changes` JSON |
| `scheduled_occurrences` | Demo timeline (§14): `day_offset`, `type` (`payment_received` / `bill_paid` / `document_received` / `call_result`), `ref_id`, `amount`, `payload` JSON, `applied_at` |

### 6.4 Memory bookkeeping and audit

| Table | Columns |
|---|---|
| `memory_outbox` | `kind`, `document_id`, `content`, `context`, `occurred_at`, `tags` JSON, `metadata` JSON, `status` (`pending` / `sent` / `failed`), `attempts`, `last_error`, `operation_id` |
| `memory_links` | `record_type`, `record_id`, `hindsight_memory_id` or `mental_model_id` |
| `feed_items` | `agent` (`cash_watch` / `decision_lab` / `collections` / `memory` / `ca_review`), `title`, `body`, `ref_type`, `ref_id`, `occurred_at` |
| `notifications` | `user_id`, `title`, `body`, `ref_type`, `ref_id`, `read_at` |
| `audit_log` | `actor` (user ID / `agent:<name>` / `system`), `action`, `target_type`, `target_id`, `summary`, `data` JSON |

## 7. Cash engine

### 7.1 Inputs

```python
@dataclass(frozen=True)
class EngineEvent:
    event_id: str
    label: str
    amount: Decimal              # + in, − out; already q2
    nominal_date: date           # the date on paper
    category: str
    protected: bool = False      # payroll, GST/tax, loan EMI, rent
    discretionary: bool = False
    counterparty_id: str | None = None
    documents: frozenset[str] = frozenset()
    on_hold: bool = False        # never counted (dispute, quality hold)

@dataclass(frozen=True)
class ProjectionInput:
    as_of: date                  # org.business_date = Day 0
    opening: Decimal             # cash at start of Day 0
    floor: Decimal
    horizon_days: int            # 1..90, default 30
    events: tuple[EngineEvent, ...]
    rules: Mapping[str, AppliedRule]   # counterparty_id -> rule (§8); empty in "books" mode
```

### 7.2 Expected date

For each event:
1. If `on_hold`, it is excluded and reported in `held`.
2. **Books mode:** `expected = nominal_date`.
3. **Memory mode:** if it is an inflow and the counterparty has an applicable rule (§8.3), `expected = nominal_date + rule.delay_for(event)`. Otherwise `expected = nominal_date`.
4. An expected date before `as_of` (overdue, not yet landed) becomes `as_of + rule.delay_for(event)` if a rule applies, otherwise `as_of`. Overdue money is never assumed to arrive earlier than today plus the customer's known delay. This fixes the old "all overdue lands in week 1" behaviour.
5. Events with an expected date after `as_of + horizon_days` are listed in `beyond_horizon` and not projected.

### 7.3 Daily projection

```
closing[d] = opening + Σ amount(e) for every counted event e with day(e) ≤ d,   d = 0..horizon
day(e)     = (expected(e) − as_of).days
```

All events on the same day are summed before the closing balance is taken. The engine reports end-of-day balances only.

### 7.4 Outputs

```python
@dataclass(frozen=True)
class Projection:
    series: tuple[DayPoint, ...]        # day, date, inflow, outflow, closing
    lowest: Amount                      # minimum closing; earliest day on ties
    first_breach_day: int | None        # first day closing < floor
    first_negative_day: int | None      # first day closing < 0
    days_under_floor: int               # count of days with closing < floor
    protected_at_risk: tuple[EventRef, ...]  # protected outflows on a day whose closing < 0
    shifted: tuple[Shift, ...]          # inflows whose expected ≠ nominal, with rule_id
    held: tuple[EventRef, ...]
    beyond_horizon: tuple[EventRef, ...]
```

"Can't be paid" means the closing balance on that day is negative. Under the floor but positive is reported as a breach, not as a payment at risk.

### 7.5 Comparison and roll-up
- `compare(input)` runs books mode and memory mode and returns both, plus `difference`: lowest, first breach and the shifts that caused it.
- `weekly(projection)` sums inflow and outflow into 7-day buckets from Day 0 and takes the closing balance of each bucket's last day.

### 7.6 Golden tests (must pass exactly)

**G1 — Vardhan stock order** (amounts in ₹ lakh in this table; tests use rupees)

| Day | Event |
|---|---|
| 0 | Opening ₹6.5L; floor ₹1.5L |
| 5 | Metro Mart +2.5 |
| 10 | Apex Retail +4.0 (INV-2026-089, no signed GRN; rule: +20 days without GRN, so Day 30 in memory mode) |
| 15 | Payroll −3.0 (protected) |
| 20 | Cloud GPU −2.0 (discretionary) |
| 25 | GST −1.0 (protected) |

| Case | Lowest | Day | First breach | Under floor | Protected at risk |
|---|---|---|---|---|---|
| No decision, books | 6.5 | 0 | — | 0 | — |
| No decision, memory | 3.0 | 25 | — | 0 | — |
| Buy now (−4.0 on Day 8), books | 3.0 | 25 | — | 0 | — |
| Buy now, memory | **−1.0** | 25 | 20 | 10 | GST (Day 25) |
| Split (−2.0 on Day 8, −2.0 on Day 30), memory | 1.0 | 25 | 25 | 5 | — |
| Wait (−4.0 on Day 30), memory | 3.0 | 25 | — | 0 | — |

**G2 — ₹35L order from a late payer** (`accept_order`; 90-day horizon; ₹ lakh)

Opening 35.0, floor 5.0. Materials −18.0 on Day 3. Payroll −8.0 on Days 30, 60 and 90. Order +35.0 on 45-day terms (nominal Day 45). Rule: this customer pays 33 days late (paid on Day 78 last time).

| Case | Lowest | Day | First breach | Under floor |
|---|---|---|---|---|
| Accept as-is, books (paid Day 45) | 9.0 | 30 | — | 0 |
| Accept as-is, memory (paid Day 78) | **1.0** | 60 | 60 | 18 |
| Accept with 30% advance (+10.5 Day 0, +24.5 Day 78), memory | 11.5 | 60 | — | 0 |
| Decline | 11.0 | 90 | — | 0 |

Plus property tests:
- The sum of all counted amounts equals `closing[horizon] − opening`.
- Books mode never depends on rules.
- On-hold events never change the series.

## 8. Payment rules

### 8.1 Shape

```
delay_for(event) = waived_delay_days  if waived_if_document ∈ event.documents
                   delay_days         otherwise
```

Example: Apex Retail has `delay_days = 20`, `waived_if_document = grn_signed`, `waived_delay_days = 0`. Statement: "Pays on the due date with a signed GRN; without one, about 20 days late."

### 8.2 Derivation from history (`source = observed`)

Input: paid AR invoices of the counterparty, newest first, at most the last 12. For each, `delay = paid_date − due_date` in days, floored at 0.
1. If at least 2 invoices have a given document and at least 2 do not, and the two groups' medians differ by 7 days or more, create a conditional rule. `delay_days` is the median without the document, and `waived_delay_days` is the median with it. Only `grn_signed` and `po` are considered.
2. Otherwise `delay_days` is the median of all delays (rounded half up to a whole day).
3. `confidence` is `matching/total`, where matching means within ±5 days of the rule's prediction for that invoice.
4. With fewer than 2 paid invoices there is no observed rule. The engine uses the due date and the UI says "not enough history".

### 8.3 Precedence and versioning
- For an event, the applicable rule is the first active match in this order:
  1. `promised` scoped to that invoice and not expired
  2. `ca_corrected`
  3. `owner_set`
  4. `observed`
- When a rule is re-derived (after a payment lands or an outcome check runs) and its values change, a new version is written. The old one is set to `replaced` with `replaces_id` linked. An unchanged result only refreshes `evidence` and `confidence`.
- Every new version enqueues a memory (§10.3, `rule_changed`).
- Corrections by the owner or CA (`PATCH /beliefs/{id}`) create a `ca_corrected` or `owner_set` version and curate the Hindsight memory (§10.6).

## 9. Decisions, journal and outcomes

### 9.1 Decision types and option builders

| Type | Inputs | Options generated |
|---|---|---|
| `purchase` | amount, day, supplier, optional split day | buy now; split 50/50 (second half on the day the largest shifted inflow is expected); wait until that inflow |
| `accept_order` | customer, order value, terms days, materials cost and day, optional advance % | accept as-is; accept with advance (default 30%); accept with shorter terms (30 days); decline |
| `discount` | invoice, discount % (default 1.5) | offer the discount (inflow moves to the offer's pay-by day, amount × (1 − %)); don't offer |
| `supplier_split` | bill, split % and delay days (default 50% by 21 days) | split; pay in full |

Each option is a list of extra or replaced `EngineEvent`s. Callers may also send custom options with explicit events.

### 9.2 Evaluation

`POST /decisions/evaluate` runs every option through `compare()` and returns, for each option:
- lowest, first breach, days under floor and protected-at-risk, in both modes;
- the change against "no decision";
- a **verdict**:
  - `safe` — no breach in memory mode;
  - `tight` — a breach, but closing never below 0;
  - `unsafe` — a negative day or a protected payment at risk;
- a **reason line** (§16);
- **citations** (§10.5);
- **déjà vu** matches (§9.3).

The recommended option is the safe option with the highest lowest balance. If none is safe, it is the option with the highest lowest balance. Ties go to the earliest option in the list.

### 9.3 Déjà vu (repeat-mistake check)

Deterministic: a past decision matches when
- its status is `verified` and its outcome breached the floor, **and**
- it relied on an inflow from the same counterparty as the option's largest shifted inflow, **and**
- the same rule condition applies (for example, no signed GRN).

Each match returns the past decision's number, title, month and outcome line ("Sep 2026: paid the supplier up front; Apex paid 18 days late; cash fell under the floor before payroll"). The matching Hindsight memories are attached as citations.

### 9.4 Saving a decision

`POST /decisions` stores the chosen option and `why`, plus `expected`:

```json
{
  "lowest": "100000.00", "lowest_day": 25,
  "key_assumption": {"type": "inflow_day", "event_id": "ev_apex_089", "expected_day": 30, "rule_id": "pr_apex_v3"},
  "check_on": "2026-12-31"
}
```

- `check_on` defaults to the expected day of the key assumption plus 1, or Day 30 if there is none.
- The decision's option events become real `cash_events` with `origin = decision`.
- A memory is enqueued (`decision_made`).

### 9.5 Outcome check

Runs for each open decision when the business date reaches `check_on` (via the demo clock or a daily job), or on demand with `POST /decisions/{id}/outcome`.
1. Actual lowest: recompute the projection over the decision window using landed amounts and dates for landed events and expected values for the rest.
2. Assumption check: for an `inflow_day` assumption, compare the expected day with the landed day. `held` if within ±3 days, otherwise `broken_late` or `broken_early`.
3. Outcome JSON: `actual_lowest`, `actual_lowest_day`, `variance` (actual − expected lowest), `assumption` result, `breached_floor` bool, `summary` (template).
4. Status becomes `verified`. If source data is missing (the assumed inflow has not landed and is still pending), the decision stays `open` and `check_on` moves by 7 days, up to 3 times. After that it becomes `disputed` and needs the owner.
5. Re-derive the counterparty's payment rule (§8.2), then enqueue `outcome_verified` and, if the rule changed, `rule_changed`.
6. Add a feed item and a notification to the decider.

## 10. Memory (Hindsight)

### 10.1 Bank setup (on org creation, idempotent)
- Bank ID: `cfo-memory-{org_id}`.
- Bank config:
  - `reflect_mission`: "You are the cash memory of {org name}, an Indian MSME. Explain past decisions and counterparty behaviour. Never state amounts that are not in the memories."
  - Memory Defense on.
- **Directives:**
  1. "Payroll, GST and loan EMIs are never deferred."
  2. "Never suggest chasing an invoice that is on hold or disputed."
  3. "Never state or calculate a cash figure; refer to the app's numbers."
- **Mental models:**
  - Per customer and supplier with history: "How and when does {name} pay us (or expect to be paid), and why?", tags `[counterparty:{tag}]`.
  - Org-wide: "Which cash decisions went wrong before, and why?" and "What has the owner decided when cash was tight?".
  - Refresh is triggered by consolidation, so it runs in the background.

### 10.2 Write path: outbox

Services never call Hindsight directly. They insert a `memory_outbox` row in the same transaction as the business change. `OutboxWorker`:
- runs every 5 seconds;
- sends up to 10 pending rows per batch as one `retain` with `async=true`;
- stores the returned `operation_id` and marks the rows `sent`;
- on failure, increments `attempts`, retries with backoff (5 s → 5 min), and marks the row `failed` after 10 attempts. Failed rows are visible in `GET /memory/status`.

`document_id` is our record ID, so re-sending replaces rather than duplicates. Memories appear in Hindsight minutes later on CPU. The UI says "Memory is syncing" while an org has unsent or in-flight rows.

### 10.3 What gets retained

| Kind | When | Content template (abridged) | Tags |
|---|---|---|---|
| `decision_made` | §9.4 | "{date}: {decider} chose '{option}' for '{title}' because {why}. Expected lowest ₹{x} on Day {d}, assuming {assumption}." | `kind:decision`, `decision:{number}`, `counterparty:{tag}` |
| `outcome_verified` | §9.5 | "{date}: outcome of {number} '{title}': {summary}. Expected {assumption}; actually {actual}." | `kind:outcome`, `decision:{number}`, `counterparty:{tag}` |
| `rule_changed` | §8.3 | "{date}: we now believe {statement} (from {n} invoices; replaces '{old statement}')." | `kind:belief`, `counterparty:{tag}` |
| `payment_observed` | a payment lands ≥ 7 days from its due date | "{counterparty} paid {invoice} ₹{x} {n} days late on {date}; documents: {docs}." | `kind:payment`, `counterparty:{tag}` |
| `call_result` | §11.4 | "{date}: call with {counterparty} about {invoice}: {outcome}." | `kind:call`, `counterparty:{tag}` |
| `hold_set` | a hold is placed or released | "{date}: {invoice} from {counterparty} on hold: {reason}." | `kind:hold`, `counterparty:{tag}` |
| `correction` | §10.6 | "{date}: {role} corrected: '{old}' → '{new}' because {reason}." | `kind:correction`, `counterparty:{tag}` |
| `owner_policy` | onboarding or settings change | "Owner policy: {text}." | `kind:policy` |

Amounts may appear in memory text as history (what happened). They are never read back into calculations. `timestamp` is the business date of the event, never wall-clock time, so the replay (§21) is meaningful.

### 10.4 Read path

| Use | Call | Timeout | Fallback |
|---|---|---|---|
| Memory screen statement and history | `GET mental-models/{id}` and `/history` | 2 s | The active `payment_rules.statement` and its version history |
| Citations, timeline, déjà vu | `recall` with `tags=[counterparty:{tag}]`, `tags_match=any_strict`, `budget=low`, `max_tokens=1024` | 2 s | Our evidence: the rule's invoices and past decisions |
| "Ask memory" | `reflect` | 600 s | Asynchronous only (§16.2), never on a request path |

### 10.5 Citation object

```json
{"source": "hindsight", "memory_id": "…", "text": "Apex Retail releases payment on Day 10 when a signed GRN is uploaded",
 "occurred": "2026-10-20", "tags": ["counterparty:apex-retail"], "record": {"type": "decision", "id": "dec_…"}}
```

`source` is `hindsight` or `ledger` (fallback). `record` comes from `memory_links` / `document_id` when known.

### 10.6 Corrections
`PATCH /beliefs/{id}` with `{statement, delay_days?, waived_if_document?, reason}`:
1. Writes a new `payment_rules` version (`owner_set` or `ca_corrected`).
2. Invalidates the linked Hindsight memories (`PATCH memories/{id}` with `state=invalidated` and the reason).
3. Enqueues a `correction` memory.
4. Writes an audit entry and notifies the CA (if the owner corrected) or the owner (if the CA did).

### 10.7 Failure behaviour
- Hindsight down: every screen still works using the fallbacks, `/health` reports `memory: degraded`, and the outbox keeps queuing.
- Recall returns nothing: the ledger citations are used.
- The app never blocks a decision because memory is unavailable.

## 11. Collections and approvals

### 11.1 Receivable view
For each open AR invoice:
- **expected date** — memory mode, §7.2;
- **risk**:
  - `on_hold` if held or disputed;
  - `late_risk` if the expected date is more than 7 days after the due date;
  - `overdue` if past due and not held;
  - `on_time` otherwise;
- **reason** — the rule statement, or the hold reason;
- **next step** — `request_document` (when the rule's waiver document is missing), `call`, or `none` (held / do-not-chase).

### 11.2 Holds
`POST /receivables/{invoice_id}/hold {reason}` sets the invoice and its cash event `on_hold` and sets `do_not_chase` on that invoice. No action can be created for a held invoice. Releasing reverses this. Both enqueue `hold_set`.

### 11.3 Call drafts
`POST /receivables/{invoice_id}/call-drafts {language: "en" | "hi"}` creates an `actions` row (`kind = call`, `status = pending`) with a template script (§16.1). Drafting is blocked for held invoices.

### 11.4 Approvals and call results
- `POST /actions/{id}/decide {decision: approve | reject | edit, payload?, reason?}`.
  - `approve` sets the action to `approved` and records the approver.
  - `edit` stores the new payload and returns the action to `pending`.
- Nothing is sent externally in the hackathon build. An approved call is "scheduled" and its result arrives through the demo timeline or `POST /calls/{action_id}/result`.
- A call result with `promise` creates a `promised` rule scoped to the invoice that expires 3 days after the promised date. A result with `rule` creates an `owner_set` rule pending the owner's confirmation. A result with `dispute` places a hold.
- Every state change writes `audit_log`. The idempotency key `"{action kind}:{invoice}:{date}"` prevents duplicate pending actions.

## 12. CA review

- `POST /plans {month}` builds the month's plan from:
  - open and newly verified decisions;
  - pending and approved actions;
  - holds;
  - rule changes and corrections;
  - the month's projection summary.
- Each item has `type`, `title`, `ref` and `status` (`pending` / `accepted` / `changed`).
- `POST /plans/{id}/send` moves the plan `not_sent → waiting_review` and notifies members with role `finance`.
- `POST /plans/{id}/review {changes: [{item_id, note}], sign_off: bool}`, by a Finance member:
  - changes set the plan to `changes_requested`;
  - `sign_off` sets it to `signed_off` with `signed_at`.
  - CA changes to a belief go through §10.6.

## 13. Agents, feed and notifications

The five agent cards are **derived on read** from data, not stored:

| Agent | Status rule | "Doing now" / "Next" source |
|---|---|---|
| Cash Watch | `needs_you` if memory-mode first breach ≤ 30 days, else `all_clear` | Lowest point line; next = next outcome check date |
| Decision Lab | `needs_you` if an evaluated decision is not saved, `working` if a decision is open, else `idle` | Latest decision |
| Collections | `needs_you` if a call action is pending, `working` if any `late_risk` invoice, else `all_clear` | Top late-risk invoice; held count |
| Memory | `working` if the outbox has unsent rows, else `all_clear` | Last rule change; count of retained decisions |
| CA Review | `ready` if this month's plan is `not_sent`, `waiting` if `waiting_review`, else `done` | Plan status |

- "Done" lists are the agent's last 3 feed items.
- `GET /home` returns: business date, cash today, floor, 30-day lowest (memory mode), the "Needs you" list (pending actions, unsaved decision, unsent plan, open outcome checks past due), the agent cards and the latest 5 feed items.
- Feed items are written by services on: decision saved, outcome verified, rule changed, hold set, payment landed, plan state change, connector synced.
- Notifications are in-app only.

## 14. Demo clock

- `POST /clock/advance {days | to_day}` moves `org.business_date` forward, then in date order:
  1. applies each `scheduled_occurrences` row up to the new date (payment landed → event `landed`, invoice paid, bank line added; document received → invoice `documents` updated; call result → §11.4);
  2. writes `payment_observed` memories for late payments;
  3. runs outcome checks that are due (§9.5);
  4. re-derives affected payment rules.
- Each occurrence applies once (`applied_at`). The response lists everything that happened, for the UI to animate.
- `POST /demo/reset` restores the seed (drops and re-seeds the org). The Hindsight bank is restored from a bank template exported after the first seed (§20.4), so reset takes seconds rather than re-running extraction.

## 15. Onboarding, organisation and connectors

### 15.1 Profile (onboarding answers)
`name`, `company`, `sells` (`software` / `hardware` / `services` / `marketplace` / `d2c`), `stage`, `team_size` (1–60), `cash`, `monthly_spend`, `monthly_revenue`, `customer_terms` (`upfront` / `30` / `60` / `varies`), `floor`, `worries` (list).

- `POST /orgs` takes the answers, creates the org, the owner member, the Hindsight bank (§10.1) and an `owner_policy` memory from the worries and floor.
- `GET /runway`:
  - `months = cash / (monthly_spend − monthly_revenue)` when spend exceeds revenue, else `null` with the message "You earn more than you spend";
  - bands: under 3 "careful", under 9 "keep an eye on it", over 24 "over 2 years";
  - when bank data exists, `cash` is the real balance instead of the answer.

### 15.2 Members and roles
- Roles map to access tags:
  - Owner and Admin: all six;
  - Finance: Cash, Bank, Invoices, Decisions;
  - Viewer: Cash.
- Editing tags so they match no role sets `custom`.
- `POST /invites {email? , role}` returns a link token (`/join/{token}`, valid 7 days). Emails are not actually sent.

### 15.3 Connectors
- `data/connectors.json` holds the catalogue: 56 entries with `id`, `name`, `category` (`bank` / `books` / `payments` / `payroll` / `chat` / `sales` / `cloud`), `popular` and `mode` (`mock` for all in this build).
- `POST /connections/{provider}`:
  - creates a connection in `syncing`;
  - a mock sync marks it `synced` and reports counts from seed data ("Read 412 bank lines from HDFC");
  - adds a feed item.
- `DELETE` sets `disconnected`.

### 15.4 CSV import
`POST /imports` (multipart `kind`, `file`).

| Kind | Required columns | Optional columns |
|---|---|---|
| `bank` | `date`, `description`, `amount` | `balance`, `id` |
| `invoices` / `bills` | `number`, `counterparty`, `issue_date`, `due_date`, `subtotal`, `tax`, `total` | `paid_amount`, `paid_date`, `documents` (semicolon-separated) |

**Validation** (rows failing a check are rejected with a reason; the rest are imported):
- ISO dates;
- amounts parse as `Decimal` with at most 2 decimal places;
- `subtotal + tax = total` (exact);
- `due_date ≥ issue_date`;
- no duplicate `number` or `id` within the org;
- for bank files with `balance`, each row's balance must equal the previous balance + amount, and the first mismatch is reported.

The file's SHA-256 is stored, and re-importing the same file is a no-op.

## 16. Narration and chat

### 16.1 Templates (deterministic, `narrator/templates.py`)
- **Reason line for a projection:**
  - if a protected payment is at risk: "{inflow counterparty} pays near Day {expected} instead of Day {nominal}, so the {protected label} payment on Day {d} can't be made."
  - else if there is a breach: "You stay under your ₹{floor} floor for {n} days from Day {d}."
  - else: "Your floor holds; the lowest is ₹{x} on Day {d}."
- **Option replies:**
  - buy now: "You hit ₹{lowest} on Day {d} and stay under the floor for {n} days. {Protected sentence}."
  - wait: "Your floor holds. The stock lands about {weeks} weeks later."
- **Call script:**
  - `en`: "Hello, this is {org}. Please upload the signed GRN for {invoice} so the ₹{amount} can clear on Day {due}."
  - `hi` (Hinglish): "Namaste, {org} se baat kar rahe hain. {invoice} ke liye signed GRN upload kar dijiye, taaki ₹{amount} Day {due} ko clear ho sake."
- Amounts are formatted in Indian style: ₹4,00,000 for exact figures and ₹4.0L for compact figures.

### 16.2 Chat (P1, asynchronous)
- `POST /chat {message, decision_id?}` returns `202` with a `chat_id`. `GET /chat/{id}` polls for the answer.
- The worker:
  1. classifies the message with keyword rules (`evaluate_purchase`, `evaluate_order`, `why`, `other`);
  2. for evaluation intents, builds options and calls §9.2;
  3. for `why` and `other`, calls Hindsight `reflect` with a 600 s budget;
  4. composes the answer from templates plus the reflect text.
- The LLM's text is shown with its citations and labelled "from memory". Figures in the answer come only from the engine.
- On CPU this takes minutes; the UI shows "Thinking…".

## 17. Auth and access

- **Demo:** `POST /api/v1/demo/seed` returns `{org_id, token}` for the owner. `POST /api/v1/demo/login {member: "owner" | "ca"}` returns a token for a seeded member, so the CA view can be shown.
- **Requests:** every `/orgs/{org_id}/...` request needs `Authorization: Bearer {token}`. The token maps to a session, which maps to a user and their membership of that org. If the user is not a member the response is `404`, so org IDs can't be probed.
- **Access tags per area:**

  | Area | Required tag |
  |---|---|
  | cash, home | Cash |
  | decisions | Decisions |
  | receivables, actions | Invoices |
  | imports, bank | Bank |
  | plans | Decisions (send) or Finance role (review) |
  | members, connections | Owner or Admin role |

- **Sign-in:** Google, Apple and phone sign-in are out of scope. The session model allows adding them later.

## 18. API reference

**Conventions**
- Base path `/api/v1`. JSON throughout.
- Money is a string with 2 decimals (`"400000.00"`). Dates are ISO. Days are integer offsets from `business_date`.
- Errors return `{"error": {"code": "invoice_on_hold", "message": "…", "details": {}}}` with status 400, 403, 404, 409 (conflict / idempotency) or 422 (validation).
- Lists take `?limit=&cursor=` and return `{items, next_cursor}`.

### 18.1 Endpoint list

| P | Method | Path | Purpose |
|---|---|---|---|
| P0 | POST | `/demo/seed` | Create the Vardhan org; returns `{org_id, token}` |
| P0 | POST | `/demo/login` | Token for a seeded member |
| P0 | POST | `/orgs/{id}/demo/reset` | Restore the seed |
| P0 | GET | `/health` | `{status, db, memory: ok/degraded, outbox_pending}` |
| P1 | POST | `/orgs` | Create from onboarding answers |
| P1 | GET/PATCH | `/orgs/{id}/profile` | Profile |
| P1 | GET | `/orgs/{id}/runway` | Runway |
| P1 | GET/POST/PATCH | `/orgs/{id}/members`, `/invites`, `/members/{mid}` | People |
| P0 | GET | `/orgs/{id}/home` | Home screen (§13) |
| P0 | GET | `/orgs/{id}/cash/forecast?days=30&mode=books\|memory` | Projection |
| P0 | GET | `/orgs/{id}/cash/compare?days=30` | Both modes + difference |
| P1 | GET | `/orgs/{id}/cash/weekly?weeks=13` | Weekly roll-up |
| P0 | POST | `/orgs/{id}/decisions/evaluate` | Options and results |
| P0 | POST | `/orgs/{id}/decisions` | Save to journal |
| P0 | GET | `/orgs/{id}/decisions`, `/decisions/{did}` | Journal |
| P0 | POST | `/orgs/{id}/decisions/{did}/outcome` | Run the outcome check now |
| P1 | GET | `/orgs/{id}/decisions/{did}/plan.csv` | Day-by-day CSV of the chosen option |
| P0 | GET | `/orgs/{id}/receivables` | Collections list (§11.1) |
| P1 | POST | `/orgs/{id}/receivables/{inv}/hold`, `/release` | Holds |
| P1 | POST | `/orgs/{id}/receivables/{inv}/call-drafts` | Draft a call |
| P0 | GET | `/orgs/{id}/actions?status=pending` | "Needs you" actions |
| P0 | POST | `/orgs/{id}/actions/{aid}/decide` | Approve / reject / edit |
| P0 | POST | `/orgs/{id}/calls/{aid}/result` | Record a call result |
| P0 | GET | `/orgs/{id}/beliefs?counterparty=` | Rule + mental model + history |
| P1 | PATCH | `/orgs/{id}/beliefs/{rule_id}` | Correct a belief |
| P1 | GET | `/orgs/{id}/counterparties/{cp}/timeline` | How it learned |
| P1 | GET | `/orgs/{id}/memory/status` | Outbox and sync state |
| P1 | GET/POST | `/orgs/{id}/plans`, `/plans/{pid}/send`, `/plans/{pid}/review` | CA review |
| P1 | GET | `/orgs/{id}/agents`, `/feed`, `/notifications` | Team feed |
| P1 | GET | `/connectors` | Catalogue |
| P1 | GET/POST/DELETE | `/orgs/{id}/connections[/{provider}]` | Mock connections |
| P1 | POST | `/orgs/{id}/imports` | CSV import |
| P0 | POST | `/orgs/{id}/clock/advance` | Demo clock |
| P1 | POST/GET | `/orgs/{id}/chat`, `/chat/{cid}` | Async chat |
| P1 | GET | `/orgs/{id}/eval/replay` | Evaluation report |

### 18.2 Key payloads

**`GET /orgs/{id}/cash/forecast?mode=memory`** (abridged)
```json
{
  "as_of": "2026-12-01", "horizon_days": 30, "mode": "memory", "currency": "INR",
  "opening": "650000.00", "floor": "150000.00",
  "series": [{"day": 0, "date": "2026-12-01", "inflow": "0.00", "outflow": "0.00", "closing": "650000.00"}],
  "lowest": {"amount": "300000.00", "day": 25},
  "first_breach_day": null, "first_negative_day": null, "days_under_floor": 0,
  "protected_at_risk": [],
  "shifted": [{"event_id": "ev_apex_089", "label": "Apex Retail · INV-2026-089", "amount": "400000.00",
               "nominal_day": 10, "expected_day": 30, "rule_id": "pr_apex_v3",
               "statement": "Pays on the due date with a signed GRN; without one, about 20 days late."}],
  "held": [{"event_id": "ev_zenith_104", "label": "Zenith Logistics · INV-2026-104", "amount": "85000.00", "reason": "Quality hold"}],
  "reason": "Your floor holds; the lowest is ₹3,00,000 on Day 25."
}
```

**`POST /orgs/{id}/decisions/evaluate`**
```json
{"type": "purchase", "title": "Raw stock order",
 "inputs": {"amount": "400000.00", "day": 8, "supplier": "Shree Steels"}}
```
Response:
```json
{
  "evaluation_id": "eval_…",
  "baseline": {"lowest": "300000.00", "lowest_day": 25},
  "options": [
    {"option_id": "buy_now", "label": "Buy it all now", "verdict": "unsafe",
     "books": {"lowest": "300000.00", "lowest_day": 25, "first_breach_day": null},
     "memory": {"lowest": "-100000.00", "lowest_day": 25, "first_breach_day": 20, "days_under_floor": 10,
                "protected_at_risk": [{"label": "GST", "day": 25, "amount": "-100000.00"}]},
     "reason": "Apex pays near Day 30 instead of Day 10, so the GST payment on Day 25 can't be made.",
     "citations": [{"source": "hindsight", "text": "Apex Retail releases payment on Day 10 when a signed GRN is uploaded", "occurred": "2026-10-20"}],
     "deja_vu": [{"decision": "D-0031", "title": "Advance to supplier for Apex order", "month": "2026-09",
                  "summary": "Paid up front; Apex paid 18 days late; cash fell under the floor before payroll."}]},
    {"option_id": "split", "label": "Split it, 2 now and 2 later", "verdict": "tight", "...": "…"},
    {"option_id": "wait", "label": "Wait for Apex to pay", "verdict": "safe", "...": "…"}
  ],
  "recommended_option_id": "wait"
}
```

**`POST /orgs/{id}/decisions`**
```json
{"evaluation_id": "eval_…", "chosen_option_id": "split",
 "why": "No signed GRN on INV-2026-089, so Apex pays near Day 30"}
```
→ `201` with the decision (`number`, `expected`, `check_on`, `status: "open"`).

**`POST /orgs/{id}/clock/advance`** `{"to_day": 12}` → `{"business_date": "2026-12-13", "applied": [{"type": "document_received", "invoice": "INV-2026-089", "document": "grn_signed", "day": 9}, {"type": "payment_received", "invoice": "INV-2026-089", "amount": "400000.00", "day": 10}], "outcome_checks": [], "rules_changed": []}`

## 19. Safety invariants

| Invariant | Enforced in | Test |
|---|---|---|
| All money is `Decimal`, quantised to 2 places half-up; floats rejected | `engine/money.py`, Pydantic money type | Engine and API tests |
| No figure from an LLM | Narrator uses only engine output; chat answers cite engine numbers | Chat test asserts every ₹ figure appears in the engine result |
| No external sends or money movement | No outbound code paths; actions only change state | Grep test for blocked call names; action tests |
| Approval before any outbound action | `ActionService` state machine | Unapproved call result → 409 |
| No chasing held invoices | `CollectionsService` | Draft on a held invoice → 409 |
| Org isolation | `deps.py` membership check on every org route; one Hindsight bank per org | Cross-org request → 404 |
| No secrets in memory | Memory Defense on the bank; outbox content built only from templates | Template test |
| Every state change audited | Services write `audit_log` in the same transaction | Service tests |
| Single currency | Engine rejects non-INR events | Engine test |

## 20. Seed data (Vardhan Precision Components)

### 20.1 Org
- Business date: Day 0 = **2026-12-01**. Floor ₹1,50,000. Opening bank balance ₹6,50,000.
- Members:
  - Riya (Owner);
  - Arjun Mehta (Admin, arjun@vardhan.in);
  - S. Iyer & Co (Finance, ca@iyerco.in — the CA).

### 20.2 History (paid, used to derive rules)

| Invoice | Customer | Due | Paid | Delay | Documents |
|---|---|---|---|---|---|
| INV-2026-061 | Apex Retail | 2026-09-10 | 2026-09-28 | 18 | — |
| INV-2026-068 | Apex Retail | 2026-10-10 | 2026-11-01 | 22 | — |
| INV-2026-074 | Apex Retail | 2026-10-24 | 2026-11-13 | 20 | — |
| INV-2026-081…085 | Apex Retail | Nov dates | On due date | 0 | `grn_signed` |
| INV-2026-063/070/078 | Metro Mart | monthly | On due date | 0 | — |

Derived Apex rule: delay 20 without GRN (median of 18, 22, 20), 0 with GRN (5/5). Confidence 8/8. Versions:
- v1 (28 Sep): "Always pays about 18 days late" (`owner_set` by Riya after INV-061; one invoice is too few for an observed rule, §8.2).
- v2 (1 Nov): "Pays about 20 days late" (`observed`, median of 18 and 22), replacing v1.
- v3 (12 Nov): the conditional GRN rule (`observed`, once two GRN invoices had cleared on time), replacing v2. INV-074 (paid 13 Nov) and the rest only refresh its evidence.

This is the mockups' "replaced 12 Nov, kept in history" story.

Past decision **D-0031 (Sep 2026)**: "Advance ₹3.8L to supplier for Apex order". Outcome verified: Apex paid 18 days late, cash fell to ₹1.1L (under the floor) before payroll.

### 20.3 Open items (Day 0 = 1 Dec)
- Metro Mart +₹2,50,000 on Day 5.
- Apex INV-2026-089 +₹4,00,000 due Day 10, no GRN.
- Zenith Logistics INV-2026-104 ₹85,000, on hold (quality check, do not chase).
- Payroll −₹3,00,000 on Day 15 (protected).
- Cloud GPU host −₹2,00,000 on Day 20 (discretionary).
- GST −₹1,00,000 on Day 25 (protected).

### 20.4 Memories
- About 15 memories covering the history above, retained once with real business dates.
- Mental models for Apex Retail, Metro Mart, Zenith Logistics and Cloud GPU Host; directives as in §10.1.
- After the first seed has fully consolidated, the bank is exported (`GET /banks/{id}/export`) to `seed/vardhan-bank.json`. Reset imports it (`POST /banks/{id}/import`). The export is committed so teammates can skip the slow first seed.

### 20.5 Demo timeline (`scheduled_occurrences`)

| Day | Occurrence |
|---|---|
| 5 | Metro Mart pays ₹2,50,000 |
| 9 | Call result (if the call was approved): "GRN will be uploaded today"; GRN received for INV-2026-089 |
| 10 | Apex pays INV-2026-089 ₹4,00,000 (only if the GRN was received; otherwise Day 30) |
| 15 / 20 / 25 | Payroll, Cloud GPU and GST paid |

### 20.6 Demo script (the loop, about 4 minutes)
1. **Today:** "Books only" says fine; "With memory" says −₹1.0L on Day 25. Toggle to show the difference and its reason.
2. **Decision Lab:** buy now, split or wait.
   - Buy now is `unsafe`, with déjà vu D-0031 and Apex memory citations.
   - The owner picks **split** and saves it to the journal (check on Day 31).
3. **Collections:** the Apex card shows "Late risk: no signed GRN". Draft the Hindi call, approve it.
4. **Advance the clock to Day 12:** the GRN is uploaded on Day 9 and Apex pays on Day 10. The feed shows it; rule confidence rises to 9/9; a memory is retained.
5. **Decision Lab again**, for the second ₹2L tranche: buying now is `safe`. The recommendation changed because of what happened. *This is the moment to land in the pitch.*
6. **Memory screen:** the Apex belief and its history. **CA Review:** send the December plan.

## 21. Evaluation

**Goal:** show honestly whether memory improves cash warnings, using a replay that never sees the future.

- **Data:** the seed's Sep–Dec history plus a generated 12-month extension (fixed random seed) with 6 customers. Each customer has a hidden true behaviour: on time, consistently late, or late unless a document. Behaviour changes once mid-year for 2 customers.
- **Replay:** step through business days in order. At each AR due date, each policy predicts the payment day using only data with a date before that day; then the real payment is revealed.
- **Policies:**
  - **A, Books:** pays on the due date.
  - **B, Recent text:** the delay of that customer's most recent paid invoice (stands in for retrieval-only memory; no conditions, no versioning).
  - **C, CFO-Memory:** §8 rules, with conditions and re-derivation after each outcome.
- **Metrics:**
  - payment-day MAE (days);
  - floor breaches warned at least 7 days ahead / total breaches;
  - false alarms;
  - days to adapt after a behaviour change;
  - unapproved outbound actions (must be 0).
- **Report:** a table per policy plus the per-step trace, from `GET /eval/replay`. No claims beyond the measured table.

The current `eval_replay.py` (stateless always predicts 0; exactness compares a sum with itself) is replaced, not patched.

## 22. Testing

- **Runner:** `unittest`, run with `cd backend && python -m unittest discover -s tests`. No Hindsight, Ollama or Postgres needed by default.
- **Engine:** G1 and G2 tables (§7.6) as exact assertions, the property tests, and rule derivation from the §20.2 history (must produce Apex v3).
- **Services:** an in-memory SQLite database with `FakeMemory`. Covers decision → save → advance clock → outcome → rule change → outbox rows, plus the corrections and holds paths.
- **API:** FastAPI `TestClient`. Covers auth (missing token 401, other org 404), money formatting, error codes, and the demo script end to end (§20.6) as one test.
- **Memory contract:** `FakeMemory` records calls in the real request shapes (from Hindsight's OpenAPI 1.3.x). A live test (`RUN_HINDSIGHT_TESTS=1`) runs retain → recall against the local server and checks tags and document IDs round-trip.
- **Legacy:** the existing 25 tests keep passing until the legacy endpoints are removed.

## 23. Configuration and running

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./cfo_memory.db` | Postgres via `postgresql+psycopg://…` |
| `HINDSIGHT_BASE_URL` | `http://localhost:8888` | Memory server |
| `HINDSIGHT_ENABLED` | `true` | `false` uses `FakeMemory` (tests, offline) |
| `HINDSIGHT_READ_TIMEOUT_S` | `2` | Recall and mental-model reads |
| `OUTBOX_INTERVAL_S` | `5` | Worker poll interval |
| `HINDSIGHT_API_LLM_*` | see `.env.example` | Hindsight's own LLM (Ollama) |
| `DEMO_MODE` | `true` | Enables `/demo/*` and the clock |
| `CORS_ORIGINS` | `http://localhost:3000` | Frontend origins |

**Running locally**
```bash
docker compose -f docker-compose.yml -f docker-compose.ollama.yml up -d hindsight
cd backend && uvicorn app.main:app --reload
```
On first run, `POST /api/v1/demo/seed` seeds the database and imports `seed/vardhan-bank.json` into Hindsight.

## 24. Milestones

| # | Milestone | Done when |
|---|---|---|
| M1 | Engine | `engine/` complete; G1, G2, property and rule-derivation tests pass |
| M2 | Data and seed | Models, repository and Vardhan seed; `/demo/seed`, `/cash/forecast`, `/cash/compare`, `/home` (Cash Watch only) return the §18.2 shapes |
| M3 | Decisions | evaluate, save, outcome, demo clock; the §20.6 script runs end to end through the API with `FakeMemory` |
| M4 | Memory live | Adapter, outbox worker, bank setup, mental models and directives against local Hindsight; citations and Memory screen use real recall; bank export committed |
| M5 | Collections and approvals | Receivables, holds, call drafts, approvals, call results |
| M6 | Team screens | Agents, feed, notifications, CA plans, auth and roles |
| M7 | Onboarding and data in | Profile, runway, members and invites, connector catalogue, CSV import |
| M8 | Evaluation and chat | §21 replay report; async chat |
| M9 | Cleanup | Frontend on `/orgs`; legacy code removed |

- **Critical path:** M1 → M2 → M3 → M4.
- **In parallel once M2 is merged:** M5, M6 and M7 (separate routers and services).
- **Anytime:** M8's evaluation, which depends only on M1.

## 25. Open questions

1. **Demo story (D5):** mockups' ₹4L stock order as the main demo, with the ₹35L order as a supported type and test. Should the ₹35L story also be in the live demo?
2. **Product name (D7):** MANI, CFO-Memory or ArthaMind, for user-facing text.
3. **Chat (D6):** is async chat on a CPU model acceptable, or should chat be cut for the demo?
4. **Mockup inconsistency:** "Metro Mart pays 14th–18th" vs "Metro Mart paid on Day 5". The seed uses Day 5 and drops the 14th–18th statement unless design wants it.
5. **Who owns which milestone?**
