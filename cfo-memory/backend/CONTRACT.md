# CFO-Memory backend: shared build contract

Source of truth: `../DESIGN_SPEC.md` (v2). This file covers the shared base (FOUNDATION lane) that the feature lanes build on.

## Ground rules
- Python 3.12+, venv at `backend/.venv`. Do not install anything else (fastapi, pydantic v2, pydantic-settings, sqlalchemy 2.x, httpx, python-multipart, uvicorn are available).
- Tests use `unittest`. Run them from `backend/`:
  `.venv/bin/python -m unittest discover -s tests -p 'test_*.py'`.
  They run on in-memory SQLite with `FakeMemory`. They never need Postgres, Hindsight or Ollama.
- In tests, import helpers as `from helpers import make_test_app, make_org, make_member, auth_headers` (the `tests/` dir is on `sys.path` under discover).
- Money is always `decimal.Decimal`, quantised with `app.engine.money.q2` (0.01, ROUND_HALF_UP). Never use float. The API returns money as 2-dp strings (`"553696.00"`) and dates as ISO strings. "Day N" is the offset from `org.business_date`.
- No LLM ever computes a number. Narration comes from `app.narrator.templates` only.
- Nothing moves money or sends anything externally. Outbound things are `actions` that need approval. They are only rendered and logged.
- Every write also writes `audit_log` through `services.common.audit` in the same transaction.
- Any response that depends on memory includes `memory_status: ok|syncing|degraded` (use `services.common.memory_status`).
- Stub a P2 item with `raise not_implemented("feature")` from `app.api.errors` (AppError code `not_implemented`, status 501). Never skip one silently.

## Package map and ownership
- `app/engine/` (ENGINE lane, pure: no DB, network or FastAPI): money, types, cash, rollup, scenarios, profiles, buffer, arbitrage, statutory/{msme_payables,gst,labour}. Also `app/narrator/templates.py`.
- FOUNDATION lane: `app/config.py`, `app/main.py`, `app/db/*`, `app/api/deps.py`, `app/api/errors.py`, `app/api/schemas/common.py`, `app/api/legacy.py`, `app/memory/port.py`, `app/memory/fake.py`, `app/services/common.py`, `tests/helpers.py`.
- Feature lanes own `app/services/<x>.py`, `app/api/routers/<x>.py`, `app/workers/<x>.py` and `tests/test_<lane>_*.py`.
- Legacy code (`app/finance`, `app/workflows`, `app/storage`, `app/agent`, `app/mcp`, `app/memory/hindsight_client.py`, `app/api/service.py`) serves only `app/api/legacy.py`. Keep it working.

## app/config.py
A frozen dataclass `Settings`. Each field reads its env var when the object is built. The module-level instance is `settings`.

| field | env | default |
|---|---|---|
| database_url | DATABASE_URL | `sqlite:///./cfo_memory.db` |
| hindsight_base_url | HINDSIGHT_BASE_URL | `http://localhost:8888` |
| hindsight_api_key | HINDSIGHT_API_KEY | `""` |
| hindsight_enabled | HINDSIGHT_ENABLED | False |
| hindsight_read_timeout_s | HINDSIGHT_READ_TIMEOUT_S | 2 |
| hindsight_reflect_timeout_s | HINDSIGHT_REFLECT_TIMEOUT_S | 600 |
| workers_enabled | WORKERS_ENABLED | False |
| outbox_interval_s | OUTBOX_INTERVAL_S | 5 |
| blob_dir | BLOB_DIR | `./data/blobs` |
| demo_mode | DEMO_MODE | True |
| cors_origins | CORS_ORIGINS (comma list) | `["http://localhost:3000"]` |
| demo_mock_connectors, default_currency | (legacy) | True, `INR` |

Override settings in tests with `Settings(database_url="sqlite://", ...)`, or use `helpers.make_test_settings(**overrides)`.

## app/db
`models.py` defines the SQLAlchemy 2.0 `Base` and every table in spec §6.

**Helpers**
- `new_id(prefix)` returns `'{prefix}_{16 hex}'`.
- `slugify(text)`.
- `make_decision_id(on_date, title)` returns `'decision-{yyyy}-{mm}-{slug}'`.
- `utcnow()`.
- `MoneyType` is Numeric(18,2). It always returns a Decimal quantised to 0.01 and rejects float on bind.
- `RateType` is Numeric(12,6) returned as a Decimal.

**Common columns.** Every table has `created_at` and `updated_at` (UTC, timezone-aware). Every table except `orgs` and `users` has `org_id`. JSON columns use `sqlalchemy.JSON`. The engine's JSON serializer turns Decimal into str and date into ISO, but you should still pass `services.common.jsonable(...)` for safety.

| Class (table) | id prefix | Notable columns |
|---|---|---|
| Org (orgs) | org_ | name, slug, legal_form, jurisdiction, sector, currency, timezone, business_date, floor_days, fixed_monthly_outflow, credit_line_limit, credit_line_apr, tax_regime, profile JSON, memory_bank_id, knowledge_bank_id, status |
| User (users) | usr_ | name, email, phone, language |
| Member (members) | mem_ | org_id, user_id, role (founder/admin/ca/viewer/custom), access_tags JSON list, display_name, status (active/removed) |
| Invite (invites) | invt_ | email, role, access_tags, token, status, invited_by, expires_at |
| AuthSession (sessions); alias `Session` | ses_ | user_id, org_id, member_id, token (bearer), expires_at, revoked_at |
| Consent (consents) | cns_ | user_id, purpose, granted_at, withdrawn_at, text_version |
| ConfigValue (config_values) | cfg_ | org_id (NULL = global), key, value (text, a decimal string), effective_from, source |
| Counterparty (counterparties) | cp_ | name, aliases, tag, kind, gstin, mse_category, activity, udyam_document_id, written_agreement_days, do_not_chase, gst_holdback, contact JSON, language |
| Invoice (invoices) | inv_ | number, direction AR/AP, counterparty_id, issue_date, acceptance_date, due_date, subtotal, tax, total, paid_amount, paid_date, priority, documents JSON, dispute_status, hold_reason, gstr2b_status, itc_claimed (Money). Legacy-compat: discretionary, disputed, dispute_reason, behavioral_delay_days |
| CashEvent (cash_events) | ev_ | label, amount (signed), nominal_date, category, protected, discretionary, counterparty_id, invoice_id, status, landed_date, landed_amount, origin, origin_ref |
| BankLine (bank_lines) | bl_ | date, description, amount, balance_after, external_id (unique per org), matched_event_id, source_artifact_id |
| Encumbrance (encumbrances) | enc_ | kind, amount, as_of, source |
| SourceArtifact (source_artifacts) | art_ | sha256, kind, filename, blob_path, size_bytes, channel_mode, kb_document_id, status, errors JSON, uploaded_by |
| ReconciliationException | rex_ | kind, ref, detail, status |
| PaymentProfile (payment_profiles) | pp_ | counterparty_id, version, status, replaces_id, median_delay_days, p75_delay_days, condition_document, delay_with_document, delay_without_document (Decimal), sample JSON, drift JSON, source, statement, confidence |
| Promise (promises) | prm_ | counterparty_id, invoice_id, promised_date, amount, source, expires_on, status, note |
| Decision (decisions) | `decision-yyyy-mm-slug` (set it yourself) | category, title, status, stakes_level, counterparty_id, inputs JSON, criteria JSON, evaluation JSON, chosen_option_id, created_by, committed_by, committed_at |
| DecisionExpectation | dx_ | decision_id, thesis, assumptions JSON, alternatives_rejected JSON, urgency_context, projected JSON, agent_recommendation, review_dates JSON (immutable once committed) |
| DecisionOutcome | dout_ | decision_id, review_kind, actuals, variances, verdict JSON, summary, source (append-only) |
| ReviewJob (review_jobs) | rj_ | decision_id, kind, run_on, status, lease_until, attempts, idempotency_key (unique), last_error |
| Correction | cor_ | target_type, target_id, by_role, by_user_id, old JSON, new JSON, reason, hindsight_action |
| Action (actions) | act_ | kind, title, payload JSON, preview JSON, status, idempotency_key (unique), ref_type, ref_id, created_by, decided_by, decided_at, reason, result JSON, executed_at |
| DeepReview (deep_reviews) | dr_ | decision_id, question, level, status, result JSON, model, latency_ms, attempts, lease_until, last_error |
| Plan (plans) | pln_ | month 'YYYY-MM', title, status (not_sent/waiting_review/changes_requested/signed_off), items JSON, summary JSON, created_by, sent_at, reviewed_by, review_notes |
| ScheduledOccurrence | occ_ | on_date, kind, payload JSON, status (pending/applied), applied_at |
| MemoryOutbox (memory_outbox) | mob_ | bank_id, op, document_id, content, context, timestamp (ISO str), tags JSON, **`meta` attribute maps to the `metadata` column**, update_mode, status, attempts, next_attempt_at, lease_until, operation_id, memory_unit_count, last_error |
| MemoryLink | mlk_ | local_type, local_id, bank_id, document_id, memory_id, kb_document_id |
| FeedItem (feed_items) | fd_ | agent, title, body, ref_type, ref_id, occurred_at |
| Notification | ntf_ | user_id, title, body, ref_type, ref_id, read_at |
| AuditLog (audit_log) | aud_ | actor, action, target_type, target_id, summary, data JSON |
| ChatMessage (chat_messages) | chat_ | user_id, question, status (queued/running/done/failed), answer JSON, last_error |
| ApprovalAction (legacy_approval_actions) | lap_ | legacy only |

`session.py` provides:
- `make_engine(url)`. For `sqlite://` it uses StaticPool with check_same_thread off.
- `make_session_factory(engine)` (expire_on_commit=False).
- `SessionLocal`, bound only for the module-level app.
- `init_db(engine)`, which runs create_all.
- `get_session(request)`, a dependency that yields a Session from `app.state.session_factory`, commits on success and rolls back on error.
- `json_default`.

## app/api
**`errors.py`**
- `AppError(code, message, status=400, details=None)` is rendered as `{"error": {"code","message","details"}}`.
- `not_implemented(feature)` returns an AppError with status 501.
- `RequestValidationError` returns 422 with code `validation_error`.
- A plain `HTTPException` returns the same envelope and also keeps `detail`, which legacy clients use.

**`deps.py`**
- `get_session`.
- `get_memory` returns `app.state.memory`, a MemoryPort.
- `get_auth_session` maps the Bearer token to an AuthSession, or raises 401 with code `unauthorized`.
- `get_auth` returns the User.
- `get_org_member` uses the `org_id` path param and returns `(Org, Member)`. It raises 404 `not_found` if the caller is not an active member.
- `require_tag("Cash"|"Bank"|"Invoices"|"Payroll"|"Investors"|"Decisions")` returns `(Org, Member)` or raises 403 `forbidden`.
- `require_role(*roles)` returns `(Org, Member)` or raises 403.
- `ROLE_TAGS` maps roles to tags: founder and admin get all six; ca gets Cash, Bank, Invoices, Decisions; viewer gets Cash.
- `effective_tags(member)`: an explicit, non-empty `member.access_tags` overrides the role defaults.

**`schemas/common.py`**
- `Money`: an annotated Decimal that serialises as a 2-dp str. It accepts int or str and rejects float.
- `OptionalMoney`, `MemoryStatus`, `Page[T]` (`{items, next_cursor}`), `to_money_str(x)` and `iso(d)`.

**`legacy.py`**: an APIRouter with the old `/api/v1/tenants/{tenant_id}/...` routes (forecast, compare, playbooks, approvals decide, voip simulate-p2p, eval replay, memory, mcp servers), unchanged and backed by `CFOService`.

## Router conventions
- Each module in `app/api/routers/` defines `router = APIRouter()`. Paths are relative to `/api/v1`, for example `@router.get('/orgs/{org_id}/cash/forecast')`.
- `main.py` auto-discovers every non-underscore module that exposes an APIRouter `router` and includes it under `/api/v1`.
- If a module fails to import, the error is logged and listed in `/health` as `router_errors`, and the rest of the API still runs.
- Org routes depend on `require_tag(...)` (which includes the membership check) and raise errors via `AppError`.

## app/main.py
- `create_app(settings=None, memory=None)` sets `app.state.settings`, `engine`, `session_factory`, `memory`, `router_errors` and `routers_included` right away.
- The lifespan runs `init_db`. When `settings.workers_enabled` is set, it also calls `start(app)` on every `app/workers/*` module that has one, and `stop(app)` on shutdown. Both may be sync or async.
- Memory: when `hindsight_enabled` is set and `app.memory.adapter.HindsightHttpMemory` imports, `main.py` uses `HindsightHttpMemory.from_settings(settings)` if that method exists, otherwise `HindsightHttpMemory(base_url=, api_key=, read_timeout=, reflect_timeout=)`. In every other case it uses `FakeMemory()`.
- The module-level app is `app = create_app()`.
- `/health` returns `{status, db, memory: ok|degraded, outbox_pending, service, demo_mock_connectors, default_currency}`.

## app/memory
**`port.py`**
- `MemoryPort` is a runtime-checkable Protocol.
- Dataclasses:
  - `RetainItem(content, document_id, timestamp, context, tags: tuple, metadata: dict, update_mode)`
  - `RetainResult(operation_id)`
  - `MemoryHit(id, text, type, tags, occurred_start, document_id, proof_count, metadata)`
  - `ReflectResult(text, based_on_ids, structured, is_stale)`
  - `KBHit(document_id, title, text, score)`
  - `MentalModel(id, name, content, is_stale)`
- Exception: `MemoryUnavailable`.
- Helpers: `memory_bank_id(org_id)` returns `'msme:{org_id}'` and `knowledge_bank_id(org_id)` returns `'kb:{org_id}'`.

Methods:
- `ensure_banks(org_id, name)`
- `retain(bank_id, items, async_=True)`
- `recall(bank_id, query, tags=None, tags_match='any', types=None, max_tokens=2048, timeout=2.0)`
- `reflect(bank_id, query, response_schema=None, include_facts=True, timeout=600.0)`
- `kb_ingest(kb_id, document_id, filename, content: bytes, tags)`
- `kb_search(kb_id, query, timeout=2.0)`
- `curate(bank_id, memory_id, text=None, state=None, reason=None)`
- `memory_history(bank_id, memory_id)`
- `get_mental_model(bank_id, mm_id)`
- `operation_status(bank_id, operation_id)`
- `delete_bank(bank_id)`
- `health()`

**`fake.py`**: `FakeMemory`, deterministic and isolated per bank.
- **Storage.** Each document_id is one unit, with id `fm_<sha1>`. `update_mode='append'` concatenates onto the existing unit. Every retain returns an operation id that is immediately `completed`; an unknown operation id reports `failed`.
- **Recall.** Ranked by keyword overlap, newest first on ties. The query must match at least one token, unless it is empty. Invalidated units are skipped.
- **`tags_match`.** `any` and `all` include untagged units; `any_strict` and `all_strict` exclude them. Also exposed as `tags_match_ok`.
- **Reflect.** Lists the top 5 hits as `[id] text`. `structured` is `{answer, based_on}` when a schema is passed.
- **Knowledge base.** `kb_ingest` stores the utf-8 text and `kb_search` uses overlap scoring.
- **Curate.** Updates the text or state (`state='invalidated'` hides the unit) and appends to its history.
- **Test hooks.** `calls` is a list of `(method, kwargs)`; `calls_of(method)` filters it. `unavailable = True` makes every method raise `MemoryUnavailable` and makes `health()` return False. `set_mental_model(bank_id, MentalModel)` sets a model.

## app/services/common.py
- `audit(session, org_id, actor, action, target_type, target_id, summary, data=None)` adds and flushes an AuditLog row. `data` is made JSON-safe.
- `add_feed(session, org_id, agent, title, body, ref_type=None, ref_id=None, occurred_at=None)`
- `notify(session, org_id, user_id, title, body, ref_type=None, ref_id=None)`
- `enqueue_memory(session, org, op, document_id, content, context, timestamp, tags, metadata=None)` inserts a `MemoryOutbox` row with status `queued`.
  - `op` must be one of `retain`, `retain_append`, `curate`, `kb_ingest`, `reprocess`.
  - For `retain`, `retain_append` and `reprocess`, the tags need at least one `role:founder` or `role:ca` and at least one `record_kind:` tag; otherwise it raises ValueError.
  - `retain_append` sets `update_mode='append'`.
  - `kb_ingest` targets `org.knowledge_bank_id`. Every other op targets `org.memory_bank_id`.
  - `timestamp` accepts a date, datetime or ISO str. A date becomes `YYYY-MM-DDT12:00:00`.
- `validate_memory_tags(tags)`.
- `outbox_pending(session, org_id=None)` counts rows in queued, leased, sent or retry_wait.
- `memory_status(session, org, memory=None)` returns `degraded` if `memory.health()` fails, `syncing` if the org has unconfirmed outbox rows, and `ok` otherwise.
- `business_day(org, date)` returns an int, and `date_for_day(org, n)` returns a date.
- `load_config(session, key, on_date, org_id=None)` returns a Decimal from effective-dated `config_values`. An org-specific row wins over a global one. When no row matches, it falls back to these defaults:
  - `rbi_bank_rate` 0.055
  - `tax.sec115baa.{base 0.22, surcharge 0.10, cess 0.04}`
  - `tax.legacy.{base 0.30, surcharge 0, cess 0.04}`

  A group key such as `tax.sec115baa` returns a dict `{base, surcharge, cess}`. An unknown key raises KeyError.
- `jsonable(value)`.

## tests/helpers.py
- `make_test_app(**settings_overrides)` returns `(app, client: TestClient, session_factory, fake_memory)`. It uses in-memory SQLite, creates the tables, keeps workers off and uses FakeMemory.
- `make_test_settings(**overrides)`.
- `make_org(session, founder_name='Rajesh', commit=True, **kw)` returns an `OrgFixture(org, user, member, token)`, which you can unpack as a tuple.
  - It uses the Apex defaults: name 'Apex Precision Components Pvt Ltd', business_date 2027-02-05, fixed_monthly_outflow 1800000.00, floor_days 15, credit_line_apr 0.135, tax_regime 'sec115baa'. It sets memory_bank_id to 'msme:<id>' and knowledge_bank_id to 'kb:<id>'.
  - It also creates a founder member and a session token.
- `make_member(session, org, role='founder', name=None, access_tags=None)` returns `(user, member, token)`. It flushes but does not commit.
- `auth_headers(token)` returns `{"Authorization": "Bearer <token>"}`.

## Final route list (integration)

Regenerate with:
`.venv/bin/python -c "from app.main import app; print('\n'.join(sorted(p for p in app.openapi()['paths'])))"`.
Auth: every `/api/v1/orgs/{org_id}/...` route needs `Authorization: Bearer <token>` and returns 404 to a
non-member (cross-org isolation). Tag and role guards are listed in each lane's section of the build reports.

Generated from `app.main.app.openapi()`: 78 operations on 69 paths.

| Method | Path | Router tag | Summary |
|---|---|---|---|
| POST | `/api/v1/orgs` | onboarding | Create an org from onboarding answers (no auth: this is how a founder signs up). |
| GET | `/api/v1/orgs/{org_id}/actions` | actions | List Actions |
| POST | `/api/v1/orgs/{org_id}/actions` | actions | Create Action |
| GET | `/api/v1/orgs/{org_id}/actions/{action_id}` | actions | Get Action |
| POST | `/api/v1/orgs/{org_id}/actions/{action_id}/decide` | actions | Decide Action |
| GET | `/api/v1/orgs/{org_id}/agents` | team | Get Agents |
| POST | `/api/v1/orgs/{org_id}/brief/generate` | team | Post Generate Brief |
| GET | `/api/v1/orgs/{org_id}/brief/latest` | team | Get Latest Brief |
| POST | `/api/v1/orgs/{org_id}/calculators/arbitrage` | statutory | Calc Arbitrage |
| POST | `/api/v1/orgs/{org_id}/calculators/hire` | statutory | Calc Hire |
| POST | `/api/v1/orgs/{org_id}/calculators/msme-exposure` | statutory | Calc Msme Exposure |
| POST | `/api/v1/orgs/{org_id}/calls/{action_id}/result` | calls | Call Result |
| GET | `/api/v1/orgs/{org_id}/cash/buffer` | cash | Cash Buffer |
| GET | `/api/v1/orgs/{org_id}/cash/compare` | cash | Cash Compare |
| GET | `/api/v1/orgs/{org_id}/cash/forecast` | cash | Cash Forecast |
| GET | `/api/v1/orgs/{org_id}/cash/weekly` | cash | Cash Weekly |
| POST | `/api/v1/orgs/{org_id}/chat` | chat | Post Chat |
| GET | `/api/v1/orgs/{org_id}/chat/{chat_id}` | chat | Get Chat |
| POST | `/api/v1/orgs/{org_id}/clock/advance` | clock | Advance Clock |
| GET | `/api/v1/orgs/{org_id}/connections` | connectors | List Connections |
| DELETE | `/api/v1/orgs/{org_id}/connections/{provider}` | connectors | Disconnect |
| GET | `/api/v1/orgs/{org_id}/connections/{provider}` | connectors | Get Connection |
| POST | `/api/v1/orgs/{org_id}/connections/{provider}` | connectors | Connect |
| GET | `/api/v1/orgs/{org_id}/consents` | privacy | List Consents |
| POST | `/api/v1/orgs/{org_id}/consents` | privacy | Record Consent |
| POST | `/api/v1/orgs/{org_id}/corrections` | memory | Post Correction |
| GET | `/api/v1/orgs/{org_id}/counterparties/{cp_id}/belief` | memory | Get Belief |
| GET | `/api/v1/orgs/{org_id}/counterparties/{cp_id}/timeline` | memory | Get Timeline |
| GET | `/api/v1/orgs/{org_id}/decisions` | decisions | List Decisions |
| POST | `/api/v1/orgs/{org_id}/decisions` | decisions | Create Decision |
| GET | `/api/v1/orgs/{org_id}/decisions/{decision_id}` | decisions | Get Decision |
| PATCH | `/api/v1/orgs/{org_id}/decisions/{decision_id}` | decisions | Patch Decision |
| POST | `/api/v1/orgs/{org_id}/decisions/{decision_id}/commit` | decisions | Commit Decision |
| GET | `/api/v1/orgs/{org_id}/decisions/{decision_id}/deep-reviews` | deep-reviews | Get Deep Reviews |
| POST | `/api/v1/orgs/{org_id}/decisions/{decision_id}/deep-reviews` | deep-reviews | Post Deep Review |
| POST | `/api/v1/orgs/{org_id}/decisions/{decision_id}/evaluate` | decisions | Evaluate Decision |
| GET | `/api/v1/orgs/{org_id}/decisions/{decision_id}/plan.csv` | decisions | Day-by-day closing balance for one option (default: chosen, else recommended). |
| POST | `/api/v1/orgs/{org_id}/decisions/{decision_id}/review` | decisions | Review Decision |
| POST | `/api/v1/orgs/{org_id}/demo/reset` | demo | Demo Reset |
| POST | `/api/v1/orgs/{org_id}/erasure` | privacy | Step 1 (no action_id): create the pending dpdp_erasure approval. Step 2: {action_id, confirm: true}. |
| GET | `/api/v1/orgs/{org_id}/eval/report` | eval | Eval Report |
| GET | `/api/v1/orgs/{org_id}/feed` | team | Get Feed |
| GET | `/api/v1/orgs/{org_id}/home` | home | Get Home |
| POST | `/api/v1/orgs/{org_id}/imports` | imports | Create Import |
| POST | `/api/v1/orgs/{org_id}/invites` | members | Create Invite |
| GET | `/api/v1/orgs/{org_id}/members` | members | List Members |
| PATCH | `/api/v1/orgs/{org_id}/members/{member_id}` | members | Patch Member |
| GET | `/api/v1/orgs/{org_id}/memory/status` | memory | Get Memory Status |
| POST | `/api/v1/orgs/{org_id}/messages` | messages | Post Message |
| GET | `/api/v1/orgs/{org_id}/notifications` | team | Get Notifications |
| POST | `/api/v1/orgs/{org_id}/notifications/{notification_id}/read` | team | Read Notification |
| GET | `/api/v1/orgs/{org_id}/plans` | plans | Get Plans |
| POST | `/api/v1/orgs/{org_id}/plans` | plans | Post Plan |
| GET | `/api/v1/orgs/{org_id}/plans/{plan_id}` | plans | Get One Plan |
| POST | `/api/v1/orgs/{org_id}/plans/{plan_id}/review` | plans | Post Review Plan |
| POST | `/api/v1/orgs/{org_id}/plans/{plan_id}/send` | plans | Post Send Plan |
| GET | `/api/v1/orgs/{org_id}/profile` | onboarding | Get Profile |
| PATCH | `/api/v1/orgs/{org_id}/profile` | onboarding | Patch Profile |
| GET | `/api/v1/orgs/{org_id}/receivables` | collections | List Receivables |
| POST | `/api/v1/orgs/{org_id}/receivables/{invoice_id}/call-drafts` | collections | Call Draft |
| POST | `/api/v1/orgs/{org_id}/receivables/{invoice_id}/hold` | collections | Hold Invoice |
| POST | `/api/v1/orgs/{org_id}/receivables/{invoice_id}/message-drafts` | collections | Message Draft |
| POST | `/api/v1/orgs/{org_id}/receivables/{invoice_id}/release` | collections | Release Invoice |
| GET | `/api/v1/orgs/{org_id}/runway` | onboarding | Get Runway |
| GET | `/api/v1/orgs/{org_id}/statutory/alerts` | statutory | Statutory Alerts |
| GET | `/api/v1/connectors` | connectors | List Connectors |
| POST | `/api/v1/demo/login` | demo | Demo Login |
| POST | `/api/v1/demo/seed` | demo | Demo Seed |
| POST | `/api/v1/invites/{token}/accept` | members | Accept an invite. Signed-in callers join as themselves; others get a new user and token. |
| POST | `/api/v1/tenants/{tenant_id}/approvals/{action_id}/decide` | legacy | Decide Approval |
| GET | `/api/v1/tenants/{tenant_id}/compare` | legacy | Get Compare |
| GET | `/api/v1/tenants/{tenant_id}/eval/replay` | legacy | Get Eval Replay |
| GET | `/api/v1/tenants/{tenant_id}/forecast` | legacy | Get Forecast |
| GET | `/api/v1/tenants/{tenant_id}/mcp/servers` | legacy | List Mcp Servers |
| GET | `/api/v1/tenants/{tenant_id}/memory` | legacy | Get Memory Evidence |
| GET | `/api/v1/tenants/{tenant_id}/playbooks` | legacy | Get Playbooks |
| POST | `/api/v1/tenants/{tenant_id}/voip/simulate-p2p` | legacy | Simulate Voip P2P |
| GET | `/health` |  | Health |

## Integration changes (made by the integrator)

- `app.services.action_registry.load_handlers()` now imports every handler module listed in
  `HANDLER_MODULES` (`decisions` -> `commit_decision`, `memory_service` -> `belief_correction`,
  `privacy` -> `dpdp_erasure`), so approvals work even when no router imported those modules first.
- Decisions: a `credit_order` cost may reference an already-booked cash event,
  `inputs.costs: [{"event_id": "<cash_event id>"}]` (the seed books the Murugan AP invoice).
  `services.decisions.order_baseline()` removes those events from the baseline so options add them
  back: accept/advance include the cost, decline drops it (G6b: decline Rs 16,20,000 safe). On commit
  the booked row is reused (no duplicate) and cancelled if the chosen option drops it. Open MSE
  payables already booked are also included in the statutory check automatically
  (`_booked_mse_payables`), so an option that breaks a booked 43B(h) due date shows the tax hit.
  `plan.csv` uses the same baseline.
- Demo clock (`services.clock`) now applies the seed's Q5 occurrence kinds:
  `invoice_issued` (creates the invoice and its expected cash event; idempotent on number),
  `ca_correction` (through `memory_service.apply_correction` as the org's CA), and payments matched by
  `invoice_number`. An AR receipt re-derives that customer's payment profile (new version, old one
  `replaced`, history kept) per §9.2.
- `app.workers.scheduler.run_once` also runs the idempotent alert sweeps
  (`services.alerts.run_sweeps`, then `services.statutory.sweep_statutory`) per org after due reviews.
- New `tests/test_e2e_apex.py`: seed -> home -> compare -> Q4 decision (criteria-first, evaluate,
  commit, approve via `/actions/{id}/decide`) -> outbox tags -> belief -> clock into Q5 (ERP
  invoices/payments, CA correction, d30/d60/d90 reviews) -> profile v2 with v1 kept; CA lens
  (`all_strict` + `role:ca`) hides founder-only memories; cross-org 404s; scheduler sweeps idempotent;
  restart on the same SQLite file reproduces the Q4 evaluation exactly.

## Known gaps (collected from every lane)

Foundation
- No Alembic migrations: `init_db` runs `create_all` (fine for SQLite/Postgres in the hackathon).
- `enqueue_memory` validates role/record_kind tags only for `retain`, `retain_append`, `reprocess`;
  `curate` and `kb_ingest` rows are not tag-checked.
- FakeMemory ignores timeouts and `include_facts`; recall types default to `world` unless
  `metadata['type']` is set. In-memory test engines are not disposed (ResourceWarning noise only).
- Legacy `Tenant`, `SourceFile`, `LedgerTransaction` models were removed; legacy-compat fields remain on
  `Invoice` and a legacy `ApprovalAction` (table `legacy_approval_actions`) keeps the legacy tests green.

Engine
- GST IMS pending alerts and Rule 88D notices are P2 stubs (`not_implemented`, 501).
- Sec 43B(h) 14-days-before-due alerts and Rule 37 Day-166 scheduling are left to services/workers.
- Labour Code hiring cost: PF wage ceiling and state rules not applied; gratuity is an accrued
  liability, not monthly cash (flagged for CA validation).
- Fault line `no_statutory_risk_pct` = "no negative day anywhere" (stricter than "on the due day";
  equal for G6b). Unknown tax regime -> upper (legacy 31.2%) hit with `verified=False`; callers use
  `tax_hit_range()` for the range.
- Overdue outflows go to Day 0; overdue inflows without a profile/promise go to
  `overdue_unscheduled` in both modes. Series is days 0..91 inclusive (92 points).
- Downside (p75) mode exists but no option builder uses it.
- Recommendation rule differs between `engine.scenarios.recommend` (returns decline for Q4) and
  `services.decisions.recommend_option` (decline/defer only as fallback, returns `advance_35`). The API
  uses the decisions rule; the engine golden test still asserts the engine rule.

Cash / statutory
- Sec 16(4) cut-off and Rule 88D notices are not emitted as alerts; IMS pending comes only from
  `invoice.gstr2b_status == 'ims_pending'`.
- The GST guardian does not persist `gst_holdback`; blocked ITC is not injected into the projection.
- The arbitrage calculator's floor check uses the memory-curve lowest without modelling the draw and
  repayment (use `early_pay` decisions for the full §8.3 gate).
- MSME April-window CA flag only on the calculator. GET forecast/compare/weekly do not audit-log.

Decisions
- `debt` has no option builder (501 unless `inputs.options` are given).
- After the Day-90 review with missing evidence the founder is notified; no structured self-report endpoint.
- Deja vu `breached_floor` relies on reconciled bank lines and has no dedicated test.
- The clock does not apply supplier (outflow) payment occurrences; a payment without invoice/event
  id matches the oldest expected inflow for the counterparty or decision. The demo seed schedules no
  receipt for the Q4 order itself, so Q4 reviews end `partially_verified` in the demo timeline.

Memory
- Outbox completion is confirmed by polling operations only (no §11.5 webhook).
- Zero-fact reprocess depends on Hindsight `result_metadata` unit counts, which may be absent.
- `kb_ingest` over HTTP accepts UTF-8 text only; binary PDFs (multipart `/files/ingest`) go dead.
- `POST /corrections` applies immediately (Action recorded as executed); the approval-path handler is
  registered but not used by that endpoint.
- Postgres `FOR UPDATE SKIP LOCKED` lease path is untested (SQLite in tests).
- No route for org-level mental models; belief-card history covers the top observation only.
- Belief cards recall `types=['observation']` only, so CA-tagged `world` memories (e.g. the Kaveri GST
  record) do not appear on the CA belief card; they do appear in CA chat/recall.

Collections
- `POST /messages` answers receivables/cash intents deterministically; no full chat/deep-review
  pipeline; JSON base64 audio only, voice blobs not written to `blob_dir`.
- Holds are per invoice (`Counterparty.do_not_chase` untouched); no endpoint to accept/reject a
  pending `owner_set` profile; handler failures mark the action `failed` without a savepoint; the
  `edited` status is not persisted; the CA cannot approve actions.

Team / home / plans / brief
- Feed cursor is an offset string. `GET /brief/latest` is 404 until a brief is generated.
- (The team lane's full report was truncated in the integrator's input; see the lane modules'
  docstrings for remaining notes.)

Demo / onboarding / connectors / imports / chat / deep review / privacy
- All 56 connectors are `mode: fixture` (deterministic fixture sync, stored on `org.profile`).
- Chat uses keyword intent rules; LLM tier-2 eval ablation is not part of the default report.
- Deep reviews run inline/queued via `app.workers.deep_review` (workers off in tests).
- Workers (`outbox_worker`, `scheduler`, `deep_review`) only start when `WORKERS_ENABLED=true`;
  the scheduler loop itself is not exercised in tests (its `run_once` is).
- The reports of these lanes were not part of the integrator's input; gaps above come from the code.
