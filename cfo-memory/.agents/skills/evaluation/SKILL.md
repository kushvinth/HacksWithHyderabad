---
name: evaluation
description: Anti-leakage chronological replay benchmark comparing Stateless LLM, RAG, and LangGraph + Hindsight.
---

# Chronological Replay Evaluation

- **Dataset:** 6–12 months of synthetic Indian MSME transactions with >= 20 sequential chronological events (late payments, partial payments, GST/seasonal spikes, vendor-term changes, owner decisions, verified outcomes).
- **Zero Leakage:** At replay timestamp `T`, mask all PostgreSQL rows and Hindsight memories created after `T`.
- **Comparisons:** Baseline A (Stateless LLM) vs. Baseline B (Conventional RAG) vs. Candidate (LangGraph + Deterministic Tools + Hindsight).
- **Metrics:** Exact balance/AR/AP match (`100%`), forecast `MAE`/`WAPE`, shortfall warning lead time, driver accuracy, recall accuracy, stale-fact correction rate, % evidence-backed recommendations, and unapproved write count (`0`).
