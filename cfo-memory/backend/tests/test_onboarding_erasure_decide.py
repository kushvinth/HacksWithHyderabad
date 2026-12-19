"""DPDP erasure approved through the generic actions decide endpoint (registry handler path)."""

from __future__ import annotations

import shutil
import tempfile
import unittest

from helpers import auth_headers, make_test_app
from sqlalchemy import select

from app.db.models import Action, AuditLog, Org


class ErasureViaDecideTests(unittest.TestCase):
    def setUp(self) -> None:
        self.blob_dir = tempfile.mkdtemp(prefix="cfo-blobs-")
        self.app, self.client, self.sf, self.fake = make_test_app(blob_dir=self.blob_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.blob_dir, ignore_errors=True)

    def test_decide_approve_runs_erasure(self) -> None:
        body = self.client.post("/api/v1/orgs", json={"name": "Asha", "company": "Erase Me Ltd",
                                                      "cash": "100000", "monthly_spend": "50000"}).json()
        org_id, h = body["org"]["id"], auth_headers(body["token"])
        action_id = self.client.post(f"/api/v1/orgs/{org_id}/erasure", headers=h).json()["action"]["id"]
        res = self.client.post(f"/api/v1/orgs/{org_id}/actions/{action_id}/decide", headers=h,
                               json={"decision": "approve"})
        self.assertIn(res.status_code, (200, 201, 202), res.text)
        self.assertNotIn(f"msme:{org_id}", self.fake.banks)
        with self.sf() as s:
            self.assertEqual(s.get(Org, org_id).status, "erased")
            self.assertEqual(s.get(Action, action_id).status, "executed")
            self.assertTrue(s.scalar(select(AuditLog).where(AuditLog.org_id == org_id,
                                                            AuditLog.action == "erasure.verified")))


if __name__ == "__main__":
    unittest.main()
