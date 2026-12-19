"""Decision gaps: awaiting_approval status, reject fallback, org-scoped commit lookup, decision_lab feed."""

from __future__ import annotations

import unittest

from sqlalchemy import select

from app.db.models import Action, Decision, FeedItem, Org
from app.services import decisions as dec
from test_decisions_loop import DecisionQ4Tests


class DecisionGapTests(DecisionQ4Tests):
    def test_awaiting_approval_then_reject_falls_back(self) -> None:
        did, _ = self._evaluate()
        r = self.client.post(f"/api/v1/orgs/{self.org_id}/decisions/{did}/commit",
                             json={"option_id": "advance_35"}, headers=self.h)
        self.assertEqual(r.status_code, 201, r.text)
        action_id = r.json()["action_id"]
        with self.sf() as s:
            org = s.get(Org, self.org_id)
            self.assertEqual(s.get(Decision, did).status, "awaiting_approval")
            titles = [f.title for f in s.scalars(select(FeedItem).where(
                FeedItem.org_id == self.org_id, FeedItem.agent == "decision_lab"))]
            self.assertTrue(any(t.startswith("Evaluated") for t in titles), titles)
            self.assertTrue(any(t.startswith("Commit requested") for t in titles), titles)
            action = s.get(Action, action_id)
            action.status = "rejected"
            s.flush()
            dec.on_action_rejected(s, org, action)
            self.assertEqual(s.get(Decision, did).status, "evaluating")

    # parent tests are run by test_decisions_loop; skip re-running them here
    test_q4_evaluation_golden = None  # type: ignore[assignment]
    test_commit_approve_freezes_and_schedules = None  # type: ignore[assignment]
    test_criteria_first_missing_info = None  # type: ignore[assignment]
    test_float_money_rejected = None  # type: ignore[assignment]
    test_viewer_cannot_see_decisions = None  # type: ignore[assignment]


if __name__ == "__main__":
    unittest.main()
