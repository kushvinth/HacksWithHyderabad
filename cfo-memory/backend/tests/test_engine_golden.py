"""Golden tests G1-G9 (spec §21). All values exact."""
from __future__ import annotations

import unittest
from datetime import date, timedelta
from decimal import Decimal

from app.engine import (
    SEC115BAA,
    LEGACY,
    AppliedProfile,
    EngineEvent,
    PaidInvoice,
    ProjectionInput,
    StatutoryPayable,
    buffer_days,
    compare,
    credit_order_options,
    derive_profile,
    detect_drift,
    evaluate_arbitrage,
    evaluate_options,
    project,
    purchase_options,
    runway_months,
    weekly,
)
from app.engine.statutory import blocked_itc_impact, statutory_due_date, tax_hit, tax_hit_range
from app.narrator import templates as T

D = Decimal


def day(as_of: date, n: int) -> date:
    return as_of + timedelta(days=n)


class G1G2BufferTests(unittest.TestCase):
    def test_g1_apex_buffer_days(self) -> None:
        result = buffer_days(D("1620000"), D("1800000"), floor_days=15)
        self.assertEqual(result.daily_fixed, D("60000.00"))
        self.assertEqual(result.buffer_days, D("27.0"))
        self.assertEqual(result.floor, D("900000.00"))
        self.assertEqual(result.sector_median_days, 27)

    def test_g2_encumbered_runway(self) -> None:
        runway = runway_months(D("150000"), D("40000"), D("50000"))
        self.assertEqual(runway.apparent_months, D("3.0"))
        self.assertEqual(runway.true_months, D("2.2"))


class G3Q1Tests(unittest.TestCase):
    as_of = date(2026, 4, 2)

    def _input(self) -> ProjectionInput:
        return ProjectionInput(
            as_of=self.as_of, opening=D("1620000"), floor=D("900000"),
            events=(
                EngineEvent("murugan", "Sri Murugan Steels", D("-2200000"), day(self.as_of, 45),
                            "payable", protected=True, counterparty_id="cp_murugan"),
                EngineEvent("metro", "Metro Auto order", D("3500000"), day(self.as_of, 45),
                            "receivable", counterparty_id="cp_metro"),
            ),
            profiles={"cp_metro": AppliedProfile("cp_metro", median_delay_days=33)},
        )

    def test_g3_memory_mode(self) -> None:
        p = project(self._input(), "memory")
        self.assertEqual(p.lowest, D("-580000.00"))
        self.assertEqual(p.lowest_day, 45)
        self.assertEqual(p.first_breach_day, 45)
        self.assertEqual(p.first_negative_day, 45)
        self.assertEqual(p.days_under_floor, 33)
        self.assertEqual(p.shifted[0].expected_day, 78)
        self.assertEqual(p.shifted[0].expected_date, date(2026, 6, 19))
        self.assertEqual([r.event_id for r in p.protected_at_risk], ["murugan"])

    def test_g3b_books_mode(self) -> None:
        p = project(self._input(), "books")
        self.assertEqual(p.lowest, D("1620000.00"))
        self.assertEqual(p.lowest_day, 0)
        self.assertIsNone(p.first_breach_day)
        self.assertEqual(p.days_under_floor, 0)

    def test_compare_and_weekly(self) -> None:
        c = compare(self._input())
        self.assertEqual(c.lowest_delta, D("-2200000.00"))
        self.assertTrue(c.breach_moved)
        self.assertEqual([s.event_id for s in c.responsible_shifts], ["metro"])
        weeks = weekly(c.memory)
        self.assertEqual(len(weeks), 13)
        self.assertEqual(weeks[0].closing, D("1620000.00"))
        self.assertEqual(weeks[-1].closing, c.memory.closing)


class G4ArbitrageTests(unittest.TestCase):
    def test_g4_two_ten_net_thirty(self) -> None:
        r = evaluate_arbitrage(D("1500000"), D("0.02"), 10, 30, D("0.135"))
        self.assertEqual(r.implied_apr_pct, D("37.24"))
        self.assertEqual(r.saving, D("30000.00"))
        self.assertEqual(r.net_payable, D("1470000.00"))
        self.assertEqual(r.draw_cost, D("10873.97"))
        self.assertEqual(r.net_gain, D("19126.03"))
        self.assertEqual(r.spread_pct, D("23.74"))
        self.assertTrue(r.recommend)

    def test_g4_other_terms(self) -> None:
        self.assertEqual(evaluate_arbitrage(D("100000"), D("0.03"), 10, 45, D("0.135")).implied_apr_pct, D("32.25"))
        self.assertEqual(evaluate_arbitrage(D("100000"), D("0.015"), 7, 30, D("0.135")).implied_apr_pct, D("24.17"))


class G5GstTests(unittest.TestCase):
    def test_g5_blocked_itc_buffer_days(self) -> None:
        r = blocked_itc_impact(D("450000"), date(2026, 10, 15), D("1800000"))
        self.assertEqual(r.buffer_days_impact, D("7.5"))
        self.assertEqual(r.payment_date, date(2026, 11, 20))
        self.assertEqual(r.gst_holdback, "recommended")


class G6Q4Tests(unittest.TestCase):
    as_of = date(2027, 2, 5)

    def test_g6_year_end_exposure(self) -> None:
        self.assertEqual(tax_hit(D("2200000"), SEC115BAA), D("553696.00"))
        self.assertEqual(tax_hit(D("2200000"), LEGACY), D("686400.00"))
        self.assertEqual(tax_hit_range(D("2200000")), (D("553696.00"), D("686400.00")))
        self.assertEqual(SEC115BAA.rate, D("0.25168"))
        self.assertEqual(LEGACY.rate, D("0.312"))
        opts = credit_order_options(
            self._base(), order_id="ord", customer_id="cp_metro", customer_name="Metro Auto",
            amount=D("3500000"), nominal_date=day(self.as_of, 45), stakes_level=3,
        )
        advance = next(o for o in opts if o.kind == "accept_with_advance")
        self.assertEqual(advance.meta["advance_amount"], D("1225000.00"))

    def _base(self) -> ProjectionInput:
        return ProjectionInput(
            as_of=self.as_of, opening=D("1620000"), floor=D("900000"),
            profiles={"cp_metro": AppliedProfile("cp_metro", median_delay_days=33)},
        )

    def test_g6b_scenarios(self) -> None:
        due = statutory_due_date(date(2027, 2, 10), 45)
        self.assertEqual(due, date(2027, 3, 27))
        self.assertEqual((due - self.as_of).days, 50)
        murugan = EngineEvent("murugan", "Sri Murugan Steels payment", D("-2200000"), due, "payable",
                              protected=True, counterparty_id="cp_murugan")
        payable = StatutoryPayable("murugan", "cp_murugan", "Sri Murugan Steels", D("2200000"), due)
        opts = credit_order_options(
            self._base(), order_id="ord", customer_id="cp_metro", customer_name="Metro Auto",
            amount=D("3500000"), nominal_date=day(self.as_of, 45), costs=(murugan,),
            statutory=(payable,), stakes_level=3,
        )
        ev = evaluate_options(self._base(), opts, regime=SEC115BAA, names={"cp_metro": "Metro Auto"})

        as_is = ev.get("ord:accept")
        self.assertEqual(as_is.memory.lowest, D("-580000.00"))
        self.assertEqual(as_is.memory.lowest_day, 50)
        self.assertEqual(as_is.memory.days_under_floor, 28)
        self.assertEqual(len(as_is.statutory), 1)
        self.assertEqual(as_is.statutory[0].tax_hit, D("553696.00"))
        self.assertEqual(as_is.verdict, "unsafe")
        self.assertEqual(
            as_is.reason,
            "Metro Auto pays near Day 78 instead of Day 45, so Sri Murugan Steels payment on Day 50 can't be made.",
        )
        self.assertIn(
            "If Sri Murugan Steels isn't paid by 27 Mar 2027, ₹5,53,696 of tax becomes payable for this year, plus interest.",
            as_is.reasons,
        )
        self.assertEqual(as_is.books.lowest, D("1620000.00"))

        adv = ev.get("ord:advance")
        self.assertEqual(adv.memory.lowest, D("645000.00"))
        self.assertEqual(adv.memory.lowest_day, 50)
        self.assertEqual(adv.memory.days_under_floor, 28)
        self.assertEqual(adv.statutory, ())
        self.assertEqual(adv.verdict, "tight")
        self.assertEqual(adv.reason, "You stay under your ₹9,00,000 floor for 28 days from Day 50.")

        decline = ev.get("ord:decline")
        self.assertEqual(decline.memory.lowest, D("1620000.00"))
        self.assertEqual(decline.verdict, "safe")
        self.assertEqual(decline.reason, "Your floor holds; the lowest is ₹16,20,000 on Day 0.")
        self.assertEqual(ev.recommended_id, "ord:decline")

        self.assertEqual(ev.fault_line.no_statutory_risk_pct, D("16.57"))
        self.assertEqual(ev.fault_line.safe_pct, D("42.29"))


class G7G8ProfileTests(unittest.TestCase):
    def test_g7_drift_not_averaged(self) -> None:
        r = detect_drift([25, 24, 26, 25, 25, 26, 68, 70, 72])
        self.assertEqual(r.kind, "drift")
        self.assertTrue(r.flagged)
        self.assertEqual(r.old_median, 25)
        self.assertEqual(r.new_median, 70)

    def test_g7_improvement(self) -> None:
        self.assertEqual(detect_drift([70, 72, 68, 70, 42, 43, 44]).kind, "improved")

    def test_g8_conditional_profile(self) -> None:
        profile = derive_profile("cp_apex", vardhan_history())
        self.assertIsNotNone(profile)
        self.assertEqual(profile.condition_document, "grn_signed")
        self.assertEqual(profile.delay_without_document, 20)
        self.assertEqual(profile.delay_with_document, 0)
        self.assertEqual((profile.confidence_matching, profile.confidence_total), (8, 8))

    def test_fewer_than_two_payments(self) -> None:
        self.assertIsNone(derive_profile("cp", vardhan_history()[:1]))


def vardhan_history() -> list[PaidInvoice]:
    start = date(2025, 1, 1)
    rows = [(18, False), (0, True), (22, False), (0, True), (0, True), (20, False), (0, True), (0, True)]
    out = []
    for i, (delay, grn) in enumerate(rows):
        due = start + timedelta(days=30 * i)
        out.append(PaidInvoice(f"inv{i}", due, due + timedelta(days=delay),
                               frozenset({"grn_signed"}) if grn else frozenset()))
    return out


class G9VardhanTests(unittest.TestCase):
    as_of = date(2026, 1, 1)

    def _input(self) -> ProjectionInput:
        a = self.as_of
        profile = derive_profile("cp_apex", vardhan_history()).to_applied()
        return ProjectionInput(
            as_of=a, opening=D("650000"), floor=D("150000"),
            events=(
                EngineEvent("metro_mart", "Metro Mart", D("250000"), day(a, 5), "receivable", counterparty_id="cp_mm"),
                EngineEvent("apex", "Apex Retail", D("400000"), day(a, 10), "receivable", counterparty_id="cp_apex"),
                EngineEvent("payroll", "Payroll", D("-300000"), day(a, 15), "payroll", protected=True),
                EngineEvent("gpu", "Cloud GPU", D("-200000"), day(a, 20), "opex"),
                EngineEvent("gst", "GST", D("-100000"), day(a, 25), "tax", protected=True),
            ),
            profiles={"cp_apex": profile},
        )

    def test_g9_no_decision(self) -> None:
        books = project(self._input(), "books")
        memory = project(self._input(), "memory")
        self.assertEqual((books.lowest, books.lowest_day), (D("650000.00"), 0))
        self.assertEqual((memory.lowest, memory.lowest_day), (D("300000.00"), 25))
        self.assertEqual(memory.shifted[0].expected_day, 30)

    def test_g9_options(self) -> None:
        inp = self._input()
        opts = purchase_options(inp, purchase_id="stock", label="Stock order", amount=D("400000"),
                                order_date=day(self.as_of, 8))
        ev = evaluate_options(inp, opts)
        buy = ev.get("stock:buy_now")
        self.assertEqual((buy.memory.lowest, buy.memory.lowest_day), (D("-100000.00"), 25))
        self.assertEqual(buy.memory.first_breach_day, 20)
        self.assertEqual(buy.memory.days_under_floor, 10)
        self.assertEqual([r.event_id for r in buy.memory.protected_at_risk], ["gst"])
        self.assertEqual(buy.verdict, "unsafe")
        self.assertEqual(buy.books.lowest, D("300000.00"))

        split = ev.get("stock:split")
        self.assertEqual((split.memory.lowest, split.memory.lowest_day), (D("100000.00"), 25))
        self.assertEqual(split.memory.first_breach_day, 25)
        self.assertEqual(split.memory.days_under_floor, 5)
        self.assertEqual(split.verdict, "tight")

        wait = ev.get("stock:wait")
        self.assertEqual((wait.memory.lowest, wait.memory.lowest_day), (D("300000.00"), 25))
        self.assertEqual(wait.verdict, "safe")
        self.assertEqual(ev.recommended_id, "stock:wait")


class StatutoryMiscTests(unittest.TestCase):
    def test_msme_helpers(self) -> None:
        from app.engine.statutory import applicability, form1_penalty, msme_interest

        self.assertEqual(statutory_due_date(date(2027, 2, 10)), date(2027, 2, 25))
        self.assertEqual(statutory_due_date(date(2027, 2, 10), 60), date(2027, 3, 27))
        self.assertEqual(applicability("small", "manufacturer"), "applies")
        self.assertEqual(applicability("medium", "manufacturer"), "excluded")
        self.assertEqual(applicability("small", "trader"), "excluded")
        self.assertEqual(applicability(None, "manufacturer"), "unverified")
        self.assertEqual(form1_penalty(10), D("30000.00"))
        self.assertEqual(form1_penalty(500), D("300000.00"))
        self.assertEqual(msme_interest(D("2200000"), 30), D("30250.00"))
        self.assertEqual(msme_interest(D("2200000"), 0), D("0"))

    def test_weekly_brief_text(self) -> None:
        nums = T.WeeklyBriefNumbers(D("1620000"), D("27.0"), D("-580000"), 50, D("0"), D("0"),
                                    D("2200000"), D("0"), D("1000000"))
        text = T.weekly_brief_text(nums, anomaly="Metro Auto moved from 25 to 70 days")
        self.assertIn("Cash today: ₹16,20,000", text)
        self.assertIn("91-day lowest: -₹5,80,000 on Day 50", text)
        self.assertEqual(len(T.weekly_brief_lines(nums)), 8)


class NarratorTests(unittest.TestCase):
    def test_indian_formatting(self) -> None:
        self.assertEqual(T.format_inr(D("553696.00")), "₹5,53,696")
        self.assertEqual(T.format_inr(D("10873.97")), "₹10,873.97")
        self.assertEqual(T.format_inr(D("-580000")), "-₹5,80,000")
        self.assertEqual(T.format_inr(D("12345678.5"), paise="always"), "₹1,23,45,678.50")
        self.assertEqual(T.format_inr_compact(D("553696")), "₹5.5L")
        self.assertEqual(T.format_inr_compact(D("3500000")), "₹35L")
        self.assertEqual(T.format_inr_compact(D("12000000")), "₹1.2Cr")

    def test_call_scripts(self) -> None:
        en = T.call_script("en", "Metro Auto", "INV-1", D("3500000"), date(2027, 3, 22), "Apex")
        hi = T.call_script("hi", "Metro Auto", "INV-1", D("3500000"), date(2027, 3, 22), "Apex")
        self.assertIn("₹35,00,000", en)
        self.assertIn("₹35,00,000", hi)
        self.assertIn("Namaste", hi)
        with self.assertRaises(ValueError):
            T.call_script("fr", "x", "y", D("1"), date(2027, 1, 1), "z")


if __name__ == "__main__":
    unittest.main()
