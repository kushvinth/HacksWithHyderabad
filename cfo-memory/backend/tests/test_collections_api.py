"""Collections, approvals and call results (§12): API-level tests on SQLite + FakeMemory."""

from __future__ import annotations

import base64
import unittest
from datetime import date
from decimal import Decimal

from helpers import auth_headers, make_member, make_org, make_test_app
from sqlalchemy import select

from app.db.models import AuditLog, CashEvent, Counterparty, Invoice, MemoryOutbox, PaymentProfile, Promise
from app.channels.fixtures import FIXTURE_TRANSCRIPTS, register_transcript


class CollectionsTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self.app, self.client, self.sf, self.memory = make_test_app()
        with self.sf() as s:
            fx = make_org(s, commit=False)
            cp = Counterparty(org_id=fx.org.id, name="Metro Auto Ltd", tag="metro-auto", kind="customer")
            s.add(cp)
            s.flush()
            # Future invoice: due Day 15 (2027-02-20); profile says 33 days late -> late_risk.
            inv = Invoice(org_id=fx.org.id, number="INV-101", direction="AR", counterparty_id=cp.id,
                          issue_date=date(2027, 1, 6), due_date=date(2027, 2, 20),
                          total=Decimal("3500000.00"), documents={"po": True})
            # Overdue invoice: due 2027-01-20.
            inv2 = Invoice(org_id=fx.org.id, number="INV-099", direction="AR", counterparty_id=cp.id,
                           issue_date=date(2026, 12, 20), due_date=date(2027, 1, 20),
                           total=Decimal("120000.00"))
            # Paid invoice: excluded from the list.
            inv3 = Invoice(org_id=fx.org.id, number="INV-050", direction="AR", counterparty_id=cp.id,
                           issue_date=date(2026, 11, 1), due_date=date(2026, 12, 1),
                           total=Decimal("50000.00"), paid_amount=Decimal("50000.00"),
                           paid_date=date(2026, 12, 20))
            s.add_all([inv, inv2, inv3])
            s.flush()
            ev = CashEvent(org_id=fx.org.id, label="Metro Auto INV-101", amount=Decimal("3500000.00"),
                           nominal_date=inv.due_date, category="receivable", counterparty_id=cp.id,
                           invoice_id=inv.id, origin="invoice")
            prof = PaymentProfile(org_id=fx.org.id, counterparty_id=cp.id, version=1, status="active",
                                  median_delay_days=Decimal("33"), p75_delay_days=Decimal("40"),
                                  source="observed", statement="Metro Auto pays about 33 days late",
                                  sample=[])
            s.add_all([ev, prof])
            s.commit()
            self.org_id = fx.org.id
            self.token = fx.token
            self.cp_id = cp.id
            self.inv_id = inv.id
            self.inv2_id = inv2.id
            self.event_id = ev.id
        self.h = auth_headers(self.token)

    def tearDown(self) -> None:
        self.client.close()
        self.app.state.engine.dispose()

    def url(self, path: str) -> str:
        return f"/api/v1/orgs/{self.org_id}{path}"

    def receivable(self, invoice_id: str) -> dict:
        r = self.client.get(self.url("/receivables"), headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        return next(i for i in r.json()["items"] if i["invoice_id"] == invoice_id)

    def call_draft(self, invoice_id: str | None = None, **body) -> dict:
        r = self.client.post(self.url(f"/receivables/{invoice_id or self.inv_id}/call-drafts"),
                             json=body or None, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["action"]

    def decide(self, action_id: str, decision: str, **extra):
        return self.client.post(self.url(f"/actions/{action_id}/decide"),
                                json={"decision": decision, **extra}, headers=self.h)


class ReceivablesViewTests(CollectionsTestBase):
    def test_list_uses_memory_expected_dates_and_risk(self) -> None:
        r = self.client.get(self.url("/receivables"), headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertIn(body["memory_status"], ("ok", "syncing", "degraded"))
        ids = {i["invoice_id"] for i in body["items"]}
        self.assertEqual(ids, {self.inv_id, self.inv2_id})  # paid invoice excluded
        row = next(i for i in body["items"] if i["invoice_id"] == self.inv_id)
        self.assertEqual(row["outstanding"], "3500000.00")
        self.assertEqual(row["expected_date"], "2027-03-25")  # 20 Feb + 33 days
        self.assertEqual(row["expected_day"], 48)
        self.assertEqual(row["risk"], "late_risk")
        self.assertEqual(row["next_step"], "call")
        self.assertIn("33 days", row["reason"])
        overdue = next(i for i in body["items"] if i["invoice_id"] == self.inv2_id)
        self.assertEqual(overdue["risk"], "overdue")

    def test_viewer_without_invoices_tag_is_forbidden(self) -> None:
        with self.sf() as s:
            from app.db.models import Org

            org = s.get(Org, self.org_id)
            _, _, token = make_member(s, org, role="viewer")
            s.commit()
        r = self.client.get(self.url("/receivables"), headers=auth_headers(token))
        self.assertEqual(r.status_code, 403)


class HoldTests(CollectionsTestBase):
    def test_held_invoice_blocks_drafts_with_409(self) -> None:
        r = self.client.post(self.url(f"/receivables/{self.inv_id}/hold"),
                             json={"reason": "Customer disputes 40 rejected parts"}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        for kind in ("call-drafts", "message-drafts"):
            r = self.client.post(self.url(f"/receivables/{self.inv_id}/{kind}"), json={}, headers=self.h)
            self.assertEqual(r.status_code, 409, r.text)
            self.assertEqual(r.json()["error"]["code"], "invoice_on_hold")
        row = self.receivable(self.inv_id)
        self.assertEqual(row["risk"], "on_hold")
        self.assertEqual(row["next_step"], "none")
        self.assertTrue(row["do_not_chase"])
        with self.sf() as s:
            self.assertEqual(s.get(CashEvent, self.event_id).status, "on_hold")
            self.assertEqual(s.get(Invoice, self.inv_id).dispute_status, "on_hold")
            audits = s.scalars(select(AuditLog).where(AuditLog.action == "receivable.hold")).all()
            self.assertEqual(len(audits), 1)
            outbox = s.scalars(select(MemoryOutbox).where(MemoryOutbox.org_id == self.org_id)).all()
            self.assertTrue(any("record_kind:counterparty_behavior" in o.tags and "role:founder" in o.tags
                                for o in outbox))

    def test_release_restores_drafts(self) -> None:
        self.client.post(self.url(f"/receivables/{self.inv_id}/hold"), json={"reason": "check"}, headers=self.h)
        r = self.client.post(self.url(f"/receivables/{self.inv_id}/release"), json={}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        with self.sf() as s:
            self.assertEqual(s.get(CashEvent, self.event_id).status, "expected")
        self.call_draft()
        r = self.client.post(self.url(f"/receivables/{self.inv_id}/release"), json={}, headers=self.h)
        self.assertEqual(r.status_code, 409)

    def test_hold_expires_pending_call_and_blocks_approval(self) -> None:
        action = self.call_draft()
        self.client.post(self.url(f"/receivables/{self.inv_id}/hold"), json={"reason": "dispute"}, headers=self.h)
        r = self.decide(action["id"], "approve")
        self.assertEqual(r.status_code, 409)
        r = self.client.get(self.url(f"/actions?status=expired"), headers=self.h)
        self.assertEqual([a["id"] for a in r.json()["items"]], [action["id"]])


class ApprovalTests(CollectionsTestBase):
    def test_call_draft_has_scripts_and_preview(self) -> None:
        action = self.call_draft(lang="hi")
        self.assertEqual(action["kind"], "call")
        self.assertEqual(action["status"], "pending")
        self.assertIn("Namaste", action["payload"]["script"])
        self.assertIn("Hello", action["payload"]["scripts"]["en"])
        self.assertIn("₹35,00,000", action["payload"]["scripts"]["en"])
        self.assertEqual(action["preview"]["before"]["expected_date"], "2027-03-25")
        # Second draft for the same invoice returns the open one.
        again = self.client.post(self.url(f"/receivables/{self.inv_id}/call-drafts"), json={}, headers=self.h)
        self.assertEqual(again.json()["action"]["id"], action["id"])
        self.assertFalse(again.json()["created"])

    def test_approval_is_idempotent(self) -> None:
        action = self.call_draft()
        r1 = self.decide(action["id"], "approve")
        r2 = self.decide(action["id"], "approve")
        self.assertEqual(r1.status_code, 200, r1.text)
        self.assertEqual(r2.status_code, 200, r2.text)
        self.assertEqual(r1.json()["status"], "approved")
        self.assertEqual(r2.json()["status"], "approved")
        with self.sf() as s:
            approvals = s.scalars(select(AuditLog).where(AuditLog.action == "action.approved",
                                                         AuditLog.target_id == action["id"])).all()
            self.assertEqual(len(approvals), 1)
        # Rejecting an approved action is an invalid transition.
        self.assertEqual(self.decide(action["id"], "reject").status_code, 409)

    def test_idempotency_key_prevents_duplicate_actions(self) -> None:
        a1 = self.call_draft(idempotency_key="call-inv-101")
        a2 = self.call_draft(idempotency_key="call-inv-101")
        self.assertEqual(a1["id"], a2["id"])
        self.assertEqual(a1["idempotency_key"], "call-inv-101")

    def test_edit_returns_to_pending(self) -> None:
        action = self.call_draft()
        r = self.decide(action["id"], "edit", edits={"script": "Hello, a shorter script."}, reason="shorter")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["status"], "pending")
        self.assertEqual(body["payload"]["script"], "Hello, a shorter script.")
        self.assertEqual(len(body["payload"]["edit_history"]), 1)
        self.assertIn("before", body["payload"]["edit_history"][0])
        self.assertEqual(self.decide(action["id"], "approve").json()["status"], "approved")
        self.assertEqual(self.decide(action["id"], "edit", edits={"script": "x"}).status_code, 409)

    def test_reject_and_list_filter(self) -> None:
        action = self.call_draft()
        r = self.decide(action["id"], "reject", reason="not now")
        self.assertEqual(r.json()["status"], "rejected")
        r = self.client.get(self.url("/actions?status=rejected"), headers=self.h)
        self.assertEqual(len(r.json()["items"]), 1)
        r = self.client.get(self.url("/actions?status=pending"), headers=self.h)
        self.assertEqual(r.json()["items"], [])

    def test_reminder_is_rendered_and_logged_not_delivered(self) -> None:
        r = self.client.post(self.url(f"/receivables/{self.inv2_id}/message-drafts"), json={}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        action = r.json()["action"]
        self.assertEqual(action["kind"], "reminder")
        r = self.decide(action["id"], "approve")
        body = r.json()
        self.assertEqual(body["status"], "executed")
        self.assertEqual(body["result"]["channel_mode"], "fixture")
        self.assertFalse(body["result"]["delivered"])
        self.assertIn("INV-099", body["result"]["rendered"])

    def test_viewer_cannot_decide(self) -> None:
        action = self.call_draft()
        with self.sf() as s:
            from app.db.models import Org

            _, _, token = make_member(s, s.get(Org, self.org_id), role="ca")
            s.commit()
        r = self.client.post(self.url(f"/actions/{action['id']}/decide"), json={"decision": "approve"},
                             headers=auth_headers(token))
        self.assertEqual(r.status_code, 403)


class ExpiryAndChannelUnitTests(CollectionsTestBase):
    def test_expired_action_cannot_be_approved(self) -> None:
        from app.db.models import Org
        from app.services.actions import create_action

        with self.sf() as s:
            org = s.get(Org, self.org_id)
            action, created = create_action(s, org, "counter_offer", "Offer 2% discount",
                                            {"expires_on": "2027-02-01", "text": "2% for payment this week"},
                                            actor="usr_test", idempotency_key="offer-1")
            self.assertTrue(created)
            again, created2 = create_action(s, org, "counter_offer", "dup", {}, actor="usr_test",
                                            idempotency_key="offer-1")
            self.assertFalse(created2)
            self.assertEqual(again.id, action.id)
            s.commit()
            action_id = action.id
        r = self.decide(action_id, "approve")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["error"]["code"], "action_expired")
        r = self.client.get(self.url(f"/actions/{action_id}"), headers=self.h)
        self.assertEqual(r.json()["status"], "expired")

    def test_fixture_adapter_receive_and_send(self) -> None:
        from app.channels import FixtureMessagingAdapter, MessagingAdapter

        adapter = FixtureMessagingAdapter()
        self.assertIsInstance(adapter, MessagingAdapter)
        msg = adapter.receive(audio=b"abc", transcript="payment kab aayega")
        self.assertEqual(msg.transcript_source, "provided")
        self.assertEqual(msg.channel_mode, "fixture")
        out = adapter.send("hello")
        self.assertFalse(out.delivered)
        self.assertEqual(adapter.sent, [out])
        with self.assertRaises(ValueError):
            adapter.receive(text="  ")


class CallResultTests(CollectionsTestBase):
    def test_unapproved_call_result_is_409(self) -> None:
        action = self.call_draft()
        r = self.client.post(self.url(f"/calls/{action['id']}/result"),
                             json={"outcome": "promise", "promised_date": "2027-02-25"}, headers=self.h)
        self.assertEqual(r.status_code, 409, r.text)
        self.assertEqual(r.json()["error"]["code"], "action_not_approved")

    def test_promise_moves_expected_date(self) -> None:
        self.assertEqual(self.receivable(self.inv_id)["expected_date"], "2027-03-25")
        action = self.call_draft()
        self.decide(action["id"], "approve")
        r = self.client.post(self.url(f"/calls/{action['id']}/result"),
                             json={"outcome": "promise", "promised_date": "2027-03-01", "note": "AP head"},
                             headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["action"]["status"], "executed")
        self.assertEqual(body["result"]["expected_before"]["date"], "2027-03-25")
        self.assertEqual(body["result"]["expected_after"]["date"], "2027-03-01")
        self.assertEqual(body["result"]["promise"]["expires_on"], "2027-03-04")
        row = self.receivable(self.inv_id)
        self.assertEqual(row["expected_date"], "2027-03-01")
        self.assertEqual(row["promise"]["promised_date"], "2027-03-01")
        with self.sf() as s:
            promise = s.scalars(select(Promise)).one()
            self.assertEqual(promise.source, "call")
            self.assertEqual(promise.amount, Decimal("3500000.00"))
            rows = s.scalars(select(MemoryOutbox).where(MemoryOutbox.org_id == self.org_id)).all()
            tags = [set(o.tags) for o in rows]
            self.assertTrue(any({"role:founder", "record_kind:counterparty_behavior", "source:call",
                                 "cp:metro-auto"} <= t for t in tags), tags)
            call_rows = [o for o in rows if "source:call" in o.tags]
            self.assertEqual(call_rows[0].document_id, "cp-metro-auto-2027-02")
            self.assertEqual(call_rows[0].update_mode, "append")
        # A second result on the same (now executed) call is rejected.
        r = self.client.post(self.url(f"/calls/{action['id']}/result"),
                             json={"outcome": "promise", "promised_date": "2027-03-02"}, headers=self.h)
        self.assertEqual(r.status_code, 409)

    def test_stated_rule_creates_pending_owner_set_profile(self) -> None:
        action = self.call_draft()
        self.decide(action["id"], "approve")
        r = self.client.post(self.url(f"/calls/{action['id']}/result"), json={
            "outcome": "stated_rule",
            "rule": {"statement": "We pay 10 days after GRN is signed", "condition_document": "grn_signed",
                     "delay_with_document": 10, "delay_without_document": 45},
        }, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        with self.sf() as s:
            prof = s.scalars(select(PaymentProfile).where(PaymentProfile.source == "owner_set")).one()
            self.assertEqual(prof.status, "pending")
            self.assertEqual(prof.version, 2)
        # Pending suggestion does not change the expected date yet.
        self.assertEqual(self.receivable(self.inv_id)["expected_date"], "2027-03-25")

    def test_dispute_places_hold(self) -> None:
        action = self.call_draft()
        self.decide(action["id"], "approve")
        r = self.client.post(self.url(f"/calls/{action['id']}/result"),
                             json={"outcome": "dispute", "dispute_reason": "Short shipment of 200 units"},
                             headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        row = self.receivable(self.inv_id)
        self.assertEqual(row["risk"], "on_hold")
        r = self.client.post(self.url(f"/receivables/{self.inv_id}/call-drafts"), json={}, headers=self.h)
        self.assertEqual(r.status_code, 409)


class MessagesFixtureTests(CollectionsTestBase):
    def tearDown(self) -> None:
        FIXTURE_TRANSCRIPTS.clear()
        super().tearDown()

    def test_text_message_reply_is_fixture(self) -> None:
        r = self.client.post(self.url("/messages"), json={"text": "Who owes us money?"}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["channel_mode"], "fixture")
        self.assertEqual(body["intent"], "receivables")
        self.assertIn("2 open receivables", body["reply"])
        self.assertFalse(body["delivered"])
        with self.sf() as s:
            log = s.scalars(select(AuditLog).where(AuditLog.action == "message.received")).one()
            self.assertEqual(log.data["channel_mode"], "fixture")

    def test_voice_note_uses_fixture_transcript(self) -> None:
        audio = b"OggS-fake-voice-note"
        register_transcript(audio, "Kitna overdue payment hai?")
        r = self.client.post(self.url("/messages"),
                             json={"audio_base64": base64.b64encode(audio).decode()}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["kind"], "audio")
        self.assertEqual(body["transcript_source"], "fixture")
        self.assertTrue(body["artifact_id"])
        r = self.client.post(self.url("/messages"),
                             json={"audio_base64": base64.b64encode(b"unknown").decode()}, headers=self.h)
        self.assertEqual(r.status_code, 422)


if __name__ == "__main__":
    unittest.main()
