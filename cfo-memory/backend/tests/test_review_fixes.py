"""Regression tests for the review findings (security, engine/service correctness, memory plumbing)."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from unittest import mock

from helpers import auth_headers, make_member, make_org, make_test_app
from sqlalchemy import select, update

from app.db.models import (
    Action,
    AuditLog,
    CashEvent,
    Counterparty,
    DeepReview,
    Decision,
    DecisionExpectation,
    Invoice,
    MemoryOutbox,
    Org,
    PaymentProfile,
    ScheduledOccurrence,
    User,
)
from app.engine import SEC115BAA, EngineEvent, ProjectionInput, StatutoryPayable, evaluate_options, project, purchase_options
from app.engine.buffer import buffer_days, floor_amount
from app.engine.rollup import weekly
from app.engine.scenarios import statutory_exposures

D = Decimal
CRITERIA = {
    "thesis": "Metro is our anchor OEM; the rush order keeps the line full in March.",
    "assumptions": [{"key": "collection_day", "value": 45, "unit": "day"}],
    "alternatives": ["decline", "ask for an advance"],
    "urgency_context": "Metro needs confirmation by Friday.",
}


class ApexBase(unittest.TestCase):
    """Apex demo seed over the API (FakeMemory, in-memory SQLite, demo mode on)."""

    def setUp(self) -> None:
        self.app, self.client, self.sf, self.mem = make_test_app()
        body = self.client.post("/api/v1/demo/seed").json()
        self.org_id = body["org_id"]
        self.F = auth_headers(body["tokens"]["founder"])
        self.CA = auth_headers(body["tokens"]["ca"])
        self.base = f"/api/v1/orgs/{self.org_id}"

    def q4(self, headers: dict[str, str] | None = None, criteria: dict[str, Any] | None = None,
           extra_inputs: dict[str, Any] | None = None) -> tuple[str, dict[str, Any]]:
        h = headers or self.F
        metro = self.client.get(f"{self.base}/counterparties/metro-auto/belief", headers=self.F).json()["counterparty"]["id"]
        alerts = self.client.get(f"{self.base}/statutory/alerts", headers=self.F).json()["items"]
        murugan = [a for a in alerts if a["kind"] == "msme_year_end_exposure"][0]["event_id"]
        inputs = {"customer_id": metro, "amount": "3500000", "terms_days": 45, "costs": [{"event_id": murugan}],
                  **(extra_inputs or {})}
        r = self.client.post(f"{self.base}/decisions", headers=h, json={
            "category": "credit_order", "title": "Metro Auto Q4 rush order", "counterparty_id": metro,
            "inputs": inputs, "criteria": criteria or CRITERIA})
        self.assertEqual(r.status_code, 201, r.text)
        did = r.json()["id"]
        ev = self.client.post(f"{self.base}/decisions/{did}/evaluate", headers=h)
        self.assertEqual(ev.status_code, 200, ev.text)
        return did, ev.json()


# ---------------------------------------------------------------- engine / decision correctness
class RecommendationTests(unittest.TestCase):
    def test_safe_wait_beats_tight_split_in_service(self) -> None:
        from app.services.decisions import recommend_option
        from test_engine_golden import G9VardhanTests

        inp = G9VardhanTests("test_g9_options")._input()
        opts = purchase_options(inp, purchase_id="stock", label="Stock order", amount=D("400000"),
                                order_date=inp.as_of + timedelta(days=8))
        ev = evaluate_options(inp, opts)
        self.assertEqual(ev.recommended_id, "stock:wait")
        self.assertEqual(recommend_option(list(ev.options)).option_id, "stock:wait")


class LateBookedMsePayableTests(unittest.TestCase):
    def test_exposure_when_event_is_booked_after_statutory_due(self) -> None:
        as_of = date(2027, 2, 5)
        inp = ProjectionInput(
            as_of=as_of, opening=D("1000000"), floor=D("0"),
            events=(
                EngineEvent("mse", "MSE bill", D("-2200000"), as_of + timedelta(days=65), "payable",
                            counterparty_id="cp_sup"),
                EngineEvent("metro", "Metro", D("3500000"), as_of + timedelta(days=78), "receivable",
                            counterparty_id="cp_metro"),
            ),
        )
        memory = project(inp, "memory")
        payable = StatutoryPayable("mse", "cp_sup", "Supplier", D("2200000"), as_of + timedelta(days=20))
        out = statutory_exposures(memory, [payable], SEC115BAA)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].payable_day, 78)


class EngineMinorTests(unittest.TestCase):
    def test_floor_full_precision(self) -> None:
        self.assertEqual(floor_amount(15, D("1000000")), D("500000.00"))
        self.assertEqual(floor_amount(15, D("700000")), D("350000.00"))
        self.assertEqual(floor_amount(15, D("1800000")), D("900000.00"))
        self.assertEqual(buffer_days(D("1000000"), D("1000000"), floor_days=15).floor, D("500000.00"))

    def test_weekly_partial_view_does_not_absorb_horizon(self) -> None:
        inp = ProjectionInput(as_of=date(2027, 2, 5), opening=D("100"), floor=D("0"), events=())
        p = project(inp, "memory")
        four = weekly(p, weeks=4)
        self.assertEqual(four[-1].end_day, 27)
        thirteen = weekly(p, weeks=13)
        self.assertEqual(thirteen[-1].end_day, p.horizon_days)


class DecisionServiceTests(ApexBase):
    def test_criteria_floor_is_the_floor_evaluated(self) -> None:
        _, ev = self.q4(criteria={**CRITERIA, "floor": "1500000"})
        self.assertEqual(ev["floor"], "1500000.00")
        adv = {o["option_id"]: o for o in ev["options"]}["advance_35"]
        self.assertIn("15,00,000", " ".join(adv["reasons"]))

    def test_order_decline_still_held_back_but_wait_style_options_compete(self) -> None:
        _, ev = self.q4()
        self.assertEqual(ev["recommended_option_id"], "advance_35")

    def test_purchase_option_reports_mse_exposure(self) -> None:
        r = self.client.post(f"{self.base}/decisions", headers=self.F, json={
            "category": "purchase", "title": "Big tooling buy", "inputs": {"amount": "500000"},
            "criteria": CRITERIA})
        self.assertEqual(r.status_code, 201, r.text)
        ev = self.client.post(f"{self.base}/decisions/{r.json()['id']}/evaluate", headers=self.F).json()
        with_stat = [o for o in ev["options"] if o["statutory"]]
        self.assertTrue(with_stat, ev["options"])
        self.assertEqual(ev["stakes_level"], 3)

    def test_committed_event_keeps_documents(self) -> None:
        did, ev = self.q4(extra_inputs={"documents": ["grn_signed"]})
        action_id = self.client.post(f"{self.base}/decisions/{did}/commit", headers=self.F,
                                     json={"option_id": "accept_as_is"}).json()["action_id"]
        r = self.client.post(f"{self.base}/actions/{action_id}/decide", headers=self.F, json={"decision": "approve"})
        self.assertEqual(r.status_code, 200, r.text)
        with self.sf() as s:
            events = list(s.scalars(select(CashEvent).where(CashEvent.origin_ref == did, CashEvent.amount > 0)))
            self.assertTrue(events)
            self.assertEqual(events[0].documents, ["grn_signed"])
            from app.services.cash import to_engine_event

            self.assertIn("grn_signed", to_engine_event(events[0], None).documents)


# ---------------------------------------------------------------- profiles, drift, clock
class ProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app, self.client, self.sf, self.mem = make_test_app()

    def _cp_with_payments(self, s, org, delays: list[int], docs: list[bool] | None = None) -> Counterparty:
        cp = Counterparty(org_id=org.id, name="Vardhan Retail", tag="vardhan", kind="customer")
        s.add(cp)
        s.flush()
        start = date(2026, 1, 1)
        for i, delay in enumerate(delays):
            due = start + timedelta(days=10 * i)
            s.add(Invoice(org_id=org.id, counterparty_id=cp.id, number=f"V-{i}", direction="AR", issue_date=due,
                          due_date=due, total=D("1000"), paid_amount=D("1000"), paid_date=due + timedelta(days=delay),
                          documents={"grn_signed": bool(docs[i])} if docs else {}))
        s.flush()
        return cp

    def test_drift_is_recorded_and_swept(self) -> None:
        from app.services.alerts import sweep_drift
        from app.services.outcomes import rederive_profiles

        with self.sf() as s:
            org = make_org(s).org
            cp = self._cp_with_payments(s, org, [25, 24, 26, 25, 25, 26, 68, 70, 72])
            rederive_profiles(s, org, {cp.id}, org.business_date)
            prof = s.scalar(select(PaymentProfile).where(PaymentProfile.counterparty_id == cp.id,
                                                         PaymentProfile.status == "active"))
            self.assertEqual(prof.drift["kind"], "drift")
            self.assertEqual(prof.drift["new_median"], 70)
            self.assertTrue(sweep_drift(s, org))
            rows = list(s.scalars(select(MemoryOutbox).where(MemoryOutbox.org_id == org.id)))
            self.assertTrue(any("Drift radar" in (r.content or "") for r in rows))

    def test_conditional_delay_change_writes_new_version(self) -> None:
        from app.services.outcomes import rederive_profiles

        with self.sf() as s:
            org = make_org(s).org
            delays = [0] * 7 + [18, 22]
            cp = self._cp_with_payments(s, org, delays, docs=[True] * 7 + [False, False])
            rederive_profiles(s, org, {cp.id}, org.business_date)
            start = date(2026, 1, 1)
            for i, delay in enumerate([60, 65, 70]):
                due = start + timedelta(days=200 + 10 * i)
                s.add(Invoice(org_id=org.id, counterparty_id=cp.id, number=f"N-{i}", direction="AR", issue_date=due,
                              due_date=due, total=D("1000"), paid_amount=D("1000"),
                              paid_date=due + timedelta(days=delay), documents={"grn_signed": False}))
            s.flush()
            rederive_profiles(s, org, {cp.id}, org.business_date)
            active = s.scalar(select(PaymentProfile).where(PaymentProfile.counterparty_id == cp.id,
                                                           PaymentProfile.status == "active"))
            self.assertEqual(active.version, 2)
            self.assertEqual(len(active.sample), 12)


class ClockPartialPaymentTests(unittest.TestCase):
    def test_partial_payment_keeps_remainder_and_opening_cash(self) -> None:
        app, client, sf, _ = make_test_app()
        with sf() as s:
            fx = make_org(s, profile={"cash": "1000000.00"})
            org = fx.org
            cp = Counterparty(org_id=org.id, name="Metro", tag="metro", kind="customer")
            s.add(cp)
            s.flush()
            inv = Invoice(org_id=org.id, counterparty_id=cp.id, number="AR-35", direction="AR",
                          issue_date=org.business_date, due_date=org.business_date + timedelta(days=30),
                          total=D("3500000"))
            s.add(inv)
            s.flush()
            ev = CashEvent(org_id=org.id, label="Metro AR-35", amount=D("3500000"),
                           nominal_date=org.business_date + timedelta(days=30), category="receivable",
                           counterparty_id=cp.id, invoice_id=inv.id)
            s.add(ev)
            s.add(ScheduledOccurrence(org_id=org.id, on_date=org.business_date + timedelta(days=1),
                                      kind="payment_received", payload={"invoice_id": inv.id, "amount": "1000000"}))
            s.commit()
            org_id, token, ev_id, inv_id = org.id, fx.token, ev.id, inv.id
        r = client.post(f"/api/v1/orgs/{org_id}/clock/advance", json={"days": 1}, headers=auth_headers(token))
        self.assertEqual(r.status_code, 200, r.text)
        paid = [h for h in r.json()["happened"] if h["kind"] == "payment_received"][0]
        self.assertEqual(paid["balance_after"], "2000000.00")
        with sf() as s:
            ev = s.get(CashEvent, ev_id)
            self.assertEqual(ev.status, "expected")
            self.assertEqual(ev.amount, D("2500000.00"))
            self.assertIsNone(s.get(Invoice, inv_id).paid_date)

    def test_clock_and_profile_inputs_are_validated(self) -> None:
        app, client, sf, _ = make_test_app()
        with sf() as s:
            fx = make_org(s)
        h = auth_headers(fx.token)
        r = client.post(f"/api/v1/orgs/{fx.org.id}/clock/advance", json={"days": 1000000000}, headers=h)
        self.assertEqual(r.status_code, 422, r.text)
        r = client.patch(f"/api/v1/orgs/{fx.org.id}/profile", json={"org": {"floor_days": "x"}}, headers=h)
        self.assertEqual(r.status_code, 422, r.text)
        r = client.patch(f"/api/v1/orgs/{fx.org.id}/profile", json={"org": {"floor_days": -5}}, headers=h)
        self.assertEqual(r.status_code, 422, r.text)


# ---------------------------------------------------------------- GST
class GstTests(unittest.TestCase):
    def test_gstr2b_missing_invoices_block_itc_and_hit_cash(self) -> None:
        blob = tempfile.mkdtemp(prefix="cfo-blobs-")
        self.addCleanup(shutil.rmtree, blob, True)
        app, client, sf, _ = make_test_app(blob_dir=blob)
        with sf() as s:
            fx = make_org(s, business_date=date(2027, 2, 5), profile={"cash": "5000000"})
            org = fx.org
            sup = Counterparty(org_id=org.id, name="Kaveri", tag="kaveri", kind="supplier", gstin="33AAAAA0000A1Z5")
            s.add(sup)
            s.flush()
            for n in ("K1", "K2"):
                s.add(Invoice(org_id=org.id, counterparty_id=sup.id, number=n, direction="AP",
                              issue_date=date(2027, 2, 1), due_date=date(2027, 3, 1), subtotal=D("2500000"),
                              tax=D("450000"), total=D("2950000")))
            s.commit()
            org_id, token, sup_id = org.id, fx.token, sup.id
        payload = {"data": {"rtnprd": "022027", "docdata": {"b2b": [
            {"ctin": "33AAAAA0000A1Z5", "inv": [{"inum": "K1", "dt": "01-02-2027"}]}]}}}
        r = client.post(f"/api/v1/orgs/{org_id}/imports", headers=auth_headers(token),
                        data={"kind": "gstr2b_json"},
                        files={"file": ("2b.json", json.dumps(payload).encode(), "application/json")})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["result"]["missing_from_2b"], ["K2"])
        alerts = client.get(f"/api/v1/orgs/{org_id}/statutory/alerts", headers=auth_headers(token)).json()["items"]
        self.assertTrue(any(a["kind"] == "gst_itc_blocked" for a in alerts), alerts)
        with sf() as s:
            org = s.get(Org, org_id)
            self.assertEqual(s.get(Counterparty, sup_id).gst_holdback, "recommended")
            from app.services.cash import build_projection_input

            inp = build_projection_input(s, org)
            itc = [e for e in inp.events if e.event_id.startswith("itc-blocked-")]
            self.assertEqual(len(itc), 1)
            self.assertEqual(itc[0].amount, D("-450000.00"))
            self.assertEqual(itc[0].nominal_date, date(2027, 3, 20))

    def test_rule37_interest_uses_utilisation_date(self) -> None:
        from app.services.statutory import gst_alerts

        app, client, sf, _ = make_test_app()
        with sf() as s:
            org = make_org(s).org
            sup = Counterparty(org_id=org.id, name="Old Supplier", tag="old", kind="supplier")
            s.add(sup)
            s.flush()
            issued = org.business_date - timedelta(days=240)
            s.add(Invoice(org_id=org.id, counterparty_id=sup.id, number="OLD-1", direction="AP", issue_date=issued,
                          due_date=issued + timedelta(days=30), subtotal=D("1000000"), tax=D("180000"),
                          total=D("1180000"), itc_claimed=D("180000")))
            s.flush()
            r37 = [a for a in gst_alerts(s, org) if a["kind"] == "gst_rule37"][0]
            self.assertGreater(D(r37["interest"]), 0)


# ---------------------------------------------------------------- security
class AuthTakeoverTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app, self.client, self.sf, _ = make_test_app(demo_mode=False)

    def _signup(self, email: str, company: str = "Victim Pvt Ltd", headers: dict[str, str] | None = None):
        return self.client.post("/api/v1/orgs", headers=headers or {}, json={
            "name": "Asha", "company": company, "email": email, "cash": "5000000", "monthly_spend": "500000"})

    def test_signup_with_existing_email_is_rejected(self) -> None:
        first = self._signup("asha@victim.example")
        self.assertEqual(first.status_code, 201, first.text)
        again = self._signup("asha@victim.example", "Evil Co")
        self.assertEqual(again.status_code, 409, again.text)
        self.assertNotIn("token", again.json())
        # The real owner, signed in, may create a second org.
        own = self._signup("asha@victim.example", "Asha Two", headers=auth_headers(first.json()["token"]))
        self.assertEqual(own.status_code, 201, own.text)

    def test_unauthenticated_invite_accept_cannot_take_over_existing_user(self) -> None:
        victim = self._signup("asha@victim.example").json()
        attacker = self._signup("mallory@evil.example", "Evil Co").json()
        ah = auth_headers(attacker["token"])
        inv = self.client.post(f"/api/v1/orgs/{attacker['org']['id']}/invites", headers=ah,
                               json={"email": "asha@victim.example", "role": "viewer"}).json()
        r = self.client.post(f"/api/v1/invites/{inv['token']}/accept", json={})
        self.assertEqual(r.status_code, 401, r.text)
        # Signed in as someone else: refused.
        r = self.client.post(f"/api/v1/invites/{inv['token']}/accept", json={}, headers=ah)
        self.assertEqual(r.status_code, 403, r.text)
        # Signed in as the invited user: accepted.
        r = self.client.post(f"/api/v1/invites/{inv['token']}/accept", json={},
                             headers=auth_headers(victim["token"]))
        self.assertEqual(r.status_code, 200, r.text)


class DemoScopeTests(unittest.TestCase):
    def test_demo_mode_defaults_off(self) -> None:
        from app.config import Settings

        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DEMO_MODE", None)
            self.assertFalse(Settings().demo_mode)

    def test_demo_login_and_reset_only_touch_demo_orgs(self) -> None:
        app, client, sf, fake = make_test_app()
        real = client.post("/api/v1/orgs", json={"name": "Asha", "company": "Real Pvt Ltd",
                                                 "cash": "100000", "monthly_spend": "50000"}).json()
        r = client.post("/api/v1/demo/login", json={"member": "founder", "org_id": real["org"]["id"]})
        self.assertEqual(r.status_code, 404, r.text)
        r = client.post(f"/api/v1/orgs/{real['org']['id']}/demo/reset", headers=auth_headers(real["token"]))
        self.assertEqual(r.status_code, 404, r.text)
        # A real org named like the demo never becomes the default demo login target.
        client.post("/api/v1/orgs", json={"name": "X", "company": "Apex Precision"})
        self.assertEqual(client.post("/api/v1/demo/login", json={"member": "founder"}).status_code, 404)
        seeded = client.post("/api/v1/demo/seed").json()
        r = client.post("/api/v1/demo/login", json={"member": "founder", "org_id": seeded["org_id"]})
        self.assertEqual(r.status_code, 200, r.text)

    def test_legacy_routes_need_demo_mode_and_auth_for_writes(self) -> None:
        _, off, _, _ = make_test_app(demo_mode=False)
        self.assertEqual(off.get("/api/v1/tenants/msme_demo/memory").status_code, 404)
        _, on, sf, _ = make_test_app()
        r = on.post("/api/v1/tenants/msme_demo/voip/simulate-p2p",
                    json={"invoice_id": "x", "promised_date": "2027-01-01", "payment_rule": "x",
                          "approved_by_human": True})
        self.assertEqual(r.status_code, 401, r.text)
        r = on.post("/api/v1/tenants/msme_demo/approvals/anything/decide", json={"decision": "approved"})
        self.assertEqual(r.status_code, 401, r.text)


class LensAndTagTests(ApexBase):
    def _founder_only_texts(self) -> list[str]:
        out = []
        for bank in self.mem.banks.values():
            for u in getattr(bank, "units", {}).values():
                tags = set(getattr(u, "tags", ()) or ())
                if "role:ca" not in tags:
                    out.append(u.text)
        return out

    def test_ca_evaluation_has_no_founder_only_memories(self) -> None:
        _, ev = self.q4(headers=self.CA)
        cites = [c for o in ev["options"] for c in o["citations"] if c.get("source") == "hindsight"]
        founder_only = set(self._founder_only_texts())
        self.assertFalse([c for c in cites if c["text"] in founder_only], cites)
        self.assertEqual(ev["lens"], "ca")

    def test_stored_founder_evaluation_is_filtered_for_ca(self) -> None:
        did, ev = self.q4()
        body = self.client.get(f"{self.base}/decisions/{did}", headers=self.CA).json()
        cites = [c for o in body["evaluation"]["options"] for c in o["citations"]]
        self.assertFalse([c for c in cites if c.get("source") == "hindsight"])

    def test_ca_cannot_run_deep_reviews(self) -> None:
        did, _ = self.q4()
        r = self.client.post(f"{self.base}/decisions/{did}/deep-reviews", headers=self.CA, json={"level": 2})
        self.assertEqual(r.status_code, 403, r.text)
        r = self.client.get(f"{self.base}/decisions/{did}/deep-reviews", headers=self.CA)
        self.assertEqual(r.status_code, 200)
        self.assertIn("memory_status", r.json())
        self.assertTrue(all(i["result"] is None for i in r.json()["items"]))

    def test_viewer_chat_and_actions_are_tag_gated(self) -> None:
        from app.services.chat import answer

        with self.sf() as s:
            org = s.get(Org, self.org_id)
            _, viewer, vtoken = make_member(s, org, role="viewer")
            _, custom, ctoken = make_member(s, org, role="custom", access_tags=["Payroll"])
            s.commit()
            out = answer(s, org, self.mem, viewer, "Why did we draw on the personal credit card?")
            self.assertTrue(out.get("forbidden"))
            self.assertEqual(out["citations"], [])
            s.add(Action(org_id=org.id, kind="call", title="Call Delta", payload={"invoice_id": "x"}, status="pending"))
            s.commit()
        items = self.client.get(f"{self.base}/actions", headers=auth_headers(ctoken)).json()["items"]
        self.assertFalse([a for a in items if a["kind"] in ("call", "counter_offer", "commit_decision")])
        msg = self.client.post(f"{self.base}/messages", headers=auth_headers(vtoken), json={"text": "who owes us money"})
        self.assertEqual(msg.status_code, 200, msg.text)
        self.assertIn("don't have access", msg.json()["reply"])

    def test_sebi_fund_questions_refused(self) -> None:
        from app.services.chat import classify

        for q in ("Should we park our idle 20L in a liquid fund?",
                  "Should we put surplus cash into an index fund or gold ETF?",
                  "Is it better to buy corporate bonds or NCDs with spare cash?"):
            self.assertEqual(classify(q), "refused", q)
        self.assertEqual(classify("Should we take Metro's 35L rush order?"), "decision")


class HeldInvoiceTests(ApexBase):
    def _ar_invoice(self) -> str:
        with self.sf() as s:
            org = s.get(Org, self.org_id)
            cp = s.scalar(select(Counterparty).where(Counterparty.org_id == org.id, Counterparty.kind == "customer"))
            inv = Invoice(org_id=org.id, counterparty_id=cp.id, number="AR-HOLD-1", direction="AR",
                          issue_date=org.business_date, due_date=org.business_date + timedelta(days=30),
                          total=D("118000"))
            s.add(inv)
            s.commit()
            return inv.id

    def test_hold_expires_approved_calls_and_edits_are_revalidated(self) -> None:
        inv_id = self._ar_invoice()
        with self.sf() as s:
            act = Action(org_id=self.org_id, kind="call", title="Call", payload={"invoice_id": inv_id},
                         status="approved")
            s.add(act)
            s.commit()
            call_id = act.id
        r = self.client.post(f"{self.base}/receivables/{inv_id}/hold", headers=self.F,
                             json={"status": "disputed", "reason": "short shipment"})
        self.assertIn(r.status_code, (200, 201), r.text)
        with self.sf() as s:
            self.assertEqual(s.get(Action, call_id).status, "expired")
        created = self.client.post(f"{self.base}/actions", headers=self.F,
                                   json={"kind": "counter_offer", "title": "Offer", "payload": {"text": "hi"}}).json()
        aid = created["action"]["id"]
        r = self.client.post(f"{self.base}/actions/{aid}/decide", headers=self.F,
                             json={"decision": "edit", "edits": {"invoice_id": inv_id, "text": "Pay now"}})
        self.assertEqual(r.status_code, 409, r.text)


class ErasureScrubTests(unittest.TestCase):
    def test_erasure_scrubs_audit_and_anonymises_users(self) -> None:
        blob = tempfile.mkdtemp(prefix="cfo-blobs-")
        self.addCleanup(shutil.rmtree, blob, True)
        app, client, sf, fake = make_test_app(blob_dir=blob, demo_mode=False)
        body = client.post("/api/v1/orgs", json={
            "name": "Asha Rao", "company": "Victim Pvt Ltd", "email": "asha@victim.example", "cash": "5000000",
            "monthly_spend": "500000", "worries": "my father's loan default"}).json()
        org_id, h = body["org"]["id"], auth_headers(body["token"])
        client.post(f"/api/v1/orgs/{org_id}/messages", headers=h, json={"text": "my PAN is ABCDE1234F"})
        aid = client.post(f"/api/v1/orgs/{org_id}/erasure", headers=h).json()["action"]["id"]
        r = client.post(f"/api/v1/orgs/{org_id}/actions/{aid}/decide", headers=h, json={"decision": "approve"})
        self.assertIn(r.status_code, (200, 201, 202), r.text)
        with sf() as s:
            dump = json.dumps([(a.summary, a.data) for a in s.scalars(select(AuditLog).where(AuditLog.org_id == org_id))],
                              default=str)
            for secret in ("father's loan default", "ABCDE1234F", "Asha Rao", "asha@victim.example"):
                self.assertNotIn(secret, dump)
            self.assertFalse(s.scalar(select(User).where(User.email == "asha@victim.example")))
            result = s.get(Action, aid).result or {}
            self.assertTrue(result.get("verified"), result)


class ImmutabilityTests(ApexBase):
    def test_core_update_on_expectation_is_rejected_by_db(self) -> None:
        did, _ = self.q4()
        aid = self.client.post(f"{self.base}/decisions/{did}/commit", headers=self.F,
                               json={"option_id": "advance_35"}).json()["action_id"]
        self.assertEqual(self.client.post(f"{self.base}/actions/{aid}/decide", headers=self.F,
                                          json={"decision": "approve"}).status_code, 200)
        with self.sf() as s:
            with self.assertRaises(Exception):
                s.execute(update(DecisionExpectation).where(DecisionExpectation.decision_id == did)
                          .values(thesis="rewritten via core"))
                s.commit()
            s.rollback()
            self.assertNotEqual(s.scalar(select(DecisionExpectation.thesis)
                                         .where(DecisionExpectation.decision_id == did)), "rewritten via core")


# ---------------------------------------------------------------- memory plumbing
class OutboxTests(unittest.TestCase):
    def test_retry_does_not_reorder_replace_after_append(self) -> None:
        from app.memory.outbox import process_once
        from app.services.common import enqueue_memory

        app, client, sf, fake = make_test_app()
        with sf() as s:
            org = make_org(s).org
            enqueue_memory(s, org, "retain", "doc-1", "Thesis", None, org.business_date,
                           ["role:founder", "record_kind:decision_thesis"])
            s.commit()
            enqueue_memory(s, org, "retain_append", "doc-1", "Outcome review", None, org.business_date,
                           ["role:founder", "record_kind:decision_outcome"])
            s.commit()
        real = fake.retain
        state = {"failed": False}

        def flaky(bank_id, items, async_=True):
            if not state["failed"] and items[0].update_mode == "replace":
                state["failed"] = True
                from app.memory.port import MemoryUnavailable

                raise MemoryUnavailable("blip")
            return real(bank_id, items, async_=async_)

        fake.retain = flaky
        process_once(sf, fake)
        with sf() as s:
            rows = {r.op: r for r in s.scalars(select(MemoryOutbox).where(MemoryOutbox.document_id == "doc-1"))}
            self.assertEqual(rows["retain"].status, "retry_wait")
            self.assertEqual(rows["retain_append"].status, "queued")
        # Later ticks (after the backoff) send the replace first, then the append.
        later = __import__("datetime").datetime.now(__import__("datetime").timezone.utc) + timedelta(minutes=5)
        process_once(sf, fake, now=later)
        process_once(sf, fake, now=later + timedelta(seconds=1))
        modes = [kw["items"][0].update_mode for name, kw in fake.calls if name == "retain"]
        self.assertEqual(modes[-2:], ["replace", "append"])

    def test_kb_ingest_reads_blob_when_content_empty(self) -> None:
        from app.memory.outbox import OutboxStats, send_row

        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        path = os.path.join(tmp, "udyam.txt")
        with open(path, "wb") as f:
            f.write(b"Udyam registration: Kaveri, small enterprise")
        captured = {}

        class Mem:
            def kb_ingest(self, bank, doc_id, filename, data, tags):
                captured["data"] = data

        row = MemoryOutbox(org_id="o", bank_id="kb:o", op="kb_ingest", document_id="d", content="",
                           meta={"blob_path": path, "filename": "udyam.txt"}, tags=[])
        from datetime import datetime, timezone

        send_row(mock.MagicMock(), row, Mem(), datetime.now(timezone.utc), OutboxStats())
        self.assertEqual(captured["data"], b"Udyam registration: Kaveri, small enterprise")
        empty = MemoryOutbox(org_id="o", bank_id="kb:o", op="kb_ingest", document_id="d2", content="",
                             meta={}, tags=[], attempts=0)
        send_row(mock.MagicMock(), empty, Mem(), datetime.now(timezone.utc), OutboxStats())
        self.assertEqual(empty.status, "retry_wait")


class AdapterHealthTests(unittest.TestCase):
    def test_health_failures_open_breaker_and_are_cached(self) -> None:
        import httpx

        from app.memory.adapter import HindsightHttpMemory

        calls = {"n": 0}

        def handler(request):
            calls["n"] += 1
            raise httpx.ConnectTimeout("down", request=request)

        mem = HindsightHttpMemory(transport=httpx.MockTransport(handler))
        self.assertFalse(mem.health())
        self.assertFalse(mem.health())  # cached: no second probe
        self.assertEqual(calls["n"], 1)
        self.assertEqual(mem.breaker.failures, 1)


class DeepReviewTransactionTests(unittest.TestCase):
    def test_reflect_runs_without_holding_the_write_lock(self) -> None:
        from app.db.session import init_db, make_engine, make_session_factory
        from app.memory.fake import FakeMemory
        from app.services.deep_review import run_review_by_id

        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        engine = make_engine(f"sqlite:///{tmp}/dr.db")
        init_db(engine)
        sf = make_session_factory(engine)
        with sf() as s:
            org = make_org(s).org
            row = DeepReview(org_id=org.id, level=2, status="queued", question="Should we?")
            s.add(row)
            s.commit()
            org_id, rid = org.id, row.id
        fake = FakeMemory()
        seen = {}
        real_reflect = fake.reflect

        def reflect(*a, **kw):
            with sf() as other:  # another request writing while reflect runs
                other.get(Org, org_id).name = "Renamed during reflect"
                other.commit()
                seen["status"] = other.get(DeepReview, rid).status
                seen["lease"] = other.get(DeepReview, rid).lease_until
            return real_reflect(*a, **kw)

        fake.reflect = reflect
        with mock.patch("sqlite3.connect", wraps=__import__("sqlite3").connect):
            status = run_review_by_id(sf, fake, rid, timeout=5)
        self.assertEqual(status, "done")
        self.assertEqual(seen["status"], "running")
        self.assertIsNotNone(seen["lease"])
        engine.dispose()


class EvalReportTests(unittest.TestCase):
    def test_get_report_never_reflects(self) -> None:
        app, client, sf, fake = make_test_app()
        with sf() as s:
            fx = make_org(s)
        r = client.get(f"/api/v1/orgs/{fx.org.id}/eval/report", headers=auth_headers(fx.token))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse([c for c in fake.calls if c[0] in ("reflect", "retain", "ensure_banks")])


if __name__ == "__main__":
    unittest.main()
