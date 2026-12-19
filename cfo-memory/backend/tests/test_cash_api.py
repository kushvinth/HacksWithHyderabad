"""Cash and statutory lane: Q4 centerpiece numbers through the API (spec §7, §8, §15.2, §21)."""
from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal

from helpers import auth_headers, make_member, make_org, make_test_app

from app.db.models import (
    AuditLog,
    BankLine,
    CashEvent,
    Counterparty,
    Encumbrance,
    FeedItem,
    Invoice,
    PaymentProfile,
    Promise,
    new_id,
)
from app.services import cash as cash_svc
from app.services import statutory as stat_svc


def seed_q4(session, org, *, with_bank: bool = True) -> dict[str, str]:
    """Minimal Q4: opening 16.2L; Murugan -22L Day 50 (MSE due 27 Mar); Metro +35L Day 45, delay 33."""
    murugan = Counterparty(
        id=new_id("cp"), org_id=org.id, name="Sri Murugan Steels", tag="murugan-steels", kind="supplier",
        mse_category="small", activity="manufacturer", written_agreement_days=45,
    )
    metro = Counterparty(id=new_id("cp"), org_id=org.id, name="Metro Auto", tag="metro-auto", kind="customer")
    session.add_all([murugan, metro])
    session.flush()
    ap = Invoice(
        id=new_id("inv"), org_id=org.id, number="MS-221", direction="AP", counterparty_id=murugan.id,
        issue_date=date(2027, 2, 10), acceptance_date=date(2027, 2, 10), due_date=date(2027, 3, 27),
        subtotal=Decimal("2200000.00"), tax=Decimal("0.00"), total=Decimal("2200000.00"),
        priority="statutory_protected",
    )
    ar = Invoice(
        id=new_id("inv"), org_id=org.id, number="APX-901", direction="AR", counterparty_id=metro.id,
        issue_date=date(2027, 2, 5), due_date=date(2027, 3, 22), subtotal=Decimal("3500000.00"),
        total=Decimal("3500000.00"), documents={"po": True},
    )
    session.add_all([ap, ar])
    session.flush()
    session.add_all([
        CashEvent(
            id=new_id("ev"), org_id=org.id, label="Sri Murugan Steels (MSE due)", amount=Decimal("-2200000.00"),
            nominal_date=date(2027, 3, 27), category="payable", protected=True, counterparty_id=murugan.id,
            invoice_id=ap.id, origin="invoice",
        ),
        CashEvent(
            id=new_id("ev"), org_id=org.id, label="Metro Auto rush order", amount=Decimal("3500000.00"),
            nominal_date=date(2027, 3, 22), category="receivable", counterparty_id=metro.id, invoice_id=ar.id,
            origin="invoice",
        ),
        PaymentProfile(
            id=new_id("pp"), org_id=org.id, counterparty_id=metro.id, version=1, status="active",
            median_delay_days=Decimal("33"), source="observed", confidence="3/3",
        ),
    ])
    if with_bank:
        session.add(BankLine(
            id=new_id("bl"), org_id=org.id, date=date(2027, 2, 4), description="Closing balance",
            amount=Decimal("0.00"), balance_after=Decimal("1620000.00"), external_id="bal-1",
        ))
    session.commit()
    return {"murugan": murugan.id, "metro": metro.id, "ap": ap.id, "ar": ar.id}


class CashApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.app, self.client, self.sf, self.memory = make_test_app()
        self.session = self.sf()
        fx = make_org(self.session)
        self.org, self.token = fx.org, fx.token
        self.ids = seed_q4(self.session, self.org)
        self.h = auth_headers(self.token)
        self.base = f"/api/v1/orgs/{self.org.id}"

    def tearDown(self) -> None:
        self.session.close()

    def test_forecast_memory_mode_q4(self) -> None:
        r = self.client.get(f"{self.base}/cash/forecast?days=91&mode=memory", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["opening"], "1620000.00")
        self.assertEqual(body["floor"], "900000.00")
        self.assertEqual(body["lowest"], "-580000.00")
        self.assertEqual(body["lowest_day"], 50)
        self.assertEqual(body["first_negative_day"], 50)
        self.assertEqual(len(body["series"]), 92)
        self.assertEqual(body["series"][78]["closing"], "2920000.00")
        self.assertEqual(body["protected_at_risk"][0]["amount"], "-2200000.00")
        self.assertEqual(body["protected_at_risk"][0]["day"], 50)
        shift = body["shifted"][0]
        self.assertEqual((shift["nominal_day"], shift["expected_day"], shift["delay_days"]), (45, 78, 33))
        self.assertEqual(shift["counterparty_name"], "Metro Auto")
        self.assertIn("Metro Auto pays near Day 78 instead of Day 45", body["reason"])
        self.assertIn(body["memory_status"], ("ok", "syncing", "degraded"))

    def test_forecast_books_mode_q4(self) -> None:
        r = self.client.get(f"{self.base}/cash/forecast?mode=books", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["lowest"], "1620000.00")
        self.assertEqual(body["lowest_day"], 0)
        self.assertIsNone(body["first_breach_day"])
        self.assertEqual(body["shifted"], [])
        self.assertTrue(body["reason"].startswith("Your floor holds"))

    def test_compare(self) -> None:
        r = self.client.get(f"{self.base}/cash/compare?days=91", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["books"]["lowest"], "1620000.00")
        self.assertEqual(body["memory"]["lowest"], "-580000.00")
        self.assertEqual(body["difference"]["lowest_delta"], "-2200000.00")
        self.assertTrue(body["difference"]["breach_moved"])
        self.assertEqual(body["difference"]["responsible_shifts"][0]["expected_day"], 78)
        self.assertNotIn("series", body["books"])

    def test_weekly(self) -> None:
        r = self.client.get(f"{self.base}/cash/weekly", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        weeks = r.json()["weeks"]
        self.assertEqual(len(weeks), 13)
        self.assertEqual(weeks[0]["start_day"], 0)
        week_with_50 = next(w for w in weeks if w["start_day"] <= 50 <= w["end_day"])
        self.assertEqual(week_with_50["outflow"], "2200000.00")
        self.assertEqual(week_with_50["closing"], "-580000.00")
        self.assertTrue(week_with_50["below_floor"])

    def test_buffer_days(self) -> None:
        r = self.client.get(f"{self.base}/cash/buffer", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["buffer_days"], "27.0")
        self.assertEqual(body["daily_fixed"], "60000.00")
        self.assertEqual(body["floor"], "900000.00")
        self.assertEqual(body["sector_median_days"], 27)
        with self.sf() as s:
            self.assertEqual(s.query(AuditLog).filter_by(org_id=self.org.id, action="calc.buffer_days").count(), 1)

    def test_buffer_with_encumbrance(self) -> None:
        self.session.add(Encumbrance(id=new_id("enc"), org_id=self.org.id, kind="gst_liability",
                                     amount=Decimal("450000.00"), as_of=date(2027, 2, 1)))
        self.session.commit()
        body = self.client.get(f"{self.base}/cash/buffer", headers=self.h).json()
        self.assertEqual(body["encumbered"], "450000.00")
        self.assertEqual(body["buffer_days"], "19.5")

    def test_statutory_alert_year_end_exposure(self) -> None:
        r = self.client.get(f"{self.base}/statutory/alerts", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        items = r.json()["items"]
        exposure = next(a for a in items if a["kind"] == "msme_year_end_exposure")
        self.assertEqual(exposure["tax_hit"], "553696.00")
        self.assertEqual(exposure["rate"], "0.25168")
        self.assertEqual(exposure["due_date"], "2027-03-27")
        self.assertEqual(exposure["due_day"], 50)
        self.assertEqual(exposure["interest_rate_pa"], "0.165")
        self.assertEqual(exposure["severity"], "critical")
        self.assertIn("₹5,53,696", exposure["body"])
        self.assertFalse(any(a["kind"] == "msme_due_soon" for a in items))

    def test_promise_pulls_inflow_forward_and_clears_exposure(self) -> None:
        self.session.add(Promise(id=new_id("prm"), org_id=self.org.id, counterparty_id=self.ids["metro"],
                                 invoice_id=self.ids["ar"], promised_date=date(2027, 3, 20)))
        self.session.commit()
        body = self.client.get(f"{self.base}/cash/forecast", headers=self.h).json()
        self.assertEqual(body["lowest"], "1620000.00")
        items = self.client.get(f"{self.base}/statutory/alerts", headers=self.h).json()["items"]
        self.assertFalse(any(a["kind"] == "msme_year_end_exposure" for a in items))

    def test_fourteen_day_warning(self) -> None:
        with self.sf() as s:
            from app.db.models import Org
            org = s.get(Org, self.org.id)
            org.business_date = date(2027, 3, 15)
            s.commit()
        items = self.client.get(f"{self.base}/statutory/alerts", headers=self.h).json()["items"]
        soon = next(a for a in items if a["kind"] == "msme_due_soon")
        self.assertEqual(soon["due_day"], 12)
        self.assertEqual(soon["severity"], "warning")

    def test_sweep_is_idempotent(self) -> None:
        new = stat_svc.sweep_statutory(self.session, self.org)
        self.session.commit()
        self.assertTrue(any(a["kind"] == "msme_year_end_exposure" for a in new))
        again = stat_svc.sweep_statutory(self.session, self.org)
        self.session.commit()
        self.assertEqual(again, [])
        self.assertGreaterEqual(self.session.query(FeedItem).filter_by(org_id=self.org.id).count(), 1)

    def test_unverified_supplier(self) -> None:
        cp = self.session.get(Counterparty, self.ids["murugan"])
        cp.mse_category = "unknown"
        self.session.commit()
        items = self.client.get(f"{self.base}/statutory/alerts", headers=self.h).json()["items"]
        kinds = {a["kind"] for a in items}
        self.assertIn("msme_unverified", kinds)

    def test_gst_blocked_itc(self) -> None:
        kaveri = Counterparty(id=new_id("cp"), org_id=self.org.id, name="Kaveri Polymers", tag="kaveri",
                              kind="supplier", mse_category="non_mse", activity="manufacturer")
        self.session.add(kaveri)
        self.session.flush()
        self.session.add(Invoice(
            id=new_id("inv"), org_id=self.org.id, number="KP-77", direction="AP", counterparty_id=kaveri.id,
            issue_date=date(2027, 1, 20), due_date=date(2027, 2, 20), subtotal=Decimal("2500000.00"),
            tax=Decimal("450000.00"), total=Decimal("2950000.00"), paid_amount=Decimal("2950000.00"),
            gstr2b_status="missing", itc_claimed=Decimal("450000.00"),
        ))
        self.session.commit()
        items = self.client.get(f"{self.base}/statutory/alerts", headers=self.h).json()["items"]
        gst = next(a for a in items if a["kind"] == "gst_itc_blocked")
        self.assertEqual(gst["blocked_itc"], "450000.00")
        self.assertEqual(gst["buffer_days_impact"], "7.5")
        self.assertEqual(gst["payment_date"], "2027-02-20")

    def test_no_opening_balance_fails_closed(self) -> None:
        fx = make_org(self.session, name="Empty Co")
        r = self.client.get(f"/api/v1/orgs/{fx.org.id}/cash/forecast", headers=auth_headers(fx.token))
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["error"]["code"], "opening_balance_missing")

    def test_profile_cash_fallback(self) -> None:
        fx = make_org(self.session, name="Onboarding Co", profile={"cash": "500000"})
        body = self.client.get(f"/api/v1/orgs/{fx.org.id}/cash/forecast?mode=books",
                               headers=auth_headers(fx.token)).json()
        self.assertEqual(body["opening"], "500000.00")

    def test_cross_org_is_404(self) -> None:
        other = make_org(self.session, name="Other Co")
        r = self.client.get(f"{self.base}/cash/forecast", headers=auth_headers(other.token))
        self.assertEqual(r.status_code, 404)

    def test_viewer_cannot_use_hire_calculator(self) -> None:
        _u, _m, token = make_member(self.session, self.org, role="viewer")
        self.session.commit()
        r = self.client.post(f"{self.base}/calculators/hire", json={"annual_ctc": "600000"},
                             headers=auth_headers(token))
        self.assertEqual(r.status_code, 403)
        r = self.client.get(f"{self.base}/cash/forecast", headers=auth_headers(token))
        self.assertEqual(r.status_code, 200)


class CalculatorTest(unittest.TestCase):
    def setUp(self) -> None:
        self.app, self.client, self.sf, self.memory = make_test_app()
        self.session = self.sf()
        fx = make_org(self.session)
        self.org, self.h = fx.org, auth_headers(fx.token)
        seed_q4(self.session, self.org)
        self.base = f"/api/v1/orgs/{self.org.id}/calculators"

    def tearDown(self) -> None:
        self.session.close()

    def test_arbitrage_q2(self) -> None:
        r = self.client.post(f"{self.base}/arbitrage", headers=self.h, json={
            "amount": "1500000", "discount": "0.02", "discount_days": 10, "net_days": 30,
            "credit_headroom": "5000000",
        })
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["implied_apr_pct"], "37.24")
        self.assertEqual(body["saving"], "30000.00")
        self.assertEqual(body["net_payable"], "1470000.00")
        with self.sf() as s:
            self.assertEqual(s.query(AuditLog).filter_by(action="calc.arbitrage").count(), 1)

    def test_arbitrage_rejects_float(self) -> None:
        r = self.client.post(f"{self.base}/arbitrage", headers=self.h,
                             json={"amount": 1500000.5, "discount": "0.02"})
        self.assertEqual(r.status_code, 422)

    def test_msme_exposure_q4(self) -> None:
        r = self.client.post(f"{self.base}/msme-exposure", headers=self.h, json={
            "amount": "2200000", "acceptance_date": "2027-02-10", "written_agreement_days": 45,
            "mse_category": "small", "activity": "manufacturer", "payment_date": "2027-04-24",
            "supplier_name": "Sri Murugan Steels",
        })
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["statutory_due_date"], "2027-03-27")
        self.assertEqual(body["tax_hit"], "553696.00")
        self.assertTrue(body["year_end_exposure"])
        self.assertEqual(body["overdue_days"], 28)

    def test_msme_exposure_unknown_regime_shows_range(self) -> None:
        r = self.client.post(f"{self.base}/msme-exposure", headers=self.h, json={
            "amount": "2200000", "acceptance_date": "2027-02-10", "mse_category": "small",
            "activity": "manufacturer", "payment_date": "2027-04-24", "tax_regime": "unknown",
        })
        body = r.json()
        self.assertEqual(body["statutory_due_date"], "2027-02-25")
        self.assertEqual(body["tax_hit_range"], ["553696.00", "686400.00"])

    def test_hire(self) -> None:
        r = self.client.post(f"{self.base}/hire", headers=self.h,
                             json={"annual_ctc": "600000", "first_payday": "2027-03-01"})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["basic_da"], "300000.00")
        self.assertEqual(body["employer_pf"], "36000.00")
        self.assertIsNotNone(body["curve"])
        self.assertLess(Decimal(body["curve"]["after"]["closing"]), Decimal(body["curve"]["before"]["closing"]))


class CashServiceTest(unittest.TestCase):
    def test_projection_input_from_db(self) -> None:
        _app, _client, sf, _mem = make_test_app()
        with sf() as s:
            fx = make_org(s)
            ids = seed_q4(s, fx.org)
            inp = cash_svc.build_projection_input(s, fx.org)
            self.assertEqual(inp.opening, Decimal("1620000.00"))
            self.assertEqual(inp.floor, Decimal("900000.00"))
            self.assertEqual(len(inp.events), 2)
            self.assertEqual(inp.profiles[ids["metro"]].median_delay_days, 33)
            ar = next(e for e in inp.events if e.amount > 0)
            self.assertEqual(ar.documents, frozenset({"po"}))
            ap = next(e for e in inp.events if e.amount < 0)
            self.assertTrue(ap.protected)


if __name__ == "__main__":
    unittest.main()
