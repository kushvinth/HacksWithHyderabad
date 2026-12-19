"""Decision loop tests (spec §10, §15): Q4 evaluation, commit approval, clock + outcome review."""

from __future__ import annotations

import unittest
from datetime import date, timedelta
from decimal import Decimal

from helpers import auth_headers, make_member, make_org, make_test_app
from sqlalchemy import select

from app.api.errors import AppError
from app.db.models import (
    Action,
    BankLine,
    CashEvent,
    Counterparty,
    Decision,
    DecisionExpectation,
    DecisionOutcome,
    FeedItem,
    MemoryOutbox,
    Notification,
    PaymentProfile,
    ReviewJob,
    ScheduledOccurrence,
)
from app.services.action_registry import ACTION_HANDLERS, load_handlers

D = Decimal

CRITERIA = {
    "thesis": "Metro is our anchor OEM; the rush order keeps the line full in March.",
    "assumptions": [{"key": "collection_day", "value": 45, "unit": "day"},
                    {"key": "margin", "value": "0.18", "unit": "ratio"}],
    "alternatives": ["decline", "ask for an advance"],
    "urgency_context": "Metro needs confirmation by Friday.",
}


def _seed(sf, business_date: date, metro_delay: int | None):
    with sf() as s:
        fx = make_org(s, business_date=business_date, commit=False)
        org = fx.org
        metro = Counterparty(org_id=org.id, name="Metro Auto", tag="metro-auto", kind="customer")
        murugan = Counterparty(org_id=org.id, name="Sri Murugan Steels", tag="sri-murugan-steels", kind="supplier",
                               mse_category="small", activity="manufacturer", written_agreement_days=45)
        s.add_all([metro, murugan])
        s.flush()
        if metro_delay is not None:
            s.add(PaymentProfile(org_id=org.id, counterparty_id=metro.id, version=1, status="active",
                                 median_delay_days=D(metro_delay), p75_delay_days=D(metro_delay),
                                 statement="Metro Auto settles about 33 days after the due date"))
        s.add(BankLine(org_id=org.id, date=business_date - timedelta(days=1), description="Opening balance",
                       amount=D("1620000.00"), balance_after=D("1620000.00"), external_id="opening"))
        s.commit()
        return org.id, metro.id, murugan.id, fx.token, fx.member.id


class DecisionQ4Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.app, self.client, self.sf, self.fake = make_test_app()
        self.org_id, self.metro, self.murugan, self.token, self.member_id = _seed(self.sf, date(2027, 2, 5), 33)
        self.h = auth_headers(self.token)

    def _create(self, criteria=None):
        body = {
            "category": "credit_order", "title": "Metro Auto rush order",
            "inputs": {"customer_id": self.metro, "amount": "3500000", "terms_days": 45,
                       "costs": [{"supplier_id": self.murugan, "amount": "2200000", "acceptance_day": 5}]},
        }
        if criteria is not None:
            body["criteria"] = criteria
        r = self.client.post(f"/api/v1/orgs/{self.org_id}/decisions", json=body, headers=self.h)
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def test_criteria_first_missing_info(self) -> None:
        d = self._create()
        self.assertTrue(d["id"].startswith("decision-2027-02-metro-auto-rush-order"))
        fields = {m["field"] for m in d["missing_info"]}
        self.assertEqual(fields, {"thesis", "assumptions", "alternatives", "urgency_context"})
        r = self.client.post(f"/api/v1/orgs/{self.org_id}/decisions/{d['id']}/evaluate", headers=self.h)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["error"]["code"], "missing_info")
        r = self.client.patch(f"/api/v1/orgs/{self.org_id}/decisions/{d['id']}", json={"criteria": CRITERIA},
                              headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["missing_info"], [])
        self.assertEqual(r.json()["criteria"]["floor"], "900000.00")

    def test_float_money_rejected(self) -> None:
        r = self.client.post(f"/api/v1/orgs/{self.org_id}/decisions", headers=self.h, json={
            "category": "credit_order", "inputs": {"customer_id": self.metro, "amount": 3500000.5}})
        self.assertEqual(r.status_code, 422)

    def _evaluate(self):
        d = self._create(CRITERIA)
        r = self.client.post(f"/api/v1/orgs/{self.org_id}/decisions/{d['id']}/evaluate", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        return d["id"], r.json()

    def test_q4_evaluation_golden(self) -> None:
        did, ev = self._evaluate()
        self.assertEqual(ev["stakes_level"], 3)
        opts = {o["option_id"]: o for o in ev["options"]}
        self.assertIn("accept_as_is", opts)
        self.assertIn("advance_35", opts)
        self.assertIn("decline", opts)

        as_is = opts["accept_as_is"]
        self.assertEqual(as_is["verdict"], "unsafe")
        self.assertEqual(as_is["memory"]["lowest"], "-580000.00")
        self.assertEqual(as_is["memory"]["lowest_day"], 50)
        self.assertEqual(as_is["memory"]["days_under_floor"], 28)
        self.assertEqual(as_is["books"]["lowest"], "1620000.00")
        self.assertEqual(len(as_is["statutory"]), 1)
        self.assertEqual(as_is["statutory"][0]["tax_hit"], "553696.00")
        self.assertEqual(as_is["statutory"][0]["due"], "2027-03-27")
        self.assertEqual(as_is["statutory"][0]["interest_rate_pa"], "0.165")
        self.assertIn("Day 78", as_is["reason"])

        adv = opts["advance_35"]
        self.assertEqual(adv["verdict"], "tight")
        self.assertEqual(adv["memory"]["lowest"], "645000.00")
        self.assertEqual(adv["memory"]["days_under_floor"], 28)
        self.assertEqual(adv["statutory"], [])
        self.assertEqual(adv["meta"]["advance_amount"], "1225000.00")

        self.assertEqual(opts["decline"]["verdict"], "safe")
        self.assertEqual(opts["decline"]["memory"]["lowest"], "1620000.00")
        self.assertEqual(ev["recommended_option_id"], "advance_35")
        self.assertEqual(ev["fault_line"], {"min_advance_pct_no_statutory_risk": "16.57",
                                            "min_advance_pct_safe": "42.29"})
        self.assertEqual(ev["deep_review"]["level"], 3)
        self.assertIn(ev["memory_status"], ("ok", "syncing", "degraded"))

        # citations: Hindsight recall with the counterparty tag, any_strict; records fallback when empty
        recalls = self.fake.calls_of("recall")
        self.assertTrue(recalls)
        self.assertTrue(all(c["tags_match"] == "any_strict" for c in recalls))
        self.assertIn(["cp:metro-auto"], [c["tags"] for c in recalls])
        sources = {c["source"] for c in as_is["citations"]}
        self.assertIn("records", sources)
        self.assertIn("kb", sources)

    def test_commit_approve_freezes_and_schedules(self) -> None:
        did, ev = self._evaluate()
        r = self.client.post(f"/api/v1/orgs/{self.org_id}/decisions/{did}/commit",
                             json={"option_id": "advance_35"}, headers=self.h)
        self.assertEqual(r.status_code, 201, r.text)
        action_id = r.json()["action_id"]
        self.assertEqual(r.json()["status"], "pending")
        # idempotent: a second request returns the same pending approval
        r2 = self.client.post(f"/api/v1/orgs/{self.org_id}/decisions/{did}/commit",
                              json={"option_id": "advance_35"}, headers=self.h)
        self.assertEqual(r2.json()["action_id"], action_id)

        load_handlers()
        self.assertIn("commit_decision", ACTION_HANDLERS)
        with self.sf() as s:
            from app.db.models import Member, Org

            org = s.get(Org, self.org_id)
            action = s.get(Action, action_id)
            _, ca_member, _ = make_member(s, org, role="ca", name="Meera")
            with self.assertRaises(AppError):
                ACTION_HANDLERS["commit_decision"](s, org, action, ca_member, self.fake)
            founder = s.get(Member, self.member_id)
            result = ACTION_HANDLERS["commit_decision"](s, org, action, founder, self.fake)
            s.commit()
            self.assertEqual(result["status"], "committed")

            decision = s.get(Decision, did)
            self.assertEqual(decision.status, "committed")
            self.assertEqual(decision.chosen_option_id, "advance_35")
            jobs = list(s.scalars(select(ReviewJob).where(ReviewJob.decision_id == did).order_by(ReviewJob.run_on)))
            self.assertEqual([(j.kind, j.run_on) for j in jobs],
                             [("d30", date(2027, 3, 7)), ("d60", date(2027, 4, 6)), ("d90", date(2027, 5, 6))])
            events = list(s.scalars(select(CashEvent).where(CashEvent.origin_ref == did)))
            self.assertEqual(sorted(e.amount for e in events),
                             [D("-2200000.00"), D("1225000.00"), D("2275000.00")])
            rows = list(s.scalars(select(MemoryOutbox).where(MemoryOutbox.document_id == did)))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0].op, "retain")
            for tag in ("role:founder", "record_kind:decision_thesis", "cp:metro-auto", "cp:sri-murugan-steels"):
                self.assertIn(tag, rows[0].tags)
            self.assertEqual(rows[0].timestamp[:10], "2027-02-05")

            exp = s.scalar(select(DecisionExpectation).where(DecisionExpectation.decision_id == did))
            self.assertEqual(exp.projected["lowest"], "645000.00")
            exp.thesis = "rewritten after the fact"
            with self.assertRaises(ValueError):
                s.flush()
            s.rollback()

        # the API also refuses edits after commit
        r = self.client.patch(f"/api/v1/orgs/{self.org_id}/decisions/{did}",
                              json={"criteria": {"thesis": "changed"}}, headers=self.h)
        self.assertEqual(r.status_code, 409)
        r = self.client.get(f"/api/v1/orgs/{self.org_id}/decisions/{did}", headers=self.h)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["expectation"]["thesis"], CRITERIA["thesis"])
        self.assertEqual(len(r.json()["review_jobs"]), 3)
        r = self.client.get(f"/api/v1/orgs/{self.org_id}/decisions/{did}/plan.csv", headers=self.h)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.text.startswith("day,date,inflow,outflow,closing"))
        r = self.client.get(f"/api/v1/orgs/{self.org_id}/decisions", headers=self.h)
        self.assertEqual(len(r.json()["items"]), 1)

    def test_viewer_cannot_see_decisions(self) -> None:
        with self.sf() as s:
            from app.db.models import Org

            org = s.get(Org, self.org_id)
            _, _, token = make_member(s, org, role="viewer")
            s.commit()
        r = self.client.get(f"/api/v1/orgs/{self.org_id}/decisions", headers=auth_headers(token))
        self.assertEqual(r.status_code, 403)


class DecisionQ1ReviewTests(unittest.TestCase):
    """Q1 replay: accept as-is on 45-day terms, Metro pays on Day 78, the 90-day review says +33."""

    def setUp(self) -> None:
        self.app, self.client, self.sf, self.fake = make_test_app()
        self.org_id, self.metro, self.murugan, self.token, self.member_id = _seed(self.sf, date(2026, 4, 2), None)
        self.h = auth_headers(self.token)

    def test_clock_payment_then_review_variance(self) -> None:
        r = self.client.post(f"/api/v1/orgs/{self.org_id}/decisions", headers=self.h, json={
            "category": "credit_order", "title": "Metro Auto", "criteria": CRITERIA,
            "inputs": {"customer_id": self.metro, "amount": "3500000", "terms_days": 45,
                       "costs": [{"supplier_id": self.murugan, "amount": "2200000", "acceptance_day": 0}]},
        })
        did = r.json()["id"]
        self.assertEqual(did, "decision-2026-04-metro-auto")
        ev = self.client.post(f"/api/v1/orgs/{self.org_id}/decisions/{did}/evaluate", headers=self.h).json()
        self.assertEqual({o["option_id"]: o["verdict"] for o in ev["options"]}["accept_as_is"], "safe")
        action_id = self.client.post(f"/api/v1/orgs/{self.org_id}/decisions/{did}/commit",
                                     json={"option_id": "accept_as_is"}, headers=self.h).json()["action_id"]
        with self.sf() as s:
            from app.db.models import Member, Org

            org = s.get(Org, self.org_id)
            ACTION_HANDLERS["commit_decision"](s, org, s.get(Action, action_id), s.get(Member, self.member_id), self.fake)
            s.add(ScheduledOccurrence(org_id=org.id, on_date=date(2026, 6, 19), kind="payment_received",
                                      payload={"decision_id": did, "counterparty_id": self.metro, "amount": "3500000"}))
            s.commit()

        r = self.client.post(f"/api/v1/orgs/{self.org_id}/clock/advance", json={"days": 90}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["to"], "2026-07-01")
        kinds = [h["kind"] for h in body["happened"]]
        self.assertIn("payment_received", kinds)
        self.assertEqual([h["review_kind"] for h in body["happened"] if h["kind"] == "review"], ["d30", "d60", "d90"])

        with self.sf() as s:
            outcomes = list(s.scalars(select(DecisionOutcome).where(DecisionOutcome.decision_id == did)
                                      .order_by(DecisionOutcome.created_at)))
            self.assertEqual([o.review_kind for o in outcomes], ["d30", "d60", "d90"])
            self.assertEqual(outcomes[0].verdict["collection_day"], "pending")
            final = outcomes[-1]
            self.assertEqual(final.variances["collection_day"]["expected"], 45)
            self.assertEqual(final.variances["collection_day"]["actual"], 78)
            self.assertEqual(final.variances["collection_day"]["variance"], 33)
            self.assertEqual(final.verdict["collection_day"], "broken_late")
            self.assertIn("+33 days", final.summary)
            decision = s.get(Decision, did)
            self.assertEqual(decision.status, "verified")
            appended = list(s.scalars(select(MemoryOutbox).where(MemoryOutbox.document_id == did,
                                                                 MemoryOutbox.op == "retain_append")))
            self.assertTrue(appended)
            self.assertEqual(appended[-1].update_mode, "append")
            self.assertIn("record_kind:outcome_postmortem", appended[-1].tags)
            self.assertIn("role:founder", appended[-1].tags)
            self.assertIn("cp:metro-auto", appended[-1].tags)
            self.assertTrue(appended[-1].context.startswith("The CFO-Memory agent is speaking"))
            self.assertTrue(s.scalars(select(Notification).where(Notification.ref_id == did)).first())
            self.assertTrue(s.scalars(select(FeedItem).where(FeedItem.ref_id == did)).first())
            landed = s.scalar(select(CashEvent).where(CashEvent.origin_ref == did, CashEvent.amount > 0))
            self.assertEqual(landed.status, "landed")
            self.assertEqual(landed.landed_date, date(2026, 6, 19))
            jobs = list(s.scalars(select(ReviewJob).where(ReviewJob.decision_id == did)))
            self.assertTrue(all(j.status == "done" for j in jobs))
            # expectation untouched
            exp = s.scalar(select(DecisionExpectation).where(DecisionExpectation.decision_id == did))
            self.assertEqual(exp.thesis, CRITERIA["thesis"])

        # a manual review appends another outcome, never edits the old ones
        r = self.client.post(f"/api/v1/orgs/{self.org_id}/decisions/{did}/review", json={}, headers=self.h)
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["variances"]["collection_day"]["variance"], 33)


if __name__ == "__main__":
    unittest.main()
