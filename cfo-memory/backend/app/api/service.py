from __future__ import annotations

import os
from dataclasses import replace
from datetime import date
from typing import Literal

from app.config import settings
from app.finance.engine import (
    build_13_week_forecast,
    compute_cash_position,
    compute_receivables_aging,
    q2,
)
from app.mcp.host import MCPHostRegistry, MCPServerConfig
from app.memory.hindsight_client import (
    HindsightAdapter,
    HttpHindsightClient,
    InMemoryHindsightClient,
)
from app.storage import (
    CHRONOLOGICAL_REPLAY_EVENTS,
    DEMO_TENANT_ID,
    InMemoryTenantStore,
    TenantStore,
    seed_msme_demo,
)
from app.workflows.eval_replay import run_chronological_replay
from app.workflows.playbooks import (
    _collect_memory_episodes,
    apply_memory_to_invoices,
    compute_forecast_comparison,
    generate_survival_playbooks,
    process_voip_p2p_event,
    serialize_scenario,
)


def _build_default_hindsight() -> HindsightAdapter:
    if os.getenv("HINDSIGHT_API_ENABLED", "false").lower() == "true":
        return HttpHindsightClient(
            base_url=settings.hindsight_base_url,
            api_key=settings.hindsight_api_key,
        )
    return InMemoryHindsightClient()


class CFOService:
    """Framework-independent application service orchestrating finance, Hindsight, and approvals."""

    def __init__(
        self,
        store: TenantStore | None = None,
        hindsight: HindsightAdapter | None = None,
        mcp_host: MCPHostRegistry | None = None,
        seed_demo: bool = True,
    ) -> None:
        self.store: TenantStore = store or InMemoryTenantStore()
        self.hindsight: HindsightAdapter = hindsight or _build_default_hindsight()
        self.mcp_host: MCPHostRegistry = mcp_host or MCPHostRegistry()

        if seed_demo and DEMO_TENANT_ID not in self.store.list_tenants():
            seed_msme_demo(self.store, self.hindsight)

        self._register_default_mcp_servers()

    def _register_default_mcp_servers(self) -> None:
        existing_ids = {s.server_id for s in self.mcp_host.list_servers(DEMO_TENANT_ID)}
        if "zoho-demo" not in existing_ids:
            self.mcp_host.register_server(
                MCPServerConfig(
                    server_id="zoho-demo",
                    tenant_id=DEMO_TENANT_ID,
                    provider="zoho_books",
                    transport="mock",
                    endpoint_or_cmd="mock://zoho-books",
                    read_only=True,
                )
            )
        if "voip-demo" not in existing_ids:
            self.mcp_host.register_server(
                MCPServerConfig(
                    server_id="voip-demo",
                    tenant_id=DEMO_TENANT_ID,
                    provider="voip",
                    transport="mock",
                    endpoint_or_cmd="mock://ringg-sarvam",
                    read_only=True,
                )
            )

    def get_compare(self, tenant_id: str) -> dict[str, object]:
        state = self.store.get_tenant(tenant_id)
        return compute_forecast_comparison(state, self.hindsight)

    def get_forecast(self, tenant_id: str, use_memory: bool = True) -> dict[str, object]:
        state = self.store.get_tenant(tenant_id)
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

        if use_memory:
            active_episodes, _ = _collect_memory_episodes(state.tenant_id, self.hindsight)
            invoices = apply_memory_to_invoices(state.invoices, active_episodes)
        else:
            invoices = [
                replace(inv, behavioral_delay_days=0, disputed=False, dispute_reason="")
                for inv in state.invoices
            ]

        scenarios = build_13_week_forecast(
            as_of_date=state.as_of_date,
            opening_cash=cash,
            invoices=invoices,
            recurring_items=state.recurring,
            min_cash_reserve=state.min_cash_reserve,
            currency=state.currency,
        )

        return {
            "tenant_id": state.tenant_id,
            "use_memory": use_memory,
            "cash": {
                "as_of_date": state.as_of_date.isoformat(),
                "cash_position": str(q2(cash)),
                "currency": state.currency,
            },
            "ar_aging": {k: str(q2(v)) for k, v in aging.items()},
            "forecast": {
                name: serialize_scenario(sc)
                for name, sc in scenarios.items()
            },
        }

    def get_playbooks(self, tenant_id: str) -> dict[str, object]:
        state = self.store.get_tenant(tenant_id)
        return generate_survival_playbooks(state, self.hindsight)

    def decide_approval(
        self,
        tenant_id: str,
        action_id: str,
        decision: Literal["approved", "rejected"] | str,
        rationale: str,
    ) -> dict[str, object]:
        if decision not in {"approved", "rejected"}:
            raise ValueError(f"Invalid approval decision '{decision}'; expected 'approved' or 'rejected'")
        clean_action_id = action_id.strip()
        if not clean_action_id:
            raise ValueError("action_id must not be empty")

        state = self.store.get_tenant(tenant_id)
        playbooks_bundle = generate_survival_playbooks(state, self.hindsight)
        playbook_match = next(
            (
                p
                for p in playbooks_bundle["playbooks"]  # type: ignore[attr-defined]
                if isinstance(p, dict) and p.get("action_id") == clean_action_id
            ),
            None,
        )
        title = str(playbook_match.get("title", clean_action_id)) if playbook_match else clean_action_id
        kind = str(playbook_match.get("kind", "manual_action")) if playbook_match else "manual_action"
        expected_impact = (
            str(playbook_match.get("expected_impact", "0.00")) if playbook_match else "0.00"
        )

        self.store.save_approval(
            tenant_id,
            {
                "action_id": clean_action_id,
                "kind": kind,
                "title": title,
                "status": decision,
                "expected_cash_impact": expected_impact,
                "rationale": rationale,
            },
        )

        ep = self.hindsight.retain(
            tenant_id=tenant_id,
            content=f"Human {decision} playbook {clean_action_id} ({title}): {rationale}",
            source_record_ids=[clean_action_id],
            metadata={
                "kind": "human_decision",
                "action_id": clean_action_id,
                "decision": decision,
            },
            fact_key=f"approval:{clean_action_id}:decision",
        )

        self.store.append_audit(
            tenant_id,
            {
                "actor": "human_owner",
                "tool_name": "decide_approval",
                "summary": f"{decision} {clean_action_id}: {rationale}",
            },
        )

        return {
            "tenant_id": tenant_id,
            "action_id": clean_action_id,
            "status": decision,
            "rationale": rationale,
            "retained_episode": {
                "content": ep.content,
                "source_record_ids": list(ep.source_record_ids),
                "fact_key": ep.fact_key or f"approval:{clean_action_id}:decision",
                "superseded": ep.superseded,
                "timestamp": ep.created_at.isoformat(),
            },
        }

    def simulate_voip_p2p(
        self,
        tenant_id: str,
        invoice_id: str,
        promised_date: date | str,
        payment_rule: str,
        approved_by_human: bool,
    ) -> dict[str, object]:
        parsed_date = (
            date.fromisoformat(promised_date)
            if isinstance(promised_date, str)
            else promised_date
        )
        return process_voip_p2p_event(
            store=self.store,
            hindsight=self.hindsight,
            tenant_id=tenant_id,
            invoice_id=invoice_id,
            promised_date=parsed_date,
            payment_rule=payment_rule,
            approved_by_human=approved_by_human,
        )

    def get_eval_replay(self, tenant_id: str) -> dict[str, object]:
        self.store.get_tenant(tenant_id)
        return run_chronological_replay(CHRONOLOGICAL_REPLAY_EVENTS, tenant_id=tenant_id)

    def get_memory_evidence(self, tenant_id: str) -> dict[str, object]:
        self.store.get_tenant(tenant_id)
        _, evidence = _collect_memory_episodes(tenant_id, self.hindsight)
        active_count = sum(1 for item in evidence if not item.get("superseded"))
        superseded_count = sum(1 for item in evidence if item.get("superseded"))
        return {
            "tenant_id": tenant_id,
            "episodes": evidence,
            "active_count": active_count,
            "superseded_count": superseded_count,
        }

    def list_mcp_servers(self, tenant_id: str) -> list[dict[str, object]]:
        self.store.get_tenant(tenant_id)
        return [
            {
                "server_id": s.server_id,
                "provider": s.provider,
                "transport": s.transport,
                "read_only": s.read_only,
                "allowed_tools": sorted(s.allowed_tools),
            }
            for s in self.mcp_host.list_servers(tenant_id)
        ]
