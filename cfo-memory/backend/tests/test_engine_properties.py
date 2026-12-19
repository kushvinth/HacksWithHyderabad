"""Engine property tests (spec §21 properties, §20 money invariant)."""
from __future__ import annotations

import random
import unittest
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

from app.engine import (
    AppliedProfile,
    EngineEvent,
    OptionSpec,
    ProjectionInput,
    apply_option,
    counted_total,
    evaluate_option,
    money_str,
    project,
    q2,
    to_decimal,
    weekly,
)

AS_OF = date(2027, 2, 5)
CPS = ("cp_a", "cp_b", "cp_c", None)


def random_input(seed: int, with_profiles: bool = True) -> ProjectionInput:
    rng = random.Random(seed)
    events = []
    for i in range(rng.randint(5, 25)):
        amount = Decimal(rng.randint(-500000, 500000)) + Decimal(rng.randint(0, 99)) / 100
        events.append(EngineEvent(
            f"e{i}", f"event {i}", amount, AS_OF + timedelta(days=rng.randint(-20, 110)),
            protected=rng.random() < 0.3, counterparty_id=rng.choice(CPS),
            documents=frozenset({"grn_signed"}) if rng.random() < 0.3 else frozenset(),
        ))
    profiles = {}
    if with_profiles:
        profiles = {
            "cp_a": AppliedProfile("cp_a", median_delay_days=rng.randint(0, 40), p75_delay_days=50),
            "cp_b": AppliedProfile("cp_b", median_delay_days=10, condition_document="grn_signed",
                                   delay_with_document=0, delay_without_document=rng.randint(5, 30)),
        }
    return ProjectionInput(as_of=AS_OF, opening=Decimal("1620000"), floor=Decimal("900000"),
                           events=tuple(events), profiles=profiles)


class EnginePropertyTests(unittest.TestCase):
    seeds = range(40)

    def test_counted_sum_equals_closing_minus_opening(self) -> None:
        for seed in self.seeds:
            inp = random_input(seed)
            for mode in ("books", "memory"):
                p = project(inp, mode)
                self.assertEqual(counted_total(p), q2(p.closing - inp.opening), (seed, mode))
                self.assertEqual(len(p.series), inp.horizon_days + 1)
                total_events = len(p.counted) + len(p.held) + len(p.overdue_unscheduled) + len(p.beyond_horizon)
                self.assertEqual(total_events, len(inp.events))

    def test_books_mode_ignores_profiles_and_promises(self) -> None:
        for seed in self.seeds:
            with_p = random_input(seed)
            with_p = replace(with_p, promises={"e0": AS_OF + timedelta(days=3)})
            without = random_input(seed, with_profiles=False)
            self.assertEqual(project(with_p, "books").series, project(without, "books").series)
            self.assertEqual(project(with_p, "books").shifted, ())

    def test_held_events_never_change_series(self) -> None:
        for seed in self.seeds:
            inp = random_input(seed)
            held = tuple(
                EngineEvent(f"h{i}", "held", Decimal(-999999 + i), AS_OF + timedelta(days=i), on_hold=True,
                            counterparty_id="cp_a")
                for i in range(5)
            )
            with_held = replace(inp, events=inp.events + held)
            for mode in ("books", "memory"):
                a, b = project(inp, mode), project(with_held, mode)
                self.assertEqual(a.series, b.series)
                self.assertEqual(len(b.held), 5)

    def test_scenario_equals_full_rerun(self) -> None:
        for seed in self.seeds:
            inp = random_input(seed)
            spec = OptionSpec(
                "opt", "custom", add=(
                    EngineEvent("x1", "add out", Decimal("-750000"), AS_OF + timedelta(days=12), protected=True),
                    EngineEvent("x2", "add in", Decimal("300000"), AS_OF + timedelta(days=40), counterparty_id="cp_a"),
                ),
                remove=("e0", "e1"),
            )
            result = evaluate_option(inp, spec)
            manual = ProjectionInput(
                as_of=inp.as_of, opening=inp.opening, floor=inp.floor, profiles=inp.profiles,
                events=tuple(e for e in inp.events if e.event_id not in {"e0", "e1"}) + spec.add,
            )
            self.assertEqual(result.memory.series, project(manual, "memory").series)
            self.assertEqual(result.books.series, project(manual, "books").series)
            self.assertEqual(apply_option(inp, spec).events, manual.events)

    def test_weekly_rollup_consistent(self) -> None:
        for seed in self.seeds:
            p = project(random_input(seed), "memory")
            weeks = weekly(p)
            self.assertEqual(len(weeks), 13)
            self.assertEqual(weeks[-1].closing, p.closing)
            net = sum((w.inflow - w.outflow for w in weeks), Decimal(0))
            self.assertEqual(q2(net), q2(p.closing - p.opening))

    def test_floats_rejected(self) -> None:
        with self.assertRaises(TypeError):
            to_decimal(1.5)
        with self.assertRaises(TypeError):
            q2(0.1)
        with self.assertRaises(TypeError):
            EngineEvent("e", "e", 100.0, AS_OF)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            ProjectionInput(as_of=AS_OF, opening=1620000.0, floor=Decimal("1"))  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            to_decimal(True)

    def test_money_quantisation(self) -> None:
        self.assertEqual(q2("10873.975"), Decimal("10873.98"))
        self.assertEqual(q2("-0.004"), Decimal("0.00"))
        self.assertEqual(money_str(Decimal("553696")), "553696.00")
        self.assertEqual(money_str("-0.001"), "0.00")

    def test_promise_overrides_profile_in_memory_mode(self) -> None:
        inp = ProjectionInput(
            as_of=AS_OF, opening=Decimal("0"), floor=Decimal("0"),
            events=(EngineEvent("inv1", "Metro", Decimal("100"), AS_OF + timedelta(days=10), counterparty_id="cp_a"),),
            profiles={"cp_a": AppliedProfile("cp_a", median_delay_days=30)},
            promises={"inv1": AS_OF + timedelta(days=20)},
        )
        p = project(inp, "memory")
        self.assertEqual(p.shifted[0].expected_day, 20)
        self.assertEqual(p.shifted[0].reason, "promise")

    def test_overdue_handling(self) -> None:
        events = (
            EngineEvent("ar_old", "Old AR", Decimal("100"), AS_OF - timedelta(days=10), counterparty_id="cp_a"),
            EngineEvent("ar_nop", "AR no profile", Decimal("50"), AS_OF - timedelta(days=3)),
            EngineEvent("ap_old", "Old AP", Decimal("-40"), AS_OF - timedelta(days=5)),
        )
        inp = ProjectionInput(as_of=AS_OF, opening=Decimal("0"), floor=Decimal("0"), events=events,
                              profiles={"cp_a": AppliedProfile("cp_a", median_delay_days=25)})
        books = project(inp, "books")
        self.assertEqual({r.event_id for r in books.overdue_unscheduled}, {"ar_old", "ar_nop"})
        self.assertEqual(books.series[0].closing, Decimal("-40.00"))
        memory = project(inp, "memory")
        self.assertEqual({r.event_id for r in memory.overdue_unscheduled}, {"ar_nop"})
        shift = memory.shifted[0]
        self.assertEqual(shift.expected_day, 15)  # 25 delay - 10 already overdue


if __name__ == "__main__":
    unittest.main()
