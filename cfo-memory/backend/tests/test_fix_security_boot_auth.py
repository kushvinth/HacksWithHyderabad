"""Security / boot regressions: legacy playground never does network I/O, emails are matched
case-insensitively for sign-up and invite accept, and onboarding imports the §11.2 bank template."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from typing import Any
from unittest import mock

from helpers import BACKEND_ROOT, auth_headers, make_test_settings

from fastapi.testclient import TestClient

from app.db.session import init_db
from app.main import create_app
from app.memory.fake import FakeMemory


class TemplateFake(FakeMemory):
    """FakeMemory that records §11.2 template imports like the HTTP adapter would receive them."""

    def __init__(self) -> None:
        super().__init__()
        self.imports: list[tuple[str, bool]] = []

    def import_template(self, bank_id: str, manifest: dict[str, Any], dry_run: bool = False) -> dict[str, Any]:
        self.imports.append((bank_id, dry_run))
        assert manifest.get("directives") or manifest, "empty manifest"
        return {"dry_run": True} if dry_run else {"imported": True}


def _app(memory: Any = None, **overrides: Any):
    app = create_app(settings=make_test_settings(**overrides), memory=memory or FakeMemory())
    init_db(app.state.engine)
    return app, TestClient(app)


class LegacyNoNetworkTests(unittest.TestCase):
    def setUp(self) -> None:
        import app.api.legacy as legacy

        self.legacy = legacy
        self._saved = legacy._service
        legacy._service = None
        self.addCleanup(setattr, legacy, "_service", self._saved)

    def test_legacy_routes_never_call_hindsight_even_when_enabled(self) -> None:
        _, client = _app(demo_mode=True)
        env = {"HINDSIGHT_API_ENABLED": "true", "HINDSIGHT_BASE_URL": "http://127.0.0.1:1"}
        with mock.patch.dict(os.environ, env), \
                mock.patch("urllib.request.urlopen", side_effect=AssertionError("network I/O in a request")) as net:
            r = client.get("/api/v1/tenants/msme_demo/forecast")
            self.assertEqual(r.status_code, 200, r.text)
            r = client.get("/api/v1/tenants/msme_demo/compare")
            self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse(net.called)

    def test_app_imports_with_hindsight_api_enabled_and_unreachable(self) -> None:
        env = {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", ""),
               "DATABASE_URL": "sqlite://", "HINDSIGHT_BASE_URL": "http://127.0.0.1:1",
               "HINDSIGHT_API_ENABLED": "true", "HINDSIGHT_ENABLED": "true", "DEMO_MODE": "true"}
        code = ("from fastapi.testclient import TestClient\n"
                "from app.main import app\n"
                "with TestClient(app) as c:\n"
                "    assert c.get('/health').status_code == 200\n"
                "    assert c.get('/api/v1/tenants/msme_demo/forecast').status_code == 200\n"
                "print('booted')\n")
        out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND_ROOT, env=env, capture_output=True,
                             text=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr[-2000:])
        self.assertIn("booted", out.stdout)


class EmailCaseTests(unittest.TestCase):
    def setUp(self) -> None:
        _, self.client = _app(demo_mode=False)

    def _signup(self, email: str, company: str = "Victim Pvt Ltd", headers: dict[str, str] | None = None):
        return self.client.post("/api/v1/orgs", headers=headers or {}, json={
            "name": "Asha", "company": company, "email": email, "cash": "5000000", "monthly_spend": "500000"})

    def test_signup_with_differently_cased_existing_email_is_rejected(self) -> None:
        first = self._signup("Asha@Victim.example")
        self.assertEqual(first.status_code, 201, first.text)
        again = self._signup("asha@victim.EXAMPLE", "Evil Co")
        self.assertEqual(again.status_code, 409, again.text)
        self.assertNotIn("token", again.json())

    def test_invite_accept_matches_existing_user_case_insensitively(self) -> None:
        victim = self._signup("Asha@Victim.example").json()
        attacker = self._signup("mallory@evil.example", "Evil Co").json()
        ah = auth_headers(attacker["token"])
        inv = self.client.post(f"/api/v1/orgs/{attacker['org']['id']}/invites", headers=ah,
                               json={"email": "asha@victim.example", "role": "viewer"}).json()
        r = self.client.post(f"/api/v1/invites/{inv['token']}/accept", json={})
        self.assertEqual(r.status_code, 401, r.text)
        r = self.client.post(f"/api/v1/invites/{inv['token']}/accept", json={},
                             headers=auth_headers(victim["token"]))
        self.assertEqual(r.status_code, 200, r.text)


class BankTemplateTests(unittest.TestCase):
    def test_onboarding_and_demo_seed_import_the_bank_template(self) -> None:
        fake = TemplateFake()
        _, client = _app(memory=fake, demo_mode=True)
        body = client.post("/api/v1/orgs", json={"name": "Asha", "company": "Asha Tools Pvt Ltd",
                                                 "cash": "100000", "monthly_spend": "50000"}).json()
        bank = f"msme:{body['org']['id']}"
        self.assertEqual(fake.imports, [(bank, True), (bank, False)])
        seeded = client.post("/api/v1/demo/seed").json()
        self.assertIn((f"msme:{seeded['org_id']}", False), fake.imports)


if __name__ == "__main__":
    unittest.main()
