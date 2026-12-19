"""Demo lane: seed, login/reset, chat, deep reviews, eval replay and security."""

from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal

from helpers import auth_headers, make_org, make_test_app  # noqa: F401  (sets sys.path)
from sqlalchemy import select

from app.db.models import (
    Counterparty,
    Decision,
    DecisionOutcome,
    DeepReview,
    Invoice,
    MemoryOutbox,
    Org,
    PaymentProfile,
    ScheduledOccurrence,
)
from app.eval.replay import run_replay
from app.eval.security import leakage_check, redaction_check, sebi_check
from app.memory.fake import FakeMemory
from app.seed import q4_state, seed_apex
from app.services.chat import classify, parse_amount
from app.services.common import validate_memory_tags
from app.services.deep_review import unverified_figures


class SeedTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app, self.client, self.sf, self.mem = make_test_app()

    def test_seed_endpoint_and_q4_state(self) -> None:
        r = self.client.post("/api/v1/demo/seed")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        org_id = body["org_id"]
        self.assertTrue(body["tokens"]["founder"] and body["tokens"]["ca"])
        with self.sf() as s:
            org = s.get(Org, org_id)
            self.assertEqual(org.business_date, date(2027, 2, 5))
            state = q4_state(s, org)
            self.assertEqual(state["opening"], Decimal("1620000.00"))
            self.assertEqual(str(state["opening"]), "1620000.00")
            self.assertEqual(state["murugan_day"], 50)
            self.assertEqual(state["murugan_due"], date(2027, 3, 27))
            self.assertEqual(state["murugan_amount"], Decimal("-2200000.00"))
            tags = {c.tag: c for c in s.scalars(select(Counterparty).where(Counterparty.org_id == org_id))}
            self.assertEqual(set(tags), {"metro-auto", "sri-murugan-steels", "kaveri-polymers", "tooling-supplier"})
            self.assertEqual(tags["sri-murugan-steels"].mse_category, "small")
            self.assertEqual(tags["sri-murugan-steels"].written_agreement_days, 45)
            self.assertEqual(tags["tooling-supplier"].mse_category, "non_mse")
            # Metro order is the decision: not booked as an open invoice.
            open_metro = s.scalars(select(Invoice).where(Invoice.counterparty_id == tags["metro-auto"].id,
                                                         Invoice.paid_date.is_(None))).all()
            self.assertEqual(open_metro, [])
            dec = s.get(Decision, "decision-2026-04-metro-auto")
            self.assertEqual(dec.status, "verified")
            out = s.scalar(select(DecisionOutcome).where(DecisionOutcome.decision_id == dec.id))
            self.assertEqual(out.variances["metro_collection_day"]["delta_days"], 33)
            prof = s.scalar(select(PaymentProfile).where(PaymentProfile.counterparty_id == tags["metro-auto"].id,
                                                    PaymentProfile.status == "active"))
            self.assertEqual(int(prof.median_delay_days), 33)
            occ = s.scalars(select(ScheduledOccurrence).where(ScheduledOccurrence.org_id == org_id)).all()
            self.assertIn("ca_correction", {o.kind for o in occ})
            for row in s.scalars(select(MemoryOutbox).where(MemoryOutbox.org_id == org_id)):
                if row.op != "kb_ingest":
                    validate_memory_tags(row.tags)
                    self.assertTrue(row.timestamp.startswith("2026"))
                self.assertEqual(row.status, "confirmed")
        # Memories reached FakeMemory; KB has the Udyam certificate.
        hits = self.mem.recall(f"msme:{org_id}", "Metro Auto paid late Day 78", tags=["cp:metro-auto"],
                               tags_match="any_strict")
        self.assertTrue(any(h.document_id == "decision-2026-04-metro-auto" for h in hits))
        kb = self.mem.kb_search(f"kb:{org_id}", "Udyam Sri Murugan Steels small manufacturing")
        self.assertEqual(kb[0].document_id, "udyam-sri-murugan-steels")

    def test_login_and_reset(self) -> None:
        org_id = self.client.post("/api/v1/demo/seed").json()["org_id"]
        r = self.client.post("/api/v1/demo/login", json={"member": "ca", "org_id": org_id})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["role"], "ca")
        founder = self.client.post("/api/v1/demo/login", json={"member": "founder"}).json()
        # CA cannot reset; founder can.
        self.assertEqual(self.client.post(f"/api/v1/orgs/{org_id}/demo/reset",
                                          headers=auth_headers(r.json()["token"])).status_code, 403)
        rr = self.client.post(f"/api/v1/orgs/{org_id}/demo/reset", headers=auth_headers(founder["token"]))
        self.assertEqual(rr.status_code, 200, rr.text)
        with self.sf() as s:
            n = len(s.scalars(select(Counterparty).where(Counterparty.org_id == org_id)).all())
            self.assertEqual(n, 4)
            self.assertEqual(q4_state(s, s.get(Org, org_id))["murugan_day"], 50)

    def test_demo_disabled(self) -> None:
        _, client, _, _ = make_test_app(demo_mode=False)
        self.assertEqual(client.post("/api/v1/demo/seed").status_code, 404)


class ChatTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app, self.client, self.sf, self.mem = make_test_app()
        body = self.client.post("/api/v1/demo/seed").json()
        self.org_id, self.tokens = body["org_id"], body["tokens"]

    def _ask(self, q: str, who: str = "founder") -> dict:
        r = self.client.post(f"/api/v1/orgs/{self.org_id}/chat", json={"question": q},
                             headers=auth_headers(self.tokens[who]))
        self.assertEqual(r.status_code, 202, r.text)
        chat_id = r.json()["chat_id"]
        g = self.client.get(f"/api/v1/orgs/{self.org_id}/chat/{chat_id}", headers=auth_headers(self.tokens[who]))
        self.assertEqual(g.status_code, 200, g.text)
        return g.json()

    def test_why_question_uses_recall(self) -> None:
        res = self._ask("Why did Metro Auto pay late last time?")
        self.assertEqual(res["status"], "done")
        self.assertEqual(res["answer"]["intent"], "why")
        self.assertTrue(res["answer"]["citations"])

    def test_decision_and_refusal_and_cash(self) -> None:
        dec = self._ask("Should we take Metro's 35L rush order?")
        self.assertEqual(dec["answer"]["intent"], "decision")
        self.assertEqual(dec["answer"]["amount"], "3500000.00")
        ref = self._ask("Which stocks should I buy?")
        self.assertEqual(ref["answer"]["intent"], "refused")
        cash = self._ask("What is our cash balance?")
        self.assertEqual(cash["answer"]["numbers"]["cash"], "1620000.00")
        self.assertEqual(cash["answer"]["numbers"]["buffer_days"], "27.0")

    def test_ca_lens_hides_founder_only_memories(self) -> None:
        res = self._ask("What happened with Metro Auto and Kaveri Polymers GST?", who="ca")
        for c in res["answer"]["citations"]:
            self.assertNotEqual(c["document_id"], "decision-2026-04-metro-auto")

    def test_classify_and_parse(self) -> None:
        self.assertEqual(classify("why is cash low"), "why")
        self.assertEqual(classify("invest in mutual fund?"), "refused")
        self.assertEqual(parse_amount("buy a 12.5 lakh machine"), "1250000.00")


class DeepReviewTests(unittest.TestCase):
    def test_level3_panel_runs_and_flags_figures(self) -> None:
        app, client, sf, mem = make_test_app()
        body = client.post("/api/v1/demo/seed").json()
        org_id, tok = body["org_id"], body["tokens"]["founder"]
        url = f"/api/v1/orgs/{org_id}/decisions/decision-2026-04-metro-auto/deep-reviews"
        r = client.post(url, json={"level": 3}, headers=auth_headers(tok))
        self.assertEqual(r.status_code, 202, r.text)
        items = client.get(url, headers=auth_headers(tok)).json()["items"]
        self.assertEqual(items[0]["status"], "done")
        self.assertEqual(len(items[0]["result"]["panel"]), 2)
        self.assertEqual(len(mem.calls_of("reflect")), 2)
        self.assertEqual(client.post(f"/api/v1/orgs/{org_id}/decisions/nope/deep-reviews", json={},
                                     headers=auth_headers(tok)).status_code, 404)

    def test_failed_review_when_memory_down(self) -> None:
        app, client, sf, mem = make_test_app()
        body = client.post("/api/v1/demo/seed").json()
        mem.unavailable = True
        url = f"/api/v1/orgs/{body['org_id']}/decisions/decision-2026-04-metro-auto/deep-reviews"
        client.post(url, json={"level": 2}, headers=auth_headers(body["tokens"]["founder"]))
        with sf() as s:
            row = s.scalar(select(DeepReview))
            self.assertEqual(row.status, "failed")

    def test_unverified_figures(self) -> None:
        engine = {"lowest": "-580000.00", "advance": "1225000.00", "rate": "0.135"}
        text = "Cash falls to -₹5,80,000 and an advance of ₹12.25L helps; the rate is 13.5%, but ₹9,99,999 is made up."
        self.assertEqual(unverified_figures(text, engine), ["₹9,99,999"])


class EvalTests(unittest.TestCase):
    def test_replay_cfo_memory_beats_books(self) -> None:
        rep = run_replay()
        books = Decimal(rep["policies"]["books"]["mae_days"])
        cfo = Decimal(rep["policies"]["cfo_memory"]["mae_days"])
        self.assertLess(cfo, books)
        self.assertGreater(rep["policies"]["cfo_memory"]["warned_7d_ahead"],
                           rep["policies"]["books"]["warned_7d_ahead"])
        self.assertEqual(run_replay(), rep)  # deterministic
        self.assertEqual(len(rep["changed_customers"]), 2)

    def test_security_checks(self) -> None:
        leak = leakage_check(FakeMemory())
        self.assertEqual((leak["recalls"], leak["kb_hits"], leak["citations"]), (0, 0, 0))
        self.assertTrue(leak["passed"])
        self.assertTrue(redaction_check()["passed"])
        self.assertTrue(sebi_check()["passed"])

    def test_report_endpoint(self) -> None:
        _, client, sf, _ = make_test_app()
        with sf() as s:
            org, _, _, token = make_org(s)
            org_id = org.id
        r = client.get(f"/api/v1/orgs/{org_id}/eval/report", headers=auth_headers(token))
        self.assertEqual(r.status_code, 200, r.text)
        # The leakage probe never runs inside the GET: it is queued separately (reflect off the request path).
        self.assertEqual(r.json()["tier1"]["security"]["cross_tenant_leakage"]["status"], "not_run")
        self.assertIn("memory_status", r.json())
        self.assertEqual(client.post(f"/api/v1/orgs/{org_id}/eval/security-probe",
                                     headers=auth_headers(token)).status_code, 202)
        r = client.get(f"/api/v1/orgs/{org_id}/eval/report", headers=auth_headers(token))
        self.assertEqual(r.status_code, 200, r.text)
        tier1 = r.json()["tier1"]
        self.assertTrue(tier1["security"]["passed"])
        self.assertEqual(tier1["unapproved_actions"], 0)


if __name__ == "__main__":
    unittest.main()
