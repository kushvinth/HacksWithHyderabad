"use client";

import React, {useCallback, useEffect, useState} from "react";
import CashTroughChart from "../components/CashTroughChart";
import MemoryEvidence from "../components/MemoryEvidence";
import PlaybookQueue from "../components/PlaybookQueue";
import {
  API_BASE_URL,
  ApprovalDecisionResponse,
  CompareResponse,
  DEFAULT_MIN_CASH_RESERVE,
  DEFAULT_TENANT_ID,
  DataMode,
  OfflineDemoBundle,
  PlaybooksResponse,
  ReplayEvalResponse,
  VoipSimulateP2PRequest,
  VoipSimulateP2PResponse,
  applyOfflineDecision,
  applyOfflineVoipP2P,
  cloneOfflineDemoState,
  formatINR,
  toAmount,
} from "../lib/types";

function formatPct(value: number | undefined): string {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "—";
  }
  const normalized = value <= 1 ? value * 100 : value;
  return `${Math.round(normalized)}%`;
}

export default function HomePage() {
  const [bundle, setBundle] = useState<OfflineDemoBundle>(() => cloneOfflineDemoState());
  const [mode, setMode] = useState<DataMode>("offline");
  const [loading, setLoading] = useState<boolean>(true);
  const [pendingActionId, setPendingActionId] = useState<string | null>(null);
  const [voipBusy, setVoipBusy] = useState<boolean>(false);
  const [statusNotice, setStatusNotice] = useState<{
    tone: "info" | "success" | "danger";
    message: string;
  } | null>(null);

  const loadFromBackend = useCallback(async () => {
    setLoading(true);
    try {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 3500);

      const [compareRes, playbooksRes, replayRes] = await Promise.all([
        fetch(`${API_BASE_URL}/api/v1/tenants/${DEFAULT_TENANT_ID}/compare`, {
          signal: controller.signal,
          cache: "no-store",
        }),
        fetch(`${API_BASE_URL}/api/v1/tenants/${DEFAULT_TENANT_ID}/playbooks`, {
          signal: controller.signal,
          cache: "no-store",
        }),
        fetch(`${API_BASE_URL}/api/v1/tenants/${DEFAULT_TENANT_ID}/eval/replay`, {
          signal: controller.signal,
          cache: "no-store",
        }),
      ]);

      clearTimeout(timer);

      if (!compareRes.ok || !playbooksRes.ok) {
        throw new Error(`API returned ${compareRes.status} / ${playbooksRes.status}`);
      }

      const compareData = (await compareRes.json()) as CompareResponse;
      const playbooksData = (await playbooksRes.json()) as PlaybooksResponse;
      const replayData = replayRes.ok
        ? ((await replayRes.json()) as ReplayEvalResponse)
        : cloneOfflineDemoState().replay;

      setBundle({
        compare: compareData,
        playbooks: playbooksData,
        replay: replayData,
      });
      setMode("live");
      setStatusNotice(null);
    } catch {
      setMode("offline");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadFromBackend();
  }, [loadFromBackend]);

  const handleDecide = async (
    actionId: string,
    decision: "approved" | "rejected",
    rationale: string
  ) => {
    setPendingActionId(actionId);
    try {
      if (mode === "live") {
        const res = await fetch(
          `${API_BASE_URL}/api/v1/tenants/${DEFAULT_TENANT_ID}/approvals/${encodeURIComponent(
            actionId
          )}/decide`,
          {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({decision, rationale}),
          }
        );
        if (!res.ok) {
          throw new Error(`Decision failed (${res.status})`);
        }
        const data = (await res.json()) as ApprovalDecisionResponse;
        await loadFromBackend();
        setStatusNotice({
          tone: decision === "approved" ? "success" : "info",
          message: `Recorded ${data.status} for ${actionId} in audit log & Hindsight.`,
        });
      } else {
        setBundle((prev: OfflineDemoBundle) =>
          applyOfflineDecision(prev, actionId, decision, rationale)
        );
        setStatusNotice({
          tone: decision === "approved" ? "success" : "info",
          message: `Offline demo recorded ${decision} for ${actionId} and retained Hindsight episode.`,
        });
      }
    } catch (err) {
      setStatusNotice({
        tone: "danger",
        message: err instanceof Error ? err.message : "Failed to submit approval decision.",
      });
    } finally {
      setPendingActionId(null);
    }
  };

  const handleSimulateVoipP2P = async (payload: VoipSimulateP2PRequest) => {
    setVoipBusy(true);
    try {
      if (mode === "live") {
        const res = await fetch(
          `${API_BASE_URL}/api/v1/tenants/${DEFAULT_TENANT_ID}/voip/simulate-p2p`,
          {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(payload),
          }
        );
        if (!res.ok) {
          throw new Error(`VoIP simulation failed (${res.status})`);
        }
        const data = (await res.json()) as VoipSimulateP2PResponse;
        const playbooksRes = await fetch(
          `${API_BASE_URL}/api/v1/tenants/${DEFAULT_TENANT_ID}/playbooks`,
          {cache: "no-store"}
        );
        const nextPlaybooks = playbooksRes.ok
          ? ((await playbooksRes.json()) as PlaybooksResponse)
          : bundle.playbooks;

        setBundle((prev: OfflineDemoBundle) => ({
          ...prev,
          compare: data.compare,
          playbooks: nextPlaybooks,
        }));
        setStatusNotice({
          tone: "success",
          message: `VoIP P2P call captured for ${payload.invoice_id} (${payload.promised_date}). Forecast updated and stale rule superseded in Hindsight.`,
        });
      } else {
        setBundle((prev: OfflineDemoBundle) => applyOfflineVoipP2P(prev, payload));
        setStatusNotice({
          tone: "success",
          message: `Offline demo: VoIP P2P captured (${payload.promised_date}). Week 3 cash shortfall recovered and Hindsight fact superseded.`,
        });
      }
    } catch (err) {
      setStatusNotice({
        tone: "danger",
        message: err instanceof Error ? err.message : "VoIP simulation failed.",
      });
    } finally {
      setVoipBusy(false);
    }
  };

  const handleResetDemo = () => {
    if (mode === "live") {
      void loadFromBackend();
      return;
    }
    setBundle(cloneOfflineDemoState());
    setStatusNotice({
      tone: "info",
      message: "Offline demo state reset to baseline Week 3 cash shortfall.",
    });
  };

  const {compare, playbooks, replay} = bundle;
  const minReserve = toAmount(
    compare.with_memory.min_cash_reserve ??
      compare.min_cash_reserve ??
      DEFAULT_MIN_CASH_RESERVE
  );

  const withoutLowest = toAmount(compare.without_memory.lowest_closing_cash);
  const withLowest = toAmount(compare.with_memory.lowest_closing_cash);
  const illusionGap = withoutLowest - withLowest;
  const hasShortfall =
    compare.with_memory.first_shortfall_week !== null || withLowest < minReserve;

  const collectibleTotal = compare.overdue_collectible.reduce(
    (acc: number, item) => acc + toAmount(item.outstanding),
    0
  );
  const disputedTotal = compare.dispute_queue.reduce(
    (acc: number, item) => acc + toAmount(item.outstanding),
    0
  );

  return (
    <main className="shell">
      {/* Top Bar */}
      <header className="topbar">
        <div>
          <div className="eyebrow">CFO-MEMORY · 13-WEEK CASH SHORTFALL PREVENTION</div>
          <h1 className="page-title">Cash-Flow &amp; Working-Capital Copilot</h1>
          <p className="page-subtitle">
            Deterministic <span className="mono">Decimal</span> cash engine paired with Hindsight
            experiential memory, counterfactual survival playbooks, and human-gated VoIP
            collections.
          </p>
        </div>

        <div className="topbar-controls">
          <span className="badge badge-neutral mono">
            {compare.tenant_id} · {compare.currency} · as of {compare.as_of_date}
          </span>

          <span
            className={`badge ${mode === "live" ? "badge-live" : "badge-offline"}`}
            title={
              mode === "live"
                ? `Connected to FastAPI at ${API_BASE_URL}`
                : `FastAPI (${API_BASE_URL}) unreachable — running deterministic offline demo`
            }
          >
            <span className="dot" />
            {mode === "live" ? "Live FastAPI" : "Offline Demo Mode"}
          </span>

          <button
            type="button"
            className="btn"
            onClick={() => void loadFromBackend()}
            disabled={loading}
          >
            {loading ? "Syncing..." : "Refresh API"}
          </button>

          {mode === "offline" && (
            <button type="button" className="btn" onClick={handleResetDemo}>
              Reset Demo
            </button>
          )}
        </div>
      </header>

      {/* Active Risk / Action Feedback Banner */}
      {statusNotice ? (
        <div
          className={`alert-banner ${
            statusNotice.tone === "danger"
              ? "danger"
              : statusNotice.tone === "success"
              ? "success"
              : ""
          }`}
        >
          <span>{statusNotice.message}</span>
          <button
            type="button"
            className="btn"
            style={{padding: "4px 9px"}}
            onClick={() => setStatusNotice(null)}
          >
            Dismiss
          </button>
        </div>
      ) : (
        <div className={`alert-banner ${hasShortfall ? "danger" : "success"}`}>
          <div>
            {hasShortfall ? (
              <>
                <strong style={{color: "var(--red)"}}>Early Warning Active:</strong>{" "}
                Stateless forecasting looks safe ({formatINR(withoutLowest)} trough), but Hindsight
                behavioral delay &amp; dispute exclusion expose a{" "}
                <strong className="mono">
                  Week {compare.with_memory.first_shortfall_week ?? 3}
                </strong>{" "}
                breach below {formatINR(minReserve)}.
              </>
            ) : (
              <>
                <strong style={{color: "var(--emerald)"}}>Runway Restored:</strong>{" "}
                With-Memory lowest closing cash is{" "}
                <strong className="mono">{formatINR(withLowest)}</strong>, clearing the{" "}
                <span className="mono">{formatINR(minReserve)}</span> reserve floor across all 13
                weeks.
              </>
            )}
          </div>
          <span className="mono" style={{color: "var(--text-muted)"}}>
            Reserve Floor: {formatINR(minReserve)}
          </span>
        </div>
      )}

      {/* 4-Card KPI Strip */}
      <section className="kpi-grid" aria-label="Working Capital KPI Summary">
        <div className="kpi-card">
          <div className="kpi-label">Current Cash Position</div>
          <div className="kpi-value">{formatINR(compare.cash_position)}</div>
          <div className="kpi-meta">
            Settled ledger balance as of <span className="mono">{compare.as_of_date}</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">AR Aging Total</div>
          <div className="kpi-value">{formatINR(compare.ar_aging.total)}</div>
          <div className="kpi-meta">
            <span className="mono" style={{color: "var(--emerald)"}}>
              {formatINR(collectibleTotal)} collectible
            </span>{" "}
            ·{" "}
            <span className="mono" style={{color: "var(--red)"}}>
              {formatINR(disputedTotal)} disputed
            </span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">With-Memory Lowest Cash</div>
          <div
            className="kpi-value"
            style={{color: hasShortfall ? "var(--red)" : "var(--emerald)"}}
          >
            {formatINR(compare.with_memory.lowest_closing_cash)}
          </div>
          <div className="kpi-meta">
            {compare.with_memory.first_shortfall_week !== null
              ? `Breaches reserve in Week ${compare.with_memory.first_shortfall_week}`
              : "Above minimum reserve across 13 weeks"}
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">Stateless Illusion Gap</div>
          <div
            className="kpi-value"
            style={{color: illusionGap > 0 ? "var(--amber)" : "var(--emerald)"}}
          >
            {illusionGap > 0 ? `-${formatINR(illusionGap)}` : formatINR(0)}
          </div>
          <div className="kpi-meta">
            Without memory trough{" "}
            <span className="mono">{formatINR(compare.without_memory.lowest_closing_cash)}</span>{" "}
            vs. Hindsight
          </div>
        </div>
      </section>

      {/* Chart + Survival Playbooks */}
      <div className="main-grid">
        <CashTroughChart
          withoutMemory={compare.without_memory}
          withMemory={compare.with_memory}
          minCashReserve={minReserve}
        />

        <PlaybookQueue
          baselineLowestCash={playbooks.baseline_lowest_cash}
          playbooks={playbooks.playbooks}
          collectibleInvoices={compare.overdue_collectible}
          pendingActionId={pendingActionId}
          voipBusy={voipBusy}
          onDecide={handleDecide}
          onSimulateVoipP2P={handleSimulateVoipP2P}
        />
      </div>

      {/* Collectible vs Disputed AR + Hindsight Memory Evidence Trail */}
      <div style={{marginTop: 16}}>
        <MemoryEvidence
          overdueCollectible={compare.overdue_collectible}
          disputeQueue={compare.dispute_queue}
          memoryEvidence={compare.memory_evidence}
        />
      </div>

      {/* Anti-Leakage Replay Benchmark Card */}
      <section
        className="card"
        style={{marginTop: 16}}
        aria-label="Anti-Leakage Replay Benchmark"
      >
        <div className="card-header">
          <div>
            <h2 className="card-title">Anti-Leakage Chronological Replay Benchmark</h2>
            <p className="card-subtitle">
              Evaluated via{" "}
              <code className="mono">
                GET /api/v1/tenants/{compare.tenant_id}/eval/replay
              </code>{" "}
              with strict as-of timestamp gating so future facts never leak into past predictions.
            </p>
          </div>
          <div style={{display: "flex", gap: 8, flexWrap: "wrap"}}>
            <span className="badge badge-live mono">
              {replay.leakage_violations ?? 0} Future Leaks
            </span>
            <span className="badge badge-neutral mono">
              {replay.events_evaluated ?? replay.total_events ?? 24} Chronological Events
            </span>
          </div>
        </div>

        <div className="replay-grid">
          <div className="metric-box">
            <div className="kpi-label">Shortfall Detection Rate</div>
            <div style={{display: "flex", alignItems: "baseline", gap: 10, marginTop: 6}}>
              <span className="mono" style={{fontSize: 13, color: "var(--text-dim)"}}>
                Stateless {formatPct(replay.stateless_baseline.shortfall_detection_rate)}
              </span>
              <span style={{color: "var(--text-dim)"}}>→</span>
              <span
                className="mono"
                style={{fontSize: 20, fontWeight: 700, color: "var(--emerald)"}}
              >
                {formatPct(replay.hindsight_candidate.shortfall_detection_rate)}
              </span>
            </div>
          </div>

          <div className="metric-box">
            <div className="kpi-label">Early-Warning Accuracy</div>
            <div style={{display: "flex", alignItems: "baseline", gap: 10, marginTop: 6}}>
              <span className="mono" style={{fontSize: 13, color: "var(--text-dim)"}}>
                Stateless {formatPct(replay.stateless_baseline.early_warning_accuracy)}
              </span>
              <span style={{color: "var(--text-dim)"}}>→</span>
              <span
                className="mono"
                style={{fontSize: 20, fontWeight: 700, color: "var(--emerald)"}}
              >
                {formatPct(replay.hindsight_candidate.early_warning_accuracy)}
              </span>
            </div>
          </div>

          <div className="metric-box">
            <div className="kpi-label">Cash Trough MAE</div>
            <div style={{display: "flex", alignItems: "baseline", gap: 10, marginTop: 6}}>
              <span className="mono" style={{fontSize: 13, color: "var(--text-dim)"}}>
                {formatINR(replay.stateless_baseline.mae_inr)}
              </span>
              <span style={{color: "var(--text-dim)"}}>→</span>
              <span
                className="mono"
                style={{fontSize: 20, fontWeight: 700, color: "var(--emerald)"}}
              >
                {formatINR(replay.hindsight_candidate.mae_inr)}
              </span>
            </div>
          </div>

          <div className="metric-box">
            <div className="kpi-label">Warning Lead Time</div>
            <div style={{display: "flex", alignItems: "baseline", gap: 10, marginTop: 6}}>
              <span className="mono" style={{fontSize: 13, color: "var(--text-dim)"}}>
                +{replay.stateless_baseline.avg_lead_days ?? 0}d
              </span>
              <span style={{color: "var(--text-dim)"}}>→</span>
              <span
                className="mono"
                style={{fontSize: 20, fontWeight: 700, color: "var(--blue)"}}
              >
                +{replay.hindsight_candidate.avg_lead_days ?? 16}d earlier
              </span>
            </div>
          </div>
        </div>

        {replay.summary && (
          <p style={{margin: "12px 0 0", fontSize: 12, color: "var(--text-muted)"}}>
            {replay.summary}
          </p>
        )}
      </section>
    </main>
  );
}
