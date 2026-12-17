export type CurrencyString = string;

export type DataMode = "live" | "offline";

export interface ArAging {
  current: CurrencyString;
  "1_30_days": CurrencyString;
  "31_60_days": CurrencyString;
  "61_plus_days": CurrencyString;
  total: CurrencyString;
}

export interface WeekProjection {
  week: number;
  week_start: string;
  week_end: string;
  opening_cash: CurrencyString;
  inflows: CurrencyString;
  outflows: CurrencyString;
  net_change: CurrencyString;
  closing_cash: CurrencyString;
}

export interface ScenarioData {
  first_shortfall_week: number | null;
  lowest_closing_cash: CurrencyString;
  min_cash_reserve?: CurrencyString;
  weeks: WeekProjection[];
}

export interface DisputeItem {
  invoice_id: string;
  counterparty: string;
  outstanding: CurrencyString;
  dispute_reason: string;
}

export interface CollectibleItem {
  invoice_id: string;
  counterparty: string;
  outstanding: CurrencyString;
  behavioral_delay_days: number;
  due_date: string;
}

export interface MemoryEpisode {
  content: string;
  source_record_ids: string[];
  fact_key: string;
  superseded: boolean;
  timestamp?: string;
}

export interface CompareResponse {
  tenant_id: string;
  as_of_date: string;
  currency: string;
  cash_position: CurrencyString;
  min_cash_reserve?: CurrencyString;
  ar_aging: ArAging;
  without_memory: ScenarioData;
  with_memory: ScenarioData;
  dispute_queue: DisputeItem[];
  overdue_collectible: CollectibleItem[];
  memory_evidence: MemoryEpisode[];
}

export type PlaybookKind =
  | "voip_p2p_call"
  | "early_pay_discount"
  | "stretch_discretionary_ap";

export type ApprovalStatus = "pending_approval" | "approved" | "rejected";

export interface PlaybookItem {
  action_id: string;
  kind: PlaybookKind;
  title: string;
  rationale: string;
  expected_impact: CurrencyString;
  projected_lowest_cash: CurrencyString;
  status: ApprovalStatus;
  requires_human_approval: boolean;
  memory_note: string;
}

export interface PlaybooksResponse {
  tenant_id: string;
  baseline_lowest_cash: CurrencyString;
  playbooks: PlaybookItem[];
}

export interface ApprovalDecisionRequest {
  decision: "approved" | "rejected";
  rationale: string;
}

export interface ApprovalDecisionResponse {
  tenant_id: string;
  action_id: string;
  status: ApprovalStatus;
  rationale?: string;
  retained_episode?: MemoryEpisode;
}

export interface VoipSimulateP2PRequest {
  invoice_id: string;
  promised_date: string;
  payment_rule: string;
  approved_by_human: boolean;
}

export interface VoipSimulateP2PResponse {
  tenant_id: string;
  compare: CompareResponse;
  retained_episode: MemoryEpisode;
}

export interface ReplayPolicyMetrics {
  shortfall_detection_rate?: number;
  early_warning_accuracy?: number;
  mae_inr?: CurrencyString;
  false_safe_weeks?: number;
  avg_lead_days?: number;
  shortfalls_caught?: number;
  total_shortfalls?: number;
}

export interface ReplayEvalResponse {
  tenant_id: string;
  events_evaluated?: number;
  total_events?: number;
  leakage_violations?: number;
  anti_leakage_verified?: boolean;
  stateless_baseline: ReplayPolicyMetrics;
  hindsight_candidate: ReplayPolicyMetrics;
  summary?: string;
}

export const DEFAULT_TENANT_ID = "msme_demo";
export const DEFAULT_MIN_CASH_RESERVE = 100000;

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000"
).replace(/\/$/, "");

export function toAmount(value: CurrencyString | number | undefined | null): number {
  if (typeof value === "number") {
    return Number.isFinite(value) ? value : 0;
  }
  if (!value) {
    return 0;
  }
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

export function formatINR(value: CurrencyString | number | undefined | null): string {
  const num = toAmount(value);
  const abs = Math.abs(num);
  const formatted = abs.toLocaleString("en-IN", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  });
  return num < 0 ? `-₹${formatted}` : `₹${formatted}`;
}

export function formatINRCompact(value: CurrencyString | number | undefined | null): string {
  const num = toAmount(value);
  const sign = num < 0 ? "-" : "";
  const abs = Math.abs(num);
  if (abs >= 100000) {
    return `${sign}₹${(abs / 100000).toFixed(2)}L`;
  }
  if (abs >= 1000) {
    return `${sign}₹${(abs / 1000).toFixed(0)}k`;
  }
  return `${sign}₹${abs.toFixed(0)}`;
}

const WITHOUT_MEMORY_WEEKS: WeekProjection[] = [
  {
    week: 1,
    week_start: "2026-12-17",
    week_end: "2026-12-23",
    opening_cash: "382980.00",
    inflows: "118000.00",
    outflows: "0.00",
    net_change: "118000.00",
    closing_cash: "500980.00",
  },
  {
    week: 2,
    week_start: "2026-12-24",
    week_end: "2026-12-30",
    opening_cash: "500980.00",
    inflows: "0.00",
    outflows: "185000.00",
    net_change: "-185000.00",
    closing_cash: "315980.00",
  },
  {
    week: 3,
    week_start: "2026-12-31",
    week_end: "2027-01-06",
    opening_cash: "315980.00",
    inflows: "0.00",
    outflows: "150000.00",
    net_change: "-150000.00",
    closing_cash: "165980.00",
  },
  {
    week: 4,
    week_start: "2027-01-07",
    week_end: "2027-01-13",
    opening_cash: "165980.00",
    inflows: "64000.00",
    outflows: "27000.00",
    net_change: "37000.00",
    closing_cash: "202980.00",
  },
  {
    week: 5,
    week_start: "2027-01-14",
    week_end: "2027-01-20",
    opening_cash: "202980.00",
    inflows: "95000.00",
    outflows: "42000.00",
    net_change: "53000.00",
    closing_cash: "255980.00",
  },
  {
    week: 6,
    week_start: "2027-01-21",
    week_end: "2027-01-27",
    opening_cash: "255980.00",
    inflows: "110000.00",
    outflows: "35000.00",
    net_change: "75000.00",
    closing_cash: "330980.00",
  },
  {
    week: 7,
    week_start: "2027-01-28",
    week_end: "2027-02-03",
    opening_cash: "330980.00",
    inflows: "45000.00",
    outflows: "185000.00",
    net_change: "-140000.00",
    closing_cash: "190980.00",
  },
  {
    week: 8,
    week_start: "2027-02-04",
    week_end: "2027-02-10",
    opening_cash: "190980.00",
    inflows: "125000.00",
    outflows: "48000.00",
    net_change: "77000.00",
    closing_cash: "267980.00",
  },
  {
    week: 9,
    week_start: "2027-02-11",
    week_end: "2027-02-17",
    opening_cash: "267980.00",
    inflows: "82000.00",
    outflows: "32000.00",
    net_change: "50000.00",
    closing_cash: "317980.00",
  },
  {
    week: 10,
    week_start: "2027-02-18",
    week_end: "2027-02-24",
    opening_cash: "317980.00",
    inflows: "90000.00",
    outflows: "44000.00",
    net_change: "46000.00",
    closing_cash: "363980.00",
  },
  {
    week: 11,
    week_start: "2027-02-25",
    week_end: "2027-03-03",
    opening_cash: "363980.00",
    inflows: "40000.00",
    outflows: "185000.00",
    net_change: "-145000.00",
    closing_cash: "218980.00",
  },
  {
    week: 12,
    week_start: "2027-03-04",
    week_end: "2027-03-10",
    opening_cash: "218980.00",
    inflows: "130000.00",
    outflows: "38000.00",
    net_change: "92000.00",
    closing_cash: "310980.00",
  },
  {
    week: 13,
    week_start: "2027-03-11",
    week_end: "2027-03-17",
    opening_cash: "310980.00",
    inflows: "105000.00",
    outflows: "35000.00",
    net_change: "70000.00",
    closing_cash: "380980.00",
  },
];

const WITH_MEMORY_WEEKS: WeekProjection[] = [
  {
    week: 1,
    week_start: "2026-12-17",
    week_end: "2026-12-23",
    opening_cash: "382980.00",
    inflows: "0.00",
    outflows: "0.00",
    net_change: "0.00",
    closing_cash: "382980.00",
  },
  {
    week: 2,
    week_start: "2026-12-24",
    week_end: "2026-12-30",
    opening_cash: "382980.00",
    inflows: "0.00",
    outflows: "185000.00",
    net_change: "-185000.00",
    closing_cash: "197980.00",
  },
  {
    week: 3,
    week_start: "2026-12-31",
    week_end: "2027-01-06",
    opening_cash: "197980.00",
    inflows: "0.00",
    outflows: "150000.00",
    net_change: "-150000.00",
    closing_cash: "47980.00",
  },
  {
    week: 4,
    week_start: "2027-01-07",
    week_end: "2027-01-13",
    opening_cash: "47980.00",
    inflows: "64000.00",
    outflows: "27000.00",
    net_change: "37000.00",
    closing_cash: "84980.00",
  },
  {
    week: 5,
    week_start: "2027-01-14",
    week_end: "2027-01-20",
    opening_cash: "84980.00",
    inflows: "213000.00",
    outflows: "42000.00",
    net_change: "171000.00",
    closing_cash: "255980.00",
  },
  {
    week: 6,
    week_start: "2027-01-21",
    week_end: "2027-01-27",
    opening_cash: "255980.00",
    inflows: "110000.00",
    outflows: "35000.00",
    net_change: "75000.00",
    closing_cash: "330980.00",
  },
  {
    week: 7,
    week_start: "2027-01-28",
    week_end: "2027-02-03",
    opening_cash: "330980.00",
    inflows: "45000.00",
    outflows: "185000.00",
    net_change: "-140000.00",
    closing_cash: "190980.00",
  },
  {
    week: 8,
    week_start: "2027-02-04",
    week_end: "2027-02-10",
    opening_cash: "190980.00",
    inflows: "125000.00",
    outflows: "48000.00",
    net_change: "77000.00",
    closing_cash: "267980.00",
  },
  {
    week: 9,
    week_start: "2027-02-11",
    week_end: "2027-02-17",
    opening_cash: "267980.00",
    inflows: "82000.00",
    outflows: "32000.00",
    net_change: "50000.00",
    closing_cash: "317980.00",
  },
  {
    week: 10,
    week_start: "2027-02-18",
    week_end: "2027-02-24",
    opening_cash: "317980.00",
    inflows: "90000.00",
    outflows: "44000.00",
    net_change: "46000.00",
    closing_cash: "363980.00",
  },
  {
    week: 11,
    week_start: "2027-02-25",
    week_end: "2027-03-03",
    opening_cash: "363980.00",
    inflows: "40000.00",
    outflows: "185000.00",
    net_change: "-145000.00",
    closing_cash: "218980.00",
  },
  {
    week: 12,
    week_start: "2027-03-04",
    week_end: "2027-03-10",
    opening_cash: "218980.00",
    inflows: "130000.00",
    outflows: "38000.00",
    net_change: "92000.00",
    closing_cash: "310980.00",
  },
  {
    week: 13,
    week_start: "2027-03-11",
    week_end: "2027-03-17",
    opening_cash: "310980.00",
    inflows: "105000.00",
    outflows: "35000.00",
    net_change: "70000.00",
    closing_cash: "380980.00",
  },
];

export interface OfflineDemoBundle {
  compare: CompareResponse;
  playbooks: PlaybooksResponse;
  replay: ReplayEvalResponse;
}

export const OFFLINE_DEMO_STATE: OfflineDemoBundle = {
  compare: {
    tenant_id: DEFAULT_TENANT_ID,
    as_of_date: "2026-12-17",
    currency: "INR",
    cash_position: "382980.00",
    min_cash_reserve: "100000.00",
    ar_aging: {
      current: "0.00",
      "1_30_days": "118000.00",
      "31_60_days": "85000.00",
      "61_plus_days": "0.00",
      total: "203000.00",
    },
    without_memory: {
      first_shortfall_week: null,
      lowest_closing_cash: "165980.00",
      min_cash_reserve: "100000.00",
      weeks: WITHOUT_MEMORY_WEEKS,
    },
    with_memory: {
      first_shortfall_week: 3,
      lowest_closing_cash: "47980.00",
      min_cash_reserve: "100000.00",
      weeks: WITH_MEMORY_WEEKS,
    },
    dispute_queue: [
      {
        invoice_id: "INV-104",
        counterparty: "Zenith Logistics",
        outstanding: "85000.00",
        dispute_reason: "Missing PO / quality hold",
      },
    ],
    overdue_collectible: [
      {
        invoice_id: "INV-101",
        counterparty: "Apex Retail",
        outstanding: "118000.00",
        behavioral_delay_days: 18,
        due_date: "2026-12-07",
      },
    ],
    memory_evidence: [
      {
        content:
          "Apex Retail settled prior GST invoices 18 days after nominal Net-30 due date unless treasury places a pre-cycle follow-up call.",
        source_record_ids: ["INV-088", "INV-094"],
        fact_key: "customer:Apex Retail:delay",
        superseded: false,
        timestamp: "2026-11-18T10:15:00Z",
      },
      {
        content:
          "Apex Retail accounts payable processes vendor batches only on the 15th of the following month after GST reconciliation.",
        source_record_ids: ["CALL-042", "INV-094"],
        fact_key: "customer:Apex Retail:payment_rule",
        superseded: false,
        timestamp: "2026-11-19T14:30:00Z",
      },
      {
        content:
          "Zenith Logistics INV-104 (₹85,000) flagged under Missing PO / quality hold — excluded from collectible inflows until dispatch memo clears.",
        source_record_ids: ["INV-104", "EMAIL-311"],
        fact_key: "customer:Zenith Logistics:dispute",
        superseded: false,
        timestamp: "2026-12-10T09:05:00Z",
      },
      {
        content:
          "Earlier Q1 assumption that Apex Retail settles within Net-30 window (superseded by Q3–Q4 ledger settlement history).",
        source_record_ids: ["INV-041"],
        fact_key: "customer:Apex Retail:delay",
        superseded: true,
        timestamp: "2026-04-02T11:00:00Z",
      },
    ],
  },
  playbooks: {
    tenant_id: DEFAULT_TENANT_ID,
    baseline_lowest_cash: "47980.00",
    playbooks: [
      {
        action_id: "act_voip_101",
        kind: "voip_p2p_call",
        title: "VoIP P2P Call · Apex Retail (INV-101)",
        rationale:
          "Secure an off-cycle Promise-to-Pay commitment for ₹1,18,000 before Week 2 payroll & Week 3 vendor outflow.",
        expected_impact: "118000.00",
        projected_lowest_cash: "165980.00",
        status: "pending_approval",
        requires_human_approval: true,
        memory_note:
          "Hindsight: Apex Retail honored 2 of 2 prior P2P commitments when contacted before the 25th.",
      },
      {
        action_id: "act_disc_101",
        kind: "early_pay_discount",
        title: "Offer 1.5% Early-Pay Rebate · INV-101",
        rationale:
          "Incentivize immediate NEFT release of ₹1,16,230 (net of ₹1,770 rebate) within 48 hours to restore Week 3 reserve.",
        expected_impact: "116230.00",
        projected_lowest_cash: "164210.00",
        status: "pending_approval",
        requires_human_approval: true,
        memory_note:
          "Hindsight: Founder previously approved 1.5% early-settlement rebates under ₹2,500 cost when reserve dropped below ₹1L.",
      },
      {
        action_id: "act_ap_204",
        kind: "stretch_discretionary_ap",
        title: "Stretch Discretionary AP · Cloud GPU Host (BILL-204)",
        rationale:
          "Defer 50% of discretionary compute billing (₹88,500) by 14 days without statutory penalty while AR clears.",
        expected_impact: "88500.00",
        projected_lowest_cash: "136480.00",
        status: "pending_approval",
        requires_human_approval: true,
        memory_note:
          "Hindsight: Cloud GPU Host accepted a 14-day split schedule in Aug 2026 with zero SLA impact.",
      },
    ],
  },
  replay: {
    tenant_id: DEFAULT_TENANT_ID,
    events_evaluated: 24,
    total_events: 24,
    leakage_violations: 0,
    anti_leakage_verified: true,
    stateless_baseline: {
      shortfall_detection_rate: 0.0,
      early_warning_accuracy: 0.25,
      mae_inr: "118000.00",
      false_safe_weeks: 4,
      avg_lead_days: 0,
      shortfalls_caught: 0,
      total_shortfalls: 3,
    },
    hindsight_candidate: {
      shortfall_detection_rate: 1.0,
      early_warning_accuracy: 0.92,
      mae_inr: "14500.00",
      false_safe_weeks: 0,
      avg_lead_days: 16,
      shortfalls_caught: 3,
      total_shortfalls: 3,
    },
    summary:
      "Across 24 chronological MSME events (2026-01 to 2026-12), Hindsight caught 3/3 cash troughs 16 days earlier with 0 future-data leaks.",
  },
};

export function cloneOfflineDemoState(): OfflineDemoBundle {
  return JSON.parse(JSON.stringify(OFFLINE_DEMO_STATE)) as OfflineDemoBundle;
}

export function applyOfflineDecision(
  bundle: OfflineDemoBundle,
  actionId: string,
  decision: "approved" | "rejected",
  rationale: string
): OfflineDemoBundle {
  const next = JSON.parse(JSON.stringify(bundle)) as OfflineDemoBundle;
  const target = next.playbooks.playbooks.find((p) => p.action_id === actionId);
  if (target) {
    target.status = decision;
  }
  next.compare.memory_evidence = [
    {
      content: `Human ${decision} playbook ${actionId}${target ? ` (${target.title})` : ""}: ${rationale}`,
      source_record_ids: [actionId],
      fact_key: `approval:${actionId}:decision`,
      superseded: false,
      timestamp: new Date().toISOString(),
    },
    ...next.compare.memory_evidence.map((ep) =>
      ep.fact_key === `approval:${actionId}:decision` ? {...ep, superseded: true} : ep
    ),
  ];
  return next;
}

export function applyOfflineVoipP2P(
  bundle: OfflineDemoBundle,
  payload: VoipSimulateP2PRequest
): OfflineDemoBundle {
  const next = JSON.parse(JSON.stringify(bundle)) as OfflineDemoBundle;
  const inv = next.compare.overdue_collectible.find(
    (item) => item.invoice_id === payload.invoice_id
  );
  const amount = inv ? toAmount(inv.outstanding) : 118000;
  if (inv) {
    // Promised date in Week 2 shifts behavioral delay from +18d to +11d
    inv.behavioral_delay_days = 11;
  }

  // Shift AR inflow from Week 5 back to Week 2 based on P2P commitment (2026-12-28)
  const weeks = next.compare.with_memory.weeks.map((w) => ({...w}));
  const week2 = weeks.find((w) => w.week === 2);
  const week5 = weeks.find((w) => w.week === 5);

  if (week2 && week5 && toAmount(week5.inflows) >= amount) {
    week2.inflows = (toAmount(week2.inflows) + amount).toFixed(2);
    week5.inflows = Math.max(0, toAmount(week5.inflows) - amount).toFixed(2);

    let runningCash = toAmount(weeks[0]?.opening_cash ?? next.compare.cash_position);
    let lowest = runningCash;
    let firstShortfall: number | null = null;
    const reserve = toAmount(next.compare.min_cash_reserve ?? DEFAULT_MIN_CASH_RESERVE);

    for (const w of weeks) {
      const inflow = toAmount(w.inflows);
      const outflow = toAmount(w.outflows);
      const net = inflow - outflow;
      const closing = runningCash + net;
      w.opening_cash = runningCash.toFixed(2);
      w.net_change = net.toFixed(2);
      w.closing_cash = closing.toFixed(2);
      if (closing < lowest) {
        lowest = closing;
      }
      if (closing < reserve && firstShortfall === null) {
        firstShortfall = w.week;
      }
      runningCash = closing;
    }

    next.compare.with_memory.weeks = weeks;
    next.compare.with_memory.lowest_closing_cash = lowest.toFixed(2);
    next.compare.with_memory.first_shortfall_week = firstShortfall;
    next.playbooks.baseline_lowest_cash = lowest.toFixed(2);
  }

  const voipPlaybook = next.playbooks.playbooks.find(
    (p) => p.kind === "voip_p2p_call"
  );
  if (voipPlaybook) {
    voipPlaybook.status = "approved";
  }

  const counterparty = inv?.counterparty ?? "Apex Retail";
  const factKey = `customer:${counterparty}:payment_rule`;

  next.compare.memory_evidence = [
    {
      content: `VoIP P2P verified (${payload.invoice_id}): ${counterparty} committed to ${payload.promised_date}. Rule updated: ${payload.payment_rule}.`,
      source_record_ids: [payload.invoice_id, "VOIP-P2P-SIM"],
      fact_key: factKey,
      superseded: false,
      timestamp: new Date().toISOString(),
    },
    ...next.compare.memory_evidence.map((ep) =>
      ep.fact_key === factKey ? {...ep, superseded: true} : ep
    ),
  ];

  return next;
}
