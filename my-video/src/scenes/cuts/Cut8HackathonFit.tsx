import {Audio} from "@remotion/media";
import React from "react";
import {
  Img,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import {LottieBadge} from "../../components/LottieBadge";
import {SceneChrome} from "../../components/SharedChrome";
import {getCutWordStartSec} from "../../data/cuts_timestamps";
import {
  COLORS,
  cueSpring,
  CUT_LAYOUT,
  FONTS,
  secToFrame,
  TABULAR_MONO_STYLE,
} from "../../theme";

const OFFSET = CUT_LAYOUT.cut8.audioOffset;
const T_SYNTH = secToFrame(getCutWordStartSec("cut8", "twelve"), OFFSET);
const T_INNOV = secToFrame(getCutWordStartSec("cut8", "innovation"), OFFSET);
const T_MEM = secToFrame(getCutWordStartSec("cut8", "hindsight"), OFFSET);
const T_TECH = secToFrame(getCutWordStartSec("cut8", "tech"), OFFSET);
const T_UX = secToFrame(getCutWordStartSec("cut8", "ux"), OFFSET);
const T_IMPACT = secToFrame(getCutWordStartSec("cut8", "impact"), OFFSET);

export const Cut8HackathonFit: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const leftS = cueSpring(frame, 2, fps);
  const synthS = cueSpring(frame, T_SYNTH, fps);

  const weights = [
    {pct: "30%", name: "Innovation", sub: "Council of Minds cognitive infra", t: T_INNOV},
    {pct: "25%", name: "Hindsight Memory", sub: "Interaction 1 → 20 learning curve", t: T_MEM},
    {pct: "20%", name: "Tech Execution", sub: "Facts · Experiences · Reflection", t: T_TECH},
    {pct: "15%", name: "User Experience", sub: "Band AI Desktop · Zero-setup UI", t: T_UX},
    {pct: "10%", name: "Real Impact", sub: "Built for solo founders & builders", t: T_IMPACT},
  ];

  return (
    <SceneChrome
      beatIndex={4}
      beatLabel="CUT 08 / HACKATHON FIT"
      beatTitle="Deterministic Build · Sweeps Every Judging Weight"
      accentColor={COLORS.emerald}
    >
      <Audio from={OFFSET} src={staticFile("audio/cuts/cut8.mp3")} />
      <Audio from={T_INNOV} src={staticFile("assets/sfx/mouse-click.wav")} volume={0.22} />

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "1fr 1.15fr",
          gap: 36,
          height: "100%",
          alignItems: "stretch",
        }}
      >
        {/* LEFT: BUILD ADVANTAGE */}
        <div
          style={{
            backgroundColor: COLORS.card,
            border: `1px solid ${COLORS.borderStrong}`,
            borderRadius: 20,
            padding: "30px 32px",
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
            opacity: leftS,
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
              SHIP FAST · WIN CLEAN
            </div>
            <h1
              style={{
                fontFamily: FONTS.display,
                fontSize: 44,
                fontWeight: 700,
                lineHeight: 1.08,
                margin: "10px 0 0 0",
              }}
            >
              Zero OAuth fragility. 100% deterministic demo.
            </h1>
          </div>

          <div style={{display: "flex", flexDirection: "column", gap: 14}}>
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 16,
                padding: "18px 20px",
                borderRadius: 14,
                backgroundColor: "#101012",
                border: `1px solid ${COLORS.emeraldBorder}`,
                opacity: synthS,
              }}
            >
              <Img
                src={staticFile("assets/3dicons/fluent/check_mark_button_3d.png")}
                style={{width: 40, height: 40}}
              />
              <div>
                <div
                  style={{
                    fontFamily: FONTS.display,
                    fontSize: 20,
                    fontWeight: 700,
                  }}
                >
                  12-Month Synthetic Founder Ledger
                </div>
                <div
                  style={{
                    fontFamily: FONTS.sans,
                    fontSize: 15,
                    color: COLORS.textMuted,
                  }}
                >
                  Pre-seeded into Hindsight Cloud ($50 credits) + Band AI Desktop
                </div>
              </div>
            </div>

            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 16,
                padding: "18px 20px",
                borderRadius: 14,
                backgroundColor: "#101012",
                border: `1px solid ${COLORS.borderStrong}`,
                opacity: synthS,
              }}
            >
              <Img
                src={staticFile("assets/3dicons/fluent/rocket_3d.png")}
                style={{width: 40, height: 40}}
              />
              <div>
                <div
                  style={{
                    fontFamily: FONTS.display,
                    fontSize: 20,
                    fontWeight: 700,
                  }}
                >
                  60-Second Live Wow Factor
                </div>
                <div
                  style={{
                    fontFamily: FONTS.sans,
                    fontSize: 15,
                    color: COLORS.textMuted,
                  }}
                >
                  Judges watch Interaction 1 → 20 + Council debate live
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* RIGHT: 5 JUDGING WEIGHTS */}
        <div
          style={{
            backgroundColor: COLORS.card,
            border: `1px solid ${COLORS.borderStrong}`,
            borderRadius: 20,
            padding: "26px 30px",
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
            JUDGING CRITERIA COVERAGE · 100%
          </div>

          <div style={{display: "flex", flexDirection: "column", gap: 13}}>
            {weights.map((w) => {
              const s = cueSpring(frame, w.t, fps);
              return (
                <div
                  key={w.name}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    padding: "16px 20px",
                    borderRadius: 14,
                    backgroundColor: "#101012",
                    border: `1px solid ${
                      s > 0.4 ? COLORS.emeraldBorder : COLORS.border
                    }`,
                    opacity: interpolate(s, [0, 1], [0.25, 1]),
                    translate: `${interpolate(s, [0, 1], [20, 0])}px 0px`,
                  }}
                >
                  <div style={{display: "flex", alignItems: "center", gap: 16}}>
                    <span
                      style={{
                        ...TABULAR_MONO_STYLE,
                        fontSize: 24,
                        fontWeight: 700,
                        color: COLORS.emerald,
                        width: 64,
                      }}
                    >
                      {w.pct}
                    </span>
                    <div>
                      <div
                        style={{
                          fontFamily: FONTS.display,
                          fontSize: 21,
                          fontWeight: 600,
                        }}
                      >
                        {w.name}
                      </div>
                      <div
                        style={{
                          fontFamily: FONTS.sans,
                          fontSize: 14,
                          color: COLORS.textMuted,
                        }}
                      >
                        {w.sub}
                      </div>
                    </div>
                  </div>
                  <LottieBadge
                    file="checkCircle.json"
                    size={32}
                    tintFilter="invert(66%) sepia(63%) saturate(473%) hue-rotate(110deg) brightness(94%) contrast(91%)"
                  />
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </SceneChrome>
  );
};
