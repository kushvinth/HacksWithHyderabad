from __future__ import annotations

import ast
import json
import unittest
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from app.finance.engine import (
    InvoiceRecord,
    build_13_week_forecast,
    compute_cash_position,
    compute_receivables_aging,
    split_dispute_and_late_ar,
    validate_invoice_totals,
)
from app.memory.hindsight_client import (
    HttpHindsightClient,
    InMemoryHindsightClient,
    bank_id_for_tenant,
)
from app.storage import (
    CHRONOLOGICAL_REPLAY_EVENTS,
    DEMO_AS_OF_DATE,
    DEMO_TENANT_ID,
    InMemoryTenantStore,
    seed_msme_demo,
)


class _FakeHttpResponse:
    def __init__(self, payload: object) -> None:
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> _FakeHttpResponse:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        return None


class HindsightSupersedingAndHttpTests(unittest.TestCase):
    def test_stale_fact_superseding_with_fact_key_and_tenant_isolation(self) -> None:
        hs = InMemoryHindsightClient()
        ep1 = hs.retain(
            "t1",
            "Apex Retail pays 10 days after Net-30 due date.",
            ["INV-072"],
            fact_key="customer:Apex Retail:delay",
        )
        ep2 = hs.retain(
            "t1",
            "Apex Retail shifted to 18 days after Net-30 due date.",
            ["INV-088"],
            fact_key="customer:Apex Retail:delay",
        )
        # Same fact_key in a different tenant must not affect t1 or be affected by t1
        other_ep = hs.retain(
            "t2",
            "Apex Retail pays on time in t2.",
            ["INV-999"],
            fact_key="customer:Apex Retail:delay",
        )

        self.assertFalse(ep1.superseded)
        self.assertFalse(ep2.superseded)
        self.assertFalse(other_ep.superseded)

        active_recall = hs.recall("t1", "Apex Retail due date")
        self.assertEqual(len(active_recall), 1)
        self.assertIn("18 days", active_recall[0].content)
        self.assertFalse(active_recall[0].superseded)

        all_recall = hs.recall("t1", "Apex Retail due date", include_superseded=True)
        self.assertEqual(len(all_recall), 2)
        self.assertEqual(sum(1 for ep in all_recall if ep.superseded), 1)

        active_reflect = hs.reflect("t1", "Apex Retail payment timing")
        self.assertEqual(len(active_reflect["supporting_episodes"]), 1)
        all_reflect = hs.reflect("t1", "Apex Retail payment timing", include_superseded=True)
        self.assertEqual(len(all_reflect["supporting_episodes"]), 2)

        t2_recall = hs.recall("t2", "Apex Retail")
        self.assertEqual(len(t2_recall), 1)
        self.assertIn("on time", t2_recall[0].content)

    def test_retain_without_fact_key_does_not_supersede(self) -> None:
        hs = InMemoryHindsightClient()
        hs.retain("t1", "Apex Retail prefers GST PDF attached", ["INV-070"])
        hs.retain("t1", "Apex Retail accounts payable closes Fridays", ["INV-071"])
        eps = hs.recall("t1", "Apex Retail")
        self.assertEqual(len(eps), 2)
        self.assertTrue(all(not ep.superseded for ep in eps))

    def test_secret_rejection_before_http_transmission(self) -> None:
        hs_mem = InMemoryHindsightClient()
        with self.assertRaises(ValueError):
            hs_mem.retain("t1", "token ghp_1234567890abcdef", ["doc1"])
        with self.assertRaises(ValueError):
            hs_mem.retain("t1", "safe content", ["doc1"], metadata={"auth": "Bearer abcdefghijklmnop1234"})

        hs_http = HttpHindsightClient(base_url="http://hindsight.local:8888", api_key="secret-bearer")
        with patch("urllib.request.urlopen") as mocked_urlopen:
            with self.assertRaises(ValueError):
                hs_http.retain("t1", "api key sk_live_1234567890abcdef", ["doc1"])
            with self.assertRaises(ValueError):
                hs_http.retain("t1", "normal note", ["doc1"], metadata={"slack": "xoxb-1234567890-abcdef"})
            mocked_urlopen.assert_not_called()

    def test_http_hindsight_client_serializes_retain_recall_and_reflect(self) -> None:
        client = HttpHindsightClient(base_url="http://localhost:8888/", api_key="hs_test_token")
        captured_requests: list[tuple[str, dict[str, str], dict[str, object]]] = []

        def fake_urlopen(req: object, timeout: float = 10.0) -> _FakeHttpResponse:
            url = req.full_url  # type: ignore[attr-defined]
            headers = {k.lower(): v for k, v in req.header_items()}  # type: ignore[attr-defined]
            body = json.loads(req.data.decode("utf-8"))  # type: ignore[attr-defined]
            captured_requests.append((url, headers, body))
            if url.endswith("/memories"):
                return _FakeHttpResponse({"status": "ok"})
            if url.endswith("/memories/recall"):
                return _FakeHttpResponse(
                    {
                        "results": [
                            {
                                "content": "Apex Retail old rule",
                                "source_record_ids": ["INV-072"],
                                "fact_key": "customer:Apex Retail:delay",
                                "superseded": True,
                            },
                            {
                                "content": "Apex Retail 18d delay rule",
                                "source_record_ids": ["INV-088"],
                                "metadata": {"kind": "customer_behavior"},
                                "fact_key": "customer:Apex Retail:delay",
                                "superseded": False,
                            },
                        ]
                    }
                )
            return _FakeHttpResponse(
                {
                    "supporting_episodes": [
                        {
                            "content": "Apex Retail 18d delay rule",
                            "source_record_ids": ["INV-088"],
                            "fact_key": "customer:Apex Retail:delay",
                            "superseded": False,
                        }
                    ]
                }
            )

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            ep = client.retain(
                "msme_demo",
                "Apex Retail pays 18 days late",
                ["INV-088"],
                metadata={"kind": "customer_behavior"},
                fact_key="customer:Apex Retail:delay",
            )
            recalled = client.recall("msme_demo", "Apex Retail delay", limit=5)
            reflected = client.reflect("msme_demo", "How late does Apex Retail pay?")

        expected_bank = bank_id_for_tenant("msme_demo")
        self.assertEqual(ep.bank_id, expected_bank)
        self.assertEqual(ep.fact_key, "customer:Apex Retail:delay")

        retain_url, retain_headers, retain_body = captured_requests[0]
        self.assertEqual(retain_url, f"http://localhost:8888/v1/default/banks/{expected_bank}/memories")
        self.assertEqual(retain_headers.get("authorization"), "Bearer hs_test_token")
        self.assertEqual(retain_headers.get("content-type"), "application/json")
        self.assertEqual(retain_body["items"][0]["fact_key"], "customer:Apex Retail:delay")  # type: ignore[index]
        self.assertEqual(retain_body["items"][0]["source_record_ids"], ["INV-088"])  # type: ignore[index]

        self.assertEqual(len(recalled), 1)
        self.assertEqual(recalled[0].content, "Apex Retail 18d delay rule")
        self.assertEqual(len(reflected["supporting_episodes"]), 1)  # type: ignore[arg-type]


class TenantStoreAndSeedTests(unittest.TestCase):
    def test_in_memory_tenant_store_crud_and_isolation(self) -> None:
        store = InMemoryTenantStore()
        hs = InMemoryHindsightClient()
        state = seed_msme_demo(store, hs)

        self.assertEqual(store.list_tenants(), [DEMO_TENANT_ID])
        self.assertEqual(store.get_tenant(DEMO_TENANT_ID).business_name, state.business_name)

        # Upsert approval by action_id and guard against float values
        with self.assertRaises(TypeError):
            store.save_approval(DEMO_TENANT_ID, {"action_id": "bad", "impact": 12.34})

        store.save_approval(DEMO_TENANT_ID, {"action_id": "act_1", "status": "pending_approval"})
        store.save_approval(DEMO_TENANT_ID, {"action_id": "act_1", "status": "approved"})
        matched = [a for a in store.get_tenant(DEMO_TENANT_ID).approvals if a.get("action_id") == "act_1"]
        self.assertEqual(len(matched), 1)
        self.assertEqual(matched[0]["status"], "approved")

        # Update invoice and block cross-tenant updates
        inv_101 = next(i for i in state.invoices if i.invoice_id == "INV-101")
        updated = replace(inv_101, behavioral_delay_days=21)
        store.update_invoice(DEMO_TENANT_ID, updated)
        refetched = next(i for i in store.get_tenant(DEMO_TENANT_ID).invoices if i.invoice_id == "INV-101")
        self.assertEqual(refetched.behavioral_delay_days, 21)

        foreign = InvoiceRecord(
            "INV-X",
            "other_tenant",
            "AR",
            "Other",
            date(2026, 12, 1),
            date(2026, 12, 10),
            Decimal("100.00"),
            Decimal("0.00"),
            Decimal("100.00"),
        )
        with self.assertRaises(ValueError):
            store.update_invoice(DEMO_TENANT_ID, foreign)

        store.append_audit(DEMO_TENANT_ID, {"actor": "owner", "tool_name": "approve", "summary": "ok"})
        self.assertEqual(store.get_tenant(DEMO_TENANT_ID).audit_log[-1]["actor"], "owner")

    def test_seed_msme_demo_invariants_and_behavioral_shortfall_shift(self) -> None:
        store = InMemoryTenantStore()
        hs = InMemoryHindsightClient()
        state = seed_msme_demo(store, hs)

        # >= 20 chronological replay events spanning 2026-01 to 2026-12
        self.assertGreaterEqual(len(CHRONOLOGICAL_REPLAY_EVENTS), 20)
        dates = [e.event_date for e in CHRONOLOGICAL_REPLAY_EVENTS]
        self.assertEqual(dates, sorted(dates))
        self.assertEqual(dates[0].month, 1)
        self.assertEqual(dates[-1].month, 12)
        self.assertTrue(all(isinstance(e.amount, Decimal) for e in CHRONOLOGICAL_REPLAY_EVENTS))

        # 12-month ledger transactions and exact Decimal cash position
        tx_months = {tx.tx_date.month for tx in state.transactions}
        self.assertEqual(tx_months, set(range(1, 13)))
        cash = compute_cash_position(state.opening_cash, state.transactions, DEMO_AS_OF_DATE, state.currency)
        self.assertEqual(cash, Decimal("382980.00"))

        # All invoices pass deterministic total validation
        for inv in state.invoices:
            self.assertEqual(validate_invoice_totals(inv), [])

        # AR aging and disputed vs collectible separation
        aging = compute_receivables_aging(state.invoices, DEMO_AS_OF_DATE, state.currency)
        self.assertEqual(aging["1_30_days"], Decimal("118000.00"))
        self.assertEqual(aging["31_60_days"], Decimal("85000.00"))
        self.assertEqual(aging["total"], Decimal("203000.00"))

        queues = split_dispute_and_late_ar(state.invoices, DEMO_AS_OF_DATE, state.currency)
        self.assertEqual([i.invoice_id for i in queues["disputed"]], ["INV-104"])
        self.assertEqual([i.invoice_id for i in queues["overdue_collectible"]], ["INV-101"])
        self.assertEqual(queues["overdue_collectible"][0].behavioral_delay_days, 18)

        bill_204 = next(i for i in state.invoices if i.invoice_id == "BILL-204")
        self.assertTrue(bill_204.discretionary)
        self.assertTrue(any(r.item_id == "REC-1" and r.label == "Payroll & Ops" for r in state.recurring))

        # Day-1 (without memory) vs Day-30 (with memory) forecast shift
        nominal_invoices = [
            replace(inv, behavioral_delay_days=0, disputed=False, dispute_reason="")
            for inv in state.invoices
        ]
        fc_without = build_13_week_forecast(
            as_of_date=DEMO_AS_OF_DATE,
            opening_cash=cash,
            invoices=nominal_invoices,
            recurring_items=state.recurring,
            min_cash_reserve=state.min_cash_reserve,
            currency=state.currency,
        )["base"]
        fc_with = build_13_week_forecast(
            as_of_date=DEMO_AS_OF_DATE,
            opening_cash=cash,
            invoices=state.invoices,
            recurring_items=state.recurring,
            min_cash_reserve=state.min_cash_reserve,
            currency=state.currency,
        )["base"]

        self.assertIsNone(fc_without.first_shortfall_week)
        self.assertGreaterEqual(fc_without.lowest_closing_cash, state.min_cash_reserve)
        self.assertEqual(fc_with.first_shortfall_week, 3)
        self.assertEqual(fc_with.lowest_closing_cash, Decimal("47980.00"))
        self.assertLess(fc_with.lowest_closing_cash, state.min_cash_reserve)

        # Hindsight memory has active 18-day rule and superseded 10-day rule
        apex_active = hs.recall(DEMO_TENANT_ID, "Apex Retail payment")
        self.assertEqual(len(apex_active), 1)
        self.assertIn("18-day", apex_active[0].content)
        apex_all = hs.recall(DEMO_TENANT_ID, "Apex Retail payment", include_superseded=True)
        self.assertEqual(len(apex_all), 2)

    def test_orm_models_schema_synced_with_engine(self) -> None:
        models_path = Path(__file__).resolve().parents[1] / "app" / "db" / "models.py"
        tree = ast.parse(models_path.read_text(encoding="utf-8"))
        class_fields: dict[str, set[str]] = {}
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                fields = {
                    stmt.target.id
                    for stmt in node.body
                    if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name)
                }
                class_fields[node.name] = fields

        self.assertTrue(
            {"discretionary", "disputed", "dispute_reason", "behavioral_delay_days"}.issubset(
                class_fields["Invoice"]
            )
        )
        self.assertTrue(
            {"expected_cash_impact", "outcome_notes"}.issubset(class_fields["ApprovalAction"])
        )


if __name__ == "__main__":
    unittest.main()
