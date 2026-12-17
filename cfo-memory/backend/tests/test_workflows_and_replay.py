from __future__ import annotations

import os
import unittest
from dataclasses import replace
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from app.api import CFOService
from app.memory.hindsight_client import HttpHindsightClient, InMemoryHindsightClient
from app.storage import DEMO_TENANT_ID, InMemoryTenantStore, seed_msme_demo
from app.workflows import run_chronological_replay


def _assert_no_floats(obj: object, path: str = "root") -> None:
    if isinstance(obj, float):
        raise AssertionError(f"Unexpected float at {path}: {obj!r}")
    if isinstance(obj, dict):
        for k, v in obj.items():
            _assert_no_floats(v, f"{path}.{k}")
    elif isinstance(obj, (list, tuple)):
        for idx, item in enumerate(obj):
            _assert_no_floats(item, f"{path}[{idx}]")


class WorkflowsAndReplayTests(unittest.TestCase):
    def test_compare_and_forecast_surface_memory_shortfall_and_queues(self) -> None:
        svc = CFOService()
        compare = svc.get_compare(DEMO_TENANT_ID)

        self.assertEqual(compare["tenant_id"], DEMO_TENANT_ID)
        self.assertEqual(compare["currency"], "INR")
        self.assertEqual(compare["cash_position"], "382980.00")

        without_mem = compare["without_memory"]
        with_mem = compare["with_memory"]
        assert isinstance(without_mem, dict)
        assert isinstance(with_mem, dict)

        self.assertIsNone(without_mem["first_shortfall_week"])
        self.assertEqual(without_mem["lowest_closing_cash"], "132980.00")
        self.assertEqual(with_mem["first_shortfall_week"], 3)
        self.assertEqual(with_mem["lowest_closing_cash"], "47980.00")
        self.assertEqual(len(without_mem["weeks"]), 13)  # type: ignore[arg-type]
        self.assertEqual(len(with_mem["weeks"]), 13)  # type: ignore[arg-type]

        dispute_ids = [d["invoice_id"] for d in compare["dispute_queue"]]  # type: ignore[index]
        collectible_ids = [c["invoice_id"] for c in compare["overdue_collectible"]]  # type: ignore[index]
        self.assertEqual(dispute_ids, ["INV-104"])
        self.assertEqual(collectible_ids, ["INV-101"])

        evidence = compare["memory_evidence"]
        assert isinstance(evidence, list)
        self.assertGreaterEqual(len(evidence), 5)
        for item in evidence:
            assert isinstance(item, dict)
            self.assertIn("content", item)
            self.assertIn("source_record_ids", item)
            self.assertIn("fact_key", item)
            self.assertIn("superseded", item)

        _assert_no_floats(compare)

        fc_with = svc.get_forecast(DEMO_TENANT_ID, use_memory=True)
        fc_without = svc.get_forecast(DEMO_TENANT_ID, use_memory=False)
        self.assertEqual(fc_with["forecast"]["base"]["first_shortfall_week"], 3)  # type: ignore[index]
        self.assertIsNone(fc_without["forecast"]["base"]["first_shortfall_week"])  # type: ignore[index]

    def test_playbooks_ranking_decimal_formatting_and_approval_decision(self) -> None:
        svc = CFOService()
        bundle = svc.get_playbooks(DEMO_TENANT_ID)

        self.assertEqual(bundle["tenant_id"], DEMO_TENANT_ID)
        self.assertEqual(bundle["baseline_lowest_cash"], "47980.00")
        playbooks = bundle["playbooks"]
        assert isinstance(playbooks, list)
        self.assertEqual(len(playbooks), 3)
        self.assertEqual(
            [p["action_id"] for p in playbooks],
            ["act_voip_101", "act_discount_101", "act_stretch_204"],
        )
        self.assertEqual(
            [p["kind"] for p in playbooks],
            ["voip_p2p_call", "early_pay_discount", "stretch_discretionary_ap"],
        )
        self.assertEqual(playbooks[0]["expected_impact"], "118000.00")
        self.assertEqual(playbooks[0]["projected_lowest_cash"], "165980.00")
        self.assertEqual(playbooks[1]["expected_impact"], "116230.00")
        self.assertEqual(playbooks[1]["projected_lowest_cash"], "164210.00")
        self.assertEqual(playbooks[2]["expected_impact"], "88500.00")
        self.assertEqual(playbooks[2]["projected_lowest_cash"], "136480.00")

        for item in playbooks:
            self.assertTrue(item["requires_human_approval"])
            self.assertEqual(item["status"], "pending_approval")
            self.assertTrue(str(item["memory_note"]))

        _assert_no_floats(bundle)

        decision_res = svc.decide_approval(
            DEMO_TENANT_ID,
            "act_stretch_204",
            "approved",
            "Owner approved 50% GPU deferral to protect payroll",
        )
        self.assertEqual(decision_res["status"], "approved")
        self.assertEqual(decision_res["retained_episode"]["fact_key"], "approval:act_stretch_204:decision")  # type: ignore[index]

        refreshed = svc.get_playbooks(DEMO_TENANT_ID)
        stretch_item = next(
            p for p in refreshed["playbooks"] if p["action_id"] == "act_stretch_204"  # type: ignore[attr-defined]
        )
        self.assertEqual(stretch_item["status"], "approved")

        with self.assertRaises(ValueError):
            svc.decide_approval(DEMO_TENANT_ID, "act_voip_101", "auto_execute", "invalid")

    def test_voip_p2p_requires_approval_blocks_disputes_and_supersedes_memory(self) -> None:
        svc = CFOService()

        # Unapproved outbound VoIP call must be blocked with PermissionError
        with self.assertRaises(PermissionError):
            svc.simulate_voip_p2p(
                DEMO_TENANT_ID,
                "INV-101",
                "2026-12-22",
                "Apex Retail pays on 22nd after reminder",
                approved_by_human=False,
            )

        # Disputed invoice must be rejected with ValueError
        with self.assertRaises(ValueError):
            svc.simulate_voip_p2p(
                DEMO_TENANT_ID,
                "INV-104",
                "2026-12-22",
                "Attempt call on disputed invoice",
                approved_by_human=True,
            )

        # Approved VoIP P2P updates timing, Week 1 inflows, and supersedes stale Apex Retail delay
        res = svc.simulate_voip_p2p(
            DEMO_TENANT_ID,
            "INV-101",
            "2026-12-22",
            "Apex Retail confirmed NEFT on 22nd post-GST",
            approved_by_human=True,
        )
        self.assertEqual(res["retained_episode"]["fact_key"], "customer:Apex Retail:delay")  # type: ignore[index]
        self.assertFalse(res["retained_episode"]["superseded"])  # type: ignore[index]

        compare = res["compare"]
        assert isinstance(compare, dict)
        self.assertEqual(compare["overdue_collectible"][0]["behavioral_delay_days"], 15)  # type: ignore[index]
        self.assertEqual(compare["with_memory"]["weeks"][0]["inflows"], "118000.00")  # type: ignore[index]
        self.assertEqual(compare["with_memory"]["weeks"][0]["closing_cash"], "500980.00")  # type: ignore[index]

        all_apex = svc.hindsight.recall(DEMO_TENANT_ID, "Apex Retail", limit=10, include_superseded=True)
        apex_delay_eps = [ep for ep in all_apex if ep.fact_key == "customer:Apex Retail:delay"]
        self.assertEqual(len(apex_delay_eps), 3)
        self.assertEqual(sum(1 for ep in apex_delay_eps if ep.superseded), 2)
        self.assertEqual(sum(1 for ep in apex_delay_eps if not ep.superseded), 1)

    def test_voip_p2p_resolves_week3_shortfall_when_delayed_ar_pulled_before_week3(self) -> None:
        store = InMemoryTenantStore()
        hs = InMemoryHindsightClient()
        state = seed_msme_demo(store, hs)

        # Simulate Apex Retail initially paying +35d late (Week 4: 2027-01-11)
        updated_invoices = [
            replace(inv, behavioral_delay_days=35) if inv.invoice_id == "INV-101" else inv
            for inv in state.invoices
        ]
        state.invoices = updated_invoices
        hs.retain(
            DEMO_TENANT_ID,
            "Apex Retail pays 35 days late",
            ["INV-095"],
            metadata={"delay_days": "35"},
            fact_key="customer:Apex Retail:delay",
        )

        svc = CFOService(store=store, hindsight=hs, seed_demo=False)
        before = svc.get_compare(DEMO_TENANT_ID)
        self.assertEqual(before["with_memory"]["first_shortfall_week"], 3)  # type: ignore[index]
        self.assertEqual(before["with_memory"]["lowest_closing_cash"], "-70020.00")  # type: ignore[index]

        after = svc.simulate_voip_p2p(
            DEMO_TENANT_ID,
            "INV-101",
            "2026-12-28",
            "Apex Retail pays on 28th post-GST billing",
            approved_by_human=True,
        )
        after_with = after["compare"]["with_memory"]  # type: ignore[index]
        self.assertEqual(after_with["first_shortfall_week"], 3)
        self.assertEqual(after_with["lowest_closing_cash"], "47980.00")

    def test_chronological_replay_beats_stateless_with_zero_leakage(self) -> None:
        svc = CFOService()
        replay = svc.get_eval_replay(DEMO_TENANT_ID)

        self.assertGreaterEqual(replay["events_evaluated"], 20)  # type: ignore[arg-type]
        self.assertEqual(replay["leakage_violations"], 0)
        self.assertTrue(replay["anti_leakage_verified"])
        self.assertEqual(replay["arithmetic_exactness_pct"], "100.0")
        self.assertEqual(replay["unapproved_external_actions"], 0)
        self.assertEqual(replay["stale_fact_override_accuracy"], 1.0)
        self.assertEqual(replay["memory_evidence_rate"], 1.0)
        self.assertGreater(
            replay["candidate_shortfall_warning_rate"],  # type: ignore[arg-type]
            replay["stateless_shortfall_warning_rate"],  # type: ignore[arg-type]
        )

        stateless = replay["stateless_baseline"]
        candidate = replay["hindsight_candidate"]
        assert isinstance(stateless, dict)
        assert isinstance(candidate, dict)
        self.assertLess(Decimal(str(candidate["mae_inr"])), Decimal(str(stateless["mae_inr"])))

        # Verify strict anti-future-leakage at evt_01 (0d) and evt_14 (+10d, before evt_16 +18d)
        trace = replay["checkpoint_trace"]
        assert isinstance(trace, list)
        evt_01_row = next(r for r in trace if r["event_id"] == "evt_01")
        evt_14_row = next(r for r in trace if r["event_id"] == "evt_14")
        evt_17_row = next(r for r in trace if r["event_id"] == "evt_17")
        self.assertEqual(evt_01_row["candidate_predicted_delay"], 0)
        self.assertEqual(evt_14_row["candidate_predicted_delay"], 10)
        self.assertEqual(evt_17_row["candidate_predicted_delay"], 18)

        # Direct call verification
        direct = run_chronological_replay()
        self.assertEqual(direct["events_evaluated"], replay["events_evaluated"])

    def test_memory_evidence_mcp_servers_and_http_hindsight_toggle(self) -> None:
        svc = CFOService()
        mem = svc.get_memory_evidence(DEMO_TENANT_ID)
        self.assertGreaterEqual(mem["active_count"], 5)  # type: ignore[arg-type]
        self.assertEqual(mem["superseded_count"], 1)

        servers = svc.list_mcp_servers(DEMO_TENANT_ID)
        self.assertTrue(any(s["server_id"] == "zoho-demo" and s["read_only"] for s in servers))
        self.assertTrue(any(s["server_id"] == "voip-demo" and s["read_only"] for s in servers))

        with patch.dict(os.environ, {"HINDSIGHT_API_ENABLED": "true"}):
            svc_http = CFOService(seed_demo=False)
            self.assertIsInstance(svc_http.hindsight, HttpHindsightClient)

        with self.assertRaises(KeyError):
            svc.get_compare("unknown_tenant")


if __name__ == "__main__":
    unittest.main()
