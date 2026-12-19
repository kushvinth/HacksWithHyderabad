from __future__ import annotations

import sys
import tempfile
import textwrap
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from helpers import auth_headers, make_member, make_org, make_test_app

from app.api.deps import get_org_member, require_role, require_tag
from app.api.errors import AppError, register_error_handlers
from app.api.schemas.common import to_money_str
from app.db.models import AuditLog, Decision, MemoryOutbox, make_decision_id, new_id
from app.main import include_discovered_routers
from app.services.common import (
    add_feed,
    audit,
    business_day,
    date_for_day,
    enqueue_memory,
    load_config,
    memory_status,
    notify,
)


def _probe_app():
    """Test app plus a few probe routes exercising the deps."""
    app, client, factory, fake = make_test_app()
    from fastapi import APIRouter

    probe = APIRouter()

    @probe.get("/orgs/{org_id}/probe/member")
    def member_probe(ctx=Depends(get_org_member)):
        return {"org": ctx[0].id, "role": ctx[1].role}

    @probe.get("/orgs/{org_id}/probe/payroll")
    def payroll_probe(ctx=Depends(require_tag("Payroll"))):
        return {"ok": True}

    @probe.get("/orgs/{org_id}/probe/cash")
    def cash_probe(ctx=Depends(require_tag("Cash"))):
        return {"ok": True}

    @probe.get("/orgs/{org_id}/probe/founder-only")
    def founder_probe(ctx=Depends(require_role("founder", "admin"))):
        return {"ok": True}

    @probe.get("/probe/boom")
    def boom():
        raise AppError("bad_thing", "It broke", status=409, details={"x": 1})

    app.include_router(probe, prefix="/api/v1")
    return app, client, factory, fake


class AuthAndAccessTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app, self.client, self.factory, self.fake = _probe_app()
        with self.factory() as s:
            self.apex = make_org(s)
            other = make_org(s, name="Other Org")
            self.other_org_id = other.org.id
            _, _, self.viewer_token = make_member(s, self.apex.org, role="viewer")
            _, _, self.ca_token = make_member(s, self.apex.org, role="ca")
            s.commit()

    def test_missing_token_is_401(self) -> None:
        r = self.client.get(f"/api/v1/orgs/{self.apex.org.id}/probe/member")
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["error"]["code"], "unauthorized")

    def test_bad_token_is_401(self) -> None:
        r = self.client.get(f"/api/v1/orgs/{self.apex.org.id}/probe/member", headers=auth_headers("nope"))
        self.assertEqual(r.status_code, 401)

    def test_member_resolves(self) -> None:
        r = self.client.get(f"/api/v1/orgs/{self.apex.org.id}/probe/member", headers=auth_headers(self.apex.token))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"org": self.apex.org.id, "role": "founder"})

    def test_non_member_org_is_404(self) -> None:
        r = self.client.get(f"/api/v1/orgs/{self.other_org_id}/probe/member", headers=auth_headers(self.apex.token))
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json()["error"]["code"], "not_found")
        r = self.client.get("/api/v1/orgs/org_missing/probe/member", headers=auth_headers(self.apex.token))
        self.assertEqual(r.status_code, 404)

    def test_require_tag_403(self) -> None:
        url = f"/api/v1/orgs/{self.apex.org.id}/probe/payroll"
        self.assertEqual(self.client.get(url, headers=auth_headers(self.apex.token)).status_code, 200)
        r = self.client.get(url, headers=auth_headers(self.viewer_token))
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"]["code"], "forbidden")
        self.assertEqual(self.client.get(url, headers=auth_headers(self.ca_token)).status_code, 403)
        cash = f"/api/v1/orgs/{self.apex.org.id}/probe/cash"
        self.assertEqual(self.client.get(cash, headers=auth_headers(self.viewer_token)).status_code, 200)

    def test_require_role(self) -> None:
        url = f"/api/v1/orgs/{self.apex.org.id}/probe/founder-only"
        self.assertEqual(self.client.get(url, headers=auth_headers(self.apex.token)).status_code, 200)
        self.assertEqual(self.client.get(url, headers=auth_headers(self.ca_token)).status_code, 403)

    def test_app_error_shape(self) -> None:
        r = self.client.get("/api/v1/probe/boom")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json(), {"error": {"code": "bad_thing", "message": "It broke", "details": {"x": 1}}})


class HealthAndDiscoveryTests(unittest.TestCase):
    def test_health_shape(self) -> None:
        _, client, factory, fake = make_test_app()
        body = client.get("/health").json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["db"], "ok")
        self.assertEqual(body["memory"], "ok")
        self.assertEqual(body["outbox_pending"], 0)
        self.assertEqual(body["service"], "cfo-memory-backend")
        self.assertIn("demo_mock_connectors", body)
        self.assertEqual(body["default_currency"], "INR")
        fake.unavailable = True
        self.assertEqual(client.get("/health").json()["memory"], "degraded")

    def test_router_auto_discovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "probe_routers_pkg"
            pkg.mkdir()
            (pkg / "__init__.py").write_text("")
            (pkg / "dummy.py").write_text(textwrap.dedent("""
                from fastapi import APIRouter
                router = APIRouter()

                @router.get("/dummy/ping")
                def ping():
                    return {"pong": True}
            """))
            (pkg / "no_router.py").write_text("VALUE = 1\n")
            (pkg / "broken.py").write_text("raise RuntimeError('lane not ready')\n")
            sys.path.insert(0, tmp)
            try:
                app = FastAPI()
                with self.assertLogs("app.main", level="ERROR"):
                    included = include_discovered_routers(app, "probe_routers_pkg")
                self.assertEqual(included, ["probe_routers_pkg.dummy"])
                self.assertIn("probe_routers_pkg.broken", app.state.router_errors)
                r = TestClient(app).get("/api/v1/dummy/ping")
                self.assertEqual(r.json(), {"pong": True})
            finally:
                sys.path.remove(tmp)
                for name in [m for m in sys.modules if m.startswith("probe_routers_pkg")]:
                    del sys.modules[name]

    def test_real_routers_package_is_scanned(self) -> None:
        app, _, _, _ = make_test_app()
        self.assertIsInstance(app.state.routers_included, list)
        for name in app.state.routers_included:
            self.assertTrue(name.startswith("app.api.routers."))

    def test_legacy_forecast_still_200(self) -> None:
        _, client, _, _ = make_test_app()
        r = client.get("/api/v1/tenants/msme_demo/forecast")
        self.assertEqual(r.status_code, 200)
        self.assertIsInstance(r.json(), dict)
        self.assertTrue(r.json())


class ServicesCommonTests(unittest.TestCase):
    def setUp(self) -> None:
        _, _, self.factory, _ = make_test_app()

    def test_enqueue_memory_tag_validation(self) -> None:
        with self.factory() as s:
            fx = make_org(s)
            with self.assertRaises(ValueError):
                enqueue_memory(s, fx.org, "retain", "d1", "x", "ctx", date(2027, 2, 5), ["record_kind:decision_thesis"])
            with self.assertRaises(ValueError):
                enqueue_memory(s, fx.org, "retain", "d1", "x", "ctx", date(2027, 2, 5), ["role:founder"])
            with self.assertRaises(ValueError):
                enqueue_memory(s, fx.org, "bogus", "d1", "x", "ctx", None, ["role:founder", "record_kind:x"])
            row = enqueue_memory(
                s, fx.org, "retain_append", "decision-2027-02-metro", "Outcome...", "Agent speaking",
                date(2027, 2, 5), ["role:founder", "record_kind:outcome_postmortem", "cp:metro-auto"],
                metadata={"amount": Decimal("553696.00")},
            )
            s.commit()
            saved = s.get(MemoryOutbox, row.id)
            self.assertEqual(saved.status, "queued")
            self.assertEqual(saved.update_mode, "append")
            self.assertEqual(saved.bank_id, f"msme:{fx.org.id}")
            self.assertEqual(saved.meta, {"amount": "553696.00"})
            self.assertTrue(saved.timestamp.startswith("2027-02-05"))
            self.assertEqual(memory_status(s, fx.org), "syncing")

    def test_audit_feed_notify(self) -> None:
        with self.factory() as s:
            fx = make_org(s)
            audit(s, fx.org.id, fx.user.id, "test.write", "org", fx.org.id, "did a thing",
                  {"lowest": Decimal("-580000.00"), "day": date(2027, 3, 27)})
            add_feed(s, fx.org.id, "cash", "Title", "Body", "decision", "d1")
            notify(s, fx.org.id, fx.user.id, "Hello", "World")
            s.commit()
            row = s.query(AuditLog).one()
            self.assertEqual(row.data, {"lowest": "-580000.00", "day": "2027-03-27"})

    def test_business_days_and_config(self) -> None:
        with self.factory() as s:
            fx = make_org(s)
            self.assertEqual(business_day(fx.org, date(2027, 3, 27)), 50)
            self.assertEqual(date_for_day(fx.org, 50), date(2027, 3, 27))
            self.assertEqual(load_config(s, "rbi_bank_rate", date(2027, 2, 5)), Decimal("0.055"))
            tax = load_config(s, "tax.sec115baa", date(2027, 2, 5))
            self.assertEqual(tax, {"base": Decimal("0.22"), "surcharge": Decimal("0.10"), "cess": Decimal("0.04")})
            self.assertEqual(load_config(s, "tax.legacy.base", date(2027, 2, 5)), Decimal("0.30"))
            from app.db.models import ConfigValue

            s.add(ConfigValue(key="rbi_bank_rate", value="0.0650", effective_from=date(2027, 1, 1), source="RBI"))
            s.flush()
            self.assertEqual(load_config(s, "rbi_bank_rate", date(2027, 2, 5)), Decimal("0.0650"))
            self.assertEqual(load_config(s, "rbi_bank_rate", date(2026, 12, 1)), Decimal("0.055"))
            with self.assertRaises(KeyError):
                load_config(s, "no.such.key", date(2027, 2, 5))

    def test_ids_and_money(self) -> None:
        self.assertTrue(new_id("cp").startswith("cp_"))
        self.assertEqual(make_decision_id(date(2027, 2, 5), "Metro Auto credit order!"), "decision-2027-02-metro-auto-credit-order")
        self.assertEqual(to_money_str(Decimal("553696")), "553696.00")
        self.assertEqual(to_money_str(Decimal("1.005")), "1.01")
        with self.assertRaises(TypeError):
            to_money_str(1.5)
        with self.factory() as s:
            fx = make_org(s)
            d = Decision(id=make_decision_id(date(2027, 2, 5), "x"), org_id=fx.org.id, category="credit_order", title="x")
            s.add(d)
            s.commit()
            again = s.get(type(fx.org), fx.org.id)
            self.assertEqual(again.fixed_monthly_outflow, Decimal("1800000.00"))


if __name__ == "__main__":
    unittest.main()
