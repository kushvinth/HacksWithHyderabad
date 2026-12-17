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

const OFFSET = CUT_LAYOUT.cut2.audioOffset;
const T_BLOATED = secToFrame(getCutWordStartSec("cut2", "bloated"), OFFSET);
const T_STATELESS = secToFrame(getCutWordStartSec("cut2", "stateless"), OFFSET);
const T_SIX = secToFrame(getCutWordStartSec("cut2", "six"), OFFSET);

export const Cut2EnterpriseGap: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const leftS = cueSpring(frame, 4, fps);
  const bloatedS = cueSpring(frame, T_BLOATED, fps);
  const statelessS = cueSpring(frame, T_STATELESS, fps);
  const sixS = cueSpring(frame, T_SIX, fps);

  return (
    <SceneChrome
      beatIndex={1}
      beatLabel="CUT 02 / THE MARKET GAP"
      beatTitle="Why Enterprise Software & Stateless AI Both Fail Builders"
      accentColor={COLORS.amber}
    >
      <Audio from={OFFSET} src={staticFile("audio/cuts/cut2.mp3")} />
      <Audio from={0} src={staticFile("assets/sfx/whip.wav")} volume={0.28} />
      <Audio from={T_BLOATED} src={staticFile("assets/sfx/switch.wav")} volume={0.25} />

      <div
        style={{
          display: "flex",
          flexDirection: "column",
          height: "100%",
          justifyContent: "space-between",
          gap: 24,
        }}
      >
        <div>
          <h1
            style={{
              fontFamily: FONTS.display,
              fontSize: 52,
              fontWeight: 700,
              letterSpacing: "-0.03em",
              margin: 0,
            }}
          >
            Small builders don&apos;t want{" "}
            <span style={{color: COLORS.amber}}>bloated finance tools</span>{" "}
            or <span style={{color: COLORS.danger}}>amnesiac chatbots</span>.
          </h1>
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: 32,
            flex: 1,
            minHeight: 0,
          }}
        >
          {/* LEFT: ENTERPRISE BLOAT */}
          <div
            style={{
              backgroundColor: COLORS.card,
              border: `1px solid ${
                bloatedS > 0.2 ? "rgba(245,158,11,0.45)" : COLORS.border
              }`,
              borderRadius: 20,
              padding: "28px 32px",
              display: "flex",
              flexDirection: "column",
              justifyContent: "space-between",
              opacity: leftS,
              translate: `0px ${(1 - leftS) * 18}px`,
            }}
          >
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
              }}
            >
              <div style={{display: "flex", alignItems: "center", gap: 14}}>
                <Img
                  src={staticFile("assets/3dicons/fluent/gear_3d.png")}
                  style={{width: 52, height: 52}}
                />
                <div>
                  <div
                    style={{
                      ...TABULAR_MONO_STYLE,
                      fontSize: 12,
                      color: COLORS.amber,
                    }}
                  >
                    ENTERPRISE STACK
                  </div>
                  <div
                    style={{
                      fontFamily: FONTS.display,
                      fontSize: 30,
                      fontWeight: 700,
                    }}
                  >
                    Custom Ops &amp; ERPs
                  </div>
                </div>
              </div>
              <Img
                src={staticFile("assets/3dicons/fluent/cross_mark_3d.png")}
                style={{
                  width: 44,
                  height: 44,
                  opacity: bloatedS,
                  scale: `${interpolate(bloatedS, [0, 1], [1.5, 1])}`,
                }}
              />
            </div>

            <div style={{display: "flex", flexDirection: "column", gap: 12}}>
              {[
                "Big orgs already build their own custom software",
                "14 OAuth setups, rigid workflows & ERP bloat",
                "Zero help with founder judgment & cognitive load",
              ].map((line) => (
                <div
                  key={line}
                  style={{
                    padding: "16px 18px",
                    borderRadius: 12,
                    backgroundColor: "#101012",
                    border: `1px solid ${COLORS.border}`,
                    fontFamily: FONTS.sans,
                    fontSize: 18,
                    color: COLORS.textMuted,
                  }}
                >
                  {line}
                </div>
              ))}
            </div>

            <div
              style={{
                padding: "14px 18px",
                borderRadius: 12,
                backgroundColor: COLORS.amberSoft,
                border: "1px solid rgba(245,158,11,0.35)",
                ...TABULAR_MONO_STYLE,
                fontSize: 14,
                fontWeight: 700,
                color: COLORS.amber,
                opacity: bloatedS,
              }}
            >
              ✗ OVERKILL FOR SOLO &amp; SMALL-SCALE FOUNDERS
            </div>
          </div>

          {/* RIGHT: STATELESS AI */}
          <div
            style={{
              backgroundColor: COLORS.card,
              border: `1px solid ${
                statelessS > 0.2 ? COLORS.dangerBorder : COLORS.border
              }`,
              borderRadius: 20,
              padding: "28px 32px",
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
              <div style={{display: "flex", alignItems: "center", gap: 14}}>
                <Img
                  src={staticFile("assets/3dicons/fluent/robot_3d.png")}
                  style={{width: 52, height: 52}}
                />
                <div>
                  <div
                    style={{
                      ...TABULAR_MONO_STYLE,
                      fontSize: 12,
                      color: COLORS.danger,
                    }}
                  >
                    GENERIC CHATBOTS
                  </div>
                  <div
                    style={{
                      fontFamily: FONTS.display,
                      fontSize: 30,
                      fontWeight: 700,
                    }}
                  >
                    Stateless AI Wrappers
                  </div>
                </div>
              </div>
              <LottieBadge
                file="alertOctagon.json"
                size={44}
                tintFilter="invert(42%) sepia(93%) saturate(3000%) hue-rotate(338deg) brightness(98%) contrast(95%)"
              />
            </div>

            <div
              style={{
                padding: "22px 24px",
                borderRadius: 16,
                backgroundColor: "#101012",
                border: `1px solid ${COLORS.border}`,
                display: "flex",
                flexDirection: "column",
                gap: 14,
              }}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  ...TABULAR_MONO_STYLE,
                  fontSize: 12,
                  color: COLORS.danger,
                }}
              >
                <span>SESSION MEMORY: 0 EVENTS</span>
                <span>WIPED ON REFRESH</span>
              </div>
              <div
                style={{
                  fontFamily: FONTS.sans,
                  fontSize: 20,
                  color: COLORS.textMuted,
                  lineHeight: 1.45,
                }}
              >
                &ldquo;Sure! Try spending $1,500 on ads this week to test growth.&rdquo;
              </div>
            </div>

            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                padding: "14px 18px",
                borderRadius: 12,
                backgroundColor: COLORS.dangerSoft,
                border: `1px solid ${COLORS.dangerBorder}`,
                opacity: sixS,
                scale: `${interpolate(sixS, [0, 1], [0.92, 1])}`,
              }}
            >
              <span
                style={{
                  fontFamily: FONTS.sans,
                  fontSize: 17,
                  fontWeight: 600,
                  color: COLORS.text,
                }}
              >
                Forgets the exact same mistake
              </span>
              <span
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 14,
                  fontWeight: 700,
                  color: COLORS.danger,
                }}
              >
                6 MONTHS AGO
              </span>
            </div>
          </div>
        </div>
      </div>
    </SceneChrome>
  );
};
