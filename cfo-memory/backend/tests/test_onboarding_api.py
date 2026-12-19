"""Onboarding lane: orgs, runway, members/invites, connectors, imports and DPDP privacy."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from helpers import auth_headers, make_member, make_org, make_test_app
from sqlalchemy import func, select

from app.db.models import (
    Action, AuditLog, BankLine, CashEvent, Consent, FeedItem, Invite, Invoice, Member, MemoryOutbox, Org,
    SourceArtifact,
)
from app.services.onboarding import runway_from

ANSWERS = {
    "name": "Rajesh", "company": "Apex Precision Components Pvt Ltd", "sells": "CNC parts", "stage": "growing",
    "team_size": 42, "cash": "5400000", "monthly_spend": "1800000", "monthly_revenue": "1500000",
    "customer_terms": "60 days", "floor": 15, "worries": "late payers",
}


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        self.blob_dir = tempfile.mkdtemp(prefix="cfo-blobs-")
        self.app, self.client, self.sf, self.fake = make_test_app(blob_dir=self.blob_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.blob_dir, ignore_errors=True)

    def onboard(self, **overrides: object) -> dict:
        res = self.client.post("/api/v1/orgs", json={**ANSWERS, **overrides})
        self.assertEqual(res.status_code, 201, res.text)
        return res.json()


class RunwayBandTests(unittest.TestCase):
    def test_bands(self) -> None:
        d = Decimal
        self.assertEqual(runway_from(d("200000"), d("100000"), d("0")).band, "careful")      # 2 months
        self.assertEqual(runway_from(d("500000"), d("100000"), d("0")).band, "watch")        # 5 months
        self.assertEqual(runway_from(d("1200000"), d("100000"), d("0")).band, "steady")      # 12 months
        self.assertEqual(runway_from(d("3000000"), d("100000"), d("0")).band, "long")        # 30 months
        r = runway_from(d("100000"), d("100000"), d("200000"))
        self.assertEqual((r.band, r.months, r.label), ("profitable", None, "You earn more than you spend"))

    def test_months_value(self) -> None:
        r = runway_from(Decimal("5400000"), Decimal("1800000"), Decimal("1500000"))
        self.assertEqual(r.months, Decimal("18.0"))
        self.assertEqual(r.to_dict()["monthly_burn"], "300000.00")


class OnboardingTests(_Base):
    def test_create_org_provisions_everything(self) -> None:
        body = self.onboard()
        org_id = body["org"]["id"]
        self.assertTrue(body["token"])
        self.assertEqual(body["runway"]["band"], "steady")
        self.assertEqual(body["runway"]["months"], "18.0")
        self.assertEqual(body["org"]["fixed_monthly_outflow"], "1800000.00")
        self.assertIn(f"msme:{org_id}", self.fake.banks)
        self.assertIn(f"kb:{org_id}", self.fake.banks)
        with self.sf() as s:
            self.assertEqual(s.scalar(select(func.count()).select_from(Consent).where(Consent.org_id == org_id)), 1)
            ob = s.scalars(select(MemoryOutbox).where(MemoryOutbox.org_id == org_id)).all()
            self.assertEqual(len(ob), 1)
            self.assertIn("record_kind:founder_constraint", ob[0].tags)
            self.assertIn("role:founder", ob[0].tags)
            self.assertTrue(s.scalar(select(AuditLog).where(AuditLog.action == "org.create")))
        h = auth_headers(body["token"])
        prof = self.client.get(f"/api/v1/orgs/{org_id}/profile", headers=h)
        self.assertEqual(prof.status_code, 200, prof.text)
        self.assertEqual(prof.json()["profile"]["company"], ANSWERS["company"])
        self.assertIn(prof.json()["memory_status"], ("ok", "syncing", "degraded"))
        run = self.client.get(f"/api/v1/orgs/{org_id}/runway", headers=h)
        self.assertEqual(run.json()["source"], "answers")

    def test_float_money_rejected_and_floor_amount(self) -> None:
        res = self.client.post("/api/v1/orgs", json={**ANSWERS, "cash": 12.5})
        self.assertEqual(res.status_code, 422, res.text)
        body = self.onboard(floor={"amount": "900000"})
        self.assertEqual(body["org"]["floor_days"], 15)  # 9L / (18L/30)

    def test_patch_profile_and_non_member_404(self) -> None:
        body = self.onboard()
        org_id, h = body["org"]["id"], auth_headers(body["token"])
        res = self.client.patch(f"/api/v1/orgs/{org_id}/profile", headers=h,
                                json={"answers": {"cash": "100000"}, "org": {"tax_regime": "legacy"}})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["tax_regime"], "legacy")
        self.assertEqual(self.client.get(f"/api/v1/orgs/{org_id}/runway", headers=h).json()["band"], "careful")
        other = self.onboard(company="Other Co")
        res = self.client.get(f"/api/v1/orgs/{org_id}/profile", headers=auth_headers(other["token"]))
        self.assertEqual(res.status_code, 404)

    def test_bank_balance_replaces_cash_answer(self) -> None:
        body = self.onboard()
        org_id, h = body["org"]["id"], auth_headers(body["token"])
        csv_bytes = b"date,description,amount,balance\n2027-02-01,Opening,0,3000000.00\n"
        res = self.client.post(f"/api/v1/orgs/{org_id}/imports", headers=h, data={"kind": "bank_csv"},
                               files={"file": ("bank.csv", csv_bytes, "text/csv")})
        self.assertEqual(res.status_code, 201, res.text)
        run = self.client.get(f"/api/v1/orgs/{org_id}/runway", headers=h).json()
        self.assertEqual((run["source"], run["cash"], run["months"]), ("bank", "3000000.00", "10.0"))


class MemberTests(_Base):
    def test_invite_accept_and_roles(self) -> None:
        body = self.onboard()
        org_id, h = body["org"]["id"], auth_headers(body["token"])
        inv = self.client.post(f"/api/v1/orgs/{org_id}/invites", headers=h, json={"email": "ca@firm.in", "role": "ca"})
        self.assertEqual(inv.status_code, 201, inv.text)
        token = inv.json()["token"]
        self.assertEqual(inv.json()["access_tags"], ["Cash", "Bank", "Invoices", "Decisions"])
        acc = self.client.post(f"/api/v1/invites/{token}/accept", json={"name": "Meena"})
        self.assertEqual(acc.status_code, 200, acc.text)
        ca_h = auth_headers(acc.json()["token"])
        self.assertEqual(acc.json()["member"]["role"], "ca")
        members = self.client.get(f"/api/v1/orgs/{org_id}/members", headers=ca_h).json()["items"]
        self.assertEqual(sorted(m["role"] for m in members), ["ca", "founder"])
        # CA cannot invite; invite can't be reused
        self.assertEqual(self.client.post(f"/api/v1/orgs/{org_id}/invites", headers=ca_h,
                                          json={"email": "x@y.in", "role": "viewer"}).status_code, 403)
        self.assertEqual(self.client.post(f"/api/v1/invites/{token}/accept", json={}).status_code, 409)
        # editing tags makes the member custom
        ca_id = acc.json()["member"]["id"]
        res = self.client.patch(f"/api/v1/orgs/{org_id}/members/{ca_id}", headers=h,
                                json={"access_tags": ["Cash", "Payroll"]})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual((res.json()["role"], res.json()["access_tags"]), ("custom", ["Cash", "Payroll"]))
        # the last founder cannot be demoted
        founder_id = body["member"]["id"]
        res = self.client.patch(f"/api/v1/orgs/{org_id}/members/{founder_id}", headers=h, json={"role": "viewer"})
        self.assertEqual(res.status_code, 409)

    def test_expired_invite(self) -> None:
        body = self.onboard()
        org_id, h = body["org"]["id"], auth_headers(body["token"])
        token = self.client.post(f"/api/v1/orgs/{org_id}/invites", headers=h,
                                 json={"email": "v@x.in", "role": "viewer"}).json()["token"]
        with self.sf() as s:
            inv = s.scalar(select(Invite).where(Invite.token == token))
            inv.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
            s.commit()
        self.assertEqual(self.client.post(f"/api/v1/invites/{token}/accept", json={}).status_code, 410)


class ConnectorTests(_Base):
    def test_catalogue_and_fixture_sync(self) -> None:
        cat = self.client.get("/api/v1/connectors").json()
        self.assertEqual(len(cat["items"]), 56)
        self.assertEqual(len(cat["categories"]), 8)
        self.assertTrue(all(p["mode"] == "fixture" for p in cat["items"]))
        body = self.onboard()
        org_id, h = body["org"]["id"], auth_headers(body["token"])
        res = self.client.post(f"/api/v1/orgs/{org_id}/connections/hdfc-bank", headers=h)
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["status"], "synced")
        self.assertEqual(res.json()["states"], ["connecting", "syncing", "synced"])
        self.assertGreater(res.json()["counts"]["bank_lines"], 0)
        with self.sf() as s:
            feed = s.scalars(select(FeedItem).where(FeedItem.org_id == org_id)).all()
            self.assertTrue(any("fixture" in f.title.lower() for f in feed))
        conns = self.client.get(f"/api/v1/orgs/{org_id}/connections", headers=h).json()["items"]
        self.assertEqual(next(c for c in conns if c["provider"] == "hdfc-bank")["status"], "synced")
        res = self.client.delete(f"/api/v1/orgs/{org_id}/connections/hdfc-bank", headers=h)
        self.assertEqual(res.json()["status"], "disconnected")
        self.assertEqual(self.client.post(f"/api/v1/orgs/{org_id}/connections/nope", headers=h).status_code, 404)


INVOICES = (
    "number,counterparty,issue_date,due_date,subtotal,tax,total\n"
    "INV-1,Metro Auto,2027-01-01,2027-03-01,100000.00,18000.00,118000.00\n"
    "INV-2,Metro Auto,2027-01-02,2027-03-02,100000.00,18000.00,120000.00\n"
    "INV-3,Kiran Tools,2027-01-03,2027-03-03,50000,9000,59000\n"
    "INV-3,Kiran Tools,2027-01-03,2027-03-03,50000,9000,59000\n"
    "INV-4,Kiran Tools,2027-02-03,2027-01-03,50000,9000,59000\n"
    "INV-5,Kiran Tools,03/01/2027,2027-03-03,50000,9000,59000\n"
    "INV-6,Kiran Tools,2027-01-03,2027-03-03,50000.123,9000,59000.123\n"
).encode()


class ImportTests(_Base):
    def setUp(self) -> None:
        super().setUp()
        body = self.onboard()
        self.org_id, self.h = body["org"]["id"], auth_headers(body["token"])

    def upload(self, kind: str, name: str, content: bytes):
        return self.client.post(f"/api/v1/orgs/{self.org_id}/imports", headers=self.h, data={"kind": kind},
                                files={"file": (name, content, "application/octet-stream")})

    def test_invoice_csv_validation_and_reimport_noop(self) -> None:
        res = self.upload("invoices_csv", "inv.csv", INVOICES)
        self.assertEqual(res.status_code, 201, res.text)
        out = res.json()["result"]
        self.assertEqual(out["imported"], 1)
        codes = {(e["row"], e["code"]) for e in out["errors"]}
        self.assertIn((3, "total_mismatch"), codes)
        self.assertIn((4, "duplicate_number"), codes)
        self.assertIn((5, "duplicate_number"), codes)
        self.assertIn((6, "due_before_issue"), codes)
        self.assertIn((7, "invalid_date"), codes)
        self.assertIn((8, "too_many_decimals"), codes)
        with self.sf() as s:
            self.assertEqual(s.scalar(select(func.count()).select_from(Invoice)), 1)
            ev = s.scalar(select(CashEvent).where(CashEvent.org_id == self.org_id))
            self.assertEqual((ev.amount, ev.category, ev.origin), (Decimal("118000.00"), "receivable", "import"))
            art = s.scalar(select(SourceArtifact))
            self.assertTrue(art.blob_path.endswith(".csv"))
        again = self.upload("invoices_csv", "inv-copy.csv", INVOICES)
        self.assertEqual(again.status_code, 201)
        self.assertTrue(again.json()["duplicate"])
        with self.sf() as s:
            self.assertEqual(s.scalar(select(func.count()).select_from(Invoice)), 1)
            self.assertEqual(s.scalar(select(func.count()).select_from(SourceArtifact)), 1)
        # a different file with an existing number is rejected as a duplicate
        res = self.upload("invoices_csv", "inv2.csv",
                          b"number,counterparty,issue_date,due_date,subtotal,tax,total\n"
                          b"INV-1,Metro Auto,2027-01-01,2027-03-01,1.00,0.00,1.00\n")
        self.assertEqual(res.json()["result"]["errors"][0]["code"], "duplicate_number")

    def test_bank_csv_balance_continuity(self) -> None:
        data = (b"date,description,amount,balance\n"
                b"2027-02-01,Opening,0,100000.00\n"
                b"2027-02-02,Metro Auto NEFT,50000.00,150000.00\n"
                b"2027-02-03,Rent,-20000.00,140000.00\n")
        out = self.upload("bank_csv", "bank.csv", data).json()["result"]
        self.assertEqual((out["imported"], out["rejected"]), (2, 1))
        self.assertEqual(out["errors"][0]["code"], "balance_discontinuity")
        with self.sf() as s:
            self.assertEqual(s.scalar(select(func.count()).select_from(BankLine)), 2)

    def test_pdf_goes_to_kb_and_gstr2b_matches(self) -> None:
        res = self.upload("udyam_pdf", "udyam.pdf", b"%PDF-1.4 Udyam registration micro enterprise Kiran Tools")
        self.assertEqual(res.status_code, 201, res.text)
        self.assertEqual(res.json()["artifact"]["status"], "indexed")
        calls = self.fake.calls_of("kb_ingest")
        self.assertEqual(calls[-1]["kb_id"], f"kb:{self.org_id}")
        self.upload("bills_csv", "bills.csv", b"number,counterparty,issue_date,due_date,subtotal,tax,total,gstin\n"
                    b"B-9,Kiran Tools,2027-01-05,2027-02-20,1000,180,1180,29ABCDE1234F1Z5\n")
        g = self.upload("gstr2b_json", "2b.json",
                        b'{"data":{"docdata":{"b2b":[{"ctin":"29ABCDE1234F1Z5","inv":[{"inum":"B-9"},{"inum":"X-1"}]}]}}}')
        self.assertEqual(g.json()["result"]["matched"], ["B-9"])
        with self.sf() as s:
            self.assertEqual(s.scalar(select(Invoice.gstr2b_status).where(Invoice.number == "B-9")), "matched")

    def test_withdrawn_consent_blocks_import(self) -> None:
        res = self.client.post(f"/api/v1/orgs/{self.org_id}/consents", headers=self.h,
                               json={"purpose": "financial_data", "action": "withdraw"})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(self.upload("bank_csv", "b.csv", b"date,description,amount\n").status_code, 403)

    def test_viewer_cannot_import_bank(self) -> None:
        with self.sf() as s:
            org = s.get(Org, self.org_id)
            _, _, token = make_member(s, org, role="viewer")
            s.commit()
        res = self.client.post(f"/api/v1/orgs/{self.org_id}/imports", headers=auth_headers(token),
                               data={"kind": "bank_csv"}, files={"file": ("b.csv", b"x", "text/csv")})
        self.assertEqual(res.status_code, 403)


class ErasureTests(_Base):
    def test_two_step_erasure_deletes_banks_rows_and_blobs(self) -> None:
        body = self.onboard()
        org_id, h = body["org"]["id"], auth_headers(body["token"])
        self.client.post(f"/api/v1/orgs/{org_id}/imports", headers=h, data={"kind": "agreement_pdf"},
                         files={"file": ("a.pdf", b"%PDF agreement Apex 45 days", "application/pdf")})
        other = self.onboard(company="Bystander Co")
        step1 = self.client.post(f"/api/v1/orgs/{org_id}/erasure", headers=h)
        self.assertEqual(step1.status_code, 202, step1.text)
        action_id = step1.json()["action"]["id"]
        self.assertEqual(step1.json()["action"]["status"], "pending")
        self.assertIn(f"msme:{org_id}", self.fake.banks)  # nothing deleted yet
        step2 = self.client.post(f"/api/v1/orgs/{org_id}/erasure", headers=h,
                                 json={"action_id": action_id, "confirm": True})
        self.assertEqual(step2.status_code, 202, step2.text)
        result = step2.json()["result"]
        self.assertTrue(result["verified"])
        self.assertEqual((result["recall_hits"], result["kb_hits"]), (0, 0))
        self.assertNotIn(f"msme:{org_id}", self.fake.banks)
        self.assertNotIn(f"kb:{org_id}", self.fake.banks)
        self.assertIn(f"msme:{other['org']['id']}", self.fake.banks)
        deleted = {kw["bank_id"] for kw in self.fake.calls_of("delete_bank")}
        self.assertEqual(deleted, {f"msme:{org_id}", f"kb:{org_id}"})
        with self.sf() as s:
            self.assertEqual(s.get(Org, org_id).status, "erased")
            self.assertEqual(s.scalar(select(func.count()).select_from(Member).where(Member.org_id == org_id)), 0)
            self.assertEqual(s.scalar(select(func.count()).select_from(SourceArtifact)
                                      .where(SourceArtifact.org_id == org_id)), 0)
            self.assertTrue(s.scalar(select(AuditLog).where(AuditLog.org_id == org_id,
                                                            AuditLog.action == "erasure.verified")))
            self.assertEqual(s.get(Action, action_id).status, "executed")
        from pathlib import Path
        self.assertFalse((Path(self.blob_dir) / org_id).exists())
        self.assertIn(self.client.get(f"/api/v1/orgs/{org_id}/profile", headers=h).status_code, (401, 404))

    def test_handler_registered_and_non_founder_forbidden(self) -> None:
        from app.services import action_registry, privacy  # noqa: F401

        self.assertIn("dpdp_erasure", action_registry.ACTION_HANDLERS)
        body = self.onboard()
        with self.sf() as s:
            org = s.get(Org, body["org"]["id"])
            _, _, token = make_member(s, org, role="admin")
            s.commit()
        res = self.client.post(f"/api/v1/orgs/{body['org']['id']}/erasure", headers=auth_headers(token))
        self.assertEqual(res.status_code, 403)


class ExistingOrgFixtureTests(_Base):
    def test_make_org_helper_org_works_with_profile(self) -> None:
        with self.sf() as s:
            fx = make_org(s)
            org_id, token = fx.org.id, fx.token
        res = self.client.get(f"/api/v1/orgs/{org_id}/runway", headers=auth_headers(token))
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["monthly_spend"], "1800000.00")


if __name__ == "__main__":
    unittest.main()
