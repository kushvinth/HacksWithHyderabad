"""Enterprise hardening: request ids, security headers, rate limiting, sessions, /metrics."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from helpers import make_org, make_test_app, make_test_settings

from app.db.models import AuthSession
from app.main import create_app


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class EnterpriseSecurityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app, self.client, self.factory, _ = make_test_app()
        with self.factory() as s:
            fx = make_org(s)
            s.commit()
            self.org_id, self.token = fx.org.id, fx.token

    def test_request_id_generated_and_echoed(self) -> None:
        r = self.client.get("/health")
        self.assertTrue(r.headers.get("x-request-id"))
        r2 = self.client.get("/health", headers={"X-Request-ID": "abc-123"})
        self.assertEqual(r2.headers["x-request-id"], "abc-123")
        r3 = self.client.get("/health", headers={"X-Request-ID": "bad id\twith junk"})
        self.assertNotEqual(r3.headers["x-request-id"], "bad id\twith junk")

    def test_security_headers(self) -> None:
        r = self.client.get("/health")
        self.assertEqual(r.headers["x-content-type-options"], "nosniff")
        self.assertEqual(r.headers["x-frame-options"], "DENY")
        self.assertIn("referrer-policy", r.headers)
        csp = r.headers["content-security-policy"]
        self.assertIn("fonts.googleapis.com", csp)
        self.assertIn("fonts.gstatic.com", csp)
        self.assertNotIn("strict-transport-security", r.headers)  # dev

    def test_hsts_in_prod_and_demo_mode_refused(self) -> None:
        with self.assertRaises(RuntimeError):
            create_app(settings=make_test_settings(environment="prod", demo_mode=True))
        app = create_app(settings=make_test_settings(environment="prod", demo_mode=False))
        from fastapi.testclient import TestClient

        r = TestClient(app).get("/metrics")
        self.assertIn("strict-transport-security", r.headers)

    def test_rate_limit_returns_429_with_error_body(self) -> None:
        _, client, _, _ = make_test_app(rate_limit_per_minute=3)
        codes = [client.get("/api/v1/auth/me").status_code for _ in range(5)]
        self.assertEqual(codes[:3], [401, 401, 401])
        r = client.get("/api/v1/auth/me")
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.json()["error"]["code"], "rate_limited")
        self.assertIn("retry-after", r.headers)
        self.assertEqual(client.get("/health").status_code, 200)  # exempt

    def test_me_and_logout_revokes_token(self) -> None:
        r = self.client.get("/api/v1/auth/me", headers=_auth(self.token))
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertIn("user", body)
        self.assertEqual(body["memberships"][0]["org_id"], self.org_id)
        self.assertIsNotNone(body["session"]["expires_at"])
        r = self.client.post("/api/v1/auth/logout", headers=_auth(self.token))
        self.assertEqual(r.status_code, 200)
        r = self.client.get("/api/v1/auth/me", headers=_auth(self.token))
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["error"]["code"], "unauthorized")

    def test_session_ttl_expiry(self) -> None:
        with self.factory() as s:
            auth = s.query(AuthSession).filter_by(token=self.token).one()
            auth.created_at = datetime.now(timezone.utc) - timedelta(hours=13)
            s.commit()
        r = self.client.get("/api/v1/auth/me", headers=_auth(self.token))
        self.assertEqual(r.status_code, 401)
        _, client, factory, _ = make_test_app(session_ttl_hours=0)  # 0 disables TTL fallback
        with factory() as s:
            fx = make_org(s)
            row = s.query(AuthSession).filter_by(token=fx.token).one()
            row.created_at = datetime.now(timezone.utc) - timedelta(days=30)
            s.commit()
            tok = fx.token
        self.assertEqual(client.get("/api/v1/auth/me", headers=_auth(tok)).status_code, 200)

    def test_metrics_prometheus_text(self) -> None:
        self.client.get(f"/api/v1/orgs/{self.org_id}/home", headers=_auth(self.token))
        self.client.get("/health")
        r = self.client.get("/metrics")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.headers["content-type"].startswith("text/plain"))
        text = r.text
        self.assertIn("# TYPE http_requests_total counter", text)
        self.assertIn('route="/health",status="200"', text)
        self.assertIn('route="/api/v1/orgs/{org_id}/home"', text)
        self.assertNotIn(self.org_id, text)  # route templates, not raw paths
        self.assertIn('http_request_duration_seconds_bucket{method="GET",route="/health",le="+Inf"}', text)
        self.assertIn("# TYPE outbox_pending gauge", text)


if __name__ == "__main__":
    unittest.main()
