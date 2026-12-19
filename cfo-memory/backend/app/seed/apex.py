"""Apex Precision Components demo scenario (§15.1-§15.3).

Loads the org, people, counterparties, Q1-Q3 history, the Q4 open items, the Q5 demo
timeline (scheduled_occurrences) and the seed memories (via the outbox) into the DB.
The Q4 Metro rush order is deliberately NOT booked: it is the decision in the centerpiece.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import (
    AuthSession,
    BankLine,
    Base,
    CashEvent,
    Counterparty,
    Decision,
    DecisionExpectation,
    DecisionOutcome,
    Invoice,
    Member,
    MemoryOutbox,
    Org,
    PaymentProfile,
    ScheduledOccurrence,
    SourceArtifact,
    User,
    new_id,
    utcnow,
)
from app.engine.money import q2
from app.engine.profiles import PaidInvoice, derive_profile
from app.engine.statutory import statutory_due_date
from app.memory.port import MemoryPort, MemoryUnavailable, RetainItem
from app.services.common import audit, business_day, enqueue_memory

D = Decimal

BUSINESS_DATE = date(2027, 2, 5)
OPENING_CASH = D("1620000.00")
Q1_DECISION_ID = "decision-2026-04-metro-auto"
UDYAM_DOC_ID = "udyam-sri-murugan-steels"
# Tables never wiped by a reset (people and access survive a demo reset).
_KEEP_ON_RESET = {"members", "sessions", "invites", "consents"}

UDYAM_TEXT = (
    "UDYAM REGISTRATION CERTIFICATE\n"
    "Udyam Registration Number: UDYAM-TN-02-0012345\n"
    "Name of Enterprise: SRI MURUGAN STEELS\n"
    "Type of Enterprise: SMALL (Classification year 2025-26)\n"
    "Major Activity: MANUFACTURING\n"
    "Address: Ambattur Industrial Estate, Chennai, Tamil Nadu\n"
    "Date of Udyam Registration: 14/08/2021\n"
    "Supply agreement with Apex Precision Components Pvt Ltd: written agreement, payment within 45 days of acceptance.\n"
)


@dataclass(frozen=True)
class SeedResult:
    org_id: str
    founder_token: str
    ca_token: str
    founder_member_id: str
    ca_member_id: str
    counterparties: dict[str, str]
    outbox_rows: int
    memory_synced: int


def _ts(d: date, hour: int = 12) -> datetime:
    return datetime(d.year, d.month, d.day, hour, 0, 0)


def _person(session: Session, org: Org, role: str, name: str, email: str) -> tuple[Member, str]:
    user = session.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(id=new_id("usr"), name=name, email=email)
        session.add(user)
        session.flush()
    member = Member(id=new_id("mem"), org_id=org.id, user_id=user.id, role=role, access_tags=[], display_name=name)
    session.add(member)
    session.flush()
    auth = AuthSession(user_id=user.id, org_id=org.id, member_id=member.id)
    session.add(auth)
    session.flush()
    return member, auth.token


def _org_fields() -> dict[str, Any]:
    return dict(
        name="Apex Precision Components Pvt Ltd",
        slug="apex-precision",
        legal_form="company",
        jurisdiction="IN",
        sector="manufacturing",
        currency="INR",
        timezone="Asia/Kolkata",
        business_date=BUSINESS_DATE,
        floor_days=15,
        fixed_monthly_outflow=D("1800000.00"),
        credit_line_limit=D("2500000.00"),
        credit_line_apr=D("0.135"),
        tax_regime="sec115baa",
        profile={
            "annual_revenue": "80000000.00",
            "city": "Chennai",
            "industry": "auto_ancillary",
            "demo": "apex",
            "opening_cash": str(OPENING_CASH),
        },
        status="active",
    )


def seed_apex(
    session: Session,
    memory: Optional[MemoryPort] = None,
    *,
    org_id: Optional[str] = None,
    sync_memory: bool = True,
    people: bool = True,
) -> SeedResult:
    """Create (or refill) the Apex org. Flushes; the caller commits.

    sync_memory: push the seed outbox rows to `memory` right away (the demo seed must be usable
    without the outbox worker). Rows that fail stay queued for the worker.
    """
    oid = org_id or new_id("org")
    org = session.get(Org, oid)
    if org is None:
        org = Org(id=oid, memory_bank_id=f"msme:{oid}", knowledge_bank_id=f"kb:{oid}", **_org_fields())
        session.add(org)
    else:
        for k, v in _org_fields().items():
            setattr(org, k, v)
        org.memory_bank_id, org.knowledge_bank_id = f"msme:{oid}", f"kb:{oid}"
    session.flush()

    founder_token = ca_token = ""
    founder_member_id = ca_member_id = ""
    if people:
        founder, founder_token = _person(session, org, "founder", "Rajesh", f"rajesh+{oid}@apex.demo")
        ca, ca_token = _person(session, org, "ca", "Meera", f"meera+{oid}@apex.demo")
        founder_member_id, ca_member_id = founder.id, ca.id
    else:
        founder = session.scalar(select(Member).where(Member.org_id == oid, Member.role == "founder"))
        ca = session.scalar(select(Member).where(Member.org_id == oid, Member.role == "ca"))
        founder_member_id = founder.id if founder else ""
        ca_member_id = ca.id if ca else ""

    cps = _seed_counterparties(session, org)
    _seed_history(session, org, cps)
    _seed_q4(session, org, cps)
    _seed_timeline(session, org, cps)
    _seed_memories(session, org)
    session.flush()

    synced = 0
    if memory is not None:
        synced = _sync_memory(session, org, memory) if sync_memory else 0
    audit(session, org.id, "system", "demo.seed", "org", org.id, "Seeded Apex Precision Components demo",
          {"business_date": BUSINESS_DATE, "opening_cash": OPENING_CASH})
    outbox_rows = len(list(session.scalars(select(MemoryOutbox.id).where(MemoryOutbox.org_id == org.id))))
    return SeedResult(
        org_id=org.id, founder_token=founder_token, ca_token=ca_token,
        founder_member_id=founder_member_id, ca_member_id=ca_member_id,
        counterparties=cps, outbox_rows=outbox_rows, memory_synced=synced,
    )


def reset_apex(session: Session, memory: Optional[MemoryPort], org_id: str, sync_memory: bool = True) -> SeedResult:
    """Wipe every org-scoped business row (people/sessions kept), wipe the banks, reseed."""
    for table in reversed(Base.metadata.sorted_tables):
        if "org_id" in table.c and table.name not in _KEEP_ON_RESET:
            session.execute(delete(table).where(table.c.org_id == org_id))
    session.flush()
    if memory is not None:
        for bank in (f"msme:{org_id}", f"kb:{org_id}"):
            try:
                memory.delete_bank(bank)
            except MemoryUnavailable:
                pass
    return seed_apex(session, memory, org_id=org_id, sync_memory=sync_memory, people=False)


# --------------------------------------------------------------------------- pieces
def _seed_counterparties(session: Session, org: Org) -> dict[str, str]:
    rows = [
        Counterparty(id=new_id("cp"), org_id=org.id, name="Metro Auto Ltd", aliases=["Metro Auto", "METRO AUTO LTD"],
                     tag="metro-auto", kind="customer", gstin="33AABCM1234F1Z5", mse_category="non_mse",
                     activity="manufacturer", contact={"name": "Suresh (AP desk)", "phone": "+91-44-0000-0001"}),
        Counterparty(id=new_id("cp"), org_id=org.id, name="Sri Murugan Steels", aliases=["SRI MURUGAN STEELS"],
                     tag="sri-murugan-steels", kind="supplier", gstin="33AAKFS5678K1Z2", mse_category="small",
                     activity="manufacturer", udyam_document_id=UDYAM_DOC_ID, written_agreement_days=45),
        Counterparty(id=new_id("cp"), org_id=org.id, name="Kaveri Polymers", aliases=["KAVERI POLYMERS"],
                     tag="kaveri-polymers", kind="supplier", gstin="33AADCK9012P1Z8", mse_category="unknown",
                     activity="manufacturer", gst_holdback="recommended"),
        Counterparty(id=new_id("cp"), org_id=org.id, name="Precision Tooling Systems", aliases=["PTS TOOLING"],
                     tag="tooling-supplier", kind="supplier", mse_category="non_mse", activity="trader"),
    ]
    session.add_all(rows)
    session.flush()
    return {r.tag: r.id for r in rows}


def _invoice(org: Org, cp: str, number: str, direction: str, issue: date, due: date, total: str, **kw: Any) -> Invoice:
    return Invoice(id=new_id("inv"), org_id=org.id, counterparty_id=cp, number=number, direction=direction,
                   issue_date=issue, due_date=due, subtotal=D(kw.pop("subtotal", total)), tax=D(kw.pop("tax", "0")),
                   total=D(total), **kw)


def _seed_history(session: Session, org: Org, cps: dict[str, str]) -> None:
    metro, murugan, kaveri, tooling = (cps["metro-auto"], cps["sri-murugan-steels"],
                                       cps["kaveri-polymers"], cps["tooling-supplier"])
    # Earlier Metro invoice (Q4 FY26) that was also ~33 days late.
    m0 = _invoice(org, metro, "APX/25-26/0412", "AR", date(2025, 12, 1), date(2026, 1, 15), "1200000.00",
                  paid_amount=D("1200000.00"), paid_date=date(2026, 2, 17), documents={"po": True, "grn_signed": True})
    # Q1: Metro Rs 35L on 45-day terms, paid Day 78 (19 Jun 2026) against due 17 May.
    m1 = _invoice(org, metro, "APX/26-27/0007", "AR", date(2026, 4, 2), date(2026, 5, 17), "3500000.00",
                  paid_amount=D("3500000.00"), paid_date=date(2026, 6, 19), documents={"po": True, "grn_signed": True})
    s1 = _invoice(org, murugan, "SMS/2026/118", "AP", date(2026, 4, 2), date(2026, 5, 17), "2200000.00",
                  acceptance_date=date(2026, 4, 2), paid_amount=D("2200000.00"), paid_date=date(2026, 5, 17),
                  priority="statutory_protected", documents={"po": True, "grn_signed": True})
    # Q2: tooling 2/10 net 30 on Rs 15L, discount taken on Day 10 using the credit line.
    t1 = _invoice(org, tooling, "PTS/0789", "AP", date(2026, 7, 15), date(2026, 8, 14), "1500000.00",
                  acceptance_date=date(2026, 7, 15), paid_amount=D("1470000.00"), paid_date=date(2026, 7, 25),
                  priority="discretionary", discretionary=True,
                  documents={"po": True, "terms": "2/10 net 30", "discount_pct": "0.02", "discount_days": 10})
    # Q3: Kaveri Rs 25L + 4.5L GST, supplier missed GSTR-1 -> GSTR-2B missing, ITC blocked.
    k1 = _invoice(org, kaveri, "KP/26/3341", "AP", date(2026, 10, 15), date(2026, 11, 14), "2950000.00",
                  subtotal="2500000.00", tax="450000.00", acceptance_date=date(2026, 10, 15),
                  paid_amount=D("2950000.00"), paid_date=date(2026, 11, 10), gstr2b_status="reversed",
                  itc_claimed=D("0.00"), documents={"po": True, "grn_signed": True})
    session.add_all([m0, m1, s1, t1, k1])
    session.flush()

    landed = [
        ("Metro Auto APX/25-26/0412", "1200000.00", date(2026, 1, 15), date(2026, 2, 17), "receivable", metro, m0.id),
        ("Metro Auto APX/26-27/0007", "3500000.00", date(2026, 5, 17), date(2026, 6, 19), "receivable", metro, m1.id),
        ("Sri Murugan Steels SMS/2026/118", "-2200000.00", date(2026, 5, 17), date(2026, 5, 17), "payable", murugan, s1.id),
        ("Personal credit card draw (founder)", "600000.00", date(2026, 5, 17), date(2026, 5, 17), "loan", None, None),
        ("Precision Tooling PTS/0789 (2% early-pay)", "-1470000.00", date(2026, 8, 14), date(2026, 7, 25), "payable", tooling, t1.id),
        ("Kaveri Polymers KP/26/3341", "-2950000.00", date(2026, 11, 14), date(2026, 11, 10), "payable", kaveri, k1.id),
        ("GST cash paid (Kaveri ITC blocked)", "-450000.00", date(2026, 11, 20), date(2026, 11, 20), "tax", None, None),
    ]
    for label, amt, nominal, landed_on, cat, cp, inv in landed:
        session.add(CashEvent(id=new_id("ev"), org_id=org.id, label=label, amount=D(amt), nominal_date=nominal,
                              category=cat, counterparty_id=cp, invoice_id=inv, status="landed",
                              landed_date=landed_on, landed_amount=D(amt), origin="import"))

    # Q1 decision: verified, with immutable expectation + appended outcome.
    session.add(Decision(
        id=Q1_DECISION_ID, org_id=org.id, category="credit_order", status="verified", stakes_level=2,
        title="Accept Metro Auto Rs 35L order on 45-day terms, no advance", counterparty_id=metro,
        inputs={"amount": "3500000.00", "terms_days": 45, "advance_pct": "0", "costs": [
            {"label": "Sri Murugan Steels raw material", "amount": "-2200000.00", "day": 45}]},
        criteria={"thesis": "Anchor OEM customer; 45-day terms aligned with the steel payable",
                  "floor_days": 15},
        evaluation={"chosen": "accept", "note": "Evaluated before CFO-Memory profiles existed (books view)"},
        chosen_option_id=f"{Q1_DECISION_ID}:accept", created_by="Rajesh", committed_by="Rajesh",
        committed_at=_ts(date(2026, 4, 2)),
    ))
    session.flush()
    session.add(DecisionExpectation(
        id=new_id("dx"), org_id=org.id, decision_id=Q1_DECISION_ID,
        thesis="Metro Auto is an anchor OEM; a Rs 35L order on 45-day terms is profitable and the 45-day "
               "terms line up with Sri Murugan Steels' 45-day payable.",
        assumptions=[{"key": "metro_collection_day", "value": 45, "unit": "day", "source": "invoice terms"},
                     {"key": "lowest_cash", "value": "1620000.00", "unit": "INR", "source": "books projection"}],
        alternatives_rejected=["ask for an advance", "decline"],
        urgency_context="Metro needed the parts within the quarter",
        projected={"lowest": "1620000.00", "trough_day": 0, "breach_day": None, "statutory_exposure": "0.00"},
        agent_recommendation="accept (books view)",
        review_dates=["2026-05-02", "2026-06-01", "2026-07-01"],
    ))
    session.add(DecisionOutcome(
        id=new_id("dout"), org_id=org.id, decision_id=Q1_DECISION_ID, review_kind="d90",
        actuals={"metro_paid_on": "2026-06-19", "metro_collection_day": 78, "lowest_cash": "-580000.00",
                 "lowest_day": 45, "credit_card_draw": "600000.00"},
        variances={"metro_collection_day": {"expected": 45, "actual": 78, "delta_days": 33},
                   "lowest_cash": {"expected": "1620000.00", "actual": "-580000.00", "delta": "-2200000.00"}},
        verdict={"metro_collection_day": "broken_late", "lowest_cash": "broken_early"},
        summary="Metro Auto paid on Day 78, 33 days after the 45-day due date. Cash went to -Rs 5,80,000 on "
                "Day 45 when Sri Murugan Steels had to be paid; the founder drew Rs 6,00,000 on a personal "
                "credit card to cover it.",
        source="bank_reconciled",
    ))

    # Metro observed profile derived by the engine from reconciled payments.
    payments = [PaidInvoice(m.id, m.due_date, m.paid_date, frozenset(k for k, v in m.documents.items() if v is True))
                for m in (m0, m1)]
    derived = derive_profile(metro, payments)
    median_delay = D(derived.median_delay_days) if derived else D(33)
    p75 = D(derived.p75_delay_days) if derived else D(33)
    # v1: the owner's original belief (pays on terms), replaced once reconciled payments disagreed.
    owner_v1 = PaymentProfile(
        id=new_id("pp"), org_id=org.id, counterparty_id=metro, version=1, status="replaced",
        median_delay_days=D(0), p75_delay_days=D(0), source="owner_set", sample=[],
        statement="Pays on the 45-day terms",
    )
    session.add(owner_v1)
    session.flush()
    session.add(PaymentProfile(
        id=new_id("pp"), org_id=org.id, counterparty_id=metro, version=2, status="active",
        replaces_id=owner_v1.id, median_delay_days=median_delay, p75_delay_days=p75, source="observed", confidence="2/2",
        sample=[{"invoice_id": p.invoice_id, "delay_days": p.delay} for p in payments],
        statement=f"Metro Auto's nominal 45-day terms mask ~{45 + int(median_delay)} days: "
                  f"median delay {int(median_delay)} days past due across reconciled payments.",
    ))
    session.flush()


def _seed_q4(session: Session, org: Org, cps: dict[str, str]) -> None:
    murugan = cps["sri-murugan-steels"]
    session.add(BankLine(id=new_id("bl"), org_id=org.id, date=date(2027, 2, 4),
                         description="Closing balance brought forward (HDFC CA ****4421)", amount=D("0.00"),
                         balance_after=OPENING_CASH, external_id="apex-opening-2027-02-04"))
    acceptance = date(2027, 2, 10)  # Day 5
    due = statutory_due_date(acceptance, 45)  # 27 Mar 2027 = Day 50
    inv = _invoice(org, murugan, "SMS/2027/021", "AP", acceptance, due, "2200000.00",
                   acceptance_date=acceptance, priority="statutory_protected",
                   documents={"po": True, "grn_signed": True})
    session.add(inv)
    session.flush()
    session.add(CashEvent(id=new_id("ev"), org_id=org.id, label="Sri Murugan Steels SMS/2027/021 (MSE, 43B(h))",
                          amount=D("-2200000.00"), nominal_date=due, category="payable", protected=True,
                          discretionary=False, counterparty_id=murugan, invoice_id=inv.id, status="expected",
                          origin="invoice", origin_ref=inv.number))
    session.flush()


def _seed_timeline(session: Session, org: Org, cps: dict[str, str]) -> None:
    """Q5: Metro moves to ERP payables (pays in 42/43 days); CA corrects Kaveri."""
    metro = cps["metro-auto"]
    occ = [
        (date(2027, 4, 10), "invoice_issued", {"counterparty_tag": "metro-auto", "counterparty_id": metro,
         "number": "APX/27-28/0003", "direction": "AR", "issue_date": "2027-04-10", "due_date": "2027-05-25",
         "total": "900000.00", "documents": {"po": True, "grn_signed": True}}),
        (date(2027, 4, 25), "invoice_issued", {"counterparty_tag": "metro-auto", "counterparty_id": metro,
         "number": "APX/27-28/0011", "direction": "AR", "issue_date": "2027-04-25", "due_date": "2027-06-09",
         "total": "1100000.00", "documents": {"po": True, "grn_signed": True}}),
        (date(2027, 5, 22), "payment", {"counterparty_tag": "metro-auto", "counterparty_id": metro,
         "invoice_number": "APX/27-28/0003", "amount": "900000.00", "paid_date": "2027-05-22",
         "days_from_issue": 42, "note": "Metro Auto moved to ERP payables"}),
        (date(2027, 6, 7), "payment", {"counterparty_tag": "metro-auto", "counterparty_id": metro,
         "invoice_number": "APX/27-28/0011", "amount": "1100000.00", "paid_date": "2027-06-07",
         "days_from_issue": 43}),
        (date(2027, 6, 10), "ca_correction", {"counterparty_tag": "kaveri-polymers",
         "counterparty_id": cps["kaveri-polymers"], "field": "gst_holdback", "old": "recommended",
         "new": "verify_gstin", "by_role": "ca",
         "reason": "ITC recovered under Kaveri's amended GSTIN; verify the GSTIN on new POs instead of holding back"}),
    ]
    for on, kind, payload in occ:
        session.add(ScheduledOccurrence(id=new_id("occ"), org_id=org.id, on_date=on, kind=kind,
                                        payload=payload, status="pending"))
    session.flush()


def _seed_memories(session: Session, org: Org) -> None:
    """Primary events only (§11.4), real business timestamps (§11.3)."""
    founder_ctx = "Founder Rajesh speaking while committing a decision."
    agent_ctx = "The CFO-Memory agent is speaking (automated 90-day outcome attribution)."
    enqueue_memory(
        session, org, "retain", Q1_DECISION_ID,
        "Decision 2026-04: accept Metro Auto's Rs 35,00,000 order on 45-day terms with no advance. Thesis: "
        "Metro is an anchor OEM customer and the 45-day terms line up with Sri Murugan Steels' 45-day steel "
        "payable of Rs 22,00,000. Assumed Metro pays on Day 45. Alternatives rejected: advance, decline.",
        founder_ctx, _ts(date(2026, 4, 2)),
        ["role:founder", "record_kind:decision_thesis", "cp:metro-auto", "cp:sri-murugan-steels", "source:founder"],
        {"decision_id": Q1_DECISION_ID, "type": "experience"},
    )
    enqueue_memory(
        session, org, "retain_append", Q1_DECISION_ID,
        "90-day outcome of decision-2026-04-metro-auto: Metro Auto paid on Day 78 (19 Jun 2026), 33 days "
        "after the 45-day due date. Cash fell to -Rs 5,80,000 on Day 45 when Sri Murugan Steels was paid; "
        "the founder drew Rs 6,00,000 on a personal credit card. The agent had recommended accept on the "
        "books view; that recommendation did not hold up. Lesson: Metro's nominal 45 days masks 78.",
        agent_ctx, _ts(date(2026, 7, 1)),
        ["role:founder", "record_kind:outcome_postmortem", "cp:metro-auto", "source:bank_reconciled"],
        {"decision_id": Q1_DECISION_ID, "type": "experience"},
    )
    enqueue_memory(
        session, org, "retain", "cp-metro-auto-2026-07",
        "Metro Auto pays about 33 days after the due date: nominal 45-day terms mean roughly Day 78 in "
        "practice (two reconciled payments, both ~33 days late).",
        "The CFO-Memory agent is speaking (payment profile update from reconciled bank lines).",
        _ts(date(2026, 7, 1)),
        ["role:founder", "record_kind:counterparty_behavior", "cp:metro-auto", "source:bank_reconciled"],
        {"type": "observation"},
    )
    enqueue_memory(
        session, org, "retain", "decision-2026-07-tooling-early-pay",
        "Precision Tooling offered 2/10 net 30 on Rs 15,00,000. The agent recommended taking the 2% discount "
        "using the 13.5% credit line (implied 37.24% APR). Paid Rs 14,70,000 on 25 Jul 2026; the bank "
        "cleared and the net gain was Rs 19,126.03.",
        "The CFO-Memory agent is speaking (working-capital arbitrage result after the bank cleared).",
        _ts(date(2026, 7, 25)),
        ["role:founder", "record_kind:outcome_postmortem", "cp:tooling-supplier", "source:bank_reconciled"],
        {"type": "experience"},
    )
    enqueue_memory(
        session, org, "retain", "gst-2026-11-kaveri-polymers",
        "Kaveri Polymers was paid Rs 25,00,000 plus Rs 4,50,000 GST but did not file GSTR-1, so the invoice is "
        "missing from GSTR-2B and the Rs 4,50,000 ITC is blocked. Apex paid Rs 4,50,000 GST in cash on 20 Nov "
        "2026 (7.5 buffer days). GST holdback on new Kaveri POs is recommended.",
        "The CFO-Memory agent is speaking (GSTR-2B reconciliation).",
        _ts(date(2026, 11, 20)),
        ["role:founder", "role:ca", "record_kind:counterparty_behavior", "record_kind:statutory_risk",
         "cp:kaveri-polymers", "source:gstr2b_reconciled"],
        {"type": "world"},
    )
    enqueue_memory(
        session, org, "retain", "constraint-2026-04-floor",
        "Founder policy: keep at least 15 days of fixed outflow (Rs 9,00,000) as a cash floor; never again "
        "fund a customer delay with a personal credit card.",
        "Founder Rajesh speaking during settings review.",
        _ts(date(2026, 7, 2)),
        ["role:founder", "record_kind:founder_constraint", "source:founder"],
        {"type": "world"},
    )
    enqueue_memory(
        session, org, "kb_ingest", UDYAM_DOC_ID, UDYAM_TEXT, "Udyam certificate (fixture)",
        _ts(date(2026, 4, 1)), ["cp:sri-murugan-steels", "kind:udyam"],
        {"filename": "udyam_sri_murugan_steels.txt"},
    )
    session.add(SourceArtifact(id=new_id("art"), org_id=org.id, sha256="fixture-udyam-sri-murugan-steels",
                               kind="udyam_pdf", filename="udyam_sri_murugan_steels.txt",
                               channel_mode="fixture", kb_document_id=UDYAM_DOC_ID, status="validated"))
    session.flush()


def _sync_memory(session: Session, org: Org, memory: MemoryPort) -> int:
    """Send this org's queued seed rows now. Failures leave rows queued for the outbox worker."""
    from app.memory.provision import provision_org

    try:
        provision_org(org, memory)  # same §11.2 template as a real org
    except MemoryUnavailable:
        try:  # template import failed: still create the banks so the seed rows can land
            memory.ensure_banks(org.id, org.name)
        except MemoryUnavailable:
            return 0
    rows = list(session.scalars(
        select(MemoryOutbox).where(MemoryOutbox.org_id == org.id, MemoryOutbox.status == "queued")
        .order_by(MemoryOutbox.timestamp, MemoryOutbox.created_at)
    ))
    sent = 0
    for row in rows:
        try:
            if row.op == "kb_ingest":
                memory.kb_ingest(row.bank_id, row.document_id, str(row.meta.get("filename") or row.document_id),
                                 row.content.encode("utf-8"), list(row.tags))
                row.status, row.operation_id = "confirmed", None
            else:
                item = RetainItem(content=row.content, document_id=row.document_id, timestamp=row.timestamp or "",
                                  context=row.context or "", tags=tuple(row.tags), metadata=dict(row.meta or {}),
                                  update_mode="append" if row.update_mode == "append" else "replace")
                res = memory.retain(row.bank_id, [item], async_=True)
                row.operation_id = res.operation_id
                done = res.operation_id is not None and memory.operation_status(row.bank_id, res.operation_id) == "completed"
                row.status = "confirmed" if done else "sent"
            row.attempts += 1
            row.updated_at = utcnow()
            sent += 1
        except MemoryUnavailable as exc:
            row.last_error = str(exc)[:500]
            break
    for art in session.scalars(select(SourceArtifact).where(SourceArtifact.org_id == org.id,
                                                            SourceArtifact.kb_document_id == UDYAM_DOC_ID)):
        if any(r.op == "kb_ingest" and r.status == "confirmed" for r in rows):
            art.status = "indexed"
    session.flush()
    return sent


def q4_state(session: Session, org: Org) -> dict[str, Any]:
    """Facts the centerpiece relies on: opening cash and the Murugan statutory payable day."""
    line = session.scalar(select(BankLine).where(BankLine.org_id == org.id, BankLine.date <= org.business_date)
                          .order_by(BankLine.date.desc(), BankLine.created_at.desc()))
    opening = q2(line.balance_after) if line is not None and line.balance_after is not None else q2(
        D(str((org.profile or {}).get("opening_cash", "0"))))
    murugan = session.scalar(select(CashEvent).where(CashEvent.org_id == org.id, CashEvent.status == "expected",
                                                     CashEvent.protected.is_(True)))
    return {
        "opening": opening,
        "business_date": org.business_date,
        "murugan_event_id": murugan.id if murugan else None,
        "murugan_amount": murugan.amount if murugan else None,
        "murugan_due": murugan.nominal_date if murugan else None,
        "murugan_day": business_day(org, murugan.nominal_date) if murugan else None,
    }
