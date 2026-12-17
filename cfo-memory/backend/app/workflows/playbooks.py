from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

from app.finance.engine import (
    InvoiceRecord,
    ScenarioForecast,
    build_13_week_forecast,
    compute_cash_position,
    compute_receivables_aging,
    q2,
    simulate_discount_vs_stretch,
    split_dispute_and_late_ar,
)
from app.memory.hindsight_client import HindsightAdapter, MemoryEpisode
from app.storage.repository import TenantState, TenantStore

VALID_APPROVAL_STATUSES = frozenset({"pending_approval", "approved", "rejected"})
EARLY_PAY_DISCOUNT_PCT = Decimal("1.5")
AP_STRETCH_FRACTION = Decimal("0.50")


def serialize_scenario(forecast: ScenarioForecast) -> dict[str, object]:
    """Serialize a ScenarioForecast into JSON-safe Decimal string fields."""
    return {
        "first_shortfall_week": forecast.first_shortfall_week,
        "lowest_closing_cash": str(q2(forecast.lowest_closing_cash)),
        "min_cash_reserve": str(q2(forecast.min_cash_reserve)),
        "weeks": [
            {
                "week": w.week,
                "week_start": w.week_start.isoformat(),
                "week_end": w.week_end.isoformat(),
                "opening_cash": str(q2(w.opening_cash)),
                "inflows": str(q2(w.inflows)),
                "outflows": str(q2(w.outflows)),
                "net_change": str(q2(w.net_change)),
                "closing_cash": str(q2(w.closing_cash)),
            }
            for w in forecast.weeks
        ],
    }


def _collect_memory_episodes(
    tenant_id: str,
    hindsight: HindsightAdapter,
) -> tuple[list[MemoryEpisode], list[dict[str, object]]]:
    """Fetch active episodes for forecasting and full active+superseded evidence trail."""
    reflection = hindsight.reflect(
        tenant_id,
        "What customer payment delays, invoice disputes, and vendor stretch policies affect cash inflows?",
        include_superseded=False,
    )
    active_raw = hindsight.recall(tenant_id, "", limit=50, include_superseded=False)
    all_raw = hindsight.recall(tenant_id, "", limit=50, include_superseded=True)

    active_episodes: list[MemoryEpisode] = list(active_raw)
    seen_active = {(ep.fact_key, ep.content) for ep in active_episodes}

    supporting = reflection.get("supporting_episodes", [])
    if isinstance(supporting, list):
        for item in supporting:
            if not isinstance(item, dict) or bool(item.get("superseded", False)):
                continue
            key = (item.get("fact_key"), str(item.get("content", "")))
            if key not in seen_active:
                raw_meta = item.get("metadata")
                meta = {str(k): str(v) for k, v in raw_meta.items()} if isinstance(raw_meta, dict) else {}
                raw_src = item.get("source_record_ids")
                sources = tuple(str(s) for s in raw_src) if isinstance(raw_src, list) else ()
                active_episodes.append(
                    MemoryEpisode(
                        bank_id=str(reflection.get("bank_id", f"cfo-memory-{tenant_id}")),
                        content=str(item.get("content", "")),
                        metadata=meta,
                        source_record_ids=sources,
                        fact_key=str(item["fact_key"]) if item.get("fact_key") is not None else None,
                        superseded=False,
                    )
                )
                seen_active.add(key)

    evidence_list: list[dict[str, object]] = []
    seen_evidence: set[tuple[str | None, str, bool]] = set()

    for ep in active_episodes + [e for e in all_raw if e.superseded]:
        dedup_key = (ep.fact_key, ep.content, ep.superseded)
        if dedup_key in seen_evidence:
            continue
        seen_evidence.add(dedup_key)
        evidence_list.append(
            {
                "content": ep.content,
                "source_record_ids": list(ep.source_record_ids),
                "fact_key": ep.fact_key or "general:memory",
                "superseded": ep.superseded,
                "timestamp": ep.created_at.isoformat(),
            }
        )

    return active_episodes, evidence_list


def apply_memory_to_invoices(
    invoices: list[InvoiceRecord],
    active_episodes: list[MemoryEpisode],
) -> list[InvoiceRecord]:
    """Apply active Hindsight delay overrides and dispute flags without mutating stored records."""
    delay_overrides: dict[str, int] = {}
    disputed_invoice_ids: set[str] = set()

    for ep in active_episodes:
        if ep.superseded:
            continue
        fact_key = ep.fact_key or ""
        if fact_key.startswith("customer:") and fact_key.endswith(":delay"):
            counterparty = fact_key[len("customer:") : -len(":delay")]
            raw_delay = ep.metadata.get("delay_days")
            if raw_delay is not None and counterparty not in delay_overrides:
                try:
                    delay_overrides[counterparty] = int(raw_delay)
                except ValueError:
                    pass
        elif fact_key.startswith("invoice:") and fact_key.endswith(":dispute"):
            invoice_id = fact_key[len("invoice:") : -len(":dispute")]
            disputed_invoice_ids.add(invoice_id)

    adjusted: list[InvoiceRecord] = []
    for inv in invoices:
        if inv.direction == "AR" and inv.outstanding > Decimal("0.00"):
            new_delay = delay_overrides.get(inv.counterparty, inv.behavioral_delay_days)
            new_disputed = inv.disputed or (inv.invoice_id in disputed_invoice_ids)
            adjusted.append(
                replace(
                    inv,
                    behavioral_delay_days=new_delay,
                    disputed=new_disputed,
                )
            )
        else:
            adjusted.append(inv)
    return adjusted


def compute_forecast_comparison(
    state: TenantState,
    hindsight: HindsightAdapter,
) -> dict[str, object]:
    """Compare Day-1 stateless forecast vs Day-30 Hindsight-adjusted forecast."""
    cash = compute_cash_position(
        state.opening_cash,
        state.transactions,
        state.as_of_date,
        state.currency,
    )
    aging = compute_receivables_aging(
        state.invoices,
        state.as_of_date,
        state.currency,
    )

    nominal_invoices = [
        replace(inv, behavioral_delay_days=0, disputed=False, dispute_reason="")
        for inv in state.invoices
    ]
    without_scenarios = build_13_week_forecast(
        as_of_date=state.as_of_date,
        opening_cash=cash,
        invoices=nominal_invoices,
        recurring_items=state.recurring,
        min_cash_reserve=state.min_cash_reserve,
        currency=state.currency,
    )

    active_episodes, memory_evidence = _collect_memory_episodes(state.tenant_id, hindsight)
    memory_invoices = apply_memory_to_invoices(state.invoices, active_episodes)
    with_scenarios = build_13_week_forecast(
        as_of_date=state.as_of_date,
        opening_cash=cash,
        invoices=memory_invoices,
        recurring_items=state.recurring,
        min_cash_reserve=state.min_cash_reserve,
        currency=state.currency,
    )

    queues = split_dispute_and_late_ar(
        memory_invoices,
        state.as_of_date,
        state.currency,
    )

    return {
        "tenant_id": state.tenant_id,
        "as_of_date": state.as_of_date.isoformat(),
        "currency": state.currency,
        "cash_position": str(q2(cash)),
        "min_cash_reserve": str(q2(state.min_cash_reserve)),
        "ar_aging": {k: str(q2(v)) for k, v in aging.items()},
        "without_memory": serialize_scenario(without_scenarios["base"]),
        "with_memory": serialize_scenario(with_scenarios["base"]),
        "dispute_queue": [
            {
                "invoice_id": inv.invoice_id,
                "counterparty": inv.counterparty,
                "outstanding": str(inv.outstanding),
                "dispute_reason": inv.dispute_reason or "Dispute hold",
            }
            for inv in queues["disputed"]
        ],
        "overdue_collectible": [
            {
                "invoice_id": inv.invoice_id,
                "counterparty": inv.counterparty,
                "outstanding": str(inv.outstanding),
                "behavioral_delay_days": inv.behavioral_delay_days,
                "due_date": inv.due_date.isoformat(),
            }
            for inv in queues["overdue_collectible"]
        ],
        "memory_evidence": memory_evidence,
    }


def _approval_status_for(state: TenantState, action_id: str) -> str:
    for entry in state.approvals:
        if entry.get("action_id") == action_id:
            status = str(entry.get("status", "pending_approval"))
            if status in VALID_APPROVAL_STATUSES:
                return status
    return "pending_approval"


def _recall_note(hindsight: HindsightAdapter, tenant_id: str, query: str, fallback: str) -> str:
    hits = hindsight.recall(tenant_id, query, limit=1, include_superseded=False)
    if hits:
        return hits[0].content
    return fallback


def generate_survival_playbooks(
    state: TenantState,
    hindsight: HindsightAdapter,
) -> dict[str, object]:
    """Deterministically rank 3 counterfactual cash-survival playbooks using Decimal math."""
    cash = compute_cash_position(
        state.opening_cash,
        state.transactions,
        state.as_of_date,
        state.currency,
    )
    active_episodes, _ = _collect_memory_episodes(state.tenant_id, hindsight)
    memory_invoices = apply_memory_to_invoices(state.invoices, active_episodes)
    with_base = build_13_week_forecast(
        as_of_date=state.as_of_date,
        opening_cash=cash,
        invoices=memory_invoices,
        recurring_items=state.recurring,
        min_cash_reserve=state.min_cash_reserve,
        currency=state.currency,
    )["base"]
    baseline_lowest = q2(with_base.lowest_closing_cash)

    queues = split_dispute_and_late_ar(memory_invoices, state.as_of_date, state.currency)
    collectible = sorted(
        queues["overdue_collectible"],
        key=lambda inv: (-inv.outstanding, inv.due_date, inv.invoice_id),
    )
    if not collectible:
        collectible = sorted(
            [
                inv
                for inv in memory_invoices
                if inv.direction == "AR" and not inv.disputed and inv.outstanding > Decimal("0.00")
            ],
            key=lambda inv: (-inv.outstanding, inv.due_date, inv.invoice_id),
        )
    ar_target = collectible[0] if collectible else None

    discretionary_aps = sorted(
        [
            inv
            for inv in memory_invoices
            if inv.direction == "AP" and inv.discretionary and inv.outstanding > Decimal("0.00")
        ],
        key=lambda inv: (-inv.outstanding, inv.due_date, inv.invoice_id),
    )
    ap_target = discretionary_aps[0] if discretionary_aps else None

    ar_amount = ar_target.outstanding if ar_target is not None else Decimal("0.00")
    ap_stretch_amount = q2(ap_target.outstanding * AP_STRETCH_FRACTION) if ap_target is not None else Decimal("0.00")

    sim = simulate_discount_vs_stretch(
        ar_target_amount=ar_amount,
        early_discount_pct=EARLY_PAY_DISCOUNT_PCT,
        ap_stretch_amount=ap_stretch_amount,
        baseline_lowest_cash=baseline_lowest,
    )

    voip_projected = q2(baseline_lowest + ar_amount)
    ar_label = f"{ar_target.counterparty} ({ar_target.invoice_id})" if ar_target else "Overdue AR"
    ap_label = f"{ap_target.counterparty} ({ap_target.invoice_id})" if ap_target else "Discretionary AP"

    voip_note = _recall_note(
        hindsight,
        state.tenant_id,
        f"{ar_target.counterparty if ar_target else 'Apex Retail'} delay",
        "Hindsight: Verify customer P2P schedule before Week 3 cash trough.",
    )
    discount_note = _recall_note(
        hindsight,
        state.tenant_id,
        "payroll gst priority policy",
        "Hindsight: Payroll & GST statutory outflows are protected; accelerate AR inflows first.",
    )
    stretch_note = _recall_note(
        hindsight,
        state.tenant_id,
        f"{ap_target.counterparty if ap_target else 'Cloud GPU Host'} stretch",
        "Hindsight: Discretionary vendor split approved previously without penalty.",
    )

    candidates: list[dict[str, object]] = [
        {
            "action_id": "act_voip_101",
            "kind": "voip_p2p_call",
            "title": f"VoIP P2P Call · {ar_label}",
            "rationale": (
                f"Place human-approved Hindi/English VoIP Promise-to-Pay call on {ar_label} "
                f"for {state.currency} {ar_amount} before payroll & statutory outflows."
            ),
            "expected_impact": str(q2(ar_amount)),
            "projected_lowest_cash": str(voip_projected),
            "status": _approval_status_for(state, "act_voip_101"),
            "requires_human_approval": True,
            "memory_note": voip_note,
        },
        {
            "action_id": "act_discount_101",
            "kind": "early_pay_discount",
            "title": f"Offer {EARLY_PAY_DISCOUNT_PCT}% Early-Pay Discount · {ar_target.invoice_id if ar_target else 'AR'}",
            "rationale": (
                f"Offer {EARLY_PAY_DISCOUNT_PCT}% early-settlement rebate ({state.currency} {sim['discount_cost']} cost) "
                f"to collect net {state.currency} {sim['net_ar_boost']} immediately."
            ),
            "expected_impact": str(sim["net_ar_boost"]),
            "projected_lowest_cash": str(sim["with_discount_lowest_cash"]),
            "status": _approval_status_for(state, "act_discount_101"),
            "requires_human_approval": True,
            "memory_note": discount_note,
        },
        {
            "action_id": "act_stretch_204",
            "kind": "stretch_discretionary_ap",
            "title": f"Defer 50% Discretionary AP · {ap_label}",
            "rationale": (
                f"Split non-statutory discretionary payable {ap_label} by deferring 50% "
                f"({state.currency} {ap_stretch_amount}) by 21 days."
            ),
            "expected_impact": str(ap_stretch_amount),
            "projected_lowest_cash": str(sim["with_stretch_lowest_cash"]),
            "status": _approval_status_for(state, "act_stretch_204"),
            "requires_human_approval": True,
            "memory_note": stretch_note,
        },
    ]

    candidates.sort(
        key=lambda item: (
            -Decimal(str(item["projected_lowest_cash"])),
            -Decimal(str(item["expected_impact"])),
            str(item["action_id"]),
        )
    )

    return {
        "tenant_id": state.tenant_id,
        "baseline_lowest_cash": str(baseline_lowest),
        "playbooks": candidates,
    }


def process_voip_p2p_event(
    store: TenantStore,
    hindsight: HindsightAdapter,
    tenant_id: str,
    invoice_id: str,
    promised_date: date,
    payment_rule: str,
    approved_by_human: bool,
) -> dict[str, object]:
    """Execute a human-approved VoIP P2P outcome, update invoice timing, and supersede stale memory."""
    if not approved_by_human:
        try:
            store.append_audit(
                tenant_id,
                {
                    "actor": "policy_guard",
                    "tool_name": "process_voip_p2p_event",
                    "summary": f"Blocked unapproved outbound VoIP P2P call for {invoice_id}",
                },
            )
        except KeyError:
            pass
        raise PermissionError("Human approval is required before placing an outbound VoIP P2P call")

    state = store.get_tenant(tenant_id)
    inv = next((i for i in state.invoices if i.invoice_id == invoice_id), None)
    if inv is None:
        raise KeyError(f"Invoice '{invoice_id}' not found for tenant '{tenant_id}'")
    if inv.direction != "AR":
        raise ValueError(f"VoIP P2P collection call only applies to AR invoices, got {inv.direction}")
    if inv.disputed:
        raise ValueError(
            f"Refusing VoIP P2P collection call on disputed invoice {invoice_id}: {inv.dispute_reason}"
        )

    new_delay_days = (promised_date - inv.due_date).days
    updated_inv = replace(inv, behavioral_delay_days=new_delay_days)
    store.update_invoice(tenant_id, updated_inv)

    store.save_approval(
        tenant_id,
        {
            "action_id": "act_voip_101",
            "kind": "voip_p2p_call",
            "status": "approved",
            "invoice_id": inv.invoice_id,
            "promised_date": promised_date.isoformat(),
            "rationale": f"Human approved VoIP P2P call; P2P date {promised_date.isoformat()}",
        },
    )

    ep = hindsight.retain(
        tenant_id=tenant_id,
        content=(
            f"Human-approved VoIP P2P verified ({inv.invoice_id}): {inv.counterparty} committed to pay "
            f"on {promised_date.isoformat()} ({new_delay_days:+d} days vs due date). Rule: {payment_rule}"
        ),
        source_record_ids=[inv.invoice_id, "VOIP-P2P"],
        metadata={
            "kind": "voip_p2p_outcome",
            "counterparty": inv.counterparty,
            "invoice_id": inv.invoice_id,
            "promised_date": promised_date.isoformat(),
            "delay_days": str(new_delay_days),
            "payment_rule": payment_rule,
        },
        fact_key=f"customer:{inv.counterparty}:delay",
    )

    store.append_audit(
        tenant_id,
        {
            "actor": "human_approved_voip",
            "tool_name": "process_voip_p2p_event",
            "summary": (
                f"Updated {inv.invoice_id} delay to {new_delay_days}d (P2P {promised_date.isoformat()}) "
                f"and retained superseding episode for customer:{inv.counterparty}:delay"
            ),
        },
    )

    updated_compare = compute_forecast_comparison(store.get_tenant(tenant_id), hindsight)
    return {
        "tenant_id": tenant_id,
        "compare": updated_compare,
        "retained_episode": {
            "content": ep.content,
            "source_record_ids": list(ep.source_record_ids),
            "fact_key": ep.fact_key or f"customer:{inv.counterparty}:delay",
            "superseded": ep.superseded,
            "timestamp": ep.created_at.isoformat(),
        },
    }
