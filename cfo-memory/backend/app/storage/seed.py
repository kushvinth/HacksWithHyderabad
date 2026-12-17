from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from app.finance.engine import InvoiceRecord, LedgerTx, RecurringItem
from app.memory.hindsight_client import HindsightAdapter
from app.storage.repository import TenantState, TenantStore

DEMO_TENANT_ID = "msme_demo"
DEMO_AS_OF_DATE = date(2026, 12, 17)


@dataclass(frozen=True)
class ReplayEvent:
    """Single chronological business event for anti-leakage Hindsight replay evaluation."""

    event_id: str
    event_date: date
    event_type: Literal[
        "ledger_tx",
        "invoice_issued",
        "payment_received",
        "dispute_flagged",
        "behavior_learned",
        "owner_decision",
        "outcome_verified",
        "fact_superseded",
    ]
    counterparty: str
    record_id: str
    summary: str
    amount: Decimal
    expected_delay_days: int = 0
    disputed: bool = False
    fact_key: str | None = None
    memory_content: str | None = None
    ground_truth_realized_date: date | None = None


CHRONOLOGICAL_REPLAY_EVENTS: tuple[ReplayEvent, ...] = (
    ReplayEvent(
        event_id="evt_01",
        event_date=date(2026, 1, 5),
        event_type="invoice_issued",
        counterparty="Apex Retail",
        record_id="INV-072",
        summary="Issued Jan invoice INV-072 to Apex Retail (Net-30 due 2026-02-04)",
        amount=Decimal("118000.00"),
        expected_delay_days=10,
        ground_truth_realized_date=date(2026, 2, 14),
    ),
    ReplayEvent(
        event_id="evt_02",
        event_date=date(2026, 1, 18),
        event_type="ledger_tx",
        counterparty="Metro Mart",
        record_id="tx_01",
        summary="Received Metro Mart Jan precision components retainer",
        amount=Decimal("145000.00"),
    ),
    ReplayEvent(
        event_id="evt_03",
        event_date=date(2026, 2, 5),
        event_type="ledger_tx",
        counterparty="Payroll & Ops",
        record_id="tx_02",
        summary="Paid Feb shop-floor payroll and Bengaluru unit rent",
        amount=Decimal("-120000.00"),
    ),
    ReplayEvent(
        event_id="evt_04",
        event_date=date(2026, 2, 14),
        event_type="payment_received",
        counterparty="Apex Retail",
        record_id="INV-072",
        summary="Apex Retail settled INV-072 10 days after Net-30 due date",
        amount=Decimal("118000.00"),
        expected_delay_days=10,
        fact_key="customer:Apex Retail:delay",
        memory_content="Apex Retail settled INV-072 10 days after Net-30 due date during Q1 2026.",
        ground_truth_realized_date=date(2026, 2, 14),
    ),
    ReplayEvent(
        event_id="evt_05",
        event_date=date(2026, 3, 2),
        event_type="invoice_issued",
        counterparty="Apex Retail",
        record_id="INV-081",
        summary="Issued Mar invoice INV-081 to Apex Retail (Net-30 due 2026-04-01)",
        amount=Decimal("118000.00"),
        expected_delay_days=10,
        ground_truth_realized_date=date(2026, 4, 11),
    ),
    ReplayEvent(
        event_id="evt_06",
        event_date=date(2026, 3, 19),
        event_type="ledger_tx",
        counterparty="Metro Mart",
        record_id="tx_04",
        summary="Received Metro Mart Mar retainer receipt",
        amount=Decimal("145000.00"),
    ),
    ReplayEvent(
        event_id="evt_07",
        event_date=date(2026, 4, 4),
        event_type="ledger_tx",
        counterparty="GST & Vendors",
        record_id="tx_05",
        summary="Settled Q1 GST remittance and vendor tooling bills",
        amount=Decimal("-135000.00"),
    ),
    ReplayEvent(
        event_id="evt_08",
        event_date=date(2026, 4, 11),
        event_type="behavior_learned",
        counterparty="Apex Retail",
        record_id="INV-081",
        summary="Confirmed Apex Retail Q1-Q2 10-day delay pattern on INV-081",
        amount=Decimal("118000.00"),
        expected_delay_days=10,
        fact_key="customer:Apex Retail:delay",
        memory_content="Apex Retail typically pays 10 days after Net-30 due date per Q1-Q2 2026 settlement logs.",
        ground_truth_realized_date=date(2026, 4, 11),
    ),
    ReplayEvent(
        event_id="evt_09",
        event_date=date(2026, 5, 4),
        event_type="invoice_issued",
        counterparty="Zenith Logistics",
        record_id="INV-084",
        summary="Issued May invoice INV-084 to Zenith Logistics (due 2026-06-03)",
        amount=Decimal("85000.00"),
        expected_delay_days=0,
        ground_truth_realized_date=date(2026, 6, 3),
    ),
    ReplayEvent(
        event_id="evt_10",
        event_date=date(2026, 5, 15),
        event_type="ledger_tx",
        counterparty="Metro Mart",
        record_id="tx_06",
        summary="Received Metro Mart May retainer and Q2 dispatch settlement",
        amount=Decimal("160000.00"),
    ),
    ReplayEvent(
        event_id="evt_11",
        event_date=date(2026, 6, 3),
        event_type="payment_received",
        counterparty="Zenith Logistics",
        record_id="INV-084",
        summary="Zenith Logistics paid INV-084 on time after PO verification",
        amount=Decimal("85000.00"),
        expected_delay_days=0,
        ground_truth_realized_date=date(2026, 6, 3),
    ),
    ReplayEvent(
        event_id="evt_12",
        event_date=date(2026, 6, 20),
        event_type="owner_decision",
        counterparty="Cloud GPU Host",
        record_id="BILL-180",
        summary="Owner approved 50% discretionary Cloud GPU Host deferral during June cash crunch",
        amount=Decimal("142000.00"),
        fact_key="vendor:Cloud GPU Host:stretch_rule",
        memory_content="Owner approved splitting discretionary Cloud GPU Host AP bills (50% deferred by 21 days) without penalty.",
    ),
    ReplayEvent(
        event_id="evt_13",
        event_date=date(2026, 7, 18),
        event_type="ledger_tx",
        counterparty="Metro Mart",
        record_id="tx_08",
        summary="Received Metro Mart July expanded retainer",
        amount=Decimal("175000.00"),
    ),
    ReplayEvent(
        event_id="evt_14",
        event_date=date(2026, 8, 8),
        event_type="invoice_issued",
        counterparty="Apex Retail",
        record_id="INV-088",
        summary="Issued Aug invoice INV-088 to Apex Retail (Net-30 due 2026-09-07)",
        amount=Decimal("118000.00"),
        expected_delay_days=18,
        ground_truth_realized_date=date(2026, 9, 25),
    ),
    ReplayEvent(
        event_id="evt_15",
        event_date=date(2026, 8, 12),
        event_type="ledger_tx",
        counterparty="Payroll & Raw Materials",
        record_id="tx_09",
        summary="Paid August payroll and CNC alloy procurement",
        amount=Decimal("-155000.00"),
    ),
    ReplayEvent(
        event_id="evt_16",
        event_date=date(2026, 9, 25),
        event_type="fact_superseded",
        counterparty="Apex Retail",
        record_id="INV-088",
        summary="Apex Retail settled INV-088 18 days late post-GST cycle change (supersedes 10-day rule)",
        amount=Decimal("118000.00"),
        expected_delay_days=18,
        fact_key="customer:Apex Retail:delay",
        memory_content="Apex Retail shifted to an 18-day post-due-date settlement cycle after their July 2026 GST reconciliation update; expect payment 18 days late.",
        ground_truth_realized_date=date(2026, 9, 25),
    ),
    ReplayEvent(
        event_id="evt_17",
        event_date=date(2026, 10, 5),
        event_type="invoice_issued",
        counterparty="Apex Retail",
        record_id="INV-095",
        summary="Issued Oct invoice INV-095 to Apex Retail (due 2026-11-04)",
        amount=Decimal("118000.00"),
        expected_delay_days=18,
        ground_truth_realized_date=date(2026, 11, 22),
    ),
    ReplayEvent(
        event_id="evt_18",
        event_date=date(2026, 10, 6),
        event_type="invoice_issued",
        counterparty="Zenith Logistics",
        record_id="INV-104",
        summary="Issued Oct invoice INV-104 to Zenith Logistics (due 2026-11-05)",
        amount=Decimal("85000.00"),
        disputed=True,
    ),
    ReplayEvent(
        event_id="evt_19",
        event_date=date(2026, 10, 14),
        event_type="ledger_tx",
        counterparty="Payroll & TDS",
        record_id="tx_11",
        summary="Paid October payroll and statutory TDS remittance",
        amount=Decimal("-168000.00"),
    ),
    ReplayEvent(
        event_id="evt_20",
        event_date=date(2026, 11, 7),
        event_type="invoice_issued",
        counterparty="Apex Retail",
        record_id="INV-101",
        summary="Issued Nov invoice INV-101 to Apex Retail (due 2026-12-07)",
        amount=Decimal("118000.00"),
        expected_delay_days=18,
        ground_truth_realized_date=date(2026, 12, 25),
    ),
    ReplayEvent(
        event_id="evt_21",
        event_date=date(2026, 11, 12),
        event_type="dispute_flagged",
        counterparty="Zenith Logistics",
        record_id="INV-104",
        summary="Zenith Logistics placed INV-104 on Missing PO / quality hold",
        amount=Decimal("85000.00"),
        disputed=True,
        fact_key="invoice:INV-104:dispute",
        memory_content="Zenith Logistics flagged INV-104 (INR 85000.00) under Missing PO / quality hold; exclude from cash inflows until resolved.",
    ),
    ReplayEvent(
        event_id="evt_22",
        event_date=date(2026, 11, 22),
        event_type="outcome_verified",
        counterparty="Apex Retail",
        record_id="INV-095",
        summary="Verified Apex Retail settled INV-095 exactly 18 days after due date",
        amount=Decimal("118000.00"),
        expected_delay_days=18,
        ground_truth_realized_date=date(2026, 11, 22),
    ),
    ReplayEvent(
        event_id="evt_23",
        event_date=date(2026, 12, 5),
        event_type="invoice_issued",
        counterparty="Cloud GPU Host",
        record_id="BILL-204",
        summary="Received discretionary Cloud GPU Host bill BILL-204 (due 2027-01-04)",
        amount=Decimal("177000.00"),
    ),
    ReplayEvent(
        event_id="evt_24",
        event_date=date(2026, 12, 12),
        event_type="ledger_tx",
        counterparty="Payroll & Cloud Ops",
        record_id="tx_14",
        summary="Paid December mid-month payroll & cloud adjustment",
        amount=Decimal("-29400.00"),
    ),
)


def seed_msme_demo(store: TenantStore, hindsight: HindsightAdapter) -> TenantState:
    """Populate `msme_demo` with 12-month Indian MSME transactions, invoices, and Hindsight episodes."""
    transactions = [
        LedgerTx("tx_01", DEMO_TENANT_ID, date(2026, 1, 18), Decimal("145000.00"), "INR", "Metro Mart Jan retainer"),
        LedgerTx("tx_02", DEMO_TENANT_ID, date(2026, 2, 5), Decimal("-120000.00"), "INR", "Feb payroll & unit rent"),
        LedgerTx("tx_03", DEMO_TENANT_ID, date(2026, 2, 22), Decimal("118000.00"), "INR", "Apex Retail INV-072 settlement"),
        LedgerTx("tx_04", DEMO_TENANT_ID, date(2026, 3, 19), Decimal("145000.00"), "INR", "Metro Mart Mar retainer"),
        LedgerTx("tx_05", DEMO_TENANT_ID, date(2026, 4, 4), Decimal("-135000.00"), "INR", "Q1 GST & tooling vendor settlement"),
        LedgerTx("tx_06", DEMO_TENANT_ID, date(2026, 5, 15), Decimal("160000.00"), "INR", "Metro Mart & Zenith Q2 receipts"),
        LedgerTx("tx_07", DEMO_TENANT_ID, date(2026, 6, 20), Decimal("-142000.00"), "INR", "June payroll & Cloud GPU Host"),
        LedgerTx("tx_08", DEMO_TENANT_ID, date(2026, 7, 18), Decimal("175000.00"), "INR", "Metro Mart July retainer"),
        LedgerTx("tx_09", DEMO_TENANT_ID, date(2026, 8, 12), Decimal("-155000.00"), "INR", "Aug payroll & alloy procurement"),
        LedgerTx("tx_10", DEMO_TENANT_ID, date(2026, 9, 25), Decimal("118000.00"), "INR", "Apex Retail INV-088 late settlement"),
        LedgerTx("tx_11", DEMO_TENANT_ID, date(2026, 10, 14), Decimal("-168000.00"), "INR", "Oct payroll & statutory TDS"),
        LedgerTx("tx_12", DEMO_TENANT_ID, date(2026, 11, 16), Decimal("190000.00"), "INR", "Metro Mart Nov retainer"),
        LedgerTx("tx_13", DEMO_TENANT_ID, date(2026, 11, 28), Decimal("-169620.00"), "INR", "Nov raw materials & freight"),
        LedgerTx("tx_14", DEMO_TENANT_ID, date(2026, 12, 12), Decimal("-29400.00"), "INR", "Monthly payroll & cloud adjustment"),
    ]

    invoices = [
        # Settled historical invoices (2026-01 to 2026-11)
        InvoiceRecord(
            invoice_id="INV-072",
            tenant_id=DEMO_TENANT_ID,
            direction="AR",
            counterparty="Apex Retail",
            issue_date=date(2026, 1, 5),
            due_date=date(2026, 2, 4),
            subtotal=Decimal("100000.00"),
            tax=Decimal("18000.00"),
            total=Decimal("118000.00"),
            paid_amount=Decimal("118000.00"),
            behavioral_delay_days=10,
        ),
        InvoiceRecord(
            invoice_id="INV-081",
            tenant_id=DEMO_TENANT_ID,
            direction="AR",
            counterparty="Apex Retail",
            issue_date=date(2026, 3, 2),
            due_date=date(2026, 4, 1),
            subtotal=Decimal("100000.00"),
            tax=Decimal("18000.00"),
            total=Decimal("118000.00"),
            paid_amount=Decimal("118000.00"),
            behavioral_delay_days=10,
        ),
        InvoiceRecord(
            invoice_id="INV-084",
            tenant_id=DEMO_TENANT_ID,
            direction="AR",
            counterparty="Zenith Logistics",
            issue_date=date(2026, 5, 4),
            due_date=date(2026, 6, 3),
            subtotal=Decimal("72033.90"),
            tax=Decimal("12966.10"),
            total=Decimal("85000.00"),
            paid_amount=Decimal("85000.00"),
        ),
        InvoiceRecord(
            invoice_id="INV-088",
            tenant_id=DEMO_TENANT_ID,
            direction="AR",
            counterparty="Apex Retail",
            issue_date=date(2026, 8, 8),
            due_date=date(2026, 9, 7),
            subtotal=Decimal("100000.00"),
            tax=Decimal("18000.00"),
            total=Decimal("118000.00"),
            paid_amount=Decimal("118000.00"),
            behavioral_delay_days=18,
        ),
        InvoiceRecord(
            invoice_id="INV-095",
            tenant_id=DEMO_TENANT_ID,
            direction="AR",
            counterparty="Apex Retail",
            issue_date=date(2026, 10, 5),
            due_date=date(2026, 11, 4),
            subtotal=Decimal("100000.00"),
            tax=Decimal("18000.00"),
            total=Decimal("118000.00"),
            paid_amount=Decimal("118000.00"),
            behavioral_delay_days=18,
        ),
        # Open AR & AP invoices driving the 13-week survival forecast
        InvoiceRecord(
            invoice_id="INV-101",
            tenant_id=DEMO_TENANT_ID,
            direction="AR",
            counterparty="Apex Retail",
            issue_date=date(2026, 11, 7),
            due_date=date(2026, 12, 7),
            subtotal=Decimal("100000.00"),
            tax=Decimal("18000.00"),
            total=Decimal("118000.00"),
            behavioral_delay_days=18,
        ),
        InvoiceRecord(
            invoice_id="INV-104",
            tenant_id=DEMO_TENANT_ID,
            direction="AR",
            counterparty="Zenith Logistics",
            issue_date=date(2026, 10, 6),
            due_date=date(2026, 11, 5),
            subtotal=Decimal("72033.90"),
            tax=Decimal("12966.10"),
            total=Decimal("85000.00"),
            disputed=True,
            dispute_reason="Missing PO / quality hold",
        ),
        InvoiceRecord(
            invoice_id="BILL-204",
            tenant_id=DEMO_TENANT_ID,
            direction="AP",
            counterparty="Cloud GPU Host",
            issue_date=date(2026, 12, 5),
            due_date=date(2027, 1, 4),
            subtotal=Decimal("150000.00"),
            tax=Decimal("27000.00"),
            total=Decimal("177000.00"),
            discretionary=True,
        ),
        InvoiceRecord(
            invoice_id="BILL-205",
            tenant_id=DEMO_TENANT_ID,
            direction="AP",
            counterparty="GST & Statutory Ops",
            issue_date=date(2026, 12, 14),
            due_date=date(2027, 1, 5),
            subtotal=Decimal("91000.00"),
            tax=Decimal("0.00"),
            total=Decimal("91000.00"),
            discretionary=False,
        ),
    ]

    recurring = [
        RecurringItem(
            item_id="REC-1",
            tenant_id=DEMO_TENANT_ID,
            label="Payroll & Ops",
            direction="OUT",
            amount=Decimal("185000.00"),
            cadence_days=30,
            next_date=date(2026, 12, 29),
            currency="INR",
            discretionary=False,
        ),
        RecurringItem(
            item_id="REC-2",
            tenant_id=DEMO_TENANT_ID,
            label="Metro Mart Monthly Retainer",
            direction="IN",
            amount=Decimal("190000.00"),
            cadence_days=30,
            next_date=date(2027, 1, 14),
            currency="INR",
            discretionary=False,
        ),
    ]

    state = TenantState(
        tenant_id=DEMO_TENANT_ID,
        business_name="Kaveri Precision Components Pvt Ltd",
        opening_cash=Decimal("251000.00"),
        currency="INR",
        as_of_date=DEMO_AS_OF_DATE,
        min_cash_reserve=Decimal("100000.00"),
        transactions=transactions,
        invoices=invoices,
        recurring=recurring,
        approvals=[
            {
                "action_id": "act_hist_180",
                "kind": "stretch_discretionary_ap",
                "title": "Split June Cloud GPU Host bill (50% deferred 21d)",
                "status": "approved",
                "expected_cash_impact": "71000.00",
                "rationale": "Preserved payroll buffer with zero vendor late-fee penalty.",
            }
        ],
        audit_log=[
            {
                "actor": "seed",
                "tool_name": "seed_msme_demo",
                "summary": "Initialized msme_demo with 2026-01..2026-12 ledger and Hindsight memory",
            }
        ],
    )
    store.save_tenant(state)

    # Seed Hindsight episodes (including stale-fact superseding on Apex Retail)
    hindsight.retain(
        tenant_id=DEMO_TENANT_ID,
        content="Apex Retail typically pays 10 days after Net-30 due date per Q1-Q2 2026 settlement logs.",
        source_record_ids=["INV-072", "INV-081"],
        metadata={"kind": "customer_behavior", "counterparty": "Apex Retail", "period": "2026-Q1-Q2"},
        fact_key="customer:Apex Retail:delay",
    )
    hindsight.retain(
        tenant_id=DEMO_TENANT_ID,
        content="Apex Retail shifted to an 18-day post-due-date settlement cycle after July 2026 GST reconciliation; expect INV-101 payment 18 days late.",
        source_record_ids=["INV-088", "INV-095"],
        metadata={"kind": "customer_behavior", "counterparty": "Apex Retail", "delay_days": "18"},
        fact_key="customer:Apex Retail:delay",
    )
    hindsight.retain(
        tenant_id=DEMO_TENANT_ID,
        content="Zenith Logistics flagged INV-104 (INR 85000.00) under Missing PO / quality hold; exclude from expected cash inflows until resolved.",
        source_record_ids=["INV-104"],
        metadata={"kind": "dispute", "counterparty": "Zenith Logistics"},
        fact_key="invoice:INV-104:dispute",
    )
    hindsight.retain(
        tenant_id=DEMO_TENANT_ID,
        content="Owner previously approved splitting discretionary Cloud GPU Host AP bills (50% deferred 21 days) during tight cash weeks without vendor penalty.",
        source_record_ids=["BILL-180", "BILL-204"],
        metadata={"kind": "owner_decision", "counterparty": "Cloud GPU Host"},
        fact_key="vendor:Cloud GPU Host:stretch_rule",
    )
    hindsight.retain(
        tenant_id=DEMO_TENANT_ID,
        content="Owner policy: Payroll & Ops (REC-1) and GST statutory filings (BILL-205) are never deferred; prioritize AR collection or discretionary GPU deferral first.",
        source_record_ids=["REC-1", "BILL-205"],
        metadata={"kind": "owner_policy", "priority": "statutory"},
        fact_key="policy:payroll_gst:priority",
    )
    hindsight.retain(
        tenant_id=DEMO_TENANT_ID,
        content="Metro Mart settles monthly precision-component retainers reliably around the 14th-18th of each month.",
        source_record_ids=["REC-2"],
        metadata={"kind": "customer_behavior", "counterparty": "Metro Mart"},
        fact_key="customer:Metro Mart:retainer",
    )

    return state
