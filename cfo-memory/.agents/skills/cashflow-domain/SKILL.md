---
name: cashflow-domain
description: Working-capital and 13-week cash-flow domain definitions, assumptions, and arithmetic invariants for Indian MSMEs.
---

# Cashflow Domain Invariants

- **Persona:** Owner-operator or finance/admin manager at a 2–15 person business without a full-time CFO.
- **Currency & Arithmetic:** Always use `decimal.Decimal` with explicit `currency` code (default `INR`) and 2-decimal quantization (`ROUND_HALF_UP`). Never use binary floats.
- **13-Week Window:** Week 1 starts on the `as_of_date` week boundary. Every forecast emits weeks `1..13` with `opening_cash`, `inflows`, `outflows`, `net_change`, and `closing_cash`.
- **Shortfall Definition:** First week where `closing_cash < min_cash_reserve` (or `< 0`).
- **Scenarios:** Always compute `base`, `downside`, and `upside` deterministically from explicit parameters (`collection_rate`, `inflow_delay_weeks`, `discretionary_deferral`).
