import {Audio} from "@remotion/media";
import React from "react";
import {
  AbsoluteFill,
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

const OFFSET = BEAT_LAYOUT.beat4.audioOffset;

const T_WTP = secToFrame(getWordStartSec("beat4", "fifty"), OFFSET);
const T_DAY1 = secToFrame(getWordStartSec("beat4", "day"), OFFSET);
const T_ZERO = secToFrame(getWordStartSec("beat4", "zero"), OFFSET);
const T_SEED = secToFrame(getWordStartSec("beat4", "twelve"), OFFSET);
const T_DEMO = secToFrame(getWordStartSec("beat4", "deterministic"), OFFSET);
const T_TITLE = secToFrame(getWordStartSec("beat4", "build"), OFFSET) - 4;

const JUDGING_WEIGHTS = [
  {weight: "30%", label: "Innovation", sub: "Anti-proxy financial memory", offset: 18},
  {weight: "25%", label: "Hindsight Memory", sub: "Facts · Experiences · Reflection", offset: 42},
  {weight: "20%", label: "Tech Architecture", sub: "Causal graph + runway simulator", offset: 66},
  {weight: "15%", label: "UX & Visualization", sub: "Tabular telemetry & cliff alerts", offset: 90},
  {weight: "10%", label: "Market Impact", sub: "$50+/mo seed founder WTP", offset: 114},
] as const;

export const Beat4HackathonClose: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const headerS = cueSpring(frame, 0, fps);
  const wtpS = cueSpring(frame, T_WTP, fps);
  const dayS = cueSpring(frame, T_DAY1, fps);
  const zeroS = cueSpring(frame, T_ZERO, fps);
  const seedS = cueSpring(frame, T_SEED, fps);
  const demoS = cueSpring(frame, T_DEMO, fps);
  const titleS = cueSpring(frame, T_TITLE, fps, {damping: 16, stiffness: 110});

  const checklistFade = interpolate(titleS, [0, 0.65], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const advantageCards = [
    {
      tag: "COMMERCIAL FIT",
      title: "$50+/mo B2B Willingness to Pay",
      desc: "Immediate ROI for any seed-stage founder—zero domain credibility friction.",
      badge: "ZERO FRICTION",
      s: wtpS,
      highlight: zeroS,
    },
    {
      tag: "MEMORY PROGRESSION",
      title: "Undeniable Day 1 vs. Day 30 Delta",
      desc: "Day 1 ingests raw logs. Day 30 catches vendor creep & prevents repeat CAC traps.",
      badge: "DAY 1 → DAY 30",
      s: dayS,
      highlight: dayS,
    },
    {
      tag: "EXECUTION ADVANTAGE",
      title: "12-Month Pre-Seeded Ledger",
      desc: "Skip fragile OAuth integrations. Pre-seed Hindsight and ship a deterministic 60s demo.",
      badge: "DETERMINISTIC DEMO",
      s: seedS,
      highlight: demoS,
    },
  ];

  return (
    <SceneChrome
      beatIndex={4}
      beatLabel="04 / WHY THIS WINS"
      beatTitle="Judging Alignment & Deterministic Build"
      accentColor={COLORS.emerald}
    >
      <Audio from={OFFSET} src={staticFile("audio/beat4.mp3")} />

      {/* MAIN CHECKLIST & ADVANTAGES VIEW */}
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          height: "100%",
          gap: 24,
          opacity: checklistFade,
          scale: `${interpolate(titleS, [0, 1], [1, 0.96])}`,
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-end",
            opacity: headerS,
          }}
        >
          <h1
            style={{
              fontFamily: FONTS.display,
              fontSize: 48,
              fontWeight: 700,
              letterSpacing: "-0.03em",
              margin: 0,
            }}
          >
            Built to sweep every judging criterion.
          </h1>
          <span
            style={{
              ...TABULAR_MONO_STYLE,
              fontSize: 13,
              padding: "7px 14px",
              borderRadius: 8,
              backgroundColor: COLORS.emeraldSoft,
              border: `1px solid ${COLORS.emeraldBorder}`,
              color: COLORS.emerald,
              fontWeight: 700,
            }}
          >
            100% CRITERIA COVERAGE
          </span>
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "1.05fr 1fr",
            gap: 32,
            flex: 1,
            minHeight: 0,
          }}
        >
          {/* LEFT: JUDGING WEIGHTS CHECKLIST */}
          <div
            style={{
              backgroundColor: COLORS.card,
              border: `1px solid ${COLORS.borderStrong}`,
              borderRadius: 20,
              padding: "26px 28px",
              display: "flex",
              flexDirection: "column",
              justifyContent: "space-between",
            }}
          >
            <div
              style={{
                ...TABULAR_MONO_STYLE,
                fontSize: 12,
                letterSpacing: "0.14em",
                color: COLORS.textDim,
              }}
            >
              HACKATHON RUBRIC · LOCKED IN
            </div>

            <div style={{display: "flex", flexDirection: "column", gap: 13}}>
              {JUDGING_WEIGHTS.map((item) => {
                const s = cueSpring(frame, item.offset, fps);
                return (
                  <div
                    key={item.label}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      padding: "16px 18px",
                      borderRadius: 14,
                      backgroundColor: "#101012",
                      border: `1px solid ${
                        s > 0.5 ? COLORS.emeraldBorder : COLORS.border
                      }`,
                      opacity: interpolate(s, [0, 1], [0.25, 1]),
                      translate: `${interpolate(s, [0, 1], [-18, 0])}px 0px`,
                    }}
                  >
                    <div style={{display: "flex", alignItems: "center", gap: 16}}>
                      <div
                        style={{
                          ...TABULAR_MONO_STYLE,
                          fontSize: 22,
                          fontWeight: 700,
                          color: COLORS.emerald,
                          width: 64,
                        }}
                      >
                        {item.weight}
                      </div>
                      <div>
                        <div
                          style={{
                            fontFamily: FONTS.display,
                            fontSize: 20,
                            fontWeight: 600,
                            color: COLORS.text,
                          }}
                        >
                          {item.label}
                        </div>
                        <div
                          style={{
                            fontFamily: FONTS.sans,
                            fontSize: 14,
                            color: COLORS.textMuted,
                            marginTop: 2,
                          }}
                        >
                          {item.sub}
                        </div>
                      </div>
                    </div>

                    {/* Animated Checkmark Badge */}
                    <div
                      style={{
                        width: 34,
                        height: 34,
                        borderRadius: "50%",
                        backgroundColor: COLORS.emeraldSoft,
                        border: `1px solid ${COLORS.emerald}`,
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                        color: COLORS.emerald,
                        fontFamily: FONTS.mono,
                        fontSize: 18,
                        fontWeight: 700,
                        scale: `${interpolate(s, [0, 1], [0.4, 1])}`,
                      }}
                    >
                      ✓
                    </div>
                  </div>
                );
              })}
            </div>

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
                  fontSize: 12,
                  color: COLORS.textDim,
                }}
              >
                TOTAL WEIGHT: 100%
              </span>
              <span
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 12,
                  color: COLORS.emerald,
                  fontWeight: 700,
                }}
              >
                5 / 5 CRITERIA SATISFIED
              </span>
            </div>
          </div>

          {/* RIGHT: BUILD & COMMERCIAL ADVANTAGE */}
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              justifyContent: "space-between",
              gap: 18,
            }}
          >
            {advantageCards.map((card) => (
              <div
                key={card.tag}
                style={{
                  flex: 1,
                  backgroundColor: COLORS.card,
                  border: `1px solid ${
                    card.highlight > 0.3
                      ? COLORS.emeraldBorder
                      : COLORS.borderStrong
                  }`,
                  borderRadius: 18,
                  padding: "24px 26px",
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "center",
                  gap: 16,
                  opacity: interpolate(card.s, [0, 1], [0.28, 1]),
                  translate: `0px ${interpolate(card.s, [0, 1], [16, 0])}px`,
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
                      fontSize: 12,
                      letterSpacing: "0.14em",
                      color: COLORS.textDim,
                    }}
                  >
                    {card.tag}
                  </span>
                  <span
                    style={{
                      ...TABULAR_MONO_STYLE,
                      fontSize: 12,
                      fontWeight: 700,
                      padding: "4px 10px",
                      borderRadius: 6,
                      backgroundColor: COLORS.emeraldSoft,
                      color: COLORS.emerald,
                      opacity: interpolate(card.highlight, [0, 1], [0.4, 1]),
                    }}
                  >
                    {card.badge}
                  </span>
                </div>

                <div>
                  <div
                    style={{
                      fontFamily: FONTS.display,
                      fontSize: 26,
                      fontWeight: 700,
                      color: COLORS.text,
                      marginTop: 8,
                    }}
                  >
                    {card.title}
                  </div>
                  <div
                    style={{
                      fontFamily: FONTS.sans,
                      fontSize: 17,
                      color: COLORS.textMuted,
                      lineHeight: 1.45,
                      marginTop: 6,
                    }}
                  >
                    {card.desc}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* FINAL CRISP TITLE CARD */}
      {titleS > 0.02 && (
        <AbsoluteFill
          style={{
            justifyContent: "center",
            alignItems: "center",
            padding: "0 120px",
            opacity: titleS,
            scale: `${interpolate(titleS, [0, 1], [0.95, 1])}`,
            pointerEvents: "none",
          }}
        >
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              textAlign: "center",
              gap: 28,
              maxWidth: 1320,
            }}
          >
            <div
              style={{
                ...TABULAR_MONO_STYLE,
                fontSize: 16,
                letterSpacing: "0.26em",
                color: COLORS.emerald,
                padding: "8px 18px",
                borderRadius: 999,
                backgroundColor: COLORS.emeraldSoft,
                border: `1px solid ${COLORS.emeraldBorder}`,
                textTransform: "uppercase",
              }}
            >
              POWERED BY HINDSIGHT · BUILT TO SHIP
            </div>

            <h1
              style={{
                fontFamily: FONTS.display,
                fontSize: 78,
                fontWeight: 700,
                lineHeight: 1.06,
                letterSpacing: "-0.035em",
                margin: 0,
                color: COLORS.text,
              }}
            >
              Startup Financial &amp; Resource Allocation Ops Agent
            </h1>

            <div
              style={{
                height: 4,
                width: 180,
                borderRadius: 999,
                backgroundColor: COLORS.emerald,
              }}
            />

            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 26,
                ...TABULAR_MONO_STYLE,
                fontSize: 18,
                color: COLORS.textMuted,
              }}
            >
              <span>FACTS</span>
              <span style={{color: COLORS.emerald}}>→</span>
              <span>EXPERIENCES</span>
              <span style={{color: COLORS.emerald}}>→</span>
              <span>REFLECTION</span>
              <span style={{color: COLORS.textDim}}>|</span>
              <span style={{color: COLORS.text}}>12-MO DETERMINISTIC DEMO</span>
            </div>
          </div>
        </AbsoluteFill>
      )}
    </SceneChrome>
  );
};
