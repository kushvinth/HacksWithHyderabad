"use client";

import React, {useState} from "react";
import {
  CollectibleItem,
  PlaybookItem,
  PlaybookKind,
  VoipSimulateP2PRequest,
  formatINR,
  toAmount,
} from "../lib/types";

interface PlaybookQueueProps {
  baselineLowestCash: string;
  playbooks: PlaybookItem[];
  collectibleInvoices: CollectibleItem[];
  pendingActionId: string | null;
  voipBusy: boolean;
  onDecide: (actionId: string, decision: "approved" | "rejected", rationale: string) => Promise<void>;
  onSimulateVoipP2P: (payload: VoipSimulateP2PRequest) => Promise<void>;
}

const KIND_LABELS: Record<PlaybookKind, string> = {
  voip_p2p_call: "VoIP P2P Call",
  early_pay_discount: "Early-Pay Discount",
  stretch_discretionary_ap: "Stretch Discretionary AP",
};

export default function PlaybookQueue({
  baselineLowestCash,
  playbooks,
  collectibleInvoices,
  pendingActionId,
  voipBusy,
  onDecide,
  onSimulateVoipP2P,
}: PlaybookQueueProps) {
  const defaultInv = collectibleInvoices[0]?.invoice_id ?? "INV-101";
  const [invoiceId, setInvoiceId] = useState<string>(defaultInv);
  const [promisedDate, setPromisedDate] = useState<string>("2026-12-28");
  const [paymentRule, setPaymentRule] = useState<string>(
    "Apex Retail pays on 28th post-GST billing"
  );

  const handleVoipSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await onSimulateVoipP2P({
      invoice_id: invoiceId,
      promised_date: promisedDate,
      payment_rule: paymentRule,
      approved_by_human: true,
    });
  };

  return (
    <section className="card" aria-label="Counterfactual Survival Playbooks">
      <div className="card-header">
        <div>
          <h2 className="card-title">Auto-Ranked Survival Playbooks</h2>
          <p className="card-subtitle">
            Counterfactual <span className="mono">Decimal</span> simulations ranked by trough
            recovery. Zero external writes occur without human sign-off.
          </p>
        </div>
        <span className="badge badge-neutral mono">
          Baseline Trough: {formatINR(baselineLowestCash)}
        </span>
      </div>

      {/* Playbook Cards */}
      <div style={{display: "flex", flexDirection: "column", gap: 10}}>
        {playbooks.length === 0 ? (
          <div
            style={{
              padding: 16,
              borderRadius: 10,
              border: "1px dashed var(--border-strong)",
              color: "var(--text-muted)",
              fontSize: 12,
            }}
          >
            No survival playbooks required — projected cash stays above reserve floor.
          </div>
        ) : (
          playbooks.map((pb, idx) => {
            const isBusy = pendingActionId === pb.action_id;
            const beforeNum = toAmount(baselineLowestCash);
            const afterNum = toAmount(pb.projected_lowest_cash);
            const deltaNum = toAmount(pb.expected_impact);

            return (
              <div
                key={pb.action_id}
                style={{
                  backgroundColor: "#0F0F0F",
                  border:
                    pb.status === "approved"
                      ? "1px solid rgba(16, 185, 129, 0.45)"
                      : pb.status === "rejected"
                      ? "1px solid rgba(239, 68, 68, 0.35)"
                      : "1px solid var(--border)",
                  borderRadius: 10,
                  padding: "13px 14px",
                }}
              >
                <div
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 8,
                    marginBottom: 8,
                  }}
                >
                  <div style={{display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap"}}>
                    <span className="badge badge-info mono">#{idx + 1}</span>
                    <span className="badge badge-neutral">{KIND_LABELS[pb.kind] ?? pb.kind}</span>
                    <strong style={{fontSize: 13}}>{pb.title}</strong>
                  </div>

                  <span
                    className={`badge ${
                      pb.status === "approved"
                        ? "badge-live"
                        : pb.status === "rejected"
                        ? "badge-danger"
                        : "badge-offline"
                    }`}
                  >
                    {pb.status === "approved"
                      ? "Approved"
                      : pb.status === "rejected"
                      ? "Rejected"
                      : "Pending Approval"}
                  </span>
                </div>

                {/* Before -> After Cash Impact */}
                <div
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: 10,
                    padding: "8px 10px",
                    borderRadius: 8,
                    backgroundColor: "#161616",
                    border: "1px solid #222222",
                    marginBottom: 8,
                    fontSize: 12,
                  }}
                >
                  <div>
                    <span style={{color: "var(--text-dim)", marginRight: 6}}>Lowest Cash:</span>
                    <span
                      className="mono"
                      style={{
                        color: beforeNum < 100000 ? "var(--red)" : "var(--text-muted)",
                      }}
                    >
                      {formatINR(beforeNum)}
                    </span>
                    <span style={{color: "var(--text-dim)", margin: "0 6px"}}>→</span>
                    <span className="mono" style={{color: "var(--emerald)", fontWeight: 700}}>
                      {formatINR(afterNum)}
                    </span>
                  </div>
                  <div className="mono" style={{color: "var(--emerald)", fontWeight: 700}}>
                    +{formatINR(deltaNum)} impact
                  </div>
                </div>

                <p style={{margin: "0 0 6px", fontSize: 12, color: "var(--text-muted)", lineHeight: 1.45}}>
                  {pb.rationale}
                </p>
                <div
                  style={{
                    fontSize: 11,
                    color: "var(--amber)",
                    backgroundColor: "rgba(245, 158, 11, 0.08)",
                    border: "1px solid rgba(245, 158, 11, 0.22)",
                    borderRadius: 6,
                    padding: "5px 8px",
                    marginBottom: 10,
                    lineHeight: 1.4,
                  }}
                >
                  {pb.memory_note}
                </div>

                <div
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 8,
                  }}
                >
                  <span className="mono" style={{fontSize: 11, color: "var(--text-dim)"}}>
                    {pb.action_id} · {pb.requires_human_approval ? "Human Gate Required" : "Auto"}
                  </span>

                  <div style={{display: "flex", gap: 8}}>
                    <button
                      type="button"
                      className="btn btn-approve"
                      disabled={isBusy || pb.status === "approved"}
                      onClick={() =>
                        void onDecide(
                          pb.action_id,
                          "approved",
                          `Owner approved ${pb.title} from Copilot dashboard`
                        )
                      }
                    >
                      {isBusy ? "Saving..." : pb.status === "approved" ? "Approved" : "Approve"}
                    </button>
                    <button
                      type="button"
                      className="btn btn-reject"
                      disabled={isBusy || pb.status === "rejected"}
                      onClick={() =>
                        void onDecide(
                          pb.action_id,
                          "rejected",
                          `Owner deferred ${pb.title} from Copilot dashboard`
                        )
                      }
                    >
                      {pb.status === "rejected" ? "Rejected" : "Reject"}
                    </button>
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* Closed-Loop VoIP Promise-to-Pay Action Box */}
      <form
        onSubmit={handleVoipSubmit}
        style={{
          marginTop: 14,
          padding: 14,
          borderRadius: 10,
          backgroundColor: "rgba(16, 185, 129, 0.06)",
          border: "1px solid rgba(16, 185, 129, 0.35)",
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 8,
            marginBottom: 10,
          }}
        >
          <div>
            <div style={{fontSize: 13, fontWeight: 700, color: "var(--emerald)"}}>
              Closed-Loop VoIP Collection &amp; Hindsight Update
            </div>
            <div style={{fontSize: 11, color: "var(--text-muted)", marginTop: 2}}>
              Places a human-approved P2P call, updates expected inflow timing, and supersedes stale
              payment rules.
            </div>
          </div>
          <span className="badge badge-live mono">Human Gate: ON</span>
        </div>

        <div className="two-col" style={{gap: 10, marginBottom: 10}}>
          <label className="field">
            <span className="field-label">Collectible Invoice</span>
            <select
              className="input mono"
              value={invoiceId}
              onChange={(e) => setInvoiceId(e.target.value)}
            >
              {collectibleInvoices.length > 0 ? (
                collectibleInvoices.map((inv) => (
                  <option key={inv.invoice_id} value={inv.invoice_id}>
                    {inv.invoice_id} · {inv.counterparty} ({formatINR(inv.outstanding)})
                  </option>
                ))
              ) : (
                <option value="INV-101">INV-101 · Apex Retail</option>
              )}
            </select>
          </label>

          <label className="field">
            <span className="field-label">Captured Promised Date</span>
            <input
              type="date"
              className="input mono"
              value={promisedDate}
              onChange={(e) => setPromisedDate(e.target.value)}
              required
            />
          </label>
        </div>

        <label className="field" style={{marginBottom: 12}}>
          <span className="field-label">New Hindsight Payment Rule</span>
          <input
            type="text"
            className="input"
            value={paymentRule}
            onChange={(e) => setPaymentRule(e.target.value)}
            required
          />
        </label>

        <button
          type="submit"
          className="btn btn-primary"
          disabled={voipBusy}
          style={{width: "100%", padding: "10px 14px", fontSize: 13}}
        >
          {voipBusy
            ? "Simulating VoIP Call & Updating Hindsight..."
            : "Simulate VoIP P2P Call (Human Approved)"}
        </button>
      </form>
    </section>
  );
}
