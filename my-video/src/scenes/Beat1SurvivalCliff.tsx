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

const OFFSET = BEAT_LAYOUT.beat1.audioOffset;

const T_MEMORY = secToFrame(getWordStartSec("beat1", "zero"), OFFSET);
const T_NINETY = secToFrame(getWordStartSec("beat1", "ninety"), OFFSET);
const T_YEAR5 = secToFrame(getWordStartSec("beat1", "half"), OFFSET);
const T_YEAR10 = secToFrame(getWordStartSec("beat1", "seventy"), OFFSET);
const T_CLIFF = secToFrame(getWordStartSec("beat1", "ten"), OFFSET) + 8;
const T_HIRING = secToFrame(getWordStartSec("beat1", "premature"), OFFSET);
const T_CLOUD = secToFrame(getWordStartSec("beat1", "cloud"), OFFSET);
const T_ADS = secToFrame(getWordStartSec("beat1", "scaling"), OFFSET);

const BLS_POINTS: readonly [number, number][] = [
  [0, 100],
  [1, 81],
  [2, 70],
  [3, 62],
  [4, 55],
  [5, 50],
  [6, 44],
  [7, 40],
  [8, 36],
  [9, 33],
  [10, 30],
];

// Cash burn-down (% of initial $500k) showing sudden cliff after premature spend
const CLIFF_POINTS: readonly [number, number][] = [
  [0, 100],
  [1, 93],
  [2, 85],
  [3, 77],
  [4, 68],
  [5, 55],
  [6, 37],
  [7, 17],
  [8, 2],
  [9, 0],
  [10, 0],
];

const EXPECTED_POINTS: readonly [number, number][] = [
  [0, 100],
  [1, 93],
  [2, 86],
  [3, 79],
  [4, 72],
  [5, 65],
  [6, 58],
  [7, 51],
  [8, 44],
  [9, 37],
  [10, 30],
];

export const Beat1SurvivalCliff: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const introS = cueSpring(frame, 0, fps);
  const memoryS = cueSpring(frame, T_MEMORY, fps);
  const ninetyS = cueSpring(frame, T_NINETY, fps);
  const yr5S = cueSpring(frame, T_YEAR5, fps);
  const yr10S = cueSpring(frame, T_YEAR10, fps);
  const cliffBlend = cueSpring(frame, T_CLIFF, fps, {damping: 16, stiffness: 100});

  const hiringS = cueSpring(frame, T_HIRING, fps);
  const cloudS = cueSpring(frame, T_CLOUD, fps);
  const adsS = cueSpring(frame, T_ADS, fps);

  const ninetyCount = Math.round(
    interpolate(ninetyS, [0, 1], [0, 90], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }),
  );

  // Subtle bank balance drain before the cliff reveal
  const cashDisplay = Math.round(
    interpolate(frame, [0, T_CLIFF], [482400, 419200], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }),
  );

  // SVG coordinate mapping
  const padL = 78;
  const padR = 44;
  const padT = 38;
  const padB = 64;
  const svgW = 980;
  const svgH = 540;
  const plotW = svgW - padL - padR;
  const plotH = svgH - padT - padB;

  const toX = (t: number) => padL + (t / 10) * plotW;
  const toY = (pct: number) => padT + ((100 - pct) / 100) * plotH;

  // Draw progress of survival curve before cliff morph
  const curveDraw = interpolate(
    frame,
    [T_MEMORY - 30, T_YEAR10 + 18],
    [0.08, 1],
    {extrapolateLeft: "clamp", extrapolateRight: "clamp"},
  );

  const blendedPoints = BLS_POINTS.map(([x, yBls], idx) => {
    const yCliff = CLIFF_POINTS[idx][1];
    const y = interpolate(cliffBlend, [0, 1], [yBls, yCliff]);
    return [toX(x), toY(y)] as const;
  });

  const maxIdx = Math.max(1, Math.floor(curveDraw * (blendedPoints.length - 1)));
  const visiblePts = blendedPoints.slice(0, maxIdx + 1);
  const linePath = visiblePts
    .map(([x, y], i) => `${i === 0 ? "M" : "L"} ${x.toFixed(1)} ${y.toFixed(1)}`)
    .join(" ");

  const areaPath =
    visiblePts.length > 1
      ? `${linePath} L ${visiblePts[visiblePts.length - 1][0].toFixed(1)} ${(
          padT + plotH
        ).toFixed(1)} L ${visiblePts[0][0].toFixed(1)} ${(padT + plotH).toFixed(
          1,
        )} Z`
      : "";

  const expectedPath = EXPECTED_POINTS.map(
    ([x, y], i) =>
      `${i === 0 ? "M" : "L"} ${toX(x).toFixed(1)} ${toY(y).toFixed(1)}`,
  ).join(" ");

  const yr5Pt = blendedPoints[5];
  const yr10Pt = blendedPoints[10];
  const cliffPt = blendedPoints[8]; // Month 8 cliff crash

  const killers = [
    {
      id: "01",
      title: "Premature Hiring",
      meta: "+$34k/mo fixed payroll",
      s: hiringS,
    },
    {
      id: "02",
      title: "Cloud & SaaS Burn Creep",
      meta: "Idle GPUs & unmonitored seats",
      s: cloudS,
    },
    {
      id: "03",
      title: "Scaling Ads Pre-Retention",
      meta: "Paid burn into leaky funnel",
      s: adsS,
    },
  ];

  return (
    <SceneChrome
      beatIndex={1}
      beatLabel="01 / THE PROBLEM"
      beatTitle="Why Early-Stage Startups Die"
      accentColor={COLORS.danger}
    >
      <Audio from={OFFSET} src={staticFile("audio/beat1.mp3")} />

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "640px 1fr",
          gap: 44,
          height: "100%",
          alignItems: "stretch",
        }}
      >
        {/* LEFT COLUMN */}
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
          }}
        >
          <div
            style={{
              opacity: introS,
              translate: `0px ${(1 - introS) * 18}px`,
            }}
          >
            <div
              style={{
                ...TABULAR_MONO_STYLE,
                fontSize: 13,
                letterSpacing: "0.14em",
                color: COLORS.danger,
                textTransform: "uppercase",
                marginBottom: 14,
              }}
            >
              CAPITAL ALLOCATION FAILURE
            </div>
            <h1
              style={{
                fontFamily: FONTS.display,
                fontSize: 52,
                lineHeight: 1.06,
                letterSpacing: "-0.03em",
                fontWeight: 700,
                margin: 0,
                color: COLORS.text,
              }}
            >
              Startups don&apos;t die from bad product.
            </h1>
            <p
              style={{
                fontFamily: FONTS.sans,
                fontSize: 21,
                lineHeight: 1.45,
                color: COLORS.textMuted,
                marginTop: 18,
                marginBottom: 0,
              }}
            >
              Founders allocate capital blindly off a bank balance—with{" "}
              <span
                style={{
                  color: memoryS > 0.2 ? COLORS.danger : COLORS.text,
                  fontWeight: 600,
                }}
              >
                zero institutional memory
              </span>
              .
            </p>
          </div>

          {/* Middle Card: Bank Balance Illusion -> 90% Failure Rate */}
          <div
            style={{
              backgroundColor: COLORS.card,
              border: `1px solid ${
                ninetyS > 0.1 ? COLORS.dangerBorder : COLORS.border
              }`,
              borderRadius: 16,
              padding: "24px 28px",
              display: "flex",
              flexDirection: "column",
              gap: 16,
            }}
          >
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
                  fontSize: 13,
                  color: COLORS.textDim,
                  letterSpacing: "0.1em",
                }}
              >
                CHECKING · ****4819
              </span>
              <span
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 12,
                  padding: "4px 10px",
                  borderRadius: 6,
                  backgroundColor: COLORS.dangerSoft,
                  color: COLORS.danger,
                  opacity: memoryS,
                }}
              >
                MEMORY: 0 EVENTS
              </span>
            </div>

            <div
              style={{
                display: "flex",
                alignItems: "baseline",
                justifyContent: "space-between",
              }}
            >
              <div>
                <div
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 34,
                    fontWeight: 600,
                    color: COLORS.text,
                  }}
                >
                  ${cashDisplay.toLocaleString("en-US")}
                </div>
                <div
                  style={{
                    fontFamily: FONTS.sans,
                    fontSize: 14,
                    color: COLORS.textDim,
                    marginTop: 4,
                  }}
                >
                  Static balance hides burn velocity
                </div>
              </div>

              {/* 90% Failure Callout */}
              <div
                style={{
                  textAlign: "right",
                  opacity: ninetyS,
                  scale: `${interpolate(ninetyS, [0, 1], [0.85, 1])}`,
                }}
              >
                <div
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 54,
                    fontWeight: 700,
                    lineHeight: 1,
                    color: COLORS.danger,
                  }}
                >
                  ~{ninetyCount}%
                </div>
                <div
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 12,
                    color: COLORS.textMuted,
                    letterSpacing: "0.08em",
                    marginTop: 6,
                  }}
                >
                  STARTUPS FAIL
                </div>
              </div>
            </div>
          </div>

          {/* Silent Killers Stack */}
          <div style={{display: "flex", flexDirection: "column", gap: 10}}>
            <div
              style={{
                ...TABULAR_MONO_STYLE,
                fontSize: 12,
                letterSpacing: "0.14em",
                color: COLORS.textDim,
                marginBottom: 2,
              }}
            >
              TOP SILENT KILLERS
            </div>
            {killers.map((k) => (
              <div
                key={k.id}
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  padding: "13px 18px",
                  borderRadius: 12,
                  backgroundColor: COLORS.card,
                  border: `1px solid ${
                    k.s > 0.2 ? COLORS.dangerBorder : COLORS.border
                  }`,
                  opacity: interpolate(k.s, [0, 1], [0.25, 1]),
                  translate: `${interpolate(k.s, [0, 1], [16, 0])}px 0px`,
                }}
              >
                <div style={{display: "flex", alignItems: "center", gap: 14}}>
                  <span
                    style={{
                      ...TABULAR_MONO_STYLE,
                      fontSize: 13,
                      color: COLORS.danger,
                      fontWeight: 600,
                    }}
                  >
                    {k.id}
                  </span>
                  <span
                    style={{
                      fontFamily: FONTS.sans,
                      fontSize: 17,
                      fontWeight: 600,
                      color: COLORS.text,
                    }}
                  >
                    {k.title}
                  </span>
                </div>
                <span
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 13,
                    color: COLORS.textMuted,
                  }}
                >
                  {k.meta}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* RIGHT COLUMN: SURVIVAL CURVE -> CASH-OUT CLIFF */}
        <div
          style={{
            backgroundColor: COLORS.card,
            border: `1px solid ${COLORS.borderStrong}`,
            borderRadius: 20,
            padding: "28px 32px",
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
            position: "relative",
          }}
        >
          {/* Chart Header */}
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "flex-start",
            }}
          >
            <div>
              <div
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 13,
                  letterSpacing: "0.12em",
                  color: cliffBlend > 0.5 ? COLORS.danger : COLORS.textMuted,
                  textTransform: "uppercase",
                }}
              >
                {cliffBlend > 0.5
                  ? "STARTUP RUNWAY BURN-DOWN · CASH-OUT CLIFF"
                  : "U.S. BUREAU OF LABOR STATISTICS (BLS) SURVIVAL CURVE"}
              </div>
              <div
                style={{
                  fontFamily: FONTS.display,
                  fontSize: 28,
                  fontWeight: 600,
                  color: COLORS.text,
                  marginTop: 6,
                }}
              >
                {cliffBlend > 0.5
                  ? "Unmonitored Burn Creates a Sudden Cliff"
                  : "Cohort Survival Rate by Operating Year"}
              </div>
            </div>

            <div style={{display: "flex", gap: 10}}>
              <div
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 13,
                  padding: "6px 12px",
                  borderRadius: 8,
                  backgroundColor: COLORS.dangerSoft,
                  border: `1px solid ${COLORS.dangerBorder}`,
                  color: COLORS.danger,
                  opacity: yr5S,
                }}
              >
                YR 5: -50%
              </div>
              <div
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 13,
                  padding: "6px 12px",
                  borderRadius: 8,
                  backgroundColor: COLORS.dangerSoft,
                  border: `1px solid ${COLORS.dangerBorder}`,
                  color: COLORS.danger,
                  opacity: yr10S,
                }}
              >
                YR 10: -70%
              </div>
            </div>
          </div>

          {/* SVG Plot */}
          <svg
            viewBox={`0 0 ${svgW} ${svgH}`}
            style={{width: "100%", height: "auto", overflow: "visible"}}
          >
            <defs>
              <linearGradient id="dangerArea" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={COLORS.danger} stopOpacity="0.34" />
                <stop offset="100%" stopColor={COLORS.danger} stopOpacity="0.02" />
              </linearGradient>
            </defs>

            {/* Horizontal Grid Lines */}
            {[100, 75, 50, 25, 0].map((val) => {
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
                    x={padL - 14}
                    y={y + 5}
                    textAnchor="end"
                    fill={COLORS.textDim}
                    fontSize={14}
                    fontFamily={FONTS.mono}
                  >
                    {cliffBlend > 0.5 ? `$${val * 5}k` : `${val}%`}
                  </text>
                </g>
              );
            })}

            {/* X-axis ticks */}
            {(cliffBlend > 0.5 ? [0, 2, 4, 6, 8, 10] : [0, 2, 5, 8, 10]).map(
              (t) => {
                const x = toX(t);
                return (
                  <text
                    key={t}
                    x={x}
                    y={svgH - 22}
                    textAnchor="middle"
                    fill={COLORS.textDim}
                    fontSize={14}
                    fontFamily={FONTS.mono}
                  >
                    {cliffBlend > 0.5 ? `M${t}` : `YR ${t}`}
                  </text>
                );
              },
            )}

            {/* Expected runway baseline (visible on cliff transition) */}
            {cliffBlend > 0.05 && (
              <path
                d={expectedPath}
                fill="none"
                stroke={COLORS.emerald}
                strokeWidth={2.5}
                strokeDasharray="8 6"
                opacity={cliffBlend * 0.65}
              />
            )}

            {/* Area fill under curve */}
            {areaPath && <path d={areaPath} fill="url(#dangerArea)" />}

            {/* Main Curve */}
            {linePath && (
              <path
                d={linePath}
                fill="none"
                stroke={COLORS.danger}
                strokeWidth={4.5}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            )}

            {/* Year 5 Marker */}
            {yr5S > 0.02 && cliffBlend < 0.85 && (
              <g opacity={yr5S * (1 - cliffBlend)}>
                <line
                  x1={yr5Pt[0]}
                  y1={yr5Pt[1]}
                  x2={yr5Pt[0]}
                  y2={padT + plotH}
                  stroke={COLORS.danger}
                  strokeDasharray="4 4"
                  opacity={0.6}
                />
                <circle
                  cx={yr5Pt[0]}
                  cy={yr5Pt[1]}
                  r={7}
                  fill={COLORS.danger}
                  stroke={COLORS.bg}
                  strokeWidth={3}
                />
                <rect
                  x={yr5Pt[0] - 86}
                  y={yr5Pt[1] - 50}
                  width={172}
                  height={34}
                  rx={8}
                  fill={COLORS.bg}
                  stroke={COLORS.dangerBorder}
                />
                <text
                  x={yr5Pt[0]}
                  y={yr5Pt[1] - 28}
                  textAnchor="middle"
                  fill={COLORS.text}
                  fontSize={14}
                  fontWeight={600}
                  fontFamily={FONTS.mono}
                >
                  YR 5 · 50% FAIL
                </text>
              </g>
            )}

            {/* Year 10 Marker */}
            {yr10S > 0.02 && cliffBlend < 0.85 && (
              <g opacity={yr10S * (1 - cliffBlend)}>
                <line
                  x1={yr10Pt[0]}
                  y1={yr10Pt[1]}
                  x2={yr10Pt[0]}
                  y2={padT + plotH}
                  stroke={COLORS.danger}
                  strokeDasharray="4 4"
                  opacity={0.6}
                />
                <circle
                  cx={yr10Pt[0]}
                  cy={yr10Pt[1]}
                  r={7}
                  fill={COLORS.danger}
                  stroke={COLORS.bg}
                  strokeWidth={3}
                />
                <rect
                  x={yr10Pt[0] - 156}
                  y={yr10Pt[1] - 50}
                  width={170}
                  height={34}
                  rx={8}
                  fill={COLORS.bg}
                  stroke={COLORS.dangerBorder}
                />
                <text
                  x={yr10Pt[0] - 71}
                  y={yr10Pt[1] - 28}
                  textAnchor="middle"
                  fill={COLORS.danger}
                  fontSize={14}
                  fontWeight={700}
                  fontFamily={FONTS.mono}
                >
                  YR 10 · 70% FAIL
                </text>
              </g>
            )}

            {/* Cash-Out Cliff Callout */}
            {cliffBlend > 0.2 && (
              <g opacity={cliffBlend}>
                <circle
                  cx={cliffPt[0]}
                  cy={cliffPt[1]}
                  r={18}
                  fill={COLORS.danger}
                  opacity={0.22}
                />
                <circle
                  cx={cliffPt[0]}
                  cy={cliffPt[1]}
                  r={8}
                  fill={COLORS.danger}
                  stroke={COLORS.bg}
                  strokeWidth={3}
                />
                <rect
                  x={cliffPt[0] - 220}
                  y={cliffPt[1] - 96}
                  width={236}
                  height={56}
                  rx={10}
                  fill={COLORS.bg}
                  stroke={COLORS.danger}
                  strokeWidth={1.5}
                />
                <text
                  x={cliffPt[0] - 102}
                  y={cliffPt[1] - 72}
                  textAnchor="middle"
                  fill={COLORS.danger}
                  fontSize={14}
                  fontWeight={700}
                  fontFamily={FONTS.mono}
                >
                  ⚠ CASH-OUT CLIFF
                </text>
                <text
                  x={cliffPt[0] - 102}
                  y={cliffPt[1] - 51}
                  textAnchor="middle"
                  fill={COLORS.textMuted}
                  fontSize={13}
                  fontFamily={FONTS.mono}
                >
                  -6.0 MO RUNWAY SHOCK
                </text>
              </g>
            )}
          </svg>

          {/* Footer Source Note */}
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              borderTop: `1px solid ${COLORS.border}`,
              paddingTop: 14,
            }}
          >
            <span
              style={{
                ...TABULAR_MONO_STYLE,
                fontSize: 13,
                color: COLORS.textDim,
              }}
            >
              SOURCE: U.S. BUREAU OF LABOR STATISTICS · STARTUP COHORT SURVIVAL
            </span>
            <span
              style={{
                ...TABULAR_MONO_STYLE,
                fontSize: 13,
                color: cliffBlend > 0.5 ? COLORS.emerald : COLORS.textDim,
              }}
            >
              {cliffBlend > 0.5
                ? "DASHED: DISCIPLINED BURN BASELINE"
                : "SOLID: SURVIVING FIRMS %"}
            </span>
          </div>
        </div>
      </div>
    </SceneChrome>
  );
};
