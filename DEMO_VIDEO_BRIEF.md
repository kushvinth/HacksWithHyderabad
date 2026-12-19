# CFO-Memory — Demo Video Brief (v2)

Source material for the main demo video and its script: features, what makes us different, and the technical explanation. Updated 19 Dec 2026 to match the reconciled design spec (`cfo-memory/DESIGN_SPEC.md` v2). The demo company is now **Apex Precision Components**, from the product research PDF.

"CFO-Memory" is used throughout; swap in the final product name (MANI / ArthaMind) once the team decides.

---

## One-line pitch

**CFO-Memory is an AI finance partner for cash-strapped Indian MSMEs. It remembers why you made each money decision, checks what actually happened against your bank, and stops you before you repeat an expensive mistake.**

Accounting software records what happened. Forecasting tools guess what might happen. CFO-Memory remembers **why you decided, and whether it worked.**

## The story we tell (Apex Precision Components)

Apex is an ₹8 Cr auto-parts maker in Chennai with ₹16.2 lakh in the bank. That's 27 days of cash at ₹60,000 a day.

- **April:** Metro Auto, a big carmaker, offers a ₹35 lakh order on 45-day terms. Apex buys ₹22 lakh of steel from Sri Murugan Steels, a registered small supplier that must legally be paid within 45 days.
  - On paper it's a ₹13 lakh profit.
  - In reality Metro pays on **Day 78**, 33 days late. Apex drops to **−₹5.8 lakh** before payroll, and the founder puts ₹6 lakh on a personal credit card.
- **CFO-Memory remembers.** It records the decision, the assumption ("Metro pays in 45 days") and what really happened ("78 days").
- **Next February**, Metro returns with another ₹35 lakh rush order. This time the steel bill falls due just before 31 March, the end of the financial year. CFO-Memory warns:
  - Metro really pays in about 78 days, so Murugan can't be paid on time.
  - That makes **₹5,53,696 of tax payable immediately**, plus 16.5% interest.
  - **Ask for an advance of at least 16.6% to avoid the tax hit**; 35% is what our CFO view recommends.
  - It cites last April's mistake and the supplier's registration certificate as evidence.

---

## 1. Project features

### Decision memory (the core)
- **Criteria-first decision capture:** before a big commitment (a large credit order, a purchase, a hire, a loan, a discount), it asks why you're doing it, what you assume (for example "Metro pays in 45 days"), what alternatives you considered, and when to check back. It asks before showing options, so you aren't anchored by them.
- **Pre-mortem from your own history:** "Imagine this failed 60 days from now. Why?" It answers from your company's past, not generic advice: "Last April Metro paid 33 days late and you used your personal card."
- **Automatic 30/60/90-day outcome check:** on the review dates, with no prompt from you, it compares what you expected with what the bank shows, records the gap, and tells you what it learned.
- **Beliefs that update without erasing history:** "Metro takes 78 days", and later, after Metro switches to automated payments, "Metro now pays in 42 days". Both stay on record with dates.

### Customers and suppliers
- **Payment drift radar:** spots a customer slipping (25 days → 70 days) early, without averaging it away.
- **GST reliability:** remembers suppliers who missed their GST filings, which costs you input tax credit. It then suggests holding back the GST portion on their next order.
- **Informal knowledge:** grace periods, who accepted a price rise, which lender is slow to reply.

### An AI CFO that matches effort to stakes
- **Level 1, fast cash check (under 1 second):** "Can I pay this ₹3 lakh bill today without hurting Friday's payroll?" Exact numbers plus remembered context.
- **Level 2, skeptical CFO:** challenges optimistic assumptions for important decisions.
- **Level 3, two-sided review for big bets:** for decisions like a credit order bigger than half your cash, a "Liquidity Guardian" and a "Growth Operator" argue it out. The system shows exactly where they disagree, for example "16.6% advance avoids the tax hit; 42.3% keeps you above your cash floor".

### Tax and cash protection (useful from Week 1)
- **MSME payment shield (Sec 43B(h) / 37(2)(g)):** tracks the 15/45-day legal deadline for paying registered small suppliers and warns 14 days ahead. It calculates the exact tax cost if a payment slips past 31 March.
- **GST guardian:** blocked input tax credit and its cost in days of cash, the 180-day rule (Rule 37), filing cut-offs.
- **True cash buffer:** separates money already owed to tax and payroll from cash you can actually spend, and compares your buffer with your industry.
- **Early-payment discount calculator:** "2% off if paid in 10 days" is worth 37.24% a year. Paying early with a 13.5% bank credit line saves ₹19,126 on a ₹15 lakh bill.
- **Hiring cost simulator:** the real cash cost of a new hire under the new Labour Codes (PF and gratuity).
- **13-week cash forecast**, day by day, with "books only" vs "with memory" side by side.

### Working with your team and your CA
- **One memory, two views:** the founder sees negotiation context and stress points; the CA sees only audit-ready tax exposures, never the founder's private worries.
- **CA review:** the monthly cash plan goes to the CA for sign-off. Their corrections update the memory.
- **Weekly brief:** 8 key numbers plus the 1 thing that changed most, readable in 30 seconds.
- **WhatsApp-style voice notes:** ask in English, Hindi or a mix ("Metro ka order le lein?"). In the demo this runs from an uploaded voice note.
- **Collections:** shows when money will really arrive, puts disputed invoices on hold ("do not chase"), and drafts calls or messages that **only go out after you approve**.
- **App screens (MANI):** five AI team cards, a Today view, a memory screen, quick onboarding and one-tap tool connections.

---

## 2. What makes us different

### Compared with existing products

| Category | Examples | What they do well | What they miss |
|---|---|---|---|
| Cloud accounting + AI | QuickBooks, Xero, Zoho Books | Bank feeds, reconciliation, reminders | Record transactions, not *why* you decided or whether it worked |
| Indian accounting backbone | TallyPrime | GST, bank connections, used by millions | Desktop, passive reports; no learning from outcomes |
| AI-native ledgers | Digits, Puzzle | Automated bookkeeping | US-focused; replace your ledger; answer lookups, don't learn decisions |
| Cash forecasters | Float, Pulse, Agicap | 13-week projections, scenarios | Trust invoice due dates; don't learn that a customer always pays late |
| AI CFO platforms | cfo.ai, Fuel, Jirav | Models, board decks | Priced for funded startups and mid-market companies |
| General chatbots | ChatGPT-style | Explain concepts | Forget your business; can make up numbers |

### Our unique selling points
1. **Decision memory, not transaction memory.** We store the decision, the reason, the assumption and the verified result, then use them next time.
2. **The loop closes on its own.** Outcome checks run on their review dates with no prompt and change what the system believes.
3. **Memory changes the maths.** A learned "Metro pays in 78 days" moves the forecast and triggers the tax calculator; it isn't just a line in a chat.
4. **Exact numbers, never AI arithmetic.** Every rupee comes from tested decimal calculations. The AI explains and cites; it never calculates.
5. **Built for Indian MSME cash traps:** the 15/45-day small-supplier rule and the 31 March cliff, GST credit blocks, the 180-day rule, Labour Code costs, a CA workflow, Hinglish voice notes.
6. **Documents beat memory.** A signed agreement or registration certificate overrides a fuzzy recollection.
7. **Safe and private.** It never moves money or files anything. Every outbound action needs approval. Memory and AI can run on the business's own machine. Each business's memory is fully isolated. It refuses stock or investment tips.
8. **An overlay, not a replacement.** It works next to Tally, Zoho or a bank statement, so there's nothing to switch.

### Compared with other hackathon teams
Judging weights: innovation 30%, Hindsight memory 25%, technical implementation 20%, user experience 15%, real-world impact 10%. Every team uses Hindsight; here's how our use differs:
- **Not "a chatbot that remembers the chat".** We remember business decisions and their verified outcomes, and act on them without being asked.
- **We use Hindsight well beyond store-and-search:**
  - observations that change with history kept;
  - mental models;
  - directives (no investment advice, never compute totals, always cite);
  - knowledge banks for legal documents;
  - separate founder and CA memory views;
  - Memory Defense for redaction;
  - a template that sets up a whole bank in one step.
- **Visible learning across sessions.** After a full restart, the same kind of question gets a different, cited answer because of what happened before.
- **A fair test.** We compare books-only, simple retrieval and CFO-Memory, replaying history in date order with no future data, and report only measured results.
- **Real-world grounding.** Indian tax and payment rules with exact rupee impact.

---

## 3. Technical explanation

### In one paragraph (for narration)
CFO-Memory is built in three layers:
- **The calculator:** an exact decimal cash and tax engine with no AI in it.
- **The memory:** Hindsight. It stores decisions, outcomes and supplier behaviour, merges them into beliefs that keep their history, and keeps signed documents in a linked knowledge bank.
- **The connector:** our backend, which links the two. It learns each customer's real payment pattern from bank data, runs every option through the calculator, pulls evidence from memory in a fraction of a second, and saves every decision and outcome back into memory in the background.

Next time, the same question gets a better answer, with proof.

### Architecture

```
 MANI app / web dashboard
            │
            ▼
 FastAPI backend ───────────────────────────────────────────────┐
   Plane 1 · Calculator (pure Decimal, no AI)                  │
     91-day cash forecast · MSME 15/45-day & 31-March rule     │
     GST guardian · discount calculator · hiring costs         │
   Plane 3 · Orchestration                                     │
     decisions → options → approval → 30/60/90-day reviews     │
     stakes router: L1 instant · L2/L3 background reviews      │
     collections · CA plans · weekly brief · demo clock        │
                                                               │
   Postgres: ledger, payment profiles, decisions, jobs, audit  │
   Memory queue ──► Plane 2 · Hindsight (self-hosted)          │
                     memory bank msme:{org}  ◄── recall < 1 s  │
                     knowledge bank kb:{org} ◄── document check│
                     observations · mental models · directives │
                     ▼                                         │
                    Ollama (local AI model) ───────────────────┘
```

### How the February decision flows (for an on-screen walkthrough)
1. **Question:** "Should we take Metro's ₹35 lakh rush order?" The decision is captured with its assumptions.
2. **Calculate:** every option runs over 91 days, twice:
   - **Books only:** Metro pays on Day 45, so it looks fine.
   - **With memory:** Metro's learned pattern moves payment to Day 78, so Murugan's 27 March deadline can't be met, and the tax calculator shows **₹5,53,696** plus interest.
3. **Evidence:** a Hindsight search (well under a second) pulls last April's outcome. The knowledge bank confirms Murugan's small-enterprise certificate.
4. **Options:**
   - **Accept as-is:** unsafe.
   - **35% advance:** tight — lowest ₹6.45 lakh, no tax hit.
   - **Decline:** safe.
   - **Fault line:** 16.6% avoids the tax hit; 42.3% keeps the cash floor.
5. **Deeper review:** the two-sided CFO review runs in the background and appears when ready.
6. **Remember:** the committed decision goes into memory. Review jobs are scheduled for Days 30, 60 and 90.
7. **Learn:** at each review the outcome is checked against the bank and stored, and beliefs update with their history kept.

### Technical choices worth mentioning
- **Exact maths:** decimal throughout, verified by golden tests against hand-calculated cases (27.0 buffer days, −₹5,80,000 trough, 37.24% rate, ₹5,53,696 tax).
- **A strict line between AI and maths:** a Hindsight directive *and* our code stop the AI from computing figures. Any number in AI text that the calculator didn't produce is highlighted.
- **Memory never blocks the app:**
  - decisions save instantly and sync to Hindsight through a queue that survives restarts;
  - reads time out after 2 seconds and fall back to database records;
  - extractions that find no facts are retried automatically.
- **No echo chamber:** summaries and AI answers are never saved back as "evidence".
- **Decisions can't be rewritten:** the original expectation is frozen; outcomes are added on top.
- **Isolation and privacy:** one memory bank and one knowledge bank per business; personal and secret data redacted on write; an erasure path; a cross-business leak test that must find nothing.
- **Stack:** Python, FastAPI, SQLAlchemy, Postgres, Hindsight 1.3 (self-hosted, Docker), Ollama (qwen3 8B), Next.js / React, Docker Compose.

---

## Demo flow

**60-second centerpiece**

| Time | Shot |
|---|---|
| 0–10 s | Fresh session after a restart. Metro's February order in books-only view: profitable, looks safe. |
| 10–25 s | Switch to memory: Metro pays on Day 78, cash goes to −₹5.8 lakh on Day 50, the ₹5,53,696 tax hit appears. Citation chips open last April's outcome and Murugan's certificate. |
| 25–42 s | Options: as-is unsafe; 35% advance tight but no tax hit; decline safe. The fault line, and the two-sided review. |
| 42–52 s | Advance time: Metro switches to automated payments and pays in 42 days. The belief updates, history stays, and the next order gets "accept with a check" instead of "decline". |
| 52–60 s | The CA's view (no founder-only notes) and the fair-test scorecard. |

**Walkthrough after the 60 seconds:**
- July discount win (₹19,126 saved);
- the October GST block and the hold on the next Kaveri order;
- the 180-day GST alert;
- the hiring simulator;
- the weekly brief;
- a voice note;
- privacy and isolation checks;
- the app screens.

## Before recording

Show only what works on demo day.
- **As of 19 Dec:** the design is complete and verified, but most of it isn't built yet. Today the code has an older 13-week forecast and suggested fixes.
- **Needed for the 60-second centerpiece:** the build milestones M1–M4 (engine, data and seed, decision loop, live memory).
- **Two caveats to plan around:**
  - With local Ollama on this laptop, the two-sided review takes minutes. Run it before the shot, or point Hindsight at a hosted AI model for demo day.
  - The mockup screens still show the old Vardhan story and need updating to Apex.
