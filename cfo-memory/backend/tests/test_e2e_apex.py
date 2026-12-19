"""End-to-end Apex story through the HTTP API only (FakeMemory, SQLite): seed -> Q4 -> commit -> Q5.

Covers the integration seams between lanes: demo seed, home, cash compare, the decision loop with the
booked Murugan payable as an order cost, approval through the generic actions endpoint, outbox tags,
belief cards and lenses, the demo clock (ERP invoices/payments, CA correction, reviews), profile
versioning, cross-org isolation and a restart on the same SQLite file.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from typing import Any

from helpers import auth_headers, make_org, make_test_app
from sqlalchemy import select

from app.db.models import MemoryOutbox, PaymentProfile

CRITERIA = {
    "thesis": "Metro is our anchor OEM; the rush order keeps the line full in March.",
    "assumptions": [{"key": "collection_day", "value": 45, "unit": "day"}],
    "alternatives": ["decline", "ask for an advance"],
    "urgency_context": "Metro needs confirmation by Friday.",
}


def _numbers(evaluation: dict[str, Any]) -> dict[str, Any]:
    """The deterministic part of an evaluation (engine numbers, verdicts, statutory, deja vu)."""
    return {
        "recommended": evaluation["recommended_option_id"],
        "fault_line": evaluation["fault_line"],
        "stakes_level": evaluation["stakes_level"],
        "options": [
            {
                "option_id": o["option_id"], "verdict": o["verdict"], "reason": o["reason"],
                "books": o["books"], "memory": o["memory"],
                "statutory": o["statutory"],
                "deja_vu": sorted(d["decision_id"] for d in o.get("deja_vu") or []),
            }
            for o in evaluation["options"]
        ],
    }


class ApexEndToEnd(unittest.TestCase):
    def setUp(self) -> None:
        self.app, self.client, self.sf, self.mem = make_test_app()
        r = self.client.post("/api/v1/demo/seed")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.org_id = body["org_id"]
        self.F = auth_headers(body["tokens"]["founder"])
        self.CA = auth_headers(body["tokens"]["ca"])
        self.base = f"/api/v1/orgs/{self.org_id}"

    # ------------------------------------------------------------------ helpers
    def get(self, path: str, headers: dict[str, str] | None = None, status: int = 200) -> Any:
        r = self.client.get(self.base + path, headers=headers or self.F)
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def post(self, path: str, body: Any = None, headers: dict[str, str] | None = None, status: int = 200) -> Any:
        r = self.client.post(self.base + path, json=body, headers=headers or self.F)
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def _ids(self) -> tuple[str, str]:
        metro = self.get("/counterparties/metro-auto/belief")["counterparty"]["id"]
        alerts = self.get("/statutory/alerts")
        exposure = [a for a in alerts["items"] if a["kind"] == "msme_year_end_exposure"]
        self.assertEqual(len(exposure), 1, alerts)
        return metro, exposure[0]["event_id"]

    def _create_and_evaluate(self) -> tuple[str, dict[str, Any]]:
        metro, murugan_event = self._ids()
        d = self.post("/decisions", {
            "category": "credit_order", "title": "Metro Auto Q4 rush order", "counterparty_id": metro,
            "inputs": {"customer_id": metro, "amount": "3500000", "terms_days": 45,
                       "costs": [{"event_id": murugan_event}]},
        }, status=201)
        self.assertEqual({m["field"] for m in d["missing_info"]},
                         {"thesis", "assumptions", "alternatives", "urgency_context"})
        did = d["id"]
        self.assertTrue(did.startswith("decision-2027-02-metro-auto"))
        r = self.client.post(f"{self.base}/decisions/{did}/evaluate", headers=self.F)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["error"]["code"], "missing_info")
        patched = self.client.patch(f"{self.base}/decisions/{did}", json={"criteria": CRITERIA}, headers=self.F)
        self.assertEqual(patched.status_code, 200, patched.text)
        self.assertEqual(patched.json()["missing_info"], [])
        return did, self.post(f"/decisions/{did}/evaluate")

    # ------------------------------------------------------------------ the story
    def test_q4_to_q5_story(self) -> None:
        # Home and the books-vs-memory view on Day 0.
        home = self.get("/home")
        self.assertEqual(home["cash_today"], "1620000.00")
        self.assertEqual(home["buffer_days"], "27.0")
        self.assertEqual(home["lowest"]["amount"], "-580000.00")
        self.assertEqual(home["lowest"]["day"], 50)
        self.assertEqual(home["missing"], [])
        self.assertIn(home["memory_status"], ("ok", "syncing", "degraded"))

        cmp_ = self.get("/cash/compare")
        self.assertEqual(cmp_["memory"]["lowest"], "-580000.00")
        self.assertEqual(cmp_["memory"]["lowest_day"], 50)

        # Q4 decision: Metro Rs 35L, the booked Murugan payable is the order's cost.
        did, ev = self._create_and_evaluate()
        self.assertEqual(ev["stakes_level"], 3)
        opts = {o["option_id"]: o for o in ev["options"]}
        as_is, adv, decline = opts["accept_as_is"], opts["advance_35"], opts["decline"]

        self.assertEqual(as_is["verdict"], "unsafe")
        self.assertEqual(as_is["books"]["lowest"], "1620000.00")
        self.assertEqual(as_is["books"]["lowest_day"], 0)
        self.assertEqual(as_is["memory"]["lowest"], "-580000.00")
        self.assertEqual(as_is["memory"]["lowest_day"], 50)
        self.assertEqual(as_is["memory"]["days_under_floor"], 28)
        self.assertEqual([s["tax_hit"] for s in as_is["statutory"]], ["553696.00"])
        self.assertEqual(as_is["statutory"][0]["due"], "2027-03-27")
        self.assertIn("decision-2026-04-metro-auto", [d["decision_id"] for d in as_is["deja_vu"]])

        self.assertEqual(adv["verdict"], "tight")
        self.assertEqual(adv["memory"]["lowest"], "645000.00")
        self.assertEqual(adv["statutory"], [])
        self.assertEqual(adv["meta"]["advance_amount"], "1225000.00")

        self.assertEqual(decline["verdict"], "safe")
        self.assertEqual(decline["memory"]["lowest"], "1620000.00")

        self.assertEqual(ev["recommended_option_id"], "advance_35")
        self.assertEqual(ev["fault_line"], {"min_advance_pct_no_statutory_risk": "16.57",
                                            "min_advance_pct_safe": "42.29"})

        # Commit -> pending action -> founder approves through the generic actions endpoint.
        commit = self.post(f"/decisions/{did}/commit", {"option_id": "advance_35"}, status=201)
        self.assertEqual(commit["status"], "pending")
        # The CA cannot approve; the founder can, and approval is idempotent.
        r = self.client.post(f"{self.base}/actions/{commit['action_id']}/decide", json={"decision": "approve"},
                             headers=self.CA)
        self.assertEqual(r.status_code, 403, r.text)
        approved = self.post(f"/actions/{commit['action_id']}/decide", {"decision": "approve"})
        self.assertEqual(approved["status"], "executed")
        again = self.post(f"/actions/{commit['action_id']}/decide", {"decision": "approve"})
        self.assertEqual(again["status"], "executed")
        decision = self.get(f"/decisions/{did}")
        self.assertEqual(decision["status"], "committed")
        self.assertEqual(len(decision["review_jobs"]), 3)

        # The Murugan payable was reused, not duplicated: memory lowest is now the tight 6.45L.
        cmp_after = self.get("/cash/compare")
        self.assertEqual(cmp_after["memory"]["lowest"], "645000.00")
        self.assertEqual(cmp_after["memory"]["lowest_day"], 50)

        # Every memory write carries a role tag and a record_kind tag.
        with self.sf() as s:
            rows = list(s.scalars(select(MemoryOutbox).where(MemoryOutbox.org_id == self.org_id)))
        retains = [r for r in rows if r.op in ("retain", "retain_append")]
        self.assertTrue(any(r.document_id == did for r in retains))
        for row in retains:
            self.assertTrue(any(t in ("role:founder", "role:ca") for t in row.tags), row.tags)
            self.assertTrue(any(t.startswith("record_kind:") for t in row.tags), row.tags)

        # Belief card for Metro (founder lens) cites the Q1 lesson.
        belief = self.get("/counterparties/metro-auto/belief")
        self.assertEqual(belief["lens"], "founder")
        self.assertEqual(belief["profile"]["version"], 2)
        self.assertEqual(belief["profile"]["median_delay_days"], 33)
        self.assertEqual([v["version"] for v in belief["versions_history"]], [1, 2])
        self.assertEqual(belief["versions_history"][0]["status"], "replaced")
        self.assertEqual(belief["versions_history"][0]["statement"], "Pays on the 45-day terms")
        self.assertIn("33 days", belief["belief"]["statement"])

        # Q5: advance the demo clock; ERP invoices and payments land, the CA correction applies,
        # and the Day 30/60/90 reviews run in date order.
        clock = self.post("/clock/advance", {"to_date": "2027-06-15"})
        kinds = [h["kind"] for h in clock["happened"]]
        self.assertEqual(kinds.count("invoice_issued"), 2)
        self.assertEqual(kinds.count("payment_received"), 2)
        self.assertIn("ca_correction", kinds)
        reviews = [h for h in clock["happened"] if h["kind"] == "review"]
        self.assertEqual(sorted(h["review_kind"] for h in reviews), ["d30", "d60", "d90"])
        payments = [h for h in clock["happened"] if h["kind"] == "payment_received"]
        self.assertTrue(all(h["invoice_id"] for h in payments))
        reviewed = self.get(f"/decisions/{did}")
        self.assertEqual(len(reviewed["outcomes"]), 3)
        # The remainder is still outstanding on 15 Jun (no Q4 receipt was scheduled): partly verified.
        self.assertEqual(reviewed["status"], reviews[-1]["status"])
        self.assertIn(reviewed["status"], ("partially_verified", "verified", "broken"))

        # The Metro profile changed and the old version is kept.
        after = self.get("/counterparties/metro-auto/belief")
        self.assertEqual(after["profile"]["version"], 3)
        self.assertEqual(after["profile"]["source"], "observed")
        self.assertLess(after["profile"]["median_delay_days"], 33)
        versions = {v["version"]: v for v in after["versions"]}
        self.assertEqual(versions[1]["status"], "replaced")
        self.assertEqual(versions[1]["source"], "owner_set")
        self.assertEqual(versions[2]["status"], "replaced")
        self.assertEqual(versions[2]["median_delay_days"], 33)
        self.assertEqual(versions[2]["replaces_id"], versions[1]["id"])
        self.assertEqual(versions[3]["replaces_id"], versions[2]["id"])
        with self.sf() as s:
            n = len(s.scalars(select(PaymentProfile).where(
                PaymentProfile.org_id == self.org_id,
                PaymentProfile.counterparty_id == after["counterparty"]["id"])).all())
        self.assertEqual(n, 3)

        # CA correction on Kaveri's GST holdback applied.
        kaveri = self.get("/counterparties/kaveri-polymers/belief", headers=self.CA)
        self.assertEqual(kaveri["counterparty"]["gst_holdback"], "verify_gstin")

    def test_ca_lens_hides_founder_only_memories(self) -> None:
        # A CA cannot ask for the founder lens.
        self.get("/counterparties/metro-auto/belief?lens=founder", headers=self.CA, status=403)
        ca = self.get("/counterparties/metro-auto/belief", headers=self.CA)
        self.assertEqual(ca["lens"], "ca")
        founder_only = {"decision-2026-04-metro-auto", "cp-metro-auto-2026-07"}
        self.assertFalse({o.get("document_id") for o in ca["observations"]} & founder_only)
        call = self.mem.calls_of("recall")[-1]
        self.assertEqual(call["tags_match"], "all_strict")
        self.assertIn("role:ca", call["tags"])
        # The same CA filter over the whole bank: CA-tagged Kaveri GST memory yes, founder-only no.
        hits = self.mem.recall(f"msme:{self.org_id}", "Kaveri GST Metro Auto decision paid late",
                               tags=["role:ca"], tags_match="all_strict")
        docs = {h.document_id for h in hits}
        self.assertIn("gst-2026-11-kaveri-polymers", docs)
        self.assertFalse(docs & founder_only)
        # Founder lens sees the founder memory.
        founder = self.get("/counterparties/metro-auto/belief")
        self.assertTrue({o.get("document_id") for o in founder["observations"]} & founder_only)

    def test_cross_org_isolation(self) -> None:
        with self.sf() as s:
            other = make_org(s, founder_name="Priya", name="Other Co Pvt Ltd")
            other_token, other_id = other.token, other.org.id
        H2 = auth_headers(other_token)
        for path in ("/home", "/cash/compare", "/receivables", "/decisions", "/counterparties/metro-auto/belief",
                     "/memory/status", "/actions", "/statutory/alerts"):
            r = self.client.get(self.base + path, headers=H2)
            self.assertEqual(r.status_code, 404, f"{path}: {r.status_code} {r.text}")
        r = self.client.post(f"{self.base}/clock/advance", json={"days": 1}, headers=H2)
        self.assertEqual(r.status_code, 404, r.text)
        # The other org's own routes work, and do not see Apex counterparties.
        self.assertEqual(self.client.get(f"/api/v1/orgs/{other_id}/decisions", headers=H2).status_code, 200)
        r = self.client.get(f"/api/v1/orgs/{other_id}/counterparties/metro-auto/belief", headers=H2)
        self.assertEqual(r.status_code, 404, r.text)
        # No token at all is rejected.
        self.assertIn(self.client.get(self.base + "/home").status_code, (401, 403))


class SchedulerTests(unittest.TestCase):
    def test_scheduler_runs_idempotent_alert_sweeps(self) -> None:
        from app.workers.scheduler import run_once

        _, client, sf, mem = make_test_app()
        self.assertEqual(client.post("/api/v1/demo/seed").status_code, 200)
        first = run_once(sf, mem)
        kinds = {a["alert"]["kind"] for a in first if a.get("kind") == "alert" and isinstance(a.get("alert"), dict)}
        self.assertIn("msme_year_end_exposure", kinds)
        self.assertEqual(run_once(sf, mem), [])  # second sweep raises nothing new


class RestartTests(unittest.TestCase):
    """A fresh app on the same SQLite file reproduces the Q4 evaluation exactly."""

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="cfo-e2e-")
        self.url = f"sqlite:///{os.path.join(self.tmp, 'apex.db')}"

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_restart_same_evaluation(self) -> None:
        app1, c1, sf1, _ = make_test_app(database_url=self.url)
        seed = c1.post("/api/v1/demo/seed").json()
        org_id, F = seed["org_id"], auth_headers(seed["tokens"]["founder"])
        case = ApexEndToEnd()
        case.client, case.F, case.base = c1, F, f"/api/v1/orgs/{org_id}"
        did, first = case._create_and_evaluate()
        c1.close()
        app1.state.engine.dispose()

        app2, c2, sf2, mem2 = make_test_app(database_url=self.url)
        login = c2.post("/api/v1/demo/login", json={"member": "founder", "org_id": org_id})
        self.assertEqual(login.status_code, 200, login.text)
        F2 = auth_headers(login.json()["token"])
        # The old session token still works after the restart too.
        self.assertEqual(c2.get(f"/api/v1/orgs/{org_id}/home", headers=F).status_code, 200)
        r = c2.post(f"/api/v1/orgs/{org_id}/decisions/{did}/evaluate", headers=F2)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(_numbers(r.json()), _numbers(first))
        c2.close()
        app2.state.engine.dispose()


if __name__ == "__main__":
    unittest.main()
