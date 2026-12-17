from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.agent.tools import NarrowCFOTools, TenantContext
from app.config import settings
from app.finance.engine import InvoiceRecord, LedgerTx, RecurringItem
from app.mcp.host import MCPHostRegistry, MCPServerConfig
from app.memory.hindsight_client import InMemoryHindsightClient

app = FastAPI(title="CFO-Memory API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Local demo registry & seeded sample MSME tenant for immediate local testing
_hindsight = InMemoryHindsightClient()
_mcp_host = MCPHostRegistry()

_demo_today = date(2026, 12, 17)
_demo_ctx = TenantContext(
    tenant_id="msme_demo",
    opening_cash=Decimal("412380.00"),
    currency="INR",
    transactions=[
        LedgerTx("tx_1", "msme_demo", _demo_today - timedelta(days=5), Decimal("-29400.00"), "INR", "Monthly payroll & cloud"),
    ],
    invoices=[
        InvoiceRecord("INV-101", "msme_demo", "AR", "Apex Retail", _demo_today - timedelta(days=40), _demo_today - timedelta(days=10), Decimal("100000.00"), Decimal("18000.00"), Decimal("118000.00")),
        InvoiceRecord("BILL-204", "msme_demo", "AP", "Cloud GPU Host", _demo_today - timedelta(days=12), _demo_today + timedelta(days=18), Decimal("150000.00"), Decimal("27000.00"), Decimal("177000.00"), discretionary=True),
    ],
    recurring=[
        RecurringItem("REC-1", "msme_demo", "Payroll & Ops", "OUT", Decimal("185000.00"), 30, _demo_today + timedelta(days=12)),
    ],
    hindsight=_hindsight,
    audit_log=[],
)

_mcp_host.register_server(
    MCPServerConfig(
        server_id="zoho-demo",
        tenant_id="msme_demo",
        provider="zoho_books",
        transport="mock",
        endpoint_or_cmd="mock://zoho-books",
        read_only=True,
    )
)


@app.get("/health")
def health() -> dict[str, object]:
    return {
        "status": "ok",
        "service": "cfo-memory-backend",
        "demo_mock_connectors": settings.demo_mock_connectors,
        "default_currency": settings.default_currency,
    }


@app.get("/api/v1/tenants/{tenant_id}/forecast")
def get_forecast(tenant_id: str) -> dict[str, object]:
    if tenant_id != _demo_ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Tenant not found in demo registry")
    tools = NarrowCFOTools(_demo_ctx)
    return {
        "tenant_id": tenant_id,
        "cash": tools.get_cash_position(_demo_today),
        "ar_aging": tools.get_receivables_aging(_demo_today),
        "forecast": tools.build_13_week_forecast(_demo_today, min_cash_reserve=Decimal("100000.00")),
    }


@app.get("/api/v1/tenants/{tenant_id}/mcp/servers")
def list_mcp_servers(tenant_id: str) -> list[dict[str, object]]:
    return [
        {
            "server_id": s.server_id,
            "provider": s.provider,
            "transport": s.transport,
            "read_only": s.read_only,
            "allowed_tools": sorted(s.allowed_tools),
        }
        for s in _mcp_host.list_servers(tenant_id)
    ]
