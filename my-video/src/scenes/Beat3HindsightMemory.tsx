import {Audio} from "@remotion/media";
import React from "react";
import {
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import {SceneChrome} from "../components/SharedChrome";
import {getWordStartSec} from "../data/timestamps";
import {
  BEAT_LAYOUT,
  COLORS,
  cueSpring,
  FONTS,
  secToFrame,
  TABULAR_MONO_STYLE,
} from "../theme";

const OFFSET = BEAT_LAYOUT.beat3.audioOffset;

// Pipeline ingestion timestamps
const T_STRIPE = secToFrame(getWordStartSec("beat3", "stripe"), OFFSET);
const T_BANK = secToFrame(getWordStartSec("beat3", "bank"), OFFSET);
const T_CLOUD = secToFrame(getWordStartSec("beat3", "cloud"), OFFSET);
const T_PAYROLL = secToFrame(getWordStartSec("beat3", "payroll"), OFFSET);

// Layer 1: FACTS
const T_FACTS = secToFrame(getWordStartSec("beat3", "facts"), OFFSET);
const T_GPU = secToFrame(getWordStartSec("beat3", "idle"), OFFSET);
const T_SEATS = secToFrame(getWordStartSec("beat3", "unused"), OFFSET);
const T_VENDOR = secToFrame(getWordStartSec("beat3", "vendor"), OFFSET);

// Layer 2: EXPERIENCES
const T_EXP = secToFrame(getWordStartSec("beat3", "experiences"), OFFSET);
const T_Q1 = secToFrame(getWordStartSec("beat3", "q1"), OFFSET);
const T_CAC = secToFrame(getWordStartSec("beat3", "cac"), OFFSET);
const T_WEEKS = secToFrame(getWordStartSec("beat3", "six"), OFFSET);

// Layer 3: REFLECTION + RUNWAY CHART
const T_REFLECT = secToFrame(getWordStartSec("beat3", "reflection"), OFFSET);
const T_HIRES = secToFrame(getWordStartSec("beat3", "two", 1), OFFSET);
const T_14MO = secToFrame(getWordStartSec("beat3", "fourteen"), OFFSET);
const T_85MO = secToFrame(getWordStartSec("beat3", "eight"), OFFSET);

// Monthly cash trajectory (% of $620k reserve) across M0..M16
const BASELINE_RUNWAY: readonly [number, number][] = [
  [0, 100],
  [2, 87],
  [4, 74],
  [6, 61],
  [8, 46],
  [10, 31],
  [12, 16],
  [14, 0],
  [16, 0],
];

const HIRE_RUNWAY: readonly [number, number][] = [
  [0, 100],
  [2, 82],
  [4, 60],
  [6, 36],
  [7.5, 16],
  [8.5, 0],
  [10, 0],
  [14, 0],
  [16, 0],
];

export const Beat3HindsightMemory: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const stripeS = cueSpring(frame, T_STRIPE, fps);
  const bankS = cueSpring(frame, T_BANK, fps);
  const cloudS = cueSpring(frame, T_CLOUD, fps);
  const payrollS = cueSpring(frame, T_PAYROLL, fps);

  const factsS = cueSpring(frame, T_FACTS, fps);
  const gpuS = cueSpring(frame, T_GPU, fps);
  const seatsS = cueSpring(frame, T_SEATS, fps);
  const vendorS = cueSpring(frame, T_VENDOR, fps);

  const expS = cueSpring(frame, T_EXP, fps);
  const q1S = cueSpring(frame, T_Q1, fps);
  const cacS = cueSpring(frame, T_CAC, fps);
  const weeksS = cueSpring(frame, T_WEEKS, fps);

  const reflectS = cueSpring(frame, T_REFLECT, fps);
  const hiresS = cueSpring(frame, T_HIRES, fps);
  const baselineS = cueSpring(frame, T_14MO - 10, fps);
  const dropS = cueSpring(frame, T_85MO - 2, fps);

  const runwayMonths = interpolate(dropS, [0, 1], [14.0, 8.5], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Active card highlight (1=Facts, 2=Experiences, 3=Reflection)
  const activeLayer =
    frame >= T_REFLECT ? 3 : frame >= T_EXP ? 2 : frame >= T_FACTS ? 1 : 0;

  const sources = [
    {label: "Stripe MRR", s: stripeS},
    {label: "Bank Exports", s: bankS},
    {label: "AWS / Cloud", s: cloudS},
    {label: "Payroll Logs", s: payrollS},
  ];

  // SVG Chart dimensions
  const svgW = 1140;
  const svgH = 265;
  const padL = 62;
  const padR = 36;
  const padT = 26;
  const padB = 42;
  const plotW = svgW - padL - padR;
  const plotH = svgH - padT - padB;

  const toX = (m: number) => padL + (m / 16) * plotW;
  const toY = (pct: number) => padT + ((100 - pct) / 100) * plotH;

  const baselinePath = BASELINE_RUNWAY.map(
    ([m, p], i) => `${i === 0 ? "M" : "L"} ${toX(m).toFixed(1)} ${toY(p).toFixed(1)}`,
  ).join(" ");

  const hirePath = HIRE_RUNWAY.map(
    ([m, p], i) => `${i === 0 ? "M" : "L"} ${toX(m).toFixed(1)} ${toY(p).toFixed(1)}`,
  ).join(" ");

  const hireAreaPath = `${hirePath} L ${toX(8.5).toFixed(1)} ${toY(0).toFixed(
    1,
  )} L ${toX(0).toFixed(1)} ${toY(0).toFixed(1)} Z`;

  return (
    <SceneChrome
      beatIndex={3}
      beatLabel="03 / PERSISTENT FINANCIAL MEMORY"
      beatTitle="Powered by Hindsight's 3-Layer Architecture"
      accentColor={COLORS.emerald}
    >
      <Audio from={OFFSET} src={staticFile("audio/beat3.mp3")} />

      <div
        style={{
          display: "flex",
          flexDirection: "column",
          height: "100%",
          gap: 18,
        }}
      >
        {/* TOP INGESTION PIPELINE BAR */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            padding: "12px 20px",
            borderRadius: 14,
            backgroundColor: COLORS.card,
            border: `1px solid ${COLORS.border}`,
          }}
        >
          <div style={{display: "flex", alignItems: "center", gap: 12}}>
            <span
              style={{
                ...TABULAR_MONO_STYLE,
                fontSize: 12,
                letterSpacing: "0.12em",
                color: COLORS.textDim,
              }}
            >
              RAW LEDGER INGESTION:
            </span>
            {sources.map((src) => (
              <div
                key={src.label}
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 13,
                  padding: "5px 12px",
                  borderRadius: 8,
                  backgroundColor:
                    src.s > 0.2 ? COLORS.emeraldSoft : "rgba(255,255,255,0.04)",
                  border: `1px solid ${
                    src.s > 0.2 ? COLORS.emeraldBorder : COLORS.border
                  }`,
                  color: src.s > 0.2 ? COLORS.emerald : COLORS.textDim,
                  scale: `${interpolate(src.s, [0, 1], [0.94, 1])}`,
                }}
              >
                ● {src.label}
              </div>
            ))}
          </div>

          <div
            style={{
              ...TABULAR_MONO_STYLE,
              fontSize: 13,
              fontWeight: 600,
              color: COLORS.text,
            }}
          >
            → HINDSIGHT LIVING MEMORY
          </div>
        </div>

        {/* THREE MEMORY LAYER CARDS */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(3, 1fr)",
            gap: 22,
            height: 356,
          }}
        >
          {/* CARD 1: FACTS */}
          <div
            style={{
              backgroundColor: COLORS.card,
              border: `1px solid ${
                activeLayer === 1
                  ? COLORS.amber
                  : factsS > 0.2
                    ? COLORS.borderStrong
                    : COLORS.border
              }`,
              borderRadius: 18,
              padding: "22px 24px",
              display: "flex",
              flexDirection: "column",
              justifyContent: "space-between",
              opacity: interpolate(factsS, [0, 1], [0.32, 1]),
              translate: `0px ${interpolate(factsS, [0, 1], [14, 0])}px`,
            }}
          >
            <div>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                }}
              >
                <span
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 12,
                    fontWeight: 700,
                    letterSpacing: "0.14em",
                    color: COLORS.amber,
                  }}
                >
                  LAYER 01 · FACTS
                </span>
                <span
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 11,
                    color: COLORS.textDim,
                  }}
                >
                  BURN & VENDOR CREEP
                </span>
              </div>
              <div
                style={{
                  fontFamily: FONTS.display,
                  fontSize: 23,
                  fontWeight: 600,
                  marginTop: 6,
                }}
              >
                Silent Spend Drift
              </div>
            </div>

            <div style={{display: "flex", flexDirection: "column", gap: 10}}>
              {[
                {
                  label: "AWS p4d GPU (Idle 19d)",
                  amt: "+$4,200/mo",
                  s: gpuS,
                },
                {
                  label: "Unused SaaS Seats (14)",
                  amt: "+$1,680/mo",
                  s: seatsS,
                },
                {
                  label: "Vendor Hike vs 90d Ago",
                  amt: "+22% drift",
                  s: vendorS,
                },
              ].map((item) => (
                <div
                  key={item.label}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    padding: "11px 14px",
                    borderRadius: 10,
                    backgroundColor: "#101012",
                    border: `1px solid ${
                      item.s > 0.2 ? "rgba(245,158,11,0.38)" : COLORS.border
                    }`,
                    opacity: interpolate(item.s, [0, 1], [0.25, 1]),
                    translate: `${interpolate(item.s, [0, 1], [12, 0])}px 0px`,
                  }}
                >
                  <span
                    style={{
                      fontFamily: FONTS.sans,
                      fontSize: 15,
                      color: COLORS.text,
                      fontWeight: 500,
                    }}
                  >
                    {item.label}
                  </span>
                  <span
                    style={{
                      ...TABULAR_MONO_STYLE,
                      fontSize: 14,
                      fontWeight: 700,
                      color: COLORS.amber,
                    }}
                  >
                    {item.amt}
                  </span>
                </div>
              ))}
            </div>

            <div
              style={{
                ...TABULAR_MONO_STYLE,
                fontSize: 12,
                color: COLORS.textDim,
              }}
            >
              CONTINUOUS INFRA + SAAS TELEMETRY
            </div>
          </div>

          {/* CARD 2: EXPERIENCES */}
          <div
            style={{
              backgroundColor: COLORS.card,
              border: `1px solid ${
                activeLayer === 2
                  ? COLORS.danger
                  : expS > 0.2
                    ? COLORS.borderStrong
                    : COLORS.border
              }`,
              borderRadius: 18,
              padding: "22px 24px",
              display: "flex",
              flexDirection: "column",
              justifyContent: "space-between",
              opacity: interpolate(expS, [0, 1], [0.32, 1]),
              translate: `0px ${interpolate(expS, [0, 1], [14, 0])}px`,
            }}
          >
            <div>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                }}
              >
                <span
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 12,
                    fontWeight: 700,
                    letterSpacing: "0.14em",
                    color: COLORS.danger,
                  }}
                >
                  LAYER 02 · EXPERIENCES
                </span>
                <span
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 11,
                    color: COLORS.textDim,
                  }}
                >
                  MEMORY OF PAST ROI
                </span>
              </div>
              <div
                style={{
                  fontFamily: FONTS.display,
                  fontSize: 23,
                  fontWeight: 600,
                  marginTop: 6,
                }}
              >
                Recalled Allocation Bets
              </div>
            </div>

            <div
              style={{
                padding: "14px 16px",
                borderRadius: 12,
                backgroundColor: "#101012",
                border: `1px solid ${
                  q1S > 0.2 ? COLORS.dangerBorder : COLORS.border
                }`,
                opacity: interpolate(q1S, [0, 1], [0.3, 1]),
              }}
            >
              <div
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 12,
                  color: COLORS.textDim,
                }}
              >
                Q1 HISTORICAL EVENT
              </div>
              <div
                style={{
                  fontFamily: FONTS.sans,
                  fontSize: 16,
                  fontWeight: 600,
                  color: COLORS.text,
                  marginTop: 4,
                }}
              >
                Ad Spend +40% before onboarding retention fix
              </div>

              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "1fr 1fr",
                  gap: 10,
                  marginTop: 14,
                }}
              >
                <div
                  style={{
                    padding: "10px 12px",
                    borderRadius: 8,
                    backgroundColor: COLORS.dangerSoft,
                    border: `1px solid ${COLORS.dangerBorder}`,
                    opacity: cacS,
                    scale: `${interpolate(cacS, [0, 1], [0.9, 1])}`,
                  }}
                >
                  <div
                    style={{
                      ...TABULAR_MONO_STYLE,
                      fontSize: 11,
                      color: COLORS.textMuted,
                    }}
                  >
                    CAC SPIKE
                  </div>
                  <div
                    style={{
                      ...TABULAR_MONO_STYLE,
                      fontSize: 22,
                      fontWeight: 700,
                      color: COLORS.danger,
                      marginTop: 2,
                    }}
                  >
                    2.1×
                  </div>
                </div>

                <div
                  style={{
                    padding: "10px 12px",
                    borderRadius: 8,
                    backgroundColor: COLORS.dangerSoft,
                    border: `1px solid ${COLORS.dangerBorder}`,
                    opacity: weeksS,
                    scale: `${interpolate(weeksS, [0, 1], [0.9, 1])}`,
                  }}
                >
                  <div
                    style={{
                      ...TABULAR_MONO_STYLE,
                      fontSize: 11,
                      color: COLORS.textMuted,
                    }}
                  >
                    RUNWAY LOST
                  </div>
                  <div
                    style={{
                      ...TABULAR_MONO_STYLE,
                      fontSize: 22,
                      fontWeight: 700,
                      color: COLORS.danger,
                      marginTop: 2,
                    }}
                  >
                    -6.0 WKS
                  </div>
                </div>
              </div>
            </div>

            <div
              style={{
                ...TABULAR_MONO_STYLE,
                fontSize: 12,
                color: COLORS.textDim,
              }}
            >
              CAUSAL OUTCOMES INDEXED BY DECISION
            </div>
          </div>

          {/* CARD 3: REFLECTION */}
          <div
            style={{
              backgroundColor: COLORS.card,
              border: `1px solid ${
                activeLayer === 3
                  ? COLORS.emerald
                  : reflectS > 0.2
                    ? COLORS.borderStrong
                    : COLORS.border
              }`,
              borderRadius: 18,
              padding: "22px 24px",
              display: "flex",
              flexDirection: "column",
              justifyContent: "space-between",
              opacity: interpolate(reflectS, [0, 1], [0.32, 1]),
              translate: `0px ${interpolate(reflectS, [0, 1], [14, 0])}px`,
            }}
          >
            <div>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                }}
              >
                <span
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 12,
                    fontWeight: 700,
                    letterSpacing: "0.14em",
                    color: COLORS.emerald,
                  }}
                >
                  LAYER 03 · REFLECTION
                </span>
                <span
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 11,
                    color: COLORS.textDim,
                  }}
                >
                  RUNWAY SIMULATION
                </span>
              </div>
              <div
                style={{
                  fontFamily: FONTS.display,
                  fontSize: 23,
                  fontWeight: 600,
                  marginTop: 6,
                }}
              >
                Pre-Spend Stress Test
              </div>
            </div>

            {/* Founder Query Box */}
            <div
              style={{
                padding: "14px 16px",
                borderRadius: 12,
                backgroundColor: "#101012",
                border: `1px solid ${COLORS.borderStrong}`,
              }}
            >
              <div
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 11,
                  color: COLORS.emerald,
                }}
              >
                FOUNDER PROMPT
              </div>
              <div
                style={{
                  fontFamily: FONTS.sans,
                  fontSize: 16,
                  fontWeight: 500,
                  color: COLORS.text,
                  marginTop: 6,
                  lineHeight: 1.35,
                }}
              >
                &ldquo;Can we afford two senior engineers right now?&rdquo;
              </div>
            </div>

            {/* Simulation Toggle */}
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                padding: "12px 14px",
                borderRadius: 12,
                backgroundColor:
                  hiresS > 0.3 ? COLORS.dangerSoft : "rgba(255,255,255,0.03)",
                border: `1px solid ${
                  hiresS > 0.3 ? COLORS.dangerBorder : COLORS.border
                }`,
              }}
            >
              <div>
                <div
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 14,
                    fontWeight: 700,
                    color: COLORS.text,
                  }}
                >
                  +2 Senior Hires
                </div>
                <div
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 12,
                    color: COLORS.textMuted,
                  }}
                >
                  +$34k/mo + ramp variance
                </div>
              </div>
              {/* Pill Switch */}
              <div
                style={{
                  width: 50,
                  height: 28,
                  borderRadius: 999,
                  backgroundColor:
                    hiresS > 0.5 ? COLORS.danger : "rgba(255,255,255,0.16)",
                  padding: 3,
                  display: "flex",
                  alignItems: "center",
                }}
              >
                <div
                  style={{
                    width: 22,
                    height: 22,
                    borderRadius: "50%",
                    backgroundColor: COLORS.text,
                    translate: `${interpolate(hiresS, [0, 1], [0, 22])}px 0px`,
                  }}
                />
              </div>
            </div>
          </div>
        </div>

        {/* BOTTOM PANEL: INTERACTIVE RUNWAY SIMULATION CHART */}
        <div
          style={{
            flex: 1,
            backgroundColor: COLORS.card,
            border: `1px solid ${
              dropS > 0.3 ? COLORS.dangerBorder : COLORS.borderStrong
            }`,
            borderRadius: 20,
            padding: "20px 26px",
            display: "grid",
            gridTemplateColumns: "340px 1fr",
            gap: 28,
            alignItems: "center",
          }}
        >
          {/* Left Readout Column */}
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              justifyContent: "space-between",
              height: "100%",
              borderRight: `1px solid ${COLORS.border}`,
              paddingRight: 24,
            }}
          >
            <div>
              <div
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 12,
                  letterSpacing: "0.12em",
                  color: COLORS.textDim,
                }}
              >
                SIMULATED CASH-OUT DATE
              </div>
              <div
                style={{
                  display: "flex",
                  alignItems: "baseline",
                  gap: 14,
                  marginTop: 8,
                }}
              >
                <span
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 58,
                    fontWeight: 700,
                    lineHeight: 1,
                    color: dropS > 0.35 ? COLORS.danger : COLORS.emerald,
                  }}
                >
                  {runwayMonths.toFixed(1)}
                </span>
                <span
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 20,
                    fontWeight: 600,
                    color: COLORS.textMuted,
                  }}
                >
                  MONTHS
                </span>
              </div>

              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 10,
                  marginTop: 10,
                  opacity: baselineS,
                }}
              >
                <span
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 13,
                    color: COLORS.emerald,
                  }}
                >
                  BASELINE: 14.0 MO
                </span>
                <span style={{color: COLORS.textDim}}>→</span>
                <span
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 13,
                    fontWeight: 700,
                    color: COLORS.danger,
                    opacity: dropS,
                  }}
                >
                  -5.5 MO DELTA
                </span>
              </div>
            </div>

            {/* Q1 Burn Spike Warning Flag */}
            <div
              style={{
                padding: "12px 14px",
                borderRadius: 12,
                backgroundColor: COLORS.dangerSoft,
                border: `1px solid ${COLORS.dangerBorder}`,
                opacity: dropS,
                scale: `${interpolate(dropS, [0, 1], [0.94, 1])}`,
              }}
            >
              <div
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 12,
                  fontWeight: 700,
                  color: COLORS.danger,
                }}
              >
                ⚑ WARNING FLAG · Q1 BURN SPIKE
              </div>
              <div
                style={{
                  fontFamily: FONTS.sans,
                  fontSize: 13,
                  color: COLORS.text,
                  marginTop: 4,
                  lineHeight: 1.35,
                }}
              >
                Factors historical burn variance, seasonal dips & 90d hiring ramp lag.
              </div>
            </div>
          </div>

          {/* Right SVG Trajectory */}
          <div style={{width: "100%", height: "100%", display: "flex", alignItems: "center"}}>
            <svg
              viewBox={`0 0 ${svgW} ${svgH}`}
              style={{width: "100%", height: "auto", overflow: "visible"}}
            >
              <defs>
                <linearGradient id="simDangerFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={COLORS.danger} stopOpacity="0.28" />
                  <stop offset="100%" stopColor={COLORS.danger} stopOpacity="0.02" />
                </linearGradient>
              </defs>

              {/* Grid */}
              {[100, 50, 0].map((val) => {
                const y = toY(val);
                return (
                  <g key={val}>
                    <line
                      x1={padL}
                      y1={y}
                      x2={svgW - padR}
                      y2={y}
                      stroke="rgba(255,255,255,0.08)"
                      strokeDasharray={val === 0 ? undefined : "4 6"}
                    />
                    <text
                      x={padL - 12}
                      y={y + 4}
                      textAnchor="end"
                      fill={COLORS.textDim}
                      fontSize={12}
                      fontFamily={FONTS.mono}
                    >
                      ${Math.round(val * 6.2)}k
                    </text>
                  </g>
                );
              })}

              {/* X-axis months */}
              {[0, 2, 4, 6, 8, 10, 12, 14, 16].map((m) => (
                <text
                  key={m}
                  x={toX(m)}
                  y={svgH - 10}
                  textAnchor="middle"
                  fill={COLORS.textDim}
                  fontSize={12}
                  fontFamily={FONTS.mono}
                >
                  M{m}
                </text>
              ))}

              {/* Baseline 14.0m green curve */}
              <path
                d={baselinePath}
                fill="none"
                stroke={COLORS.emerald}
                strokeWidth={3.2}
                strokeDasharray={dropS > 0.2 ? "7 5" : undefined}
                opacity={interpolate(dropS, [0, 1], [0.95, 0.55])}
              />
              <circle
                cx={toX(14)}
                cy={toY(0)}
                r={6}
                fill={COLORS.emerald}
                stroke={COLORS.bg}
                strokeWidth={2}
              />
              <rect
                x={toX(14) - 72}
                y={toY(0) - 42}
                width={144}
                height={26}
                rx={6}
                fill={COLORS.bg}
                stroke={COLORS.emeraldBorder}
              />
              <text
                x={toX(14)}
                y={toY(0) - 24}
                textAnchor="middle"
                fill={COLORS.emerald}
                fontSize={12}
                fontWeight={700}
                fontFamily={FONTS.mono}
              >
                BASELINE: 14.0 MO
              </text>

              {/* Simulated +2 Hires curve */}
              {hiresS > 0.05 && (
                <g opacity={hiresS}>
                  <path d={hireAreaPath} fill="url(#simDangerFill)" />
                  <path
                    d={hirePath}
                    fill="none"
                    stroke={COLORS.danger}
                    strokeWidth={4}
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                  {/* Inflection flag at M4 */}
                  <line
                    x1={toX(4)}
                    y1={toY(60)}
                    x2={toX(4)}
                    y2={toY(60) - 48}
                    stroke={COLORS.danger}
                    strokeWidth={1.5}
                  />
                  <rect
                    x={toX(4) + 2}
                    y={toY(60) - 52}
                    width={170}
                    height={24}
                    rx={6}
                    fill={COLORS.danger}
                  />
                  <text
                    x={toX(4) + 87}
                    y={toY(60) - 36}
                    textAnchor="middle"
                    fill={COLORS.text}
                    fontSize={11}
                    fontWeight={700}
                    fontFamily={FONTS.mono}
                  >
                    ⚑ Q1 BURN SPIKE REF
                  </text>

                  {/* Cash-out marker at 8.5 MO */}
                  <circle
                    cx={toX(8.5)}
                    cy={toY(0)}
                    r={14}
                    fill={COLORS.danger}
                    opacity={0.25 * dropS}
                  />
                  <circle
                    cx={toX(8.5)}
                    cy={toY(0)}
                    r={7}
                    fill={COLORS.danger}
                    stroke={COLORS.bg}
                    strokeWidth={2.5}
                  />
                  {dropS > 0.2 && (
                    <g opacity={dropS}>
                      <rect
                        x={toX(8.5) - 72}
                        y={toY(0) - 46}
                        width={144}
                        height={30}
                        rx={7}
                        fill={COLORS.bg}
                        stroke={COLORS.danger}
                        strokeWidth={1.5}
                      />
                      <text
                        x={toX(8.5)}
                        y={toY(0) - 27}
                        textAnchor="middle"
                        fill={COLORS.danger}
                        fontSize={13}
                        fontWeight={700}
                        fontFamily={FONTS.mono}
                      >
                        8.5 MO CASH-OUT
                      </text>
                    </g>
                  )}
                </g>
              )}
            </svg>
          </div>
        </div>
      </div>
    </SceneChrome>
  );
};
