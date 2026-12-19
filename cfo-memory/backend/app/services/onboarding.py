"""Onboarding (§16.1): create an org from the 11 answers, profile edits and the runway calculation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.db.models import AuthSession, BankLine, Consent, Member, Org, User, new_id, slugify
from app.engine.buffer import daily_fixed_outflow
from app.engine.money import q1, q2, round_half_up_int, to_decimal
from app.memory.port import MemoryUnavailable, knowledge_bank_id, memory_bank_id
from app.services.common import audit, enqueue_memory, jsonable

IST = timezone(timedelta(hours=5, minutes=30))
CONSENT_TEXT_VERSION = "v1"
PROFILE_KEYS = (
    "name", "company", "sells", "stage", "team_size", "cash", "monthly_spend", "monthly_revenue",
    "customer_terms", "floor", "worries",
)
MONEY_ANSWERS = ("cash", "monthly_spend", "monthly_revenue")
EDITABLE_ORG_FIELDS = (
    "name", "sector", "legal_form", "floor_days", "fixed_monthly_outflow", "credit_line_limit",
    "credit_line_apr", "tax_regime",
)
LEGAL_FORMS = ("company", "llp", "partnership", "proprietorship")
TAX_REGIMES = ("sec115baa", "legacy", "unknown")


@dataclass(frozen=True)
class Runway:
    """Runway from onboarding answers or reconciled bank data (§16.1)."""

    cash: Decimal
    monthly_spend: Decimal
    monthly_revenue: Decimal
    monthly_burn: Decimal
    months: Optional[Decimal]
    band: str
    label: str
    source: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "cash": f"{self.cash:.2f}",
            "monthly_spend": f"{self.monthly_spend:.2f}",
            "monthly_revenue": f"{self.monthly_revenue:.2f}",
            "monthly_burn": f"{self.monthly_burn:.2f}",
            "months": None if self.months is None else f"{self.months:.1f}",
            "band": self.band,
            "label": self.label,
            "source": self.source,
            "formula": "cash / (monthly_spend - monthly_revenue)",
        }


def _money(value: Any, field: str, *, required: bool = False) -> Optional[Decimal]:
    if value is None or value == "":
        if required:
            raise AppError("validation_error", f"{field} is required", status=422, details={"field": field})
        return None
    try:
        amount = to_decimal(value)
    except (TypeError, ValueError, ArithmeticError) as exc:
        raise AppError(
            "validation_error", f"{field} must be a money string or integer", status=422,
            details={"field": field, "reason": str(exc)},
        ) from exc
    if amount < 0:
        raise AppError("validation_error", f"{field} must not be negative", status=422, details={"field": field})
    return q2(amount)


def runway_from(cash: Decimal, spend: Decimal, revenue: Decimal, source: str = "answers") -> Runway:
    """runway = cash / (spend - revenue) when spend > revenue; bands per §16.1."""
    cash, spend, revenue = q2(cash), q2(spend), q2(revenue)
    burn = q2(spend - revenue)
    if burn <= 0:
        return Runway(cash, spend, revenue, burn, None, "profitable", "You earn more than you spend", source)
    months = q1(cash / burn)
    if months < 3:
        band, label = "careful", "Careful: under 3 months of runway"
    elif months < 9:
        band, label = "watch", "Keep an eye on it"
    elif months > 24:
        band, label = "long", "Over 2 years"
    else:
        band, label = "steady", "Steady: 9 to 24 months"
    return Runway(cash, spend, revenue, burn, months, band, label, source)


def latest_bank_balance(session: Session, org_id: str) -> Optional[Decimal]:
    """Closing balance from the latest imported bank line, if any (real data beats answers)."""
    line = session.scalar(
        select(BankLine)
        .where(BankLine.org_id == org_id, BankLine.balance_after.is_not(None))
        .order_by(BankLine.date.desc(), BankLine.created_at.desc())
        .limit(1)
    )
    return line.balance_after if line is not None else None


def org_runway(session: Session, org: Org) -> Runway:
    """Runway for an org; bank balance replaces the cash answer when present."""
    profile = org.profile or {}
    spend = _money(profile.get("monthly_spend"), "monthly_spend") or q2(org.fixed_monthly_outflow or 0)
    revenue = _money(profile.get("monthly_revenue"), "monthly_revenue") or Decimal("0.00")
    bank = latest_bank_balance(session, org.id)
    if bank is not None:
        return runway_from(bank, spend, revenue, source="bank")
    cash = _money(profile.get("cash"), "cash") or Decimal("0.00")
    return runway_from(cash, spend, revenue, source="answers")


def _floor_days(floor: Any, monthly_spend: Optional[Decimal]) -> tuple[int, dict[str, Any]]:
    """Floor answer as days. Accepts an int (days), {'days': n} or {'amount': '...'} (rupees)."""
    if floor is None or floor == "":
        return 15, {"days": 15, "source": "default"}
    if isinstance(floor, bool):
        raise AppError("validation_error", "floor must be days or an amount", status=422)
    if isinstance(floor, int):
        days = floor
        info: dict[str, Any] = {"days": days}
    elif isinstance(floor, dict) and floor.get("days") is not None:
        days = int(floor["days"])
        info = {"days": days}
    elif isinstance(floor, dict) and floor.get("amount") is not None:
        amount = _money(floor["amount"], "floor.amount", required=True)
        if not monthly_spend:
            raise AppError(
                "validation_error", "floor as an amount needs monthly_spend", status=422,
                details={"field": "floor"},
            )
        days = round_half_up_int(amount / daily_fixed_outflow(monthly_spend))
        info = {"amount": f"{amount:.2f}", "days": days}
    elif isinstance(floor, str) and floor.strip().isdigit():
        days = int(floor.strip())
        info = {"days": days}
    else:
        raise AppError("validation_error", "floor must be days or {'amount': ...}", status=422,
                       details={"field": "floor"})
    if days < 0 or days > 365:
        raise AppError("validation_error", "floor days must be between 0 and 365", status=422,
                       details={"field": "floor"})
    return days, info


def provision_banks(memory: Any, org: Org) -> str:
    """Create the org's bank pair (§11.1). Returns 'ok' or 'degraded' (ids are derived from the org anyway)."""
    org.memory_bank_id = memory_bank_id(org.id)
    org.knowledge_bank_id = knowledge_bank_id(org.id)
    if memory is None:
        return "degraded"
    from app.memory.provision import provision_org

    try:
        provision_org(org, memory)  # banks + §11.2 template (directives, defense, mental models, kb link)
        return "ok"
    except MemoryUnavailable:
        return "degraded"


def create_org(
    session: Session,
    memory: Any,
    answers: dict[str, Any],
    *,
    email: Optional[str] = None,
    consent: bool = True,
    business_date: Optional[date] = None,
    caller: Optional[User] = None,
) -> dict[str, Any]:
    """POST /orgs: org + founder member + consent + session token + banks + founder_constraint memory.

    An email that already belongs to a user is only reused when the caller is signed in as that user;
    an unauthenticated sign-up never gets a session for someone else's account (409 instead).
    """
    if not consent:
        raise AppError("consent_required", "Consent to process financial data is required", status=422,
                       details={"purpose": "financial_data"})
    founder_name = str(answers.get("name") or "").strip()
    company = str(answers.get("company") or "").strip()
    if not founder_name or not company:
        raise AppError("validation_error", "name and company are required", status=422)
    money = {k: _money(answers.get(k), k) for k in MONEY_ANSWERS}
    floor_days, floor_info = _floor_days(answers.get("floor"), money["monthly_spend"])

    email = (email or "").strip().lower() or None  # one account per address, whatever the casing
    if email:
        existing = session.scalars(
            select(User).where(func.lower(User.email) == email).order_by(User.created_at)
        ).first()
        if existing is not None and (caller is None or caller.id != existing.id):
            raise AppError("email_registered", "This email is already registered; sign in to create another org",
                           status=409, details={"field": "email"})
        user = existing or User(id=new_id("usr"), name=founder_name, email=email)
    elif caller is not None:
        user = caller
    else:
        user = User(id=new_id("usr"), name=founder_name, email=None)
    session.add(user)
    session.flush()

    profile = {k: answers.get(k) for k in PROFILE_KEYS if answers.get(k) is not None}
    for k, v in money.items():
        if v is not None:
            profile[k] = f"{v:.2f}"
    profile["floor"] = floor_info
    bdate = business_date or datetime.now(IST).date()
    org = Org(
        id=new_id("org"),
        name=company,
        slug=slugify(company),
        business_date=bdate,
        floor_days=floor_days,
        fixed_monthly_outflow=money["monthly_spend"] or Decimal("0.00"),
        profile=jsonable(profile),
        status="active",
    )
    session.add(org)
    session.flush()
    member = Member(id=new_id("mem"), org_id=org.id, user_id=user.id, role="founder",
                    access_tags=[], display_name=founder_name)
    session.add(member)
    session.add(Consent(org_id=org.id, user_id=user.id, purpose="financial_data",
                        text_version=CONSENT_TEXT_VERSION))
    auth = AuthSession(user_id=user.id, org_id=org.id, member_id=member.id)
    session.add(auth)
    session.flush()

    memory_state = provision_banks(memory, org)
    constraint = (
        f"Founder {founder_name} set a cash floor of {floor_days} days of fixed outflow"
        + (f" (₹{floor_info['amount']})" if "amount" in floor_info else "")
        + (f". Customer terms: {answers['customer_terms']}" if answers.get("customer_terms") else "")
        + (f". Worries: {answers['worries']}" if answers.get("worries") else "")
        + "."
    )
    enqueue_memory(
        session, org, "retain", f"founder-constraint-{org.id}", constraint,
        f"Founder {founder_name} speaking during onboarding", bdate,
        ["role:founder", "record_kind:founder_constraint", "source:founder"],
        {"org_id": org.id, "floor_days": floor_days},
    )
    runway = org_runway(session, org)
    audit(session, org.id, user.id, "org.create", "org", org.id, f"Onboarded {company}",
          # §18.4: the audit row records which answers were given, never their raw values.
          {"answered": sorted(profile), "memory": memory_state})
    return {
        "org": org_summary(org),
        "member": {"id": member.id, "user_id": user.id, "role": member.role},
        "token": auth.token,
        "runway": runway.to_dict(),
        "memory_status": "syncing" if memory_state == "ok" else "degraded",
    }


def org_summary(org: Org) -> dict[str, Any]:
    return {
        "id": org.id,
        "name": org.name,
        "slug": org.slug,
        "legal_form": org.legal_form,
        "sector": org.sector,
        "currency": org.currency,
        "timezone": org.timezone,
        "business_date": org.business_date.isoformat(),
        "floor_days": org.floor_days,
        "fixed_monthly_outflow": f"{q2(org.fixed_monthly_outflow or 0):.2f}",
        "credit_line_limit": None if org.credit_line_limit is None else f"{q2(org.credit_line_limit):.2f}",
        "credit_line_apr": None if org.credit_line_apr is None else str(org.credit_line_apr),
        "tax_regime": org.tax_regime,
        "status": org.status,
        "profile": org.profile or {},
    }


def update_profile(session: Session, org: Org, actor_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    """PATCH /orgs/{id}/profile: onboarding answers and a few org settings; audited."""
    before = org_summary(org)
    profile = dict(org.profile or {})
    answers = changes.get("answers") or {}
    for key, value in answers.items():
        if key not in PROFILE_KEYS:
            raise AppError("validation_error", f"unknown profile answer {key!r}", status=422)
        if key in MONEY_ANSWERS:
            m = _money(value, key)
            profile[key] = None if m is None else f"{m:.2f}"
        elif key == "floor":
            days, info = _floor_days(value, _money(profile.get("monthly_spend"), "monthly_spend"))
            profile["floor"] = info
            org.floor_days = days
        else:
            profile[key] = value
    for key, value in (changes.get("org") or {}).items():
        if key not in EDITABLE_ORG_FIELDS:
            raise AppError("validation_error", f"field {key!r} is not editable", status=422)
        if key in ("fixed_monthly_outflow", "credit_line_limit"):
            value = _money(value, key)
        elif key == "credit_line_apr" and value is not None:
            if isinstance(value, float):
                raise AppError("validation_error", "credit_line_apr must be a string", status=422)
            value = Decimal(str(value))
        elif key == "floor_days":
            try:
                value = int(str(value))
            except (TypeError, ValueError):
                raise AppError("validation_error", "floor_days must be a whole number of days", status=422,
                               details={"field": "floor_days"}) from None
            if value < 0 or value > 365:
                raise AppError("validation_error", "floor_days must be between 0 and 365", status=422,
                               details={"field": "floor_days"})
        elif key == "legal_form" and value not in LEGAL_FORMS:
            raise AppError("validation_error", f"legal_form must be one of {LEGAL_FORMS}", status=422)
        elif key == "tax_regime" and value not in TAX_REGIMES:
            raise AppError("validation_error", f"tax_regime must be one of {TAX_REGIMES}", status=422)
        setattr(org, key, value)
    org.profile = jsonable(profile)
    session.flush()
    after = org_summary(org)
    audit(session, org.id, actor_id, "org.profile.update", "org", org.id, "Updated organisation profile",
          {"before": before, "after": after})
    if "floor" in answers:
        enqueue_memory(
            session, org, "retain", f"founder-constraint-{org.id}",
            f"Founder updated the cash floor to {org.floor_days} days of fixed outflow.",
            "Founder speaking from settings", org.business_date,
            ["role:founder", "record_kind:founder_constraint", "source:founder"], {"floor_days": org.floor_days},
        )
    return after
