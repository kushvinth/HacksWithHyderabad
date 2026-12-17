---
name: hindsight-memory
description: Hindsight retain, recall, and reflect rules, tenant isolation, and provenance requirements.
---

# Hindsight Experiential Memory Rules

- **Single Memory System:** Hindsight is the ONLY long-term experiential memory layer. Do NOT add Mem0, Supermemory, Graphiti, Cognee, or Letta.
- **Tenant Isolation:** Every business uses an isolated Hindsight memory bank (`cfo-memory-{tenant_id}`). Never share banks across tenants.
- **What to Retain (`retain`):**
  - Verified business facts (typical customer collection delays, supplier terms, seasonality, recurring fixed costs).
  - Decisions (proposed intervention, owner accept/reject/edit, rationale).
  - Verified outcomes (actual receipt/payment dates, forecast-vs-actual variance, whether action helped).
  - Provenance (`source_record_ids`, timestamps, `verification_status`).
- **Never Retain:** Bank credentials, OAuth tokens, API secrets, or raw bulk transaction/mailbox dumps.
- **Recall & Reflect:** Call `recall()` / `reflect()` before generating recommendations, surface influencing memories in the UI, and allow newer verified facts to supersede stale assumptions.
