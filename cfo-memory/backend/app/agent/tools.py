from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from app.finance.engine import (
    InvoiceRecord,
    LedgerTx,
    RecurringItem,
    build_13_week_forecast,
    compute_cash_position,
    compute_receivables_aging,
    q2,
)
from app.memory.hindsight_client import HindsightAdapter


@dataclass
class AuditEntry:
    tenant_id: str
    tool_name: str
    summary: str


@dataclass
class TenantContext:
    tenant_id: str
    opening_cash: Decimal
    currency: str
    transactions: list[LedgerTx]
    invoices: list[InvoiceRecord]
    recurring: list[RecurringItem]
    hindsight: HindsightAdapter
    audit_log: list[AuditEntry]


class NarrowCFOTools:
    """The 11 narrow, tenant-scoped, audit-logged tools exposed to LangGraph."""

    def __init__(self, ctx: TenantContext) -> None:
        self.ctx = ctx

    def _audit(self, tool_name: str, summary: str) -> None:
        self.ctx.audit_log.append(
            AuditEntry(tenant_id=self.ctx.tenant_id, tool_name=tool_name, summary=summary)
        )

    def get_cash_position(self, as_of_date: date) -> dict[str, str]:
        bal = compute_cash_position(
            self.ctx.opening_cash,
            [t for t in self.ctx.transactions if t.tenant_id == self.ctx.tenant_id],
            as_of_date,
            self.ctx.currency,
        )
        self._audit("get_cash_position", f"as_of={as_of_date.isoformat()} bal={bal}")
        return {"as_of_date": as_of_date.isoformat(), "cash_position": str(bal), "currency": self.ctx.currency}

    def get_receivables_aging(self, as_of_date: date) -> dict[str, str]:
        aging = compute_receivables_aging(
            [i for i in self.ctx.invoices if i.tenant_id == self.ctx.tenant_id],
            as_of_date,
            self.ctx.currency,
        )
        self._audit("get_receivables_aging", f"as_of={as_of_date.isoformat()} total={aging['total']}")
        return {k: str(v) for k, v in aging.items()}

    def get_payables_schedule(self, start_date: date, end_date: date) -> list[dict[str, str]]:
        ap = [
            {
                "invoice_id": i.invoice_id,
                "counterparty": i.counterparty,
                "due_date": i.due_date.isoformat(),
                "outstanding": str(i.outstanding),
            }
            for i in self.ctx.invoices
            if i.tenant_id == self.ctx.tenant_id
            and i.direction == "AP"
            and start_date <= i.due_date <= end_date
            and i.outstanding > Decimal("0.00")
        ]
        self._audit("get_payables_schedule", f"count={len(ap)}")
        return ap

    def get_recurring_expenses(self, start_date: date, end_date: date) -> list[dict[str, str]]:
        items = [
            {"item_id": r.item_id, "label": r.label, "amount": str(r.amount), "next_date": r.next_date.isoformat()}
            for r in self.ctx.recurring
            if r.tenant_id == self.ctx.tenant_id
            and r.direction == "OUT"
            and start_date <= r.next_date <= end_date
        ]
        self._audit("get_recurring_expenses", f"count={len(items)}")
        return items

    def build_13_week_forecast(
        self,
        as_of_date: date,
        min_cash_reserve: Decimal = Decimal("0.00"),
    ) -> dict[str, object]:
        cash = compute_cash_position(
            self.ctx.opening_cash,
            [t for t in self.ctx.transactions if t.tenant_id == self.ctx.tenant_id],
            as_of_date,
            self.ctx.currency,
        )
        scenarios = build_13_week_forecast(
            as_of_date=as_of_date,
            opening_cash=cash,
            invoices=[i for i in self.ctx.invoices if i.tenant_id == self.ctx.tenant_id],
            recurring_items=[r for r in self.ctx.recurring if r.tenant_id == self.ctx.tenant_id],
            min_cash_reserve=min_cash_reserve,
            currency=self.ctx.currency,
        )
        self._audit("build_13_week_forecast", f"base_shortfall={scenarios['base'].first_shortfall_week}")
        return {
            name: {
                "first_shortfall_week": sc.first_shortfall_week,
                "lowest_closing_cash": str(sc.lowest_closing_cash),
                "weeks": [
                    {
                        "week": w.week,
                        "opening_cash": str(w.opening_cash),
                        "inflows": str(w.inflows),
                        "outflows": str(w.outflows),
                        "closing_cash": str(w.closing_cash),
                    }
                    for w in sc.weeks
                ],
            }
            for name, sc in scenarios.items()
        }

    def explain_forecast_variance(self, projected: Decimal, actual: Decimal) -> dict[str, str]:
        variance = q2(actual - projected)
        self._audit("explain_forecast_variance", f"variance={variance}")
        return {"projected": str(q2(projected)), "actual": str(q2(actual)), "variance": str(variance)}

    def simulate_cash_action(
        self,
        action_type: Literal["accelerate_ar", "defer_discretionary_ap"],
        amount: Decimal,
        baseline_lowest_cash: Decimal,
    ) -> dict[str, str]:
        new_lowest = q2(baseline_lowest_cash + amount)
        self._audit("simulate_cash_action", f"action={action_type} delta={amount}")
        return {"action_type": action_type, "impact": str(q2(amount)), "new_lowest_cash": str(new_lowest)}

    def get_historical_business_experiences(self, query: str) -> list[dict[str, object]]:
        eps = self.ctx.hindsight.recall(self.ctx.tenant_id, query)
        self._audit("get_historical_business_experiences", f"hits={len(eps)}")
        return [
            {"content": e.content, "source_record_ids": list(e.source_record_ids), "metadata": e.metadata}
            for e in eps
        ]

    def draft_customer_payment_reminder(self, invoice_id: str) -> dict[str, str]:
        inv = next(
            (i for i in self.ctx.invoices if i.tenant_id == self.ctx.tenant_id and i.invoice_id == invoice_id),
            None,
        )
        if inv is None:
            raise KeyError(f"Invoice {invoice_id} not found for tenant {self.ctx.tenant_id}")
        self._audit("draft_customer_payment_reminder", f"invoice={invoice_id} status=draft_only")
        return {
            "status": "pending_human_approval",
            "counterparty": inv.counterparty,
            "subject": f"Payment reminder: Invoice {inv.invoice_id} ({inv.currency} {inv.outstanding})",
            "body": f"Hi {inv.counterparty}, gentle reminder that invoice {inv.invoice_id} for {inv.currency} {inv.outstanding} was due on {inv.due_date.isoformat()}.",
        }

    def record_decision(
        self,
        decision: str,
        rationale: str,
        approval_status: Literal["approved", "rejected", "modified"],
        source_record_ids: list[str],
    ) -> dict[str, str]:
        ep = self.ctx.hindsight.retain(
            tenant_id=self.ctx.tenant_id,
            content=f"Decision ({approval_status}): {decision}. Rationale: {rationale}",
            source_record_ids=source_record_ids,
            metadata={"kind": "decision", "approval_status": approval_status},
        )
        self._audit("record_decision", f"status={approval_status} bank={ep.bank_id}")
        return {"bank_id": ep.bank_id, "approval_status": approval_status}

    def record_verified_outcome(
        self,
        decision_id: str,
        outcome: str,
        source_record_ids: list[str],
    ) -> dict[str, str]:
        ep = self.ctx.hindsight.retain(
            tenant_id=self.ctx.tenant_id,
            content=f"Verified outcome for {decision_id}: {outcome}",
            source_record_ids=source_record_ids,
            metadata={"kind": "outcome", "decision_id": decision_id, "verification_status": "verified"},
        )
        self._audit("record_verified_outcome", f"decision_id={decision_id}")
        return {"bank_id": ep.bank_id, "decision_id": decision_id, "status": "verified"}
