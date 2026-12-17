import {Audio} from "@remotion/media";
import React from "react";
import {
  Img,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import {AvatarActor} from "../../components/AvatarActor";
import {ProductWindow} from "../../components/ProductWindow";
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

const OFFSET = CUT_LAYOUT.cut4.audioOffset;
const T_INT1 = secToFrame(getCutWordStartSec("cut4", "one"), OFFSET);
const T_1500 = secToFrame(getCutWordStartSec("cut4", "fifteen"), OFFSET);
const T_INT20 = secToFrame(getCutWordStartSec("cut4", "twenty"), OFFSET);
const T_TRAP = secToFrame(getCutWordStartSec("cut4", "q1"), OFFSET);

export const Cut4LearningCurve: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const winS = cueSpring(frame, 2, fps);
  const int1S = cueSpring(frame, T_INT1, fps);
  const spendS = cueSpring(frame, T_1500, fps);
  const int20S = cueSpring(frame, T_INT20, fps);
  const trapS = cueSpring(frame, T_TRAP, fps);

  return (
    <SceneChrome
      beatIndex={2}
      beatLabel="CUT 04 / PRODUCT IN ACTION"
      beatTitle="Hindsight Learning Curve: Interaction 1 vs. 20"
      accentColor={COLORS.emerald}
    >
      <Audio from={OFFSET} src={staticFile("audio/cuts/cut4.mp3")} />
      <Audio from={T_INT1} src={staticFile("assets/sfx/mouse-click.wav")} volume={0.28} />
      <Audio from={T_INT20} src={staticFile("assets/sfx/ding.wav")} volume={0.28} />

      <div
        style={{
          height: "100%",
          opacity: winS,
          scale: `${interpolate(winS, [0, 1], [0.97, 1])}`,
        }}
      >
        <ProductWindow
          title="Kairo Decision Console · Memory Progression"
          badge="BEFORE / AFTER DEMO"
        >
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              height: "100%",
              gap: 20,
            }}
          >
            {/* Founder Prompt Bar */}
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                padding: "16px 22px",
                borderRadius: 14,
                backgroundColor: "#18181D",
                border: `1px solid ${COLORS.borderStrong}`,
              }}
            >
              <div style={{display: "flex", alignItems: "center", gap: 14}}>
                <span
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 12,
                    fontWeight: 700,
                    padding: "4px 10px",
                    borderRadius: 6,
                    backgroundColor: "rgba(255,255,255,0.08)",
                    color: COLORS.textMuted,
                  }}
                >
                  FOUNDER PROMPT
                </span>
                <span
                  style={{
                    fontFamily: FONTS.display,
                    fontSize: 25,
                    fontWeight: 600,
                    color: COLORS.text,
                  }}
                >
                  &ldquo;Should I spend $1,500 on paid ads right now?&rdquo;
                </span>
              </div>
              <span
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 13,
                  color: COLORS.textDim,
                }}
              >
                BANK: $42,800
              </span>
            </div>

            {/* Split Before / After Grid */}
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "1fr 1.25fr",
                gap: 24,
                flex: 1,
                minHeight: 0,
              }}
            >
              {/* INTERACTION 1: GENERIC */}
              <div
                style={{
                  backgroundColor: COLORS.card,
                  border: `1px solid ${
                    spendS > 0.2 ? COLORS.dangerBorder : COLORS.border
                  }`,
                  borderRadius: 18,
                  padding: "24px 26px",
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "space-between",
                  opacity: interpolate(int1S, [0, 1], [0.35, 1]),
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
                      fontWeight: 700,
                      padding: "6px 12px",
                      borderRadius: 8,
                      backgroundColor: "rgba(255,255,255,0.06)",
                      color: COLORS.textMuted,
                    }}
                  >
                    INTERACTION 01 · NO MEMORY
                  </span>
                  <Img
                    src={staticFile("assets/3dicons/fluent/cross_mark_3d.png")}
                    style={{width: 34, height: 34, opacity: spendS}}
                  />
                </div>

                <div
                  style={{
                    padding: "22px 24px",
                    borderRadius: 14,
                    backgroundColor: "#0D0D10",
                    border: `1px solid ${COLORS.border}`,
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
                    GENERIC AI REPLY
                  </div>
                  <div
                    style={{
                      fontFamily: FONTS.sans,
                      fontSize: 22,
                      lineHeight: 1.45,
                      color: COLORS.textMuted,
                    }}
                  >
                    &ldquo;Sure! $1,500 is a reasonable test budget to validate paid customer acquisition.&rdquo;
                  </div>
                </div>

                <div
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 13,
                    color: COLORS.danger,
                    opacity: spendS,
                  }}
                >
                  ✗ BLIND TO YOUR PAST LOSSES &amp; RETENTION LEAK
                </div>
              </div>

              {/* INTERACTION 20: KAIRO + HINDSIGHT */}
              <div
                style={{
                  backgroundColor: COLORS.card,
                  border: `1.5px solid ${
                    int20S > 0.2 ? COLORS.emerald : COLORS.borderStrong
                  }`,
                  borderRadius: 18,
                  padding: "24px 26px",
                  display: "grid",
                  gridTemplateColumns: "1fr 220px",
                  gap: 20,
                  alignItems: "stretch",
                  opacity: interpolate(int20S, [0, 1], [0.35, 1]),
                }}
              >
                <div
                  style={{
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
                    <span
                      style={{
                        ...TABULAR_MONO_STYLE,
                        fontSize: 13,
                        fontWeight: 700,
                        padding: "6px 12px",
                        borderRadius: 8,
                        backgroundColor: COLORS.emeraldSoft,
                        border: `1px solid ${COLORS.emeraldBorder}`,
                        color: COLORS.emerald,
                      }}
                    >
                      INTERACTION 20 · HINDSIGHT RECALL
                    </span>
                  </div>

                  <div
                    style={{
                      padding: "20px 22px",
                      borderRadius: 14,
                      backgroundColor: "#0D0D10",
                      border: `1px solid ${
                        trapS > 0.2 ? COLORS.dangerBorder : COLORS.emeraldBorder
                      }`,
                    }}
                  >
                    <div
                      style={{
                        ...TABULAR_MONO_STYLE,
                        fontSize: 12,
                        fontWeight: 700,
                        color: COLORS.danger,
                        marginBottom: 8,
                      }}
                    >
                      ⚠ RECALLED Q1 TRAP (18 WEEKS AGO)
                    </div>
                    <div
                      style={{
                        fontFamily: FONTS.sans,
                        fontSize: 21,
                        fontWeight: 500,
                        lineHeight: 1.4,
                        color: COLORS.text,
                      }}
                    >
                      &ldquo;Wait—you ran this exact $1.5k ad play before fixing Day-7 retention. CAC spiked{" "}
                      <span style={{color: COLORS.danger, fontWeight: 700}}>
                        2.1×
                      </span>{" "}
                      and shaved 6 weeks off runway.&rdquo;
                    </div>
                  </div>

                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 12,
                      opacity: trapS,
                    }}
                  >
                    <span
                      style={{
                        ...TABULAR_MONO_STYLE,
                        fontSize: 13,
                        fontWeight: 700,
                        color: COLORS.emerald,
                      }}
                    >
                      ✓ SUMMONING COUNCIL OF MINDS...
                    </span>
                  </div>
                </div>

                {/* Live Kairo Avatar Reacting */}
                <AvatarActor
                  src="avatar-agent-hero.jpg"
                  width={220}
                  height={460}
                  objectPosition="center 22%"
                  enterProgress={int20S}
                  active={int20S > 0.3}
                  accentColor={COLORS.emerald}
                  badge="MEMORY HIT"
                  floatAmp={4}
                />
              </div>
            </div>
          </div>
        </ProductWindow>
      </div>
    </SceneChrome>
  );
};
