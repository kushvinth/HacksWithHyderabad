import React from "react";

export default function HomePage() {
  return (
    <main style={{maxWidth: 1120, margin: "0 auto", padding: "48px 24px"}}>
      <div style={{fontSize: 12, letterSpacing: "0.14em", color: "#10B981", fontFamily: "monospace"}}>
        CFO-MEMORY · 13-WEEK CASH SHORTFALL PREVENTION
      </div>
      <h1 style={{fontSize: 38, marginTop: 10, marginBottom: 8}}>
        Cash-Flow &amp; Working-Capital Copilot
      </h1>
      <p style={{color: "#A1A1AA", fontSize: 16, lineHeight: 1.5}}>
        Deterministic PostgreSQL + Decimal finance engine paired with Vectorize Hindsight experiential memory and read-only MCP connectors.
      </p>

      <div style={{display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 16, marginTop: 28}}>
        {[
          {label: "Cash Position API", path: "/api/v1/tenants/msme_demo/forecast"},
          {label: "MCP Host Registry", path: "/api/v1/tenants/msme_demo/mcp/servers"},
          {label: "Health Check", path: "/health"},
        ].map((card) => (
          <div
            key={card.label}
            style={{
              backgroundColor: "#141414",
              border: "1px solid #262626",
              borderRadius: 12,
              padding: 20,
            }}
          >
            <div style={{fontWeight: 600, fontSize: 16}}>{card.label}</div>
            <div style={{fontFamily: "monospace", fontSize: 13, color: "#60A5FA", marginTop: 8}}>
              GET {card.path}
            </div>
          </div>
        ))}
      </div>
    </main>
  );
}
