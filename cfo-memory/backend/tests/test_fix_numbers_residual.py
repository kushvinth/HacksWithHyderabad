"""Residual NUMBERS & DECISIONS fixes: custom order options get §8.2 exposure; profile updates append."""

from __future__ import annotations

import unittest
from datetime import date, timedelta
from decimal import Decimal

from helpers import make_org, make_test_app
from sqlalchemy import select

from app.db.models import Counterparty, Invoice, MemoryOutbox

from test_review_fixes import CRITERIA, ApexBase

D = Decimal


class CustomOrderOptionStatutoryTests(ApexBase):
    def test_custom_option_on_credit_order_reports_booked_mse_exposure(self) -> None:
        metro = self.client.get(f"{self.base}/counterparties/metro-auto/belief",
                                headers=self.F).json()["counterparty"]["id"]
        biz = date.fromisoformat(self.client.get(f"{self.base}/cash/forecast", headers=self.F).json()["as_of"])
        custom = {"option_id": "big_spend", "label": "Accept and buy tooling now", "kind": "custom",
                  "add": [{"label": "Tooling", "amount": "-1500000", "date": biz.isoformat(), "category": "purchase"},
                          {"label": "Metro order", "amount": "3500000", "category": "receivable",
                           "date": (biz + timedelta(days=80)).isoformat(), "counterparty_id": metro}]}
        r = self.client.post(f"{self.base}/decisions", headers=self.F, json={
            "category": "credit_order", "title": "Metro order with custom option", "counterparty_id": metro,
            "inputs": {"customer_id": metro, "amount": "3500000", "terms_days": 45, "options": [custom]},
            "criteria": CRITERIA})
        self.assertEqual(r.status_code, 201, r.text)
        ev = self.client.post(f"{self.base}/decisions/{r.json()['id']}/evaluate", headers=self.F)
        self.assertEqual(ev.status_code, 200, ev.text)
        opt = next(o for o in ev.json()["options"] if o["engine_option_id"].endswith(":big_spend"))
        self.assertTrue(opt["statutory"], opt)
        self.assertEqual(opt["verdict"], "unsafe")


class ProfileUpdateAppendsTests(unittest.TestCase):
    def test_profile_update_never_replaces_the_monthly_cp_document(self) -> None:
        from app.services.outcomes import rederive_profiles

        _app, _client, sf, _mem = make_test_app()
        with sf() as s:
            org = make_org(s).org
            cp = Counterparty(org_id=org.id, name="Vardhan Retail", tag="vardhan", kind="customer")
            s.add(cp)
            s.flush()
            start = date(2026, 1, 1)
            for i, delay in enumerate([20, 22, 21, 19, 20]):
                due = start + timedelta(days=10 * i)
                s.add(Invoice(org_id=org.id, counterparty_id=cp.id, number=f"V-{i}", direction="AR", issue_date=due,
                              due_date=due, total=D("1000"), paid_amount=D("1000"),
                              paid_date=due + timedelta(days=delay)))
            s.flush()
            self.assertTrue(rederive_profiles(s, org, {cp.id}, org.business_date))
            doc = f"cp-vardhan-{org.business_date.year:04d}-{org.business_date.month:02d}"
            rows = list(s.scalars(select(MemoryOutbox).where(MemoryOutbox.org_id == org.id,
                                                             MemoryOutbox.document_id == doc)))
            self.assertTrue(rows)
            self.assertTrue(all(r.op == "retain_append" for r in rows), [r.op for r in rows])


if __name__ == "__main__":
    unittest.main()
