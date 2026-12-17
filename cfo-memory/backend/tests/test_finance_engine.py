from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal

from app.finance.engine import (
    InvoiceRecord,
    LedgerTx,
    RecurringItem,
    build_13_week_forecast,
    compute_cash_position,
    compute_receivables_aging,
    simulate_discount_vs_stretch,
    split_dispute_and_late_ar,
    validate_invoice_totals,
)


class FinanceEngineTests(unittest.TestCase):
    def test_cash_position_uses_exact_decimal(self) -> None:
        today = date(2026, 12, 17)
        txs = [
            LedgerTx("t1", "biz1", date(2026, 12, 10), Decimal("100.10")),
            LedgerTx("t2", "biz1", date(2026, 12, 17), Decimal("-0.20")),
            LedgerTx("t3", "biz1", date(2026, 12, 18), Decimal("500.00")),  # future
        ]
        bal = compute_cash_position(Decimal("1000.00"), txs, today, "INR")
        self.assertEqual(bal, Decimal("1099.90"))

    def test_rejects_mixed_currencies(self) -> None:
        with self.assertRaises(ValueError):
            compute_cash_position(
                Decimal("100.00"),
                [LedgerTx("t1", "biz1", date(2026, 12, 10), Decimal("10.00"), currency="USD")],
                date(2026, 12, 17),
                "INR",
            )

    def test_invoice_validation_catches_bad_total(self) -> None:
        bad = InvoiceRecord(
            invoice_id="INV-1",
            tenant_id="biz1",
            direction="AR",
            counterparty="Acme",
            issue_date=date(2026, 12, 1),
            due_date=date(2026, 12, 15),
            subtotal=Decimal("100.00"),
            tax=Decimal("18.00"),
            total=Decimal("120.00"),
        )
        errs = validate_invoice_totals(bad)
        self.assertEqual(len(errs), 1)

    def test_ar_aging_buckets(self) -> None:
        as_of = date(2026, 12, 17)
        invs = [
            InvoiceRecord("I1", "biz1", "AR", "A", date(2026, 12, 1), date(2026, 12, 20), Decimal("100.00"), Decimal("0.00"), Decimal("100.00")),
            InvoiceRecord("I2", "biz1", "AR", "B", date(2026, 11, 1), date(2026, 12, 1), Decimal("200.00"), Decimal("0.00"), Decimal("200.00")),
            InvoiceRecord("I3", "biz1", "AR", "C", date(2026, 9, 1), date(2026, 10, 1), Decimal("300.00"), Decimal("0.00"), Decimal("300.00")),
        ]
        aging = compute_receivables_aging(invs, as_of)
        self.assertEqual(aging["current"], Decimal("100.00"))
        self.assertEqual(aging["1_30_days"], Decimal("200.00"))
        self.assertEqual(aging["61_plus_days"], Decimal("300.00"))
        self.assertEqual(aging["total"], Decimal("600.00"))

    def test_13_week_forecast_identifies_shortfall_and_scenarios(self) -> None:
        as_of = date(2026, 12, 17)
        invoices = [
            InvoiceRecord("AR-1", "biz1", "AR", "Buyer", date(2026, 12, 1), date(2026, 12, 24), Decimal("50000.00"), Decimal("0.00"), Decimal("50000.00")),
            InvoiceRecord("AP-1", "biz1", "AP", "Vendor", date(2026, 12, 5), date(2026, 12, 28), Decimal("120000.00"), Decimal("0.00"), Decimal("120000.00"), discretionary=True),
        ]
        recurring = [
            RecurringItem("REC-1", "biz1", "Payroll", "OUT", Decimal("60000.00"), 30, date(2026, 12, 25)),
        ]
        forecasts = build_13_week_forecast(
            as_of_date=as_of,
            opening_cash=Decimal("140000.00"),
            invoices=invoices,
            recurring_items=recurring,
            min_cash_reserve=Decimal("50000.00"),
        )
        self.assertEqual(len(forecasts["base"].weeks), 13)
        self.assertEqual(forecasts["base"].first_shortfall_week, 2)
        self.assertLess(forecasts["downside"].lowest_closing_cash, forecasts["upside"].lowest_closing_cash)

    def test_behavioral_delay_and_dispute_queue(self) -> None:
        as_of = date(2026, 12, 17)
        invs = [
            InvoiceRecord(
                "AR-DELAYED", "biz1", "AR", "Late Buyer",
                date(2026, 11, 20), date(2026, 12, 18),
                Decimal("50000.00"), Decimal("0.00"), Decimal("50000.00"),
                behavioral_delay_days=21,
            ),
            InvoiceRecord(
                "AR-DISPUTED", "biz1", "AR", "Blocked Buyer",
                date(2026, 11, 1), date(2026, 12, 5),
                Decimal("80000.00"), Decimal("0.00"), Decimal("80000.00"),
                disputed=True, dispute_reason="Missing PO",
            ),
        ]
        queues = split_dispute_and_late_ar(invs, as_of)
        self.assertEqual([i.invoice_id for i in queues["disputed"]], ["AR-DISPUTED"])
        self.assertEqual(queues["overdue_collectible"], [])

        fc = build_13_week_forecast(as_of, Decimal("10000.00"), invs, [])
        # Disputed excluded; delayed AR-DELAYED lands in week 4 (Dec 18 + 21d = Jan 8)
        self.assertEqual(fc["base"].weeks[0].inflows, Decimal("0.00"))
        self.assertEqual(fc["base"].weeks[3].inflows, Decimal("50000.00"))

    def test_discount_vs_stretch_simulator(self) -> None:
        sim = simulate_discount_vs_stretch(
            ar_target_amount=Decimal("100000.00"),
            early_discount_pct=Decimal("1.5"),
            ap_stretch_amount=Decimal("60000.00"),
            baseline_lowest_cash=Decimal("-40000.00"),
        )
        self.assertEqual(sim["discount_cost"], Decimal("1500.00"))
        self.assertEqual(sim["with_discount_lowest_cash"], Decimal("58500.00"))
        self.assertEqual(sim["with_stretch_lowest_cash"], Decimal("20000.00"))


if __name__ == "__main__":
    unittest.main()
