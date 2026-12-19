"""TEAM lane: home, agent cards, feed, notifications, weekly brief, CA plan, alert sweeps (§13.2, §14, §19)."""

from __future__ import annotations

import unittest
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from helpers import auth_headers, make_member, make_org, make_test_app

from app.db.models import (
    Action,
    AuditLog,
    BankLine,
    CashEvent,
    Counterparty,
    Decision,
    FeedItem,
    MemoryOutbox,
    Notification,
    PaymentProfile,
    ReviewJob,
)
from app.memory.port import RetainItem
from app.services.alerts import run_sweeps
from app.services.common import add_feed, enqueue_memory, notify

BD = date(2027, 2, 5)


def seed_apex(session, org, *, with_cash: bool = True) -> dict[str, str]:
    """Opening ₹20L; Metro Auto ₹35L due Day 10 (profile: 33 days late); MSE ₹22L Day 12; payroll ₹18L Day 20."""
    if with_cash:
        session.add(BankLine(org_id=org.id, date=BD - timedelta(days=1), description="closing",
                             amount=Decimal("0.00"), balance_after=Decimal("2000000.00"), external_id="bl-1"))
    metro = Counterparty(org_id=org.id, name="Metro Auto", tag="metro-auto", kind="customer")
    murugan = Counterparty(org_id=org.id, name="Sri Murugan Steels", tag="sri-murugan", kind="supplier",
                           mse_category="small", activity="manufacturer")
    session.add_all([metro, murugan])
    session.flush()
    session.add(PaymentProfile(org_id=org.id, counterparty_id=metro.id, median_delay_days=Decimal("33"),
                               p75_delay_days=Decimal("40"), source="observed"))
    events = [
        CashEvent(org_id=org.id, label="Metro Auto INV-101", amount=Decimal("3500000.00"),
                  nominal_date=BD + timedelta(days=10), category="receivable", counterparty_id=metro.id),
        CashEvent(org_id=org.id, label="Sri Murugan Steels steel", amount=Decimal("-2200000.00"),
                  nominal_date=BD + timedelta(days=12), category="payable", protected=True,
                  counterparty_id=murugan.id),
        CashEvent(org_id=org.id, label="Payroll", amount=Decimal("-1800000.00"),
                  nominal_date=BD + timedelta(days=20), category="payroll", protected=True),
    ]
    session.add_all(events)
    session.commit()
    return {"metro": metro.id, "murugan": murugan.id, "msme_event": events[1].id}


class TeamTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self.app, self.client, self.sf, self.memory = make_test_app()
        with self.sf() as s:
            fx = make_org(s)
            self.org_id, self.user_id, self.token = fx.org.id, fx.user.id, fx.token
            self.ids = seed_apex(s, fx.org)

    def h(self, token: str | None = None) -> dict[str, str]:
        return auth_headers(token or self.token)

    def add_member(self, role: str) -> tuple[str, str]:
        with self.sf() as s:
            from app.db.models import Org
            org = s.get(Org, self.org_id)
            user, _member, token = make_member(s, org, role=role)
            s.commit()
            return user.id, token


class HomeTests(TeamTestBase):
    def test_home_payload_numbers_and_cards(self) -> None:
        with self.sf() as s:
            s.add(Action(org_id=self.org_id, kind="call", title="Call Metro Auto", status="pending"))
            s.add(Decision(id="decision-2027-02-metro-order", org_id=self.org_id, category="credit_order",
                           title="Metro Auto ₹35L order", status="draft"))
            s.add(ReviewJob(org_id=self.org_id, decision_id="decision-2026-04-old", kind="d90",
                            run_on=BD - timedelta(days=2), idempotency_key="rj-1"))
            add_feed(s, self.org_id, "cash_watch", "Older", "x")
            s.commit()
        r = self.client.get(f"/api/v1/orgs/{self.org_id}/home", headers=self.h())
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["cash_today"], "2000000.00")
        self.assertEqual(body["floor"], "900000.00")
        self.assertEqual(body["buffer_days"], "33.3")
        # memory mode: Metro lands Day 43, so Day 20 closing = 20L - 22L - 18L = -20L
        self.assertEqual(body["lowest"]["amount"], "-2000000.00")
        self.assertEqual(body["lowest"]["day"], 20)
        self.assertEqual(body["lowest"]["first_breach_day"], 12)
        self.assertEqual(body["books_lowest"]["amount"], "1500000.00")
        self.assertIn(body["memory_status"], ("ok", "syncing", "degraded"))
        self.assertEqual([c["agent"] for c in body["agents"]],
                         ["cash_watch", "decision_lab", "collections", "memory", "ca_review"])
        cards = {c["agent"]: c for c in body["agents"]}
        self.assertEqual(cards["cash_watch"]["state"], "needs_you")
        self.assertEqual(cards["collections"]["state"], "needs_you")
        self.assertEqual(cards["decision_lab"]["state"], "working")
        self.assertEqual(cards["cash_watch"]["recent"][0]["title"], "Older")
        kinds = {(n["type"], n["kind"]) for n in body["needs_you"]}
        self.assertIn(("action", "call"), kinds)
        self.assertIn(("decision", "draft"), kinds)
        self.assertIn(("review", "d90"), kinds)
        self.assertLessEqual(len(body["feed"]), 5)

    def test_home_without_cash_fails_closed_but_renders(self) -> None:
        _app, client, sf, _mem = make_test_app()
        with sf() as s:
            fx = make_org(s)
            seed_apex(s, fx.org, with_cash=False)
            org_id, token = fx.org.id, fx.token
        r = client.get(f"/api/v1/orgs/{org_id}/home", headers=auth_headers(token))
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertIsNone(body["cash_today"])
        self.assertEqual(body["missing"][0]["code"], "opening_balance_missing")
        self.assertEqual(len(body["agents"]), 5)
        self.assertEqual(body["agents"][0]["state"], "needs_you")

    def test_access_viewer_ok_non_member_404(self) -> None:
        _uid, viewer = self.add_member("viewer")
        self.assertEqual(self.client.get(f"/api/v1/orgs/{self.org_id}/home", headers=self.h(viewer)).status_code, 200)
        with self.sf() as s:
            other = make_org(s, name="Other Co")
        r = self.client.get(f"/api/v1/orgs/{self.org_id}/home", headers=self.h(other.token))
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json()["error"]["code"], "not_found")
        self.assertEqual(self.client.get(f"/api/v1/orgs/{self.org_id}/home").status_code, 401)


class AgentCardTests(TeamTestBase):
    def card(self, agent: str) -> dict:
        r = self.client.get(f"/api/v1/orgs/{self.org_id}/agents", headers=self.h())
        self.assertEqual(r.status_code, 200, r.text)
        return {c["agent"]: c for c in r.json()["items"]}[agent]

    def test_decision_lab_states(self) -> None:
        self.assertEqual(self.card("decision_lab")["state"], "done")
        with self.sf() as s:
            s.add(Decision(id="decision-2027-02-x", org_id=self.org_id, category="purchase", title="X",
                           status="evaluating", evaluation={"options": []}))
            s.commit()
        self.assertEqual(self.card("decision_lab")["state"], "needs_you")

    def test_memory_card_working_while_outbox_pending(self) -> None:
        self.assertEqual(self.card("memory")["state"], "done")
        with self.sf() as s:
            from app.db.models import Org
            enqueue_memory(s, s.get(Org, self.org_id), "retain", "cp-metro-auto-2027-02", "Metro pays late",
                           "agent", BD, ["role:founder", "record_kind:counterparty_behavior"])
            s.commit()
        card = self.card("memory")
        self.assertEqual(card["state"], "working")
        self.assertEqual(card["count"], 1)

    def test_collections_working_on_late_risk_and_ca_review_plan_state(self) -> None:
        self.assertEqual(self.card("collections")["state"], "working")  # Metro shifted by profile
        self.assertEqual(self.card("ca_review")["state"], "done")
        self.client.post(f"/api/v1/orgs/{self.org_id}/plans", headers=self.h(), json={})
        self.assertEqual(self.card("ca_review")["state"], "needs_you")


class FeedNotificationTests(TeamTestBase):
    def test_feed_pagination_and_filter(self) -> None:
        with self.sf() as s:
            for i in range(5):
                add_feed(s, self.org_id, "collections" if i % 2 else "cash_watch", f"item {i}", None)
            s.commit()
        r = self.client.get(f"/api/v1/orgs/{self.org_id}/feed?limit=3", headers=self.h())
        self.assertEqual(r.status_code, 200)
        page1 = r.json()
        self.assertEqual(len(page1["items"]), 3)
        self.assertEqual(page1["next_cursor"], "3")
        page2 = self.client.get(f"/api/v1/orgs/{self.org_id}/feed?limit=3&cursor=3", headers=self.h()).json()
        self.assertEqual(len(page2["items"]), 2)
        self.assertIsNone(page2["next_cursor"])
        only = self.client.get(f"/api/v1/orgs/{self.org_id}/feed?agent=collections", headers=self.h()).json()
        self.assertEqual({i["agent"] for i in only["items"]}, {"collections"})
        self.assertEqual(len(only["items"]), 2)

    def test_notifications_list_and_read(self) -> None:
        other_uid, other_token = self.add_member("ca")
        with self.sf() as s:
            mine = notify(s, self.org_id, self.user_id, "For founder", "b")
            theirs = notify(s, self.org_id, other_uid, "For CA", "b")
            s.commit()
            mine_id, theirs_id = mine.id, theirs.id
        r = self.client.get(f"/api/v1/orgs/{self.org_id}/notifications", headers=self.h())
        body = r.json()
        self.assertEqual([n["title"] for n in body["items"]], ["For founder"])
        self.assertEqual(body["unread_count"], 1)
        r = self.client.post(f"/api/v1/orgs/{self.org_id}/notifications/{mine_id}/read", headers=self.h())
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["read"])
        self.assertEqual(
            self.client.get(f"/api/v1/orgs/{self.org_id}/notifications?unread=true", headers=self.h()).json()["items"],
            [])
        r = self.client.post(f"/api/v1/orgs/{self.org_id}/notifications/{theirs_id}/read", headers=self.h())
        self.assertEqual(r.status_code, 404)
        with self.sf() as s:
            audits = s.scalars(select(AuditLog).where(AuditLog.action == "notification.read")).all()
            self.assertEqual(len(audits), 1)


class BriefTests(TeamTestBase):
    def test_brief_numbers_anomaly_citation_and_never_retained(self) -> None:
        r = self.client.get(f"/api/v1/orgs/{self.org_id}/brief/latest", headers=self.h())
        self.assertEqual(r.status_code, 404)
        self.memory.retain(f"msme:{self.org_id}", [RetainItem(
            content="Sri Murugan Steels is a Small Enterprise; statutory due within 45 days of acceptance",
            document_id="gst-2026-11-sri-murugan", timestamp="2026-11-02T12:00:00",
            tags=("role:founder", "role:ca", "record_kind:statutory_risk"))])
        r = self.client.post(f"/api/v1/orgs/{self.org_id}/brief/generate", headers=self.h())
        self.assertEqual(r.status_code, 201, r.text)
        brief = r.json()
        n = brief["numbers"]
        self.assertEqual(n["cash_today"], "2000000.00")
        self.assertEqual(n["buffer_days"], "33.3")
        self.assertEqual(n["lowest_91"], "-2000000.00")
        self.assertEqual(n["lowest_day"], 20)
        self.assertEqual(n["receivables_14d"], "3500000.00")
        self.assertEqual(n["payables_14d"], "2200000.00")
        self.assertEqual(n["statutory_30d"], "2200000.00")
        self.assertEqual(n["overdue_receivables"], "0.00")
        self.assertEqual(n["credit_headroom"], "0.00")
        self.assertEqual(brief["anomaly"]["kind"], "statutory_alert")
        self.assertEqual(brief["anomaly"]["citation"]["source"], "hindsight")
        self.assertIn("Murugan", brief["anomaly"]["citation"]["text"])
        self.assertIn("Weekly brief", brief["text"])
        self.assertIn("memory_status", brief)
        self.assertTrue(self.memory.calls_of("recall"))
        self.assertFalse(self.memory.calls_of("reflect"))
        latest = self.client.get(f"/api/v1/orgs/{self.org_id}/brief/latest", headers=self.h()).json()
        self.assertEqual(latest["id"], brief["id"])
        self.assertEqual(latest["numbers"], n)
        with self.sf() as s:
            self.assertEqual(s.scalars(select(MemoryOutbox)).all(), [])

    def test_brief_degraded_memory_still_returns_numbers(self) -> None:
        self.memory.unavailable = True
        r = self.client.post(f"/api/v1/orgs/{self.org_id}/brief/generate", headers=self.h())
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["memory_status"], "degraded")
        self.assertIsNone(r.json()["anomaly"]["citation"])
        self.assertEqual(r.json()["numbers"]["cash_today"], "2000000.00")


class PlanTests(TeamTestBase):
    def test_plan_lifecycle_and_roles(self) -> None:
        base = f"/api/v1/orgs/{self.org_id}/plans"
        r = self.client.post(base, headers=self.h(), json={})
        self.assertEqual(r.status_code, 201, r.text)
        plan = r.json()
        self.assertEqual(plan["status"], "not_sent")
        self.assertEqual(plan["month"], "2027-02")
        self.assertIn("statutory_alert", {i["type"] for i in plan["items"]})
        self.assertEqual(plan["summary"]["lowest"], "-2000000.00")
        # resubmitting refreshes the same unsent plan
        again = self.client.post(base, headers=self.h(), json={})
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.json()["id"], plan["id"])
        # no CA yet
        r = self.client.post(f"{base}/{plan['id']}/send", headers=self.h())
        self.assertEqual(r.status_code, 409)
        ca_uid, ca_token = self.add_member("ca")
        _vid, viewer = self.add_member("viewer")
        self.assertEqual(self.client.get(base, headers=self.h(viewer)).status_code, 403)
        r = self.client.post(f"{base}/{plan['id']}/send", headers=self.h())
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["status"], "waiting_review")
        self.assertEqual(r.json()["notified_user_ids"], [ca_uid])
        ca_notes = self.client.get(f"/api/v1/orgs/{self.org_id}/notifications", headers=self.h(ca_token)).json()
        self.assertEqual(ca_notes["items"][0]["ref_id"], plan["id"])
        # founder cannot review; CA must give notes for changes
        r = self.client.post(f"{base}/{plan['id']}/review", headers=self.h(), json={"decision": "sign_off"})
        self.assertEqual(r.status_code, 403)
        r = self.client.post(f"{base}/{plan['id']}/review", headers=self.h(ca_token),
                             json={"decision": "request_changes"})
        self.assertEqual(r.status_code, 422)
        r = self.client.post(f"{base}/{plan['id']}/review", headers=self.h(ca_token),
                             json={"decision": "request_changes", "notes": "Add the GST hold"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["status"], "changes_requested")
        self.assertEqual(self.client.post(f"{base}/{plan['id']}/send", headers=self.h()).status_code, 200)
        r = self.client.post(f"{base}/{plan['id']}/review", headers=self.h(ca_token), json={"decision": "sign_off"})
        self.assertEqual(r.json()["status"], "signed_off")
        self.assertEqual(self.client.post(f"{base}/{plan['id']}/send", headers=self.h()).status_code, 409)
        self.assertEqual(self.client.post(base, headers=self.h(), json={}).status_code, 409)
        listing = self.client.get(base, headers=self.h(ca_token)).json()
        self.assertEqual([p["id"] for p in listing["items"]], [plan["id"]])
        with self.sf() as s:
            actions = {a.action for a in s.scalars(select(AuditLog).where(AuditLog.target_id == plan["id"]))}
            self.assertTrue({"plan.created", "plan.sent", "plan.changes_requested", "plan.signed_off"} <= actions)
            founder_notes = s.scalars(select(Notification).where(Notification.user_id == self.user_id)).all()
            self.assertTrue(any("signed off" in n.title for n in founder_notes))

    def test_bad_month(self) -> None:
        r = self.client.post(f"/api/v1/orgs/{self.org_id}/plans", headers=self.h(), json={"month": "Feb"})
        self.assertEqual(r.status_code, 422)


class AlertSweepTests(TeamTestBase):
    def test_breach_and_drift_alerts_are_idempotent(self) -> None:
        with self.sf() as s:
            p = s.scalars(select(PaymentProfile)).first()
            p.drift = {"kind": "drift", "old_median": 25, "new_median": 70}
            s.commit()
        with self.sf() as s:
            from app.db.models import Org
            org = s.get(Org, self.org_id)
            first = run_sweeps(s, org)
            s.commit()
            kinds = {a["kind"] for a in first}
            self.assertIn("breach_forecast", kinds)
            self.assertIn("drift", kinds)
            second = run_sweeps(s, org)
            s.commit()
            self.assertEqual(second, [])
            breach = s.scalars(select(FeedItem).where(FeedItem.ref_type == "breach_forecast")).all()
            self.assertEqual(len(breach), 1)
            self.assertEqual(breach[0].agent, "cash_watch")
            notes = s.scalars(select(Notification).where(Notification.user_id == self.user_id)).all()
            self.assertTrue(any(n.ref_type == "breach_forecast" for n in notes))
            self.assertEqual(s.scalars(select(MemoryOutbox)).all(), [])


if __name__ == "__main__":
    unittest.main()
