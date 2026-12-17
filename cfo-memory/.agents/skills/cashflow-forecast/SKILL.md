---
name: cashflow-forecast
description: Deterministic 13-week cash forecast calculations and scenario modeling rules.
---

# Deterministic 13-Week Forecast Rules

- All arithmetic MUST run in deterministic Python functions using `decimal.Decimal`. Never ask an LLM to sum balances or predict weekly numbers.
- **Formula per week:** `closing_cash = opening_cash + expected_inflows - expected_outflows`.
- **Sparse History Rule:** When historical data is limited, present explicit `base` / `downside` / `upside` assumption bands rather than pretending to have a trained ML forecast.
- **Drivers:** Rank shortfall drivers by quantified rupee/currency impact (`overdue_receivables`, `clustered_payables`, `recurring_burn_creep`, `collection_delay`).
