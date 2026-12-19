"""Shared test helpers: in-memory app, Apex org fixture, auth headers."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

from app.config import Settings  # noqa: E402
from app.db.models import AuthSession, Member, Org, User, new_id  # noqa: E402
from app.db.session import init_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.memory.fake import FakeMemory  # noqa: E402

APEX_DEFAULTS: dict[str, Any] = {
    "name": "Apex Precision Components Pvt Ltd",
    "slug": "apex-precision",
    "legal_form": "company",
    "sector": "auto_components",
    "business_date": date(2027, 2, 5),
    "fixed_monthly_outflow": Decimal("1800000.00"),
    "floor_days": 15,
    "credit_line_apr": Decimal("0.135"),
    "tax_regime": "sec115baa",
}


@dataclass
class OrgFixture:
    org: Org
    user: User
    member: Member
    token: str

    def __iter__(self):  # allows: org, user, member, token = make_org(s)
        return iter((self.org, self.user, self.member, self.token))


def make_test_settings(**overrides: Any) -> Settings:
    base = dict(
        database_url="sqlite://",
        hindsight_enabled=False,
        workers_enabled=False,
        demo_mode=True,
        blob_dir=str(BACKEND_ROOT / "data" / "test-blobs"),
    )
    base.update(overrides)
    return Settings(**base)


def make_test_app(**settings_overrides: Any) -> tuple[FastAPI, TestClient, sessionmaker[Session], FakeMemory]:
    """App on in-memory SQLite (StaticPool) + FakeMemory; tables created; workers off."""
    fake = FakeMemory()
    app = create_app(settings=make_test_settings(**settings_overrides), memory=fake)
    init_db(app.state.engine)
    client = TestClient(app)
    return app, client, app.state.session_factory, fake


def make_member(
    session: Session,
    org: Org,
    role: str = "founder",
    name: str | None = None,
    access_tags: list[str] | None = None,
) -> tuple[User, Member, str]:
    """Create a user + active member of org + bearer session. Flushes, does not commit."""
    user = User(id=new_id("usr"), name=name or f"{role.title()} User", email=f"{new_id(role)}@example.test")
    session.add(user)
    session.flush()
    member = Member(
        id=new_id("mem"), org_id=org.id, user_id=user.id, role=role,
        access_tags=list(access_tags or []), display_name=user.name,
    )
    session.add(member)
    session.flush()
    auth = AuthSession(user_id=user.id, org_id=org.id, member_id=member.id)
    session.add(auth)
    session.flush()
    return user, member, auth.token


def make_org(session: Session, founder_name: str = "Rajesh", commit: bool = True, **kw: Any) -> OrgFixture:
    """Apex-default org + founder user/member + token. Commits by default."""
    fields = {**APEX_DEFAULTS, **kw}
    org_id = fields.pop("id", None) or new_id("org")
    fields.setdefault("memory_bank_id", f"msme:{org_id}")
    fields.setdefault("knowledge_bank_id", f"kb:{org_id}")
    org = Org(id=org_id, **fields)
    session.add(org)
    session.flush()
    user, member, token = make_member(session, org, role="founder", name=founder_name)
    if commit:
        session.commit()
    return OrgFixture(org=org, user=user, member=member, token=token)


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
