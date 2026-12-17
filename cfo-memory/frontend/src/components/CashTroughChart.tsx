"use client";

import React, {useMemo, useState} from "react";
import {
  DEFAULT_MIN_CASH_RESERVE,
  ScenarioData,
  WeekProjection,
  formatINR,
  formatINRCompact,
  toAmount,
} from "../lib/types";

export type ChartViewMode = "overlay" | "with_memory" | "without_memory";

interface CashTroughChartProps {
  withoutMemory: ScenarioData;
  withMemory: ScenarioData;
  minCashReserve: number;
}

const VIEW_MODES: {id: ChartViewMode; label: string}[] = [
  {id: "overlay", label: "Side-by-Side Overlay"},
  {id: "with_memory", label: "With Hindsight"},
  {id: "without_memory", label: "Without Hindsight"},
];

export default function CashTroughChart({
  withoutMemory,
  withMemory,
  minCashReserve = DEFAULT_MIN_CASH_RESERVE,
}: CashTroughChartProps) {
  const [mode, setMode] = useState<ChartViewMode>("overlay");
  const [hoveredWeek, setHoveredWeek] = useState<number | null>(
    withMemory.first_shortfall_week ?? 3
  );

  const withoutWeeks = withoutMemory.weeks;
  const withWeeks = withMemory.weeks;
  const weekCount = Math.max(withoutWeeks.length, withWeeks.length, 1);

  const hasShortfall =
    withMemory.first_shortfall_week !== null ||
    toAmount(withMemory.lowest_closing_cash) < minCashReserve;

  const withLineColor = hasShortfall ? "#EF4444" : "#10B981";
  const withoutLineColor = "#60A5FA";

  const chartGeometry = useMemo(() => {
    const width = 760;
    const height = 300;
    const padLeft = 64;
    const padRight = 24;
    const padTop = 26;
    const padBottom = 42;
    const plotW = width - padLeft - padRight;
    const plotH = height - padTop - padBottom;

    const values: number[] = [minCashReserve, 0];
    if (mode !== "with_memory") {
      for (const w of withoutWeeks) {
        values.push(toAmount(w.closing_cash));
      }
    }
    if (mode !== "without_memory") {
      for (const w of withWeeks) {
        values.push(toAmount(w.closing_cash));
      }
    }

    const rawMin = Math.min(...values);
    const rawMax = Math.max(...values);
    const span = Math.max(rawMax - rawMin, 50000);
    const yMin = Math.max(0, Math.floor((rawMin - span * 0.1) / 25000) * 25000);
    const yMax = Math.ceil((rawMax + span * 0.14) / 25000) * 25000;
    const yRange = Math.max(yMax - yMin, 1);

    const xForIndex = (index: number, count: number) => {
      if (count <= 1) return padLeft + plotW / 2;
      return padLeft + (index / (count - 1)) * plotW;
    };

    const yForValue = (val: number) => {
      return padTop + ((yMax - val) / yRange) * plotH;
    };

    const buildPoints = (weeks: WeekProjection[]) =>
      weeks.map((w, i) => ({
        week: w.week,
        x: xForIndex(i, Math.max(weeks.length, weekCount)),
        y: yForValue(toAmount(w.closing_cash)),
        closing: toAmount(w.closing_cash),
        data: w,
      }));

    const withoutPts = buildPoints(withoutWeeks);
    const withPts = buildPoints(withWeeks);

    const toPath = (pts: {x: number; y: number}[]) =>
      pts.map((p, idx) => `${idx === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(" ");

    const ticks: number[] = [];
    const tickCount = 5;
    for (let i = 0; i <= tickCount; i += 1) {
      ticks.push(yMin + (yRange * i) / tickCount);
    }

    return {
      width,
      height,
      padLeft,
      padRight,
      padTop,
      padBottom,
      plotW,
      plotH,
      yMin,
      yMax,
      ticks,
      reserveY: yForValue(minCashReserve),
      withoutPts,
      withPts,
      withoutPath: toPath(withoutPts),
      withPath: toPath(withPts),
      xForIndex,
    };
  }, [withoutWeeks, withWeeks, minCashReserve, mode, weekCount]);

  const activeWeekNum = hoveredWeek ?? withMemory.first_shortfall_week ?? 1;
  const activeWithout = withoutWeeks.find((w) => w.week === activeWeekNum);
  const activeWith = withWeeks.find((w) => w.week === activeWeekNum);

  const shortfallPoint =
    withMemory.first_shortfall_week !== null
      ? chartGeometry.withPts.find((p) => p.week === withMemory.first_shortfall_week)
      : undefined;

  return (
    <section className="card" aria-label="13-Week Cash Trajectory Chart">
      <div className="card-header">
        <div>
          <h2 className="card-title">13-Week Cash Trough Trajectory</h2>
          <p className="card-subtitle">
            Day-1 stateless projection vs. Hindsight memory-adjusted closing cash against{" "}
            <span className="mono">{formatINR(minCashReserve)}</span> reserve floor.
          </p>
        </div>

        <div className="segmented" role="tablist" aria-label="Forecast comparison view">
          {VIEW_MODES.map((item) => (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={mode === item.id}
              className={`segmented-btn ${mode === item.id ? "active" : ""}`}
              onClick={() => setMode(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      {/* Legend + Status Pill */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "space-between",
          alignItems: "center",
          gap: 10,
          marginBottom: 10,
          fontSize: 12,
          color: "var(--text-muted)",
        }}
      >
        <div style={{display: "flex", flexWrap: "wrap", gap: 16, alignItems: "center"}}>
          {mode !== "with_memory" && (
            <span style={{display: "inline-flex", alignItems: "center", gap: 6}}>
              <svg width="22" height="8" aria-hidden="true">
                <line
                  x1="0"
                  y1="4"
                  x2="22"
                  y2="4"
                  stroke={withoutLineColor}
                  strokeWidth="2"
                  strokeDasharray="5 3"
                />
              </svg>
              Without Hindsight (Stateless)
            </span>
          )}
          {mode !== "without_memory" && (
            <span style={{display: "inline-flex", alignItems: "center", gap: 6}}>
              <svg width="22" height="8" aria-hidden="true">
                <line x1="0" y1="4" x2="22" y2="4" stroke={withLineColor} strokeWidth="2.5" />
              </svg>
              With Hindsight ({hasShortfall ? "Shortfall Alert" : "Reserve Safe"})
            </span>
          )}
          <span style={{display: "inline-flex", alignItems: "center", gap: 6}}>
            <svg width="22" height="8" aria-hidden="true">
              <line
                x1="0"
                y1="4"
                x2="22"
                y2="4"
                stroke="#F59E0B"
                strokeWidth="1.5"
                strokeDasharray="4 4"
              />
            </svg>
            Min Reserve ({formatINRCompact(minCashReserve)})
          </span>
        </div>

        <span className={`badge ${hasShortfall ? "badge-danger" : "badge-live"}`}>
          <span className="dot" />
          {withMemory.first_shortfall_week !== null
            ? `First Shortfall: Week ${withMemory.first_shortfall_week} (${formatINR(
                withMemory.lowest_closing_cash
              )})`
            : `Runway Safe · Trough ${formatINR(withMemory.lowest_closing_cash)}`}
        </span>
      </div>

      {/* Pure SVG Chart */}
      <div style={{width: "100%", overflowX: "auto"}}>
        <svg
          viewBox={`0 0 ${chartGeometry.width} ${chartGeometry.height}`}
          style={{width: "100%", height: "auto", minWidth: 540, display: "block"}}
          role="img"
          aria-label="13-week closing cash projection chart"
        >
          <defs>
            <linearGradient id="withMemoryShade" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={withLineColor} stopOpacity="0.22" />
              <stop offset="100%" stopColor={withLineColor} stopOpacity="0.01" />
            </linearGradient>
          </defs>

          {/* Horizontal Grid + Y Axis Ticks */}
          {chartGeometry.ticks.map((tick) => {
            const y =
              chartGeometry.padTop +
              ((chartGeometry.yMax - tick) /
                Math.max(chartGeometry.yMax - chartGeometry.yMin, 1)) *
                chartGeometry.plotH;
            return (
              <g key={tick}>
                <line
                  x1={chartGeometry.padLeft}
                  y1={y}
                  x2={chartGeometry.width - chartGeometry.padRight}
                  y2={y}
                  stroke="#202020"
                  strokeWidth="1"
                />
                <text
                  x={chartGeometry.padLeft - 8}
                  y={y + 4}
                  textAnchor="end"
                  fill="#71717A"
                  fontSize="10.5"
                  fontFamily="ui-monospace, monospace"
                >
                  {formatINRCompact(tick)}
                </text>
              </g>
            );
          })}

          {/* Shaded Danger Zone Below Reserve */}
          {chartGeometry.reserveY < chartGeometry.padTop + chartGeometry.plotH && (
            <rect
              x={chartGeometry.padLeft}
              y={chartGeometry.reserveY}
              width={chartGeometry.plotW}
              height={Math.max(
                0,
                chartGeometry.padTop + chartGeometry.plotH - chartGeometry.reserveY
              )}
              fill="rgba(239, 68, 68, 0.05)"
            />
          )}

          {/* Min Cash Reserve Threshold Line */}
          <line
            x1={chartGeometry.padLeft}
            y1={chartGeometry.reserveY}
            x2={chartGeometry.width - chartGeometry.padRight}
            y2={chartGeometry.reserveY}
            stroke="#F59E0B"
            strokeWidth="1.5"
            strokeDasharray="5 5"
          />
          <text
            x={chartGeometry.width - chartGeometry.padRight - 4}
            y={chartGeometry.reserveY - 6}
            textAnchor="end"
            fill="#F59E0B"
            fontSize="10.5"
            fontWeight="600"
            fontFamily="ui-monospace, monospace"
          >
            Reserve Floor {formatINR(minCashReserve)}
          </text>

          {/* Active Hovered Week Column Highlight */}
          {Array.from({length: weekCount}, (_, idx) => {
            const weekNum = idx + 1;
            const x = chartGeometry.xForIndex(idx, weekCount);
            const isSelected = weekNum === activeWeekNum;
            const isShortfall = weekNum === withMemory.first_shortfall_week;
            return (
              <g key={weekNum}>
                {(isSelected || isShortfall) && (
                  <line
                    x1={x}
                    y1={chartGeometry.padTop}
                    x2={x}
                    y2={chartGeometry.padTop + chartGeometry.plotH}
                    stroke={isShortfall ? "rgba(239,68,68,0.45)" : "#2E2E2E"}
                    strokeWidth={isShortfall ? "1.5" : "1"}
                    strokeDasharray={isShortfall ? "3 3" : undefined}
                  />
                )}
                <text
                  x={x}
                  y={chartGeometry.height - 14}
                  textAnchor="middle"
                  fill={isShortfall ? "#EF4444" : isSelected ? "#FAFAFA" : "#71717A"}
                  fontSize="11"
                  fontWeight={isSelected || isShortfall ? "700" : "500"}
                  fontFamily="ui-monospace, monospace"
                >
                  W{weekNum}
                </text>
              </g>
            );
          })}

          {/* With-Memory Area Fill */}
          {mode !== "without_memory" && chartGeometry.withPts.length > 1 && (
            <path
              d={`${chartGeometry.withPath} L ${chartGeometry.withPts[
                chartGeometry.withPts.length - 1
              ].x.toFixed(1)} ${(chartGeometry.padTop + chartGeometry.plotH).toFixed(
                1
              )} L ${chartGeometry.withPts[0].x.toFixed(1)} ${(
                chartGeometry.padTop + chartGeometry.plotH
              ).toFixed(1)} Z`}
              fill="url(#withMemoryShade)"
            />
          )}

          {/* Without-Memory Line (Dashed) */}
          {mode !== "with_memory" && chartGeometry.withoutPath && (
            <path
              d={chartGeometry.withoutPath}
              fill="none"
              stroke={withoutLineColor}
              strokeWidth="2.2"
              strokeDasharray="6 4"
            />
          )}

          {/* With-Memory Line (Solid) */}
          {mode !== "without_memory" && chartGeometry.withPath && (
            <path
              d={chartGeometry.withPath}
              fill="none"
              stroke={withLineColor}
              strokeWidth="2.8"
            />
          )}

          {/* Without-Memory Nodes */}
          {mode !== "with_memory" &&
            chartGeometry.withoutPts.map((pt) => (
              <circle
                key={`wo-${pt.week}`}
                cx={pt.x}
                cy={pt.y}
                r={pt.week === activeWeekNum ? 4.5 : 3}
                fill="#0A0A0A"
                stroke={withoutLineColor}
                strokeWidth="2"
              />
            ))}

          {/* With-Memory Nodes */}
          {mode !== "without_memory" &&
            chartGeometry.withPts.map((pt) => {
              const below = pt.closing < minCashReserve;
              const nodeColor = below ? "#EF4444" : withLineColor;
              return (
                <g key={`wm-${pt.week}`}>
                  {pt.week === withMemory.first_shortfall_week && (
                    <circle
                      cx={pt.x}
                      cy={pt.y}
                      r={10}
                      fill="rgba(239, 68, 68, 0.2)"
                      stroke="#EF4444"
                      strokeWidth="1.2"
                    />
                  )}
                  <circle
                    cx={pt.x}
                    cy={pt.y}
                    r={pt.week === activeWeekNum || below ? 4.8 : 3.4}
                    fill={nodeColor}
                    stroke="#0A0A0A"
                    strokeWidth="1.5"
                  />
                </g>
              );
            })}

          {/* First Shortfall Callout */}
          {mode !== "without_memory" && shortfallPoint && (
            <g
              transform={`translate(${Math.min(
                shortfallPoint.x + 12,
                chartGeometry.width - 175
              )}, ${Math.max(shortfallPoint.y - 26, chartGeometry.padTop + 6)})`}
            >
              <rect
                x="0"
                y="0"
                width="162"
                height="24"
                rx="6"
                fill="#1C1010"
                stroke="#EF4444"
                strokeWidth="1"
              />
              <text
                x="81"
                y="15.5"
                textAnchor="middle"
                fill="#FCA5A5"
                fontSize="10.5"
                fontWeight="700"
                fontFamily="ui-monospace, monospace"
              >
                W{shortfallPoint.week} Trough: {formatINR(shortfallPoint.closing)}
              </text>
            </g>
          )}

          {/* Invisible Hover Hit Targets */}
          {Array.from({length: weekCount}, (_, idx) => {
            const weekNum = idx + 1;
            const x = chartGeometry.xForIndex(idx, weekCount);
            const sliceW = chartGeometry.plotW / Math.max(weekCount - 1, 1);
            return (
              <rect
                key={`hit-${weekNum}`}
                x={x - sliceW / 2}
                y={chartGeometry.padTop}
                width={sliceW}
                height={chartGeometry.plotH + 28}
                fill="transparent"
                style={{cursor: "pointer"}}
                onMouseEnter={() => setHoveredWeek(weekNum)}
                onClick={() => setHoveredWeek(weekNum)}
              />
            );
          })}
        </svg>
      </div>

      {/* Interactive Week Readout Strip */}
      <div
        style={{
          marginTop: 12,
          padding: "12px 14px",
          borderRadius: 10,
          backgroundColor: "#0F0F0F",
          border: "1px solid var(--border)",
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))",
          gap: 12,
          fontSize: 12,
        }}
      >
        <div>
          <div style={{color: "var(--text-dim)", fontSize: 11, fontWeight: 600}}>
            INSPECTED WEEK
          </div>
          <div className="mono" style={{fontSize: 14, fontWeight: 700, marginTop: 3}}>
            Week {activeWeekNum}
            {activeWith ? ` · ${activeWith.week_start} → ${activeWith.week_end}` : ""}
          </div>
        </div>

        <div>
          <div style={{color: withoutLineColor, fontSize: 11, fontWeight: 600}}>
            WITHOUT HINDSIGHT (STATELESS)
          </div>
          {activeWithout ? (
            <div className="mono" style={{marginTop: 3}}>
              Closing <strong>{formatINR(activeWithout.closing_cash)}</strong>{" "}
              <span style={{color: "var(--text-dim)"}}>
                (+{formatINRCompact(activeWithout.inflows)} / -{formatINRCompact(activeWithout.outflows)})
              </span>
            </div>
          ) : (
            <div style={{color: "var(--text-dim)", marginTop: 3}}>No projection data</div>
          )}
        </div>

        <div>
          <div style={{color: withLineColor, fontSize: 11, fontWeight: 600}}>
            WITH HINDSIGHT (MEMORY-ADJUSTED)
          </div>
          {activeWith ? (
            <div className="mono" style={{marginTop: 3}}>
              Closing{" "}
              <strong
                style={{
                  color:
                    toAmount(activeWith.closing_cash) < minCashReserve
                      ? "var(--red)"
                      : "var(--emerald)",
                }}
              >
                {formatINR(activeWith.closing_cash)}
              </strong>{" "}
              <span style={{color: "var(--text-dim)"}}>
                (+{formatINRCompact(activeWith.inflows)} / -{formatINRCompact(activeWith.outflows)})
              </span>
            </div>
          ) : (
            <div style={{color: "var(--text-dim)", marginTop: 3}}>No projection data</div>
          )}
        </div>
      </div>
    </section>
  );
}
