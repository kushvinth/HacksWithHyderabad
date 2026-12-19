# CFO-Memory security

This document covers how CFO-Memory protects tenant financial data, what it deliberately cannot do, and how to report a vulnerability. Operational steps (rotation, backups) are in [`RUNBOOK.md`](RUNBOOK.md). Design detail is in `DESIGN_SPEC.md` §18.

## Threat model summary

Assets: an MSME's bank lines, invoices, payables, payroll figures, decision history, and the memory derived from them.

| Threat | Main control |
|---|---|
| One org reading another org's data | Server-side membership check on every `/orgs/{org_id}` route; one memory bank pair per org; isolation tests in CI |
| Stolen or leaked session token | Bearer tokens with a TTL, revocation on logout, rate limiting |
| Agent or LLM taking a harmful action | No money movement and no external sends; every outbound step is an approval-gated `action` |
| LLM inventing numbers | All figures come from the deterministic `Decimal` engine; narration uses fixed templates |
| Secrets or identifiers leaking into memory or logs | Retention allowlist, Memory Defense redaction, log hygiene |
| Prompt injection via uploaded documents | Documents are data for the engine and memory; they cannot trigger actions, and every action needs a human approval |
| Unlicensed investment advice | SEBI directive and keyword pre-filter |
| Abuse / brute force | Per-client rate limit (`RATE_LIMIT_PER_MINUTE`) |

Out of scope for the app itself: TLS termination, network firewalling, host hardening and database encryption at rest. Provide these in the deployment (reverse proxy, private network, encrypted volumes).

## Authentication and sessions

- Clients send `Authorization: Bearer <token>`. Tokens are random, stored in the `sessions` table with `expires_at` and `revoked_at`.
- Sessions expire after `SESSION_TTL_HOURS` (default 12). `POST /auth/logout` revokes the current token immediately; `GET /auth/me` returns who the token belongs to.
- Invites carry a single-use token with an expiry. Accepting one creates a membership with the role and access tags set by the inviter.
- Demo login (`POST /api/v1/demo/login`) and demo seed exist only when `DEMO_MODE=true`. With `ENVIRONMENT=prod` the app refuses to start if `DEMO_MODE=true`, so demo credentials cannot reach production by mistake.

## Tenant isolation

- Every `/api/v1/orgs/{org_id}/...` request resolves membership server-side from the token. A non-member gets `404`, so org IDs cannot be enumerated.
- Within an org, roles and access tags gate each area. Founder and admin see all tags (Cash, Bank, Invoices, Payroll, Investors, Decisions); CA sees Cash, Bank, Invoices, Decisions; viewer sees Cash. Managing members and connections needs founder or admin.
- Hindsight bank IDs are derived from the org only. Each org has its own bank pair. Tags filter within a bank; they are never the tenant boundary.
- A CI test retains memories in org A using names that also exist in org B (for example "HDFC Bank") and queries as org B. It must find 0 recalls, 0 knowledge-base hits and 0 citations.

## Approvals, not money movement

- CFO-Memory never moves money, files returns or sends messages to counterparties by itself.
- Anything outbound (reminders, calls, counter-offers, GST holdback notices, lender packets, plan sends, DPDP erasure) is stored as an `action` with a preview of its cash effect and status `pending`. A permitted member must approve it. Approved actions are rendered and logged; delivery stays with the human.
- Every write also writes an `audit_log` row in the same transaction (actor, action, target, summary).

## Secrets handling

- All secrets come from environment variables: `POSTGRES_PASSWORD`, `DATABASE_URL`, `HINDSIGHT_API_KEY`, `HINDSIGHT_API_LLM_API_KEY`, provider keys and Langfuse keys. None are stored in the database or in memory banks.
- `.env` is for local use and must not be committed; `.env.example` holds placeholders only. In staging and prod, inject secrets from your platform's secret manager.
- Logs never contain raw document text, PAN or tokens. Use `LOG_FORMAT=json` and ship logs to a store with access control.
- Rotation procedures are in `RUNBOOK.md`.

## Memory Defense

- What is retained is an allowlist: decision theses, outcomes and curated beliefs. Raw bank lines and invoices, simulations, briefs, reflect answers, chat replies and secrets are never retained.
- Memory Defense redacts on write as a second layer (for example a pasted PAN or API key). It is enabled when a bank is created and does not apply retroactively, so it must be on before data is ingested.
- Memory writes go through the `memory_outbox` table, so every retained item has a matching row in Postgres that can be audited.
- Members can curate memory: correct a unit's text or invalidate it. Invalidated units are excluded from recall and the change is kept in the unit's history.

## DPDP Act: consent and erasure

- Consent is recorded (purpose, text version, timestamps) before financial data or voice notes are ingested, and can be withdrawn.
- Erasure is a two-step `dpdp_erasure` action: `POST /api/v1/orgs/{org_id}/erasure` creates a pending approval; a second call with `{action_id, confirm: true}` executes it.
- Execution hard-deletes both Hindsight banks through the core API, deletes the org's Postgres rows and blobs, then runs a post-delete check that must return zero hits and records it in the audit log.
- Erasure removes live data only. Backups taken before it still contain the org; expire backups on a schedule that matches your retention policy.

## SEBI boundary

- CFO-Memory is a cash-flow and working-capital tool, not an investment adviser. A priority-100 directive and a keyword pre-filter refuse requests for stock, mutual fund or securities advice.
- Every AI output is stored next to the human's final decision, so it is always clear who decided.

## Reporting a vulnerability

Please report security issues privately, not in a public issue. Contact the maintainers through the repository's private security advisory ("Report a vulnerability" on the GitHub Security tab) with:

- what you found and its impact,
- steps to reproduce (an `X-Request-ID` from an affected response helps),
- whether any real tenant data was involved.

We aim to acknowledge reports within 3 working days. Test only against your own deployment or demo data, never against another organisation's data.
