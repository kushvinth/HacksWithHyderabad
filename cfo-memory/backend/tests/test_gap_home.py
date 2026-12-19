"""Gap fixes: home decision fields, feed alias mapping, statutory overdue flag."""

import unittest
from datetime import date
from types import SimpleNamespace

from app.services.agents import agent_aliases
from app.services.home import _decision_amount, _recommended_lowest
from app.services.statutory import _is_overdue


class GapHomeTest(unittest.TestCase):
    def test_decision_amount_and_recommended_lowest(self):
        d = SimpleNamespace(inputs={"order_value": "3500000"}, evaluation={
            "recommended_option_id": "o2",
            "options": [{"option_id": "o1", "memory": {"lowest": "-10.00"}},
                        {"option_id": "o2", "memory": {"lowest": "125000.00"}}]})
        self.assertEqual(_decision_amount(d), "3500000.00")
        self.assertEqual(_recommended_lowest(d), "125000.00")
        empty = SimpleNamespace(inputs={}, evaluation=None)
        self.assertIsNone(_decision_amount(empty))
        self.assertIsNone(_recommended_lowest(empty))

    def test_brief_and_connectors_feed_into_cash_watch(self):
        aliases = agent_aliases("cash_watch")
        self.assertIn("brief", aliases)
        self.assertIn("connectors", aliases)
        self.assertIn("Cash Watch", aliases)

    def test_overdue_flag(self):
        today = date(2026, 12, 19)
        self.assertTrue(_is_overdue({"payment_date": "2026-11-20"}, today))
        self.assertFalse(_is_overdue({"deadline": "2027-01-05"}, today))
        self.assertTrue(_is_overdue({"due_date": "2026-12-30", "overdue_days": 3}, today))
        self.assertFalse(_is_overdue({}, today))


if __name__ == "__main__":
    unittest.main()
