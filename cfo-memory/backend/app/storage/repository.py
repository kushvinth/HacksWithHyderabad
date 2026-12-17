from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Protocol

from app.finance.engine import InvoiceRecord, LedgerTx, RecurringItem, q2


@dataclass
class TenantState:
    """In-memory or repository-backed state snapshot for a single MSME tenant."""

    tenant_id: str
    business_name: str
    opening_cash: Decimal
    currency: str
    as_of_date: date
    min_cash_reserve: Decimal
    transactions: list[LedgerTx] = field(default_factory=list)
    invoices: list[InvoiceRecord] = field(default_factory=list)
    recurring: list[RecurringItem] = field(default_factory=list)
    approvals: list[dict[str, object]] = field(default_factory=list)
    audit_log: list[dict[str, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.opening_cash = q2(self.opening_cash)
        self.min_cash_reserve = q2(self.min_cash_reserve)


class TenantStore(Protocol):
    """Repository boundary for tenant financial state, approvals, and audit trails."""

    def get_tenant(self, tenant_id: str) -> TenantState: ...

    def save_tenant(self, state: TenantState) -> TenantState: ...

    def save_approval(
        self,
        tenant_id: str,
        approval: dict[str, object],
    ) -> dict[str, object]: ...

    def update_invoice(self, tenant_id: str, invoice: InvoiceRecord) -> InvoiceRecord: ...

    def append_audit(self, tenant_id: str, entry: dict[str, str]) -> None: ...

    def list_tenants(self) -> list[str]: ...


class InMemoryTenantStore:
    """Deterministic tenant-isolated in-memory repository for local execution & tests."""

    def __init__(self) -> None:
        self._tenants: dict[str, TenantState] = {}

    def save_tenant(self, state: TenantState) -> TenantState:
        self._tenants[state.tenant_id] = state
        return state

    def get_tenant(self, tenant_id: str) -> TenantState:
        if tenant_id not in self._tenants:
            raise KeyError(f"Tenant '{tenant_id}' not found")
        return self._tenants[tenant_id]

    def save_approval(
        self,
        tenant_id: str,
        approval: dict[str, object],
    ) -> dict[str, object]:
        state = self.get_tenant(tenant_id)
        for key, value in approval.items():
            if isinstance(value, float):
                raise TypeError(f"Approval field '{key}' must not use float; use Decimal or str")
        record = dict(approval)
        action_id = record.get("action_id")
        if action_id is not None:
            for idx, existing in enumerate(state.approvals):
                if existing.get("action_id") == action_id:
                    state.approvals[idx] = record
                    return record
        state.approvals.append(record)
        return record

    def update_invoice(self, tenant_id: str, invoice: InvoiceRecord) -> InvoiceRecord:
        state = self.get_tenant(tenant_id)
        if invoice.tenant_id != tenant_id:
            raise ValueError(
                f"Cross-tenant invoice update rejected: {invoice.tenant_id} != {tenant_id}"
            )
        for idx, existing in enumerate(state.invoices):
            if existing.invoice_id == invoice.invoice_id:
                state.invoices[idx] = invoice
                return invoice
        raise KeyError(f"Invoice '{invoice.invoice_id}' not found for tenant '{tenant_id}'")

    def append_audit(self, tenant_id: str, entry: dict[str, str]) -> None:
        state = self.get_tenant(tenant_id)
        state.audit_log.append({str(k): str(v) for k, v in entry.items()})

    def list_tenants(self) -> list[str]:
        return sorted(self._tenants.keys())
