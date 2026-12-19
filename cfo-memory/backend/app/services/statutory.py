"""Statutory service: MSE payables shield (§8.2) and GST guardian (§8.4) alerts, plus the
stand-alone calculators (§8.3, §8.5, §8.2). Maths comes from app.engine only.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Mapping, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.db.models import Counterparty, FeedItem, Invoice, Member, Org
from app.engine import (
    EngineError,
    StatutoryPayable,
    TaxRegime,
    evaluate_arbitrage,
    project,
    q2,
    regime_from_config,
    to_decimal,
)
from app.engine.scenarios import statutory_exposures
from app.engine.statutory import gst as gst_rules
from app.engine.statutory import labour
from app.engine.statutory import msme_payables as msme
from app.narrator import templates as T
from app.services import cash as cash_svc
from app.services.common import add_feed, audit, load_config, notify

WARNING_WINDOW_DAYS = 14
FEED_AGENT = "cash_watch"
FEED_REF_TYPE = "statutory_alert"
_SEVERITY_ORDER = {"critical": 0, "warning": 1, "info": 2}


def _m(x: Decimal) -> str:
    return format(q2(x), "f")


def _rate(x: Decimal) -> str:
    return format(x.normalize(), "f")


# ---- config ----------------------------------------------------------------------------------

def org_regime(session: Session, org: Org) -> Optional[TaxRegime]:
    """Tax regime from org.tax_regime + effective-dated config; None when unknown (§8.6)."""
    name = (org.tax_regime or "unknown").lower()
    if name not in ("sec115baa", "legacy"):
        return None
    config = load_config(session, f"tax.{name}", org.business_date, org.id)
    return regime_from_config(name, config if isinstance(config, Mapping) else None)


def rbi_bank_rate(session: Session, org: Org) -> Decimal:
    value = load_config(session, "rbi_bank_rate", org.business_date, org.id)
    assert isinstance(value, Decimal)
    return value


def _tax_fields(disallowed: Decimal, regime: Optional[TaxRegime]) -> dict[str, Any]:
    if regime is None:
        low, high = msme.tax_hit_range(disallowed)
        return {
            "tax_hit": _m(high),
            "tax_hit_range": [_m(low), _m(high)],
            "rate": None,
            "rate_range": [_rate(msme.SEC115BAA.rate), _rate(msme.LEGACY.rate)],
            "regime": None,
        }
    return {
        "tax_hit": _m(msme.tax_hit(disallowed, regime)),
        "tax_hit_range": None,
        "rate": _rate(regime.rate),
        "rate_range": None,
        "regime": regime.name,
    }


# ---- MSE payables -----------------------------------------------------------------------------

def _unpaid_base(invoice: Invoice) -> Decimal:
    base = invoice.subtotal if invoice.subtotal and invoice.subtotal > 0 else invoice.total
    if invoice.paid_amount and invoice.total and invoice.total > 0:
        share = (invoice.total - invoice.paid_amount) / invoice.total
        return q2(max(Decimal("0"), base * share))
    return q2(base)


def mse_payables(session: Session, org: Org) -> list[tuple[StatutoryPayable, Counterparty, Optional[Invoice], Any]]:
    """Open supplier outflows with an MSE status: (payable, counterparty, invoice, cash_event)."""
    events = [e for e in cash_svc.open_cash_events(session, org) if e.amount < 0]
    cp_ids = {e.counterparty_id for e in events if e.counterparty_id}
    inv_ids = {e.invoice_id for e in events if e.invoice_id}
    invoices = {i.id: i for i in session.scalars(select(Invoice).where(Invoice.id.in_(inv_ids)))} if inv_ids else {}
    cp_ids |= {i.counterparty_id for i in invoices.values()}
    cps = {c.id: c for c in session.scalars(select(Counterparty).where(Counterparty.id.in_(cp_ids)))} if cp_ids else {}
    out = []
    for event in events:
        invoice = invoices.get(event.invoice_id or "")
        cp = cps.get(event.counterparty_id or (invoice.counterparty_id if invoice else ""))
        if cp is None:
            continue
        is_supplier = cp.kind == "supplier" or (invoice is not None and invoice.direction == "AP")
        if not is_supplier:
            continue
        status = msme.applicability(cp.mse_category, cp.activity)
        if status == "excluded":
            continue
        if invoice is not None and invoice.acceptance_date is not None:
            due = msme.statutory_due_date(invoice.acceptance_date, cp.written_agreement_days)
        else:
            due = event.nominal_date
        if invoice is not None:
            base = _unpaid_base(invoice)
            gst_amount = q2(invoice.tax or 0)
            itc_claimed = bool(invoice.itc_claimed and invoice.itc_claimed > 0) or gst_amount == 0
        else:
            base, gst_amount, itc_claimed = q2(-event.amount), Decimal("0.00"), True
        payable = StatutoryPayable(
            event_id=event.id, supplier_id=cp.id, supplier_name=cp.name, amount=base,
            due_date=due, status=status, gst_amount=gst_amount, itc_claimed=itc_claimed,
        )
        out.append((payable, cp, invoice, event))
    return out


def _alert(kind: str, ref: str, severity: str, title: str, body: str, **fields: Any) -> dict[str, Any]:
    return {"id": f"{kind}:{ref}", "kind": kind, "severity": severity, "title": title, "body": body, **fields}


def msme_alerts(session: Session, org: Org, projection: Any, regime: Optional[TaxRegime]) -> list[dict[str, Any]]:
    """14-day warnings, overdue interest, year-end exposure and unverified suppliers (§8.2)."""
    alerts: list[dict[str, Any]] = []
    rows = mse_payables(session, org)
    if not rows:
        return alerts
    bank_rate = rbi_bank_rate(session, org)
    interest_pa = _rate(3 * bank_rate)
    exposures = {}
    if projection is not None:
        exposures = {x.event_id: x for x in statutory_exposures(projection, [r[0] for r in rows], regime)}
    for payable, cp, invoice, event in rows:
        due_day = (payable.due_date - org.business_date).days
        common = {
            "rule": "sec43bh",
            "counterparty_id": cp.id,
            "supplier": cp.name,
            "invoice_id": invoice.id if invoice else None,
            "event_id": event.id,
            "due_date": payable.due_date.isoformat(),
            "due_day": due_day,
            "amount": _m(payable.amount),
            "applicability": payable.status,
            "verified": payable.status == "applies",
            "interest_rate_pa": interest_pa,
        }
        if payable.status == "unverified":
            alerts.append(_alert(
                "msme_unverified", event.id, "info",
                f"MSE status unknown for {cp.name}",
                f"Upload the Udyam certificate for {cp.name} to check the {T.format_date(payable.due_date)} "
                "statutory due date; until then this is not treated as risk-free.",
                **common,
            ))
        exposure = exposures.get(event.id)
        if exposure is not None:
            disallowed = exposure.disallowed
            tax = _tax_fields(disallowed, regime)
            alerts.append(_alert(
                "msme_year_end_exposure", event.id, "critical",
                f"Pay {cp.name} by {T.format_date(payable.due_date)} to avoid a tax hit",
                T.reason_statutory(cp.name, payable.due_date, Decimal(tax["tax_hit"])),
                **{**common, "rule": "sec37_2g", "disallowed": _m(disallowed),
                   "payable_day": exposure.payable_day,
                   "fiscal_year_end": msme.fiscal_year_end(payable.due_date).isoformat(), **tax},
            ))
        if due_day < 0:
            overdue = -due_day
            alerts.append(_alert(
                "msme_overdue", event.id, "critical",
                f"{cp.name} statutory due date passed {overdue} days ago",
                f"Interest at {interest_pa} a year accrues from {T.format_date(payable.due_date + timedelta(days=1))}.",
                **common, overdue_days=overdue,
                interest=_m(msme.msme_interest(payable.amount, overdue, bank_rate)),
                form1_penalty=_m(msme.form1_penalty(overdue)),
            ))
        elif due_day <= WARNING_WINDOW_DAYS and payable.status != "excluded":
            alerts.append(_alert(
                "msme_due_soon", event.id, "warning",
                f"{cp.name} must be paid by {T.format_date(payable.due_date)}",
                f"{T.format_inr(payable.amount)} to {cp.name} is due in {due_day} days (Day {due_day}).",
                **common,
            ))
    return alerts


# ---- GST guardian -----------------------------------------------------------------------------

def gst_alerts(session: Session, org: Org) -> list[dict[str, Any]]:
    """Blocked ITC (Sec 16(2)(aa)), IMS pending, Rule 37 (Day 166 and past 180) (§8.4)."""
    alerts: list[dict[str, Any]] = []
    rows = session.scalars(
        select(Invoice).where(Invoice.org_id == org.id, Invoice.direction == "AP")
    ).all()
    if not rows:
        return alerts
    cps = {c.id: c for c in session.scalars(
        select(Counterparty).where(Counterparty.id.in_({r.counterparty_id for r in rows}))
    )}
    monthly = org.fixed_monthly_outflow or Decimal("0")
    for inv in rows:
        cp = cps.get(inv.counterparty_id)
        name = cp.name if cp else inv.counterparty_id
        base = {"counterparty_id": inv.counterparty_id, "supplier": name, "invoice_id": inv.id,
                "invoice_number": inv.number}
        itc = q2(inv.itc_claimed if inv.itc_claimed and inv.itc_claimed > 0 else (inv.tax or 0))
        fully_paid = bool(inv.total and inv.total > 0 and (inv.total - (inv.paid_amount or 0)) <= 0)
        if inv.gstr2b_status == "missing" and itc > 0 and monthly > 0:
            impact = gst_rules.blocked_itc_impact(itc, inv.issue_date, monthly)
            # Blocked ITC is a cash hit even on a paid invoice, but a past GSTR-3B date is only
            # shown while the invoice is unpaid (then flagged overdue in statutory_alerts).
            if fully_paid and impact.payment_date < org.business_date:
                continue
            alerts.append(_alert(
                "gst_itc_blocked", inv.id, "critical",
                f"ITC blocked on {name} invoice {inv.number}",
                f"{T.format_inr(impact.blocked_itc)} of ITC is missing from GSTR-2B and becomes cash due on "
                f"{T.format_date(impact.payment_date)} ({impact.buffer_days_impact} buffer days).",
                rule="sec16_2_aa", **base, blocked_itc=_m(impact.blocked_itc),
                payment_date=impact.payment_date.isoformat(),
                payment_day=(impact.payment_date - org.business_date).days,
                buffer_days_impact=format(impact.buffer_days_impact, "f"),
                gst_holdback_current=cp.gst_holdback if cp else None,
                gst_holdback_recommended=impact.gst_holdback,
                po_check_rate=format(impact.po_check_rate, "f"),
            ))
        elif inv.gstr2b_status == "ims_pending" and not fully_paid:
            alerts.append(_alert(
                "gst_ims_pending", inv.id, "info",
                f"IMS action pending on {name} invoice {inv.number}",
                "Inaction counts as acceptance; review it in IMS before the return is filed.",
                rule="ims", **base,
            ))
        unpaid = (inv.total or 0) - (inv.paid_amount or 0)
        if itc > 0 and unpaid > 0 and inv.total and inv.total > 0:
            share = to_decimal(unpaid) / to_decimal(inv.total)
            # Utilisation date default: the invoice month's GSTR-3B date (ITC is used in that return).
            # It is an assumption the CA confirms (ca_flag below), not a stored fact.
            utilised_on = gst_rules.gstr3b_payment_date(inv.issue_date)
            check = gst_rules.rule37_check(inv.issue_date, org.business_date, itc, share, utilised_on=utilised_on)
            if org.business_date >= check.alert_date:
                past = check.past_deadline
                alerts.append(_alert(
                    "gst_rule37", inv.id, "critical" if past else "warning",
                    f"Rule 37: pay {name} invoice {inv.number} by {T.format_date(check.deadline)}",
                    (f"Unpaid past 180 days: reverse {T.format_inr(check.reversal)} of ITC." if past else
                     f"ITC on this invoice reverses if it is still unpaid on {T.format_date(check.deadline)}."),
                    rule="rule37", **base, deadline=check.deadline.isoformat(),
                    deadline_day=(check.deadline - org.business_date).days,
                    reversal=_m(check.reversal), interest=_m(check.interest), ca_flag="interest_start_date",
                    interest_from=utilised_on.isoformat(),
                ))
    return alerts


# ---- public entry points ----------------------------------------------------------------------

_DUE_KEYS = ("due_date", "payment_date", "deadline")


def _is_overdue(alert: Mapping[str, Any], today: date) -> bool:
    """True when the alert's due date is before the business date (alerts only exist while unpaid)."""
    if alert.get("overdue_days"):
        return True
    for key in _DUE_KEYS:
        value = alert.get(key)
        if value:
            try:
                return date.fromisoformat(str(value)) < today
            except ValueError:
                return False
    return False


def statutory_alerts(session: Session, org: Org) -> dict[str, Any]:
    """All current statutory alerts for the org, most severe first."""
    regime = org_regime(session, org)
    projection = None
    projection_error = None
    try:
        projection = project(cash_svc.build_projection_input(session, org), "memory")
    except AppError as exc:
        projection_error = exc.code
    alerts = msme_alerts(session, org, projection, regime) + gst_alerts(session, org)
    for a in alerts:
        a["overdue"] = _is_overdue(a, org.business_date)
    alerts.sort(key=lambda a: (_SEVERITY_ORDER.get(a["severity"], 9), a.get("due_day") or 0, a["id"]))
    return {
        "as_of": org.business_date.isoformat(),
        "tax_regime": regime.name if regime else None,
        "items": alerts,
        "projection_error": projection_error,
    }


def sweep_statutory(session: Session, org: Org, actor: str = "system") -> list[dict[str, Any]]:
    """Daily sweep (§14.2): post new warning/critical alerts to the feed + notify; idempotent."""
    result = statutory_alerts(session, org)
    existing = set(session.scalars(
        select(FeedItem.ref_id).where(FeedItem.org_id == org.id, FeedItem.ref_type == FEED_REF_TYPE)
    ))
    members = session.scalars(
        select(Member).where(Member.org_id == org.id, Member.status == "active",
                             Member.role.in_(("founder", "admin", "ca")))
    ).all()
    new: list[dict[str, Any]] = []
    for alert in result["items"]:
        if alert["severity"] == "info" or alert["id"] in existing:
            continue
        add_feed(session, org.id, FEED_AGENT, alert["title"], alert["body"], FEED_REF_TYPE, alert["id"])
        for member in members:
            notify(session, org.id, member.user_id, alert["title"], alert["body"], FEED_REF_TYPE, alert["id"])
        new.append(alert)
    if new:
        audit(session, org.id, actor, "statutory.sweep", "org", org.id,
              f"{len(new)} new statutory alert(s)", {"alerts": [a["id"] for a in new]})
    return new


# ---- calculators ------------------------------------------------------------------------------

def _dec(body: Mapping[str, Any], key: str, default: Any = None, *, required: bool = False) -> Optional[Decimal]:
    value = body.get(key, default)
    if value is None:
        if required:
            raise AppError("validation_error", f"{key} is required", status=422, details={"field": key})
        return None
    if isinstance(value, float):
        raise AppError("validation_error", f"{key} must be a string or integer, not a float", status=422,
                       details={"field": key})
    try:
        return to_decimal(value)
    except (TypeError, ValueError, ArithmeticError) as exc:
        raise AppError("validation_error", f"{key} is not a number", status=422, details={"field": key}) from exc


def _memory_lowest(session: Session, org: Org) -> Optional[Any]:
    try:
        return project(cash_svc.build_projection_input(session, org), "memory")
    except AppError:
        return None


def calc_arbitrage(session: Session, org: Org, body: Mapping[str, Any]) -> dict[str, Any]:
    """§8.3 early-payment discount vs credit line draw."""
    amount = _dec(body, "amount", required=True)
    discount = _dec(body, "discount", required=True)
    discount_days = int(body.get("discount_days", 10))
    net_days = int(body.get("net_days", 30))
    if net_days <= discount_days:
        raise AppError("validation_error", "net_days must exceed discount_days", status=422)
    apr = _dec(body, "credit_apr") or org.credit_line_apr
    if apr is None:
        raise AppError("credit_apr_missing", "Set the credit line APR first", status=422,
                       details={"ask": "credit_line_apr"})
    headroom = _dec(body, "credit_headroom")
    if headroom is None and org.credit_line_limit is not None:
        headroom = org.credit_line_limit
    projection = _memory_lowest(session, org)
    result = evaluate_arbitrage(
        amount, discount, discount_days, net_days, apr, credit_headroom=headroom,
        min_closing_after_draw=projection.lowest if projection is not None else None,
        floor=projection.floor if projection is not None else None,
    )
    return {
        "amount": _m(result.amount),
        "discount": format(result.discount, "f"),
        "discount_days": result.discount_days,
        "net_days": result.net_days,
        "credit_apr": format(result.credit_apr, "f"),
        "credit_headroom": _m(headroom) if headroom is not None else None,
        "implied_apr_pct": format(result.implied_apr_pct, "f"),
        "saving": _m(result.saving),
        "net_payable": _m(result.net_payable),
        "draw_cost": _m(result.draw_cost),
        "net_gain": _m(result.net_gain),
        "spread_pct": format(result.spread_pct, "f"),
        "recommend": result.recommend,
        "blockers": list(result.blockers),
        "curve_checked": projection is not None,
        "inputs": dict(result.inputs),
    }


def calc_hire(session: Session, org: Org, body: Mapping[str, Any]) -> dict[str, Any]:
    """§8.5 Labour Code hiring cost plus its effect on the 91-day memory curve when cash is known."""
    ctc = _dec(body, "annual_ctc", required=True)
    proposed = _dec(body, "proposed_basic_da", 0) or Decimal("0")
    headcount = int(body.get("headcount", 1))
    if headcount < 1:
        raise AppError("validation_error", "headcount must be >= 1", status=422)
    cost = labour.hiring_cost(ctc, proposed, headcount)
    out: dict[str, Any] = {
        "annual_ctc": _m(cost.annual_ctc),
        "basic_da": _m(cost.basic_da),
        "employer_pf": _m(cost.employer_pf),
        "gratuity": _m(cost.gratuity),
        "baseline_basic_da": _m(cost.baseline_basic_da),
        "baseline_pf": _m(cost.baseline_pf),
        "baseline_gratuity": _m(cost.baseline_gratuity),
        "annual_delta": _m(cost.annual_delta),
        "monthly_delta": _m(cost.monthly_delta),
        "monthly_cash_per_head": _m(cost.monthly_cash_per_head),
        "monthly_cash_total": _m(cost.monthly_cash_total),
        "headcount": cost.headcount,
        "ca_flags": ["pf_wage_ceiling", "state_rules"],
        "curve": None,
    }
    try:
        inp = cash_svc.build_projection_input(session, org)
    except AppError:
        return out
    first = body.get("first_payday")
    first_payday = date.fromisoformat(first) if first else org.business_date + timedelta(days=30)
    events = labour.hiring_events(cost, first_payday, org.business_date + timedelta(days=inp.horizon_days))
    before = project(inp, "memory")
    after = project(cash_svc.build_projection_input(session, org, extra_events=events), "memory")
    out["curve"] = {
        "first_payday": first_payday.isoformat(),
        "before": cash_svc.projection_summary(before),
        "after": cash_svc.projection_summary(after),
        "reason": cash_svc.projection_reason(after, cash_svc.counterparty_names(session, org)),
    }
    return out


def calc_msme_exposure(session: Session, org: Org, body: Mapping[str, Any]) -> dict[str, Any]:
    """§8.2 for one supplier payment: due date, interest, Form 1, year-end tax hit."""
    amount = _dec(body, "amount", required=True)
    gst_amount = _dec(body, "gst_amount", 0) or Decimal("0")
    itc_claimed = bool(body.get("itc_claimed", True))
    try:
        acceptance = date.fromisoformat(body["acceptance_date"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AppError("validation_error", "acceptance_date (YYYY-MM-DD) is required", status=422) from exc
    cp = None
    if body.get("supplier_id"):
        cp = session.get(Counterparty, body["supplier_id"])
        if cp is None or cp.org_id != org.id:
            raise AppError("not_found", "Supplier not found", status=404)
    category = body.get("mse_category") or (cp.mse_category if cp else None)
    activity = body.get("activity") or (cp.activity if cp else None)
    agreement = body.get("written_agreement_days", cp.written_agreement_days if cp else None)
    status = msme.applicability(category, activity)
    due = msme.statutory_due_date(acceptance, int(agreement) if agreement is not None else None)
    pay_raw = body.get("payment_date")
    payment_date = date.fromisoformat(pay_raw) if pay_raw else None
    regime_name = body.get("tax_regime") or org.tax_regime
    regime = None
    if regime_name in ("sec115baa", "legacy"):
        cfg = load_config(session, f"tax.{regime_name}", org.business_date, org.id)
        regime = regime_from_config(regime_name, cfg if isinstance(cfg, Mapping) else None)
    bank_rate = rbi_bank_rate(session, org)
    fy_end = msme.fiscal_year_end(due)
    overdue = (payment_date - due).days if payment_date else 0
    disallowed = msme.disallowed_amount(amount, gst_amount, itc_claimed)
    year_end_exposed = status != "excluded" and payment_date is not None and payment_date > fy_end
    out: dict[str, Any] = {
        "applicability": status,
        "verified": status == "applies",
        "statutory_due_date": due.isoformat(),
        "due_day": (due - org.business_date).days,
        "fiscal_year_end": fy_end.isoformat(),
        "payment_date": payment_date.isoformat() if payment_date else None,
        "overdue_days": max(0, overdue),
        "interest_rate_pa": _rate(3 * bank_rate),
        "interest": _m(msme.msme_interest(amount, overdue, bank_rate)) if status != "excluded" else "0.00",
        "form1_penalty": _m(msme.form1_penalty(overdue)) if status != "excluded" else "0.00",
        "disallowed": _m(disallowed),
        "year_end_exposure": year_end_exposed,
        "ca_flags": ["interest_monthly_rest", "april_window"] if due.month == 4 else ["interest_monthly_rest"],
    }
    tax = _tax_fields(disallowed, regime)
    if year_end_exposed or payment_date is None:
        out.update(tax)
        out["reason"] = T.reason_statutory(cp.name if cp else body.get("supplier_name", "the supplier"), due,
                                           Decimal(tax["tax_hit"]))
    else:
        out.update({**tax, "tax_hit": "0.00", "tax_hit_range": None,
                    "reason": "Paid before the year end; no disallowance for this year."})
    if status == "excluded":
        out.update({"tax_hit": "0.00", "tax_hit_range": None,
                    "reason": "Sec 43B(h) does not apply to this supplier (trader, medium or non-MSE)."})
    return out


def engine_error_to_app(exc: EngineError) -> AppError:
    return AppError(exc.code, getattr(exc, "message", str(exc)), status=getattr(exc, "status", 400),
                    details=getattr(exc, "details", None))
