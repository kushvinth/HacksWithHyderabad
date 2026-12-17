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

const OFFSET = BEAT_LAYOUT.beat2.audioOffset;

const T_STATELESS = secToFrame(getWordStartSec("beat2", "stateless"), OFFSET);
const T_CSV = secToFrame(getWordStartSec("beat2", "upload"), OFFSET);
const T_GENERIC = secToFrame(getWordStartSec("beat2", "generic"), OFFSET);
const T_SIX_MO = secToFrame(getWordStartSec("beat2", "six"), OFFSET);
const T_JUDGMENT = secToFrame(getWordStartSec("beat2", "outsource"), OFFSET);
const T_ENGINE = secToFrame(getWordStartSec("beat2", "ruthless"), OFFSET);

const TIMELINE_NODES = [
  {
    id: "M-6",
    x: 105,
    y: 165,
    tag: "6 MO AGO",
    title: "Q1 Ads +40%",
    delta: "CAC 2.1× · -6w",
    tone: COLORS.danger,
  },
  {
    id: "M-4",
    x: 295,
    y: 95,
    tag: "4 MO AGO",
    title: "Idle GPUs",
    delta: "+$4.2k/mo",
    tone: COLORS.amber,
  },
  {
    id: "M-2",
    x: 485,
    y: 195,
    tag: "2 MO AGO",
    title: "SaaS Drift",
    delta: "+22% vendor",
    tone: COLORS.amber,
  },
  {
    id: "NOW",
    x: 690,
    y: 125,
    tag: "TODAY",
    title: "Pre-Spend Gate",
    delta: "Pattern Match",
    tone: COLORS.emerald,
  },
] as const;

export const Beat2StatelessFlaw: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const headerS = cueSpring(frame, 0, fps);
  const statelessS = cueSpring(frame, T_STATELESS, fps);
  const csvS = cueSpring(frame, T_CSV, fps);
  const genericS = cueSpring(frame, T_GENERIC, fps);
  const sixMoS = cueSpring(frame, T_SIX_MO, fps);
  const judgmentS = cueSpring(frame, T_JUDGMENT, fps);
  const engineS = cueSpring(frame, T_ENGINE, fps);

  const genericText =
    "Based on your uploaded CSV, consider reducing discretionary expenses and monitoring your monthly burn rate.";
  const typedChars = Math.floor(
    interpolate(frame, [T_GENERIC, T_GENERIC + 48], [0, genericText.length], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }),
  );

  // Node graph activation sequence
  const nodeActivation = [
    cueSpring(frame, T_SIX_MO - 4, fps),
    cueSpring(frame, T_SIX_MO + 14, fps),
    cueSpring(frame, T_SIX_MO + 28, fps),
    cueSpring(frame, T_ENGINE - 6, fps),
  ];

  const edgeProgress = interpolate(
    frame,
    [T_SIX_MO - 4, T_ENGINE + 10],
    [0, 1],
    {extrapolateLeft: "clamp", extrapolateRight: "clamp"},
  );

  return (
    <SceneChrome
      beatIndex={2}
      beatLabel="02 / THE STATELESS FLAW"
      beatTitle="Stateless Chatbots vs. Persistent Memory"
      accentColor={COLORS.amber}
    >
      <Audio from={OFFSET} src={staticFile("audio/beat2.mp3")} />

      <div
        style={{
          display: "flex",
          flexDirection: "column",
          height: "100%",
          justifyContent: "space-between",
          gap: 24,
        }}
      >
        {/* Top Header */}
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-end",
            opacity: headerS,
            translate: `0px ${(1 - headerS) * 14}px`,
          }}
        >
          <div>
            <h1
              style={{
                fontFamily: FONTS.display,
                fontSize: 46,
                fontWeight: 700,
                letterSpacing: "-0.03em",
                margin: 0,
                color: COLORS.text,
              }}
            >
              Stateless tools forget every mistake you paid for.
            </h1>
          </div>
          <div
            style={{
              ...TABULAR_MONO_STYLE,
              fontSize: 13,
              padding: "7px 14px",
              borderRadius: 8,
              backgroundColor: COLORS.card,
              border: `1px solid ${COLORS.border}`,
              color: COLORS.textMuted,
            }}
          >
            COMPARISON: EPHEMERAL PROMPT vs. GRAPH MEMORY
          </div>
        </div>

        {/* Split Screen Grid */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: 32,
            flex: 1,
            minHeight: 0,
          }}
        >
          {/* LEFT: GENERIC LLM (STATELESS) */}
          <div
            style={{
              backgroundColor: COLORS.card,
              border: `1px solid ${
                statelessS > 0.2 ? COLORS.dangerBorder : COLORS.border
              }`,
              borderRadius: 20,
              padding: "28px 30px",
              display: "flex",
              flexDirection: "column",
              justifyContent: "space-between",
              opacity: interpolate(statelessS, [0, 1], [0.85, 1]),
            }}
          >
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
              }}
            >
              <div>
                <div
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 12,
                    letterSpacing: "0.14em",
                    color: COLORS.textDim,
                  }}
                >
                  BASELINE APPROACH
                </div>
                <div
                  style={{
                    fontFamily: FONTS.display,
                    fontSize: 28,
                    fontWeight: 600,
                    marginTop: 4,
                  }}
                >
                  Generic LLM / Dashboard
                </div>
              </div>
              <span
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 12,
                  fontWeight: 700,
                  padding: "6px 12px",
                  borderRadius: 8,
                  backgroundColor: COLORS.dangerSoft,
                  border: `1px solid ${COLORS.dangerBorder}`,
                  color: COLORS.danger,
                  scale: `${interpolate(statelessS, [0, 1], [0.9, 1])}`,
                }}
              >
                STATELESS · 0 MEMORY
              </span>
            </div>

            {/* Simulated CSV Drop + Generic Response */}
            <div style={{display: "flex", flexDirection: "column", gap: 18}}>
              <div
                style={{
                  alignSelf: "flex-end",
                  display: "flex",
                  alignItems: "center",
                  gap: 12,
                  padding: "12px 18px",
                  borderRadius: 12,
                  backgroundColor: "#1D1D22",
                  border: `1px solid ${COLORS.borderStrong}`,
                  opacity: csvS,
                  translate: `0px ${(1 - csvS) * 14}px`,
                }}
              >
                <span
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 13,
                    padding: "4px 8px",
                    borderRadius: 6,
                    backgroundColor: "rgba(255,255,255,0.08)",
                    color: COLORS.text,
                  }}
                >
                  CSV
                </span>
                <span
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 15,
                    color: COLORS.text,
                  }}
                >
                  burn_october_export.csv
                </span>
                <span
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 12,
                    color: COLORS.textDim,
                  }}
                >
                  42 KB
                </span>
              </div>

              <div
                style={{
                  padding: "22px 24px",
                  borderRadius: 14,
                  backgroundColor: "#101012",
                  border: `1px solid ${COLORS.border}`,
                  minHeight: 154,
                  opacity: genericS,
                }}
              >
                <div
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 12,
                    color: COLORS.textDim,
                    marginBottom: 10,
                  }}
                >
                  ASSISTANT RESPONSE · CONTEXT RESET
                </div>
                <div
                  style={{
                    fontFamily: FONTS.sans,
                    fontSize: 20,
                    lineHeight: 1.5,
                    color: COLORS.textMuted,
                  }}
                >
                  &ldquo;{genericText.slice(0, typedChars)}&rdquo;
                </div>
              </div>
            </div>

            {/* Amnesia Warning */}
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                padding: "14px 18px",
                borderRadius: 12,
                backgroundColor: COLORS.dangerSoft,
                border: `1px solid ${COLORS.dangerBorder}`,
                opacity: sixMoS,
                translate: `0px ${(1 - sixMoS) * 10}px`,
              }}
            >
              <span
                style={{
                  fontFamily: FONTS.sans,
                  fontSize: 16,
                  fontWeight: 600,
                  color: COLORS.text,
                }}
              >
                ⚠ Blind to Q1 ad-spend mistake
              </span>
              <span
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 13,
                  color: COLORS.danger,
                  fontWeight: 600,
                }}
              >
                6 MO AGO = FORGOTTEN
              </span>
            </div>
          </div>

          {/* RIGHT: HINDSIGHT FINANCIAL OPS AGENT */}
          <div
            style={{
              backgroundColor: COLORS.card,
              border: `1px solid ${
                sixMoS > 0.2 ? COLORS.emeraldBorder : COLORS.borderStrong
              }`,
              borderRadius: 20,
              padding: "28px 30px",
              display: "flex",
              flexDirection: "column",
              justifyContent: "space-between",
            }}
          >
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
              }}
            >
              <div>
                <div
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 12,
                    letterSpacing: "0.14em",
                    color: COLORS.emerald,
                  }}
                >
                  HINDSIGHT ARCHITECTURE
                </div>
                <div
                  style={{
                    fontFamily: FONTS.display,
                    fontSize: 28,
                    fontWeight: 600,
                    marginTop: 4,
                  }}
                >
                  Financial Memory Graph
                </div>
              </div>
              <span
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 12,
                  fontWeight: 700,
                  padding: "6px 12px",
                  borderRadius: 8,
                  backgroundColor: COLORS.emeraldSoft,
                  border: `1px solid ${COLORS.emeraldBorder}`,
                  color: COLORS.emerald,
                }}
              >
                PERSISTENT TIMELINE
              </span>
            </div>

            {/* Timeline Node Graph SVG */}
            <div
              style={{
                backgroundColor: "#0E0E11",
                borderRadius: 14,
                border: `1px solid ${COLORS.border}`,
                padding: "12px 8px",
              }}
            >
              <svg viewBox="0 0 800 285" style={{width: "100%", height: "auto"}}>
                {/* Causal Timeline Edges */}
                {TIMELINE_NODES.slice(0, -1).map((node, idx) => {
                  const next = TIMELINE_NODES[idx + 1];
                  const segProg = interpolate(
                    edgeProgress,
                    [idx * 0.3, idx * 0.3 + 0.35],
                    [0, 1],
                    {extrapolateLeft: "clamp", extrapolateRight: "clamp"},
                  );
                  const x2 = interpolate(segProg, [0, 1], [node.x, next.x]);
                  const y2 = interpolate(segProg, [0, 1], [node.y, next.y]);
                  return (
                    <line
                      key={node.id}
                      x1={node.x}
                      y1={node.y}
                      x2={x2}
                      y2={y2}
                      stroke={COLORS.emerald}
                      strokeWidth={3}
                      strokeDasharray="6 4"
                      opacity={segProg > 0.01 ? 0.75 : 0}
                    />
                  );
                })}

                {/* Direct Memory Recall Arc: M-6 -> TODAY */}
                {sixMoS > 0.1 && (
                  <path
                    d={`M ${TIMELINE_NODES[0].x} ${TIMELINE_NODES[0].y + 18} Q 400 282 ${TIMELINE_NODES[3].x} ${TIMELINE_NODES[3].y + 18}`}
                    fill="none"
                    stroke={COLORS.danger}
                    strokeWidth={2.5}
                    strokeDasharray="6 5"
                    opacity={nodeActivation[3] * 0.85}
                  />
                )}

                {nodeActivation[3] > 0.3 && (
                  <g opacity={nodeActivation[3]}>
                    <rect
                      x={280}
                      y={242}
                      width={240}
                      height={26}
                      rx={6}
                      fill={COLORS.bg}
                      stroke={COLORS.dangerBorder}
                    />
                    <text
                      x={400}
                      y={259}
                      textAnchor="middle"
                      fill={COLORS.danger}
                      fontSize={12}
                      fontWeight={700}
                      fontFamily={FONTS.mono}
                    >
                      RECALLED: SAME CAC TRAP
                    </text>
                  </g>
                )}

                {/* Nodes */}
                {TIMELINE_NODES.map((node, idx) => {
                  const act = nodeActivation[idx];
                  const scaleVal = interpolate(act, [0, 1], [0.75, 1]);
                  return (
                    <g
                      key={node.id}
                      opacity={interpolate(act, [0, 1], [0.35, 1])}
                    >
                      <circle
                        cx={node.x}
                        cy={node.y}
                        r={24 * scaleVal}
                        fill={node.tone}
                        opacity={0.18}
                      />
                      <circle
                        cx={node.x}
                        cy={node.y}
                        r={10 * scaleVal}
                        fill={node.tone}
                        stroke={COLORS.bg}
                        strokeWidth={3}
                      />
                      <rect
                        x={node.x - 78}
                        y={node.y - 74}
                        width={156}
                        height={52}
                        rx={8}
                        fill={COLORS.card}
                        stroke={act > 0.4 ? node.tone : COLORS.border}
                      />
                      <text
                        x={node.x}
                        y={node.y - 54}
                        textAnchor="middle"
                        fill={node.tone}
                        fontSize={11}
                        fontWeight={700}
                        fontFamily={FONTS.mono}
                      >
                        {node.tag}
                      </text>
                      <text
                        x={node.x}
                        y={node.y - 36}
                        textAnchor="middle"
                        fill={COLORS.text}
                        fontSize={13}
                        fontWeight={600}
                        fontFamily={FONTS.sans}
                      >
                        {node.title}
                      </text>
                      <text
                        x={node.x}
                        y={node.y + 34}
                        textAnchor="middle"
                        fill={COLORS.textMuted}
                        fontSize={12}
                        fontFamily={FONTS.mono}
                      >
                        {node.delta}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </div>

            {/* Anti-Meat Proxy Stance */}
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                padding: "14px 18px",
                borderRadius: 12,
                backgroundColor: COLORS.emeraldSoft,
                border: `1px solid ${COLORS.emeraldBorder}`,
                opacity: judgmentS,
                translate: `0px ${(1 - judgmentS) * 10}px`,
              }}
            >
              <div style={{display: "flex", alignItems: "center", gap: 12}}>
                <span
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 12,
                    fontWeight: 700,
                    padding: "4px 8px",
                    borderRadius: 6,
                    backgroundColor: COLORS.bg,
                    color: COLORS.textMuted,
                  }}
                >
                  NOT A PROXY
                </span>
                <span
                  style={{
                    fontFamily: FONTS.sans,
                    fontSize: 16,
                    fontWeight: 600,
                    color: COLORS.text,
                  }}
                >
                  Founder decides · Agent simulates consequences
                </span>
              </div>
              <span
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 13,
                  color: COLORS.emerald,
                  fontWeight: 700,
                  opacity: engineS,
                }}
              >
                SIMULATION ENGINE
              </span>
            </div>
          </div>
        </div>
      </div>
    </SceneChrome>
  );
};
