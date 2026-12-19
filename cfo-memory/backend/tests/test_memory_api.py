"""Memory API: belief card, CA lens, timeline, corrections, status, isolation (§11.6, §11.8, §13.1, §18.3)."""

from __future__ import annotations

import unittest
from decimal import Decimal

from sqlalchemy import select

from helpers import auth_headers, make_member, make_org, make_test_app

from app.db.models import Action, AuditLog, Correction, Counterparty, MemoryOutbox, Notification, Org, PaymentProfile
from app.memory.outbox import drain
from app.memory.port import RetainItem
from app.services import memory_service as svc


def seed_cp(s, org: Org, tag: str = "metro-auto", name: str = "Metro Auto") -> tuple[Counterparty, PaymentProfile]:  # noqa: ANN001
    cp = Counterparty(org_id=org.id, name=name, tag=tag, kind="customer")
    s.add(cp)
    s.flush()
    prof = PaymentProfile(
        org_id=org.id, counterparty_id=cp.id, version=1, status="active", source="observed",
        median_delay_days=Decimal("70"), p75_delay_days=Decimal("78"), condition_document="grn_signed",
        delay_with_document=Decimal("25"), delay_without_document=Decimal("70"),
        sample=[{"invoice_id": "inv_1", "delay": 70, "paid_date": "2026-06-19"}], confidence="5/6",
    )
    s.add(prof)
    s.flush()
    return cp, prof


class MemoryApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.app, self.client, self.sf, self.fake = make_test_app()
        with self.sf() as s:
            fx = make_org(s, commit=False)
            self.org_id, self.token, self.founder_user = fx.org.id, fx.token, fx.user.id
            cp, prof = seed_cp(s, fx.org)
            self.cp_id, self.prof_id = cp.id, prof.id
            _, _, self.ca_token = make_member(s, fx.org, role="ca", name="Priya CA")
            _, _, self.viewer_token = make_member(s, fx.org, role="viewer")
            s.commit()
        self.bank = f"msme:{self.org_id}"
        self.fake.ensure_banks(self.org_id, "Apex")
        self.fake.retain(self.bank, [
            RetainItem(content="Metro Auto pays about 70 days late unless the GRN is signed", document_id="obs-1",
                       timestamp="2026-06-19", tags=("cp:metro-auto", "role:founder"), metadata={"type": "observation"}),
            RetainItem(content="Metro Auto negotiation leverage: founder stressed about losing them", document_id="obs-2",
                       timestamp="2026-07-01", tags=("cp:metro-auto", "role:founder"), metadata={"type": "observation"}),
            RetainItem(content="Metro Auto statutory TDS deducted correctly, pays 70 days", document_id="obs-3",
                       timestamp="2026-07-02", tags=("cp:metro-auto", "role:ca", "role:founder"), metadata={"type": "observation"}),
        ])

    def url(self, path: str) -> str:
        return f"/api/v1/orgs/{self.org_id}{path}"

    def test_router_registered(self) -> None:
        self.assertIn("app.api.routers.memory", self.app.state.routers_included)

    def test_belief_card_founder(self) -> None:
        r = self.client.get(self.url(f"/counterparties/{self.cp_id}/belief"), headers=auth_headers(self.token))
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["lens"], "founder")
        self.assertEqual(body["belief"]["source"], "hindsight")
        self.assertEqual(len(body["observations"]), 3)
        self.assertEqual(body["profile"]["delay_without_document"], 70)
        self.assertEqual(body["profile"]["condition_document"], "grn_signed")
        self.assertEqual(len(body["versions"]), 1)
        self.assertIsInstance(body["history"], list)
        self.assertIn(body["memory_status"], ("ok", "syncing", "degraded"))
        call = self.fake.calls_of("recall")[-1]
        self.assertEqual((call["tags"], call["tags_match"], call["types"]), (["cp:metro-auto"], "any_strict", ["observation"]))
        # by tag works too
        r2 = self.client.get(self.url("/counterparties/metro-auto/belief"), headers=auth_headers(self.token))
        self.assertEqual(r2.status_code, 200)

    def test_ca_lens_all_strict(self) -> None:
        r = self.client.get(self.url(f"/counterparties/{self.cp_id}/belief"), headers=auth_headers(self.ca_token))
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["lens"], "ca")
        call = self.fake.calls_of("recall")[-1]
        self.assertEqual(call["tags_match"], "all_strict")
        self.assertEqual(sorted(call["tags"]), ["cp:metro-auto", "role:ca"])
        texts = [o["text"] for o in body["observations"]]
        self.assertEqual(len(texts), 1)
        self.assertNotIn("stressed", " ".join(texts))
        # A CA cannot ask for the founder lens
        r = self.client.get(self.url(f"/counterparties/{self.cp_id}/belief?lens=founder"), headers=auth_headers(self.ca_token))
        self.assertEqual(r.status_code, 403)

    def test_viewer_forbidden(self) -> None:
        r = self.client.get(self.url(f"/counterparties/{self.cp_id}/belief"), headers=auth_headers(self.viewer_token))
        self.assertEqual(r.status_code, 403)

    def test_degraded_fallback(self) -> None:
        self.fake.unavailable = True
        r = self.client.get(self.url(f"/counterparties/{self.cp_id}/belief"), headers=auth_headers(self.token))
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["memory_status"], "degraded")
        self.assertEqual(body["belief"]["source"], "records")
        self.assertIn("25 days late with grn_signed", body["belief"]["statement"])
        with self.sf() as s:
            org = s.get(Org, self.org_id)
            cit = svc.citations(s, org, self.fake, ["metro-auto"], "Metro Auto delays")
            self.assertEqual(cit["source"], "records")
            self.assertEqual(cit["citations"][0]["label"], "from records")
            self.assertEqual(cit["memory_status"], "degraded")

    def test_citations_hindsight(self) -> None:
        with self.sf() as s:
            org = s.get(Org, self.org_id)
            cit = svc.citations(s, org, self.fake, ["metro-auto"], "Metro Auto pays late")
            self.assertEqual(cit["source"], "hindsight")
            self.assertTrue(cit["citations"][0]["memory_id"])
            call = self.fake.calls_of("recall")[-1]
            self.assertEqual(call["tags_match"], "any_strict")
            self.assertEqual(call["types"], ["world", "experience", "observation"])

    def test_isolation_between_orgs(self) -> None:
        with self.sf() as s:
            other = make_org(s, name="Other Co", commit=False)
            ocp, _ = seed_cp(s, other.org)
            s.commit()
            other_id, other_token, other_cp = other.org.id, other.token, ocp.id
        # Other org's founder sees none of Apex's memories (separate bank)
        r = self.client.get(f"/api/v1/orgs/{other_id}/counterparties/{other_cp}/belief", headers=auth_headers(other_token))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["observations"], [])
        self.assertEqual(self.fake.calls_of("recall")[-1]["bank_id"], f"msme:{other_id}")
        # Cross-org access is 404, both for the org and for a counterparty id from another org
        r = self.client.get(self.url(f"/counterparties/{self.cp_id}/belief"), headers=auth_headers(other_token))
        self.assertEqual(r.status_code, 404)
        r = self.client.get(f"/api/v1/orgs/{other_id}/counterparties/{self.cp_id}/belief", headers=auth_headers(other_token))
        self.assertEqual(r.status_code, 404)

    def test_correction_by_ca_versions_profile_and_notifies_founder(self) -> None:
        r = self.client.post(self.url("/corrections"), headers=auth_headers(self.ca_token), json={
            "target_type": "payment_profile", "counterparty_id": self.cp_id, "kind": "changed",
            "new": {"median_delay_days": 42, "statement": "Metro moved to ERP payables; settles in about 42 days"},
            "reason": "ERP migration confirmed with their AP team",
        })
        self.assertEqual(r.status_code, 201, r.text)
        body = r.json()
        self.assertEqual(body["correction"]["by_role"], "ca")
        self.assertEqual(body["correction"]["hindsight_action"], "retain")
        self.assertEqual(body["profile"]["version"], 2)
        self.assertEqual(body["profile"]["source"], "ca_corrected")
        self.assertEqual(body["profile"]["median_delay_days"], 42)
        self.assertEqual(body["profile"]["delay_with_document"], 25, "unchanged fields carry over")
        with self.sf() as s:
            old = s.get(PaymentProfile, self.prof_id)
            self.assertEqual(old.status, "replaced")
            self.assertEqual(len(s.scalars(select(Correction)).all()), 1)
            row = s.scalars(select(MemoryOutbox).where(MemoryOutbox.org_id == self.org_id)).one()
            self.assertEqual(row.op, "retain")
            self.assertTrue(row.document_id.startswith("correction-"))
            self.assertIn("role:ca", row.tags)
            self.assertIn("cp:metro-auto", row.tags)
            notes = s.scalars(select(Notification).where(Notification.org_id == self.org_id)).all()
            self.assertEqual([n.user_id for n in notes], [self.founder_user])
            self.assertEqual(s.scalars(select(Action).where(Action.kind == "belief_correction")).one().status, "executed")
            self.assertTrue(s.scalars(select(AuditLog).where(AuditLog.action == "correction.create")).all())
        status = self.client.get(self.url("/memory/status"), headers=auth_headers(self.token)).json()
        self.assertEqual(status["memory_status"], "syncing")
        self.assertEqual(status["outbox"]["queued"], 1)
        drain(self.sf, self.fake)
        status = self.client.get(self.url("/memory/status"), headers=auth_headers(self.token)).json()
        self.assertEqual((status["memory_status"], status["pending"], status["outbox"]["confirmed"]), ("ok", 0, 1))
        tl = self.client.get(self.url(f"/counterparties/{self.cp_id}/timeline"), headers=auth_headers(self.token))
        self.assertEqual(tl.status_code, 200, tl.text)
        kinds = {e["kind"] for e in tl.json()["entries"]}
        self.assertTrue({"profile_version", "correction", "memory_write", "memory"} <= kinds, kinds)

    def test_correction_wrong_memory_curates(self) -> None:
        mid = self.fake.recall(self.bank, "negotiation leverage stressed")[0].id
        r = self.client.post(self.url("/corrections"), headers=auth_headers(self.token), json={
            "target_type": "memory", "memory_id": mid, "counterparty_id": self.cp_id, "kind": "wrong",
            "reason": "That was never said",
        })
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["correction"]["hindsight_action"], "curate")
        drain(self.sf, self.fake)
        curate = self.fake.calls_of("curate")[-1]
        self.assertEqual((curate["memory_id"], curate["state"]), (mid, "invalidated"))
        remaining = [h.id for h in self.fake.recall(self.bank, "negotiation leverage stressed")]
        self.assertNotIn(mid, remaining, "invalidated memory is no longer recalled")
        with self.sf() as s:
            notes = s.scalars(select(Notification).where(Notification.org_id == self.org_id)).all()
            self.assertEqual(len(notes), 1, "founder correction notifies the CA")

    def test_correction_validation_and_holdback(self) -> None:
        r = self.client.post(self.url("/corrections"), headers=auth_headers(self.token), json={
            "target_type": "payment_profile", "counterparty_id": self.cp_id, "reason": ""})
        self.assertEqual(r.status_code, 422)
        r = self.client.post(self.url("/corrections"), headers=auth_headers(self.viewer_token), json={
            "target_type": "payment_profile", "counterparty_id": self.cp_id, "reason": "x"})
        self.assertEqual(r.status_code, 403)
        r = self.client.post(self.url("/corrections"), headers=auth_headers(self.token), json={
            "target_type": "gst_holdback", "counterparty_id": self.cp_id, "new": {"gst_holdback": "hard_hold"},
            "reason": "Supplier GSTR-1 missing three months"})
        self.assertEqual(r.status_code, 201, r.text)
        with self.sf() as s:
            self.assertEqual(s.get(Counterparty, self.cp_id).gst_holdback, "hard_hold")
            row = s.scalars(select(MemoryOutbox).where(MemoryOutbox.org_id == self.org_id)).one()
            self.assertIn("record_kind:statutory_risk", row.tags)

    def test_memory_status_degraded(self) -> None:
        self.fake.unavailable = True
        r = self.client.get(self.url("/memory/status"), headers=auth_headers(self.viewer_token))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["memory_status"], "degraded")
        self.assertEqual(r.json()["banner"], "Past-decision memory temporarily unavailable")


if __name__ == "__main__":
    unittest.main()
