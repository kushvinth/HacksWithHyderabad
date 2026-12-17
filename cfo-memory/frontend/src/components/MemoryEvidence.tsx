"use client";

import React, {useMemo, useState} from "react";
import {CollectibleItem, DisputeItem, MemoryEpisode, formatINR} from "../lib/types";

interface MemoryEvidenceProps {
  overdueCollectible: CollectibleItem[];
  disputeQueue: DisputeItem[];
  memoryEvidence: MemoryEpisode[];
}

type EvidenceFilter = "all" | "active" | "superseded";

export default function MemoryEvidence({
  overdueCollectible,
  disputeQueue,
  memoryEvidence,
}: MemoryEvidenceProps) {
  const [filter, setFilter] = useState<EvidenceFilter>("all");

  const filteredEpisodes = useMemo(() => {
    if (filter === "active") {
      return memoryEvidence.filter((ep) => !ep.superseded);
    }
    if (filter === "superseded") {
      return memoryEvidence.filter((ep) => ep.superseded);
    }
    return memoryEvidence;
  }, [memoryEvidence, filter]);

  const activeCount = memoryEvidence.filter((ep) => !ep.superseded).length;
  const supersededCount = memoryEvidence.filter((ep) => ep.superseded).length;

  return (
    <section className="stack" aria-label="Receivables Triage and Hindsight Memory Evidence">
      {/* Side-by-side Collectible vs Disputed AR */}
      <div className="two-col">
        {/* Collectible Overdue AR */}
        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Collectible Overdue AR</h2>
              <p className="card-subtitle">
                Eligible for VoIP P2P collection &amp; early-pay incentives, adjusted by Hindsight
                behavioral delay.
              </p>
            </div>
            <span className="badge badge-info mono">{overdueCollectible.length} Active</span>
          </div>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Invoice</th>
                  <th>Counterparty</th>
                  <th>Behavioral Delay</th>
                  <th className="text-right">Outstanding</th>
                </tr>
              </thead>
              <tbody>
                {overdueCollectible.length === 0 ? (
                  <tr>
                    <td colSpan={4} style={{color: "var(--text-dim)"}}>
                      No overdue collectible receivables.
                    </td>
                  </tr>
                ) : (
                  overdueCollectible.map((item) => (
                    <tr key={item.invoice_id}>
                      <td>
                        <div className="mono" style={{fontWeight: 700}}>
                          {item.invoice_id}
                        </div>
                        <div className="mono" style={{fontSize: 11, color: "var(--text-dim)"}}>
                          Due {item.due_date}
                        </div>
                      </td>
                      <td>{item.counterparty}</td>
                      <td>
                        <span className="badge badge-offline mono">
                          +{item.behavioral_delay_days}d delay
                        </span>
                      </td>
                      <td className="text-right mono" style={{fontWeight: 700}}>
                        {formatINR(item.outstanding)}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Disputed / Blocked AR Queue */}
        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Disputed / Blocked AR Queue</h2>
              <p className="card-subtitle">
                Excluded from cash inflows and automated collection chases until dispute clears.
              </p>
            </div>
            <span className="badge badge-danger mono">{disputeQueue.length} Blocked</span>
          </div>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Invoice</th>
                  <th>Counterparty</th>
                  <th>Dispute Reason</th>
                  <th className="text-right">Blocked Amount</th>
                </tr>
              </thead>
              <tbody>
                {disputeQueue.length === 0 ? (
                  <tr>
                    <td colSpan={4} style={{color: "var(--text-dim)"}}>
                      No disputed invoices in hold queue.
                    </td>
                  </tr>
                ) : (
                  disputeQueue.map((item) => (
                    <tr key={item.invoice_id}>
                      <td>
                        <div className="mono" style={{fontWeight: 700, color: "var(--red)"}}>
                          {item.invoice_id}
                        </div>
                        <span
                          className="badge badge-danger"
                          style={{marginTop: 4, fontSize: 10, padding: "2px 6px"}}
                        >
                          Do Not Chase
                        </span>
                      </td>
                      <td>{item.counterparty}</td>
                      <td style={{color: "var(--text-muted)", lineHeight: 1.4}}>
                        {item.dispute_reason}
                      </td>
                      <td
                        className="text-right mono"
                        style={{fontWeight: 700, color: "var(--text-muted)"}}
                      >
                        {formatINR(item.outstanding)}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Hindsight Memory Evidence Trail */}
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Hindsight Memory Evidence Trail</h2>
            <p className="card-subtitle">
              Every forecast adjustment cites grounded episodes keyed by{" "}
              <span className="mono">fact_key</span>. Verified changes supersede stale rules
              without erasing audit lineage.
            </p>
          </div>

          <div className="segmented" role="tablist" aria-label="Memory episode filter">
            <button
              type="button"
              role="tab"
              aria-selected={filter === "all"}
              className={`segmented-btn ${filter === "all" ? "active" : ""}`}
              onClick={() => setFilter("all")}
            >
              All ({memoryEvidence.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={filter === "active"}
              className={`segmented-btn ${filter === "active" ? "active" : ""}`}
              onClick={() => setFilter("active")}
            >
              Active ({activeCount})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={filter === "superseded"}
              className={`segmented-btn ${filter === "superseded" ? "active" : ""}`}
              onClick={() => setFilter("superseded")}
            >
              Superseded ({supersededCount})
            </button>
          </div>
        </div>

        <div style={{display: "flex", flexDirection: "column", gap: 10}}>
          {filteredEpisodes.length === 0 ? (
            <div style={{fontSize: 12, color: "var(--text-dim)", padding: "8px 0"}}>
              No episodes match this filter.
            </div>
          ) : (
            filteredEpisodes.map((ep, idx) => (
              <div
                key={`${ep.fact_key}-${idx}`}
                style={{
                  padding: "12px 14px",
                  borderRadius: 10,
                  backgroundColor: ep.superseded ? "#0C0C0C" : "#101010",
                  border: ep.superseded
                    ? "1px dashed #2A2A2A"
                    : "1px solid var(--border-strong)",
                  opacity: ep.superseded ? 0.68 : 1,
                }}
              >
                <div
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 8,
                    marginBottom: 6,
                  }}
                >
                  <div style={{display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8}}>
                    <span
                      className={`badge ${ep.superseded ? "badge-neutral" : "badge-live"}`}
                    >
                      {ep.superseded ? "SUPERSEDED" : "ACTIVE"}
                    </span>
                    <code
                      className="mono"
                      style={{
                        fontSize: 12,
                        color: ep.superseded ? "var(--text-dim)" : "var(--blue)",
                        backgroundColor: "#171717",
                        padding: "2px 8px",
                        borderRadius: 6,
                        border: "1px solid var(--border)",
                      }}
                    >
                      {ep.fact_key}
                    </code>
                  </div>

                  <div style={{display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center"}}>
                    {ep.source_record_ids.map((src) => (
                      <span
                        key={src}
                        className="mono"
                        style={{
                          fontSize: 11,
                          padding: "2px 7px",
                          borderRadius: 5,
                          backgroundColor: "#1A1A1A",
                          border: "1px solid #2A2A2A",
                          color: "var(--text-muted)",
                        }}
                      >
                        src:{src}
                      </span>
                    ))}
                  </div>
                </div>

                <p
                  style={{
                    margin: 0,
                    fontSize: 12.5,
                    lineHeight: 1.5,
                    color: ep.superseded ? "var(--text-dim)" : "var(--text)",
                    textDecoration: ep.superseded ? "line-through" : "none",
                  }}
                >
                  {ep.content}
                </p>
              </div>
            ))
          )}
        </div>
      </div>
    </section>
  );
}
