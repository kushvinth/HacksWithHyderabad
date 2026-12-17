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

const OFFSET = CUT_LAYOUT.cut6.audioOffset;
const T_FACTS = secToFrame(getCutWordStartSec("cut6", "facts"), OFFSET);
const T_EXP = secToFrame(getCutWordStartSec("cut6", "experiences"), OFFSET);
const T_REFLECT = secToFrame(getCutWordStartSec("cut6", "reflection"), OFFSET);
const T_IDLE = secToFrame(getCutWordStartSec("cut6", "idle"), OFFSET);
const T_SEATS = secToFrame(getCutWordStartSec("cut6", "unused"), OFFSET);

export const Cut6HindsightUnderHood: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const pipeS = cueSpring(frame, 4, fps);
  const factsS = cueSpring(frame, T_FACTS, fps);
  const expS = cueSpring(frame, T_EXP, fps);
  const reflectS = cueSpring(frame, T_REFLECT, fps);
  const idleS = cueSpring(frame, T_IDLE, fps);
  const seatsS = cueSpring(frame, T_SEATS, fps);

  const layers = [
    {
      num: "01",
      title: "FACTS",
      sub: "Recurring spend & drift telemetry",
      detail: "AWS GPU +$420 · 5 dormant seats",
      color: COLORS.amber,
      s: factsS,
    },
    {
      num: "02",
      title: "EXPERIENCES",
      sub: "Outcome memory of past founder bets",
      detail: "Q1 ads +40% → CAC 2.1× (-6 wks)",
      color: COLORS.danger,
      s: expS,
    },
    {
      num: "03",
      title: "REFLECTION",
      sub: "Second-order runway & bias simulation",
      detail: "Guardrail: Hold 12+ mo cash floor",
      color: COLORS.emerald,
      s: reflectS,
    },
  ];

  return (
    <SceneChrome
      beatIndex={3}
      beatLabel="CUT 06 / UNDER THE HOOD"
      beatTitle="Hindsight 3-Layer Memory Engine"
      accentColor={COLORS.emerald}
    >
      <Audio from={OFFSET} src={staticFile("audio/cuts/cut6.mp3")} />
      <Audio from={T_IDLE} src={staticFile("assets/sfx/mouse-click.wav")} volume={0.25} />

      <ProductWindow
        title="Hindsight Memory Inspector · Vectorize Graph"
        badge="LIVE INGESTION PIPELINE"
      >
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            height: "100%",
            justifyContent: "space-between",
            gap: 20,
          }}
        >
          {/* Pipeline strip with brand SVGs */}
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              padding: "14px 20px",
              borderRadius: 14,
              backgroundColor: "#0D0D10",
              border: `1px solid ${COLORS.border}`,
              opacity: pipeS,
            }}
          >
            <div style={{display: "flex", alignItems: "center", gap: 14}}>
              {[
                {label: "Stripe", icon: "brands/stripe.svg"},
                {label: "Linear", icon: "brands/linear.svg"},
                {label: "Cloud Logs", icon: "lucide/cloud.svg"},
              ].map((src) => (
                <div
                  key={src.label}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 8,
                    padding: "7px 14px",
                    borderRadius: 8,
                    backgroundColor: COLORS.card,
                    border: `1px solid ${COLORS.emeraldBorder}`,
                  }}
                >
                  <Img
                    src={staticFile(`assets/icons/${src.icon}`)}
                    style={{
                      width: 18,
                      height: 18,
                      filter: "brightness(0) invert(1)",
                    }}
                  />
                  <span
                    style={{
                      ...TABULAR_MONO_STYLE,
                      fontSize: 13,
                      fontWeight: 600,
                      color: COLORS.text,
                    }}
                  >
                    {src.label}
                  </span>
                </div>
              ))}
            </div>

            <div style={{display: "flex", alignItems: "center", gap: 10}}>
              <LottieBadge
                file="activity.json"
                size={30}
                tintFilter="invert(66%) sepia(63%) saturate(473%) hue-rotate(110deg) brightness(94%) contrast(91%)"
              />
              <span
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 13,
                  fontWeight: 700,
                  color: COLORS.emerald,
                }}
              >
                INDEXING INTO HINDSIGHT MEMORY
              </span>
            </div>
          </div>

          {/* 3 Memory Layer Cards */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(3, 1fr)",
              gap: 20,
              flex: 1,
            }}
          >
            {layers.map((l) => (
              <div
                key={l.title}
                style={{
                  padding: "24px 26px",
                  borderRadius: 16,
                  backgroundColor: COLORS.card,
                  border: `1.5px solid ${
                    l.s > 0.3 ? l.color : COLORS.border
                  }`,
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "space-between",
                  opacity: interpolate(l.s, [0, 1], [0.25, 1]),
                  translate: `0px ${interpolate(l.s, [0, 1], [16, 0])}px`,
                }}
              >
                <div>
                  <div
                    style={{
                      ...TABULAR_MONO_STYLE,
                      fontSize: 12,
                      fontWeight: 700,
                      color: l.color,
                    }}
                  >
                    LAYER {l.num}
                  </div>
                  <div
                    style={{
                      fontFamily: FONTS.display,
                      fontSize: 32,
                      fontWeight: 700,
                      marginTop: 6,
                    }}
                  >
                    {l.title}
                  </div>
                  <div
                    style={{
                      fontFamily: FONTS.sans,
                      fontSize: 18,
                      color: COLORS.textMuted,
                      marginTop: 10,
                      lineHeight: 1.45,
                    }}
                  >
                    {l.sub}
                  </div>
                </div>

                <div
                  style={{
                    padding: "12px 14px",
                    borderRadius: 10,
                    backgroundColor: "#0D0D10",
                    border: `1px solid ${COLORS.border}`,
                    ...TABULAR_MONO_STYLE,
                    fontSize: 13,
                    fontWeight: 600,
                    color: l.color,
                  }}
                >
                  {l.detail}
                </div>
              </div>
            ))}
          </div>

          {/* Live Burn Leak Catcher */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "1fr 1fr",
              gap: 20,
              height: 124,
              flexShrink: 0,
            }}
          >
            <div
              style={{
                padding: "20px 24px",
                borderRadius: 16,
                backgroundColor: COLORS.amberSoft,
                border: "1px solid rgba(245,158,11,0.4)",
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                opacity: idleS,
                scale: `${interpolate(idleS, [0, 1], [0.94, 1])}`,
              }}
            >
              <div style={{display: "flex", alignItems: "center", gap: 14}}>
                <Img
                  src={staticFile("assets/3dicons/fluent/fire_3d.png")}
                  style={{width: 44, height: 44}}
                />
                <div>
                  <div
                    style={{
                      fontFamily: FONTS.display,
                      fontSize: 22,
                      fontWeight: 700,
                    }}
                  >
                    Idle Cloud GPU Flagged
                  </div>
                  <div
                    style={{
                      ...TABULAR_MONO_STYLE,
                      fontSize: 13,
                      color: COLORS.textMuted,
                    }}
                  >
                    0% utilization for 19 days
                  </div>
                </div>
              </div>
              <span
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 22,
                  fontWeight: 700,
                  color: COLORS.emerald,
                }}
              >
                -$420/mo
              </span>
            </div>

            <div
              style={{
                padding: "20px 24px",
                borderRadius: 16,
                backgroundColor: COLORS.emeraldSoft,
                border: `1px solid ${COLORS.emeraldBorder}`,
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                opacity: seatsS,
                scale: `${interpolate(seatsS, [0, 1], [0.94, 1])}`,
              }}
            >
              <div style={{display: "flex", alignItems: "center", gap: 14}}>
                <Img
                  src={staticFile("assets/3dicons/fluent/money_bag_3d.png")}
                  style={{width: 44, height: 44}}
                />
                <div>
                  <div
                    style={{
                      fontFamily: FONTS.display,
                      fontSize: 22,
                      fontWeight: 700,
                    }}
                  >
                    Unused SaaS Seats Reclaimed
                  </div>
                  <div
                    style={{
                      ...TABULAR_MONO_STYLE,
                      fontSize: 13,
                      color: COLORS.textMuted,
                    }}
                  >
                    5 dormant seats auto-paused
                  </div>
                </div>
              </div>
              <span
                style={{
                  ...TABULAR_MONO_STYLE,
                  fontSize: 22,
                  fontWeight: 700,
                  color: COLORS.emerald,
                }}
              >
                -$185/mo
              </span>
            </div>
          </div>
        </div>
      </ProductWindow>
    </SceneChrome>
  );
};
