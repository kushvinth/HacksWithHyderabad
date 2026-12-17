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

const OFFSET = CUT_LAYOUT.cut3.audioOffset;
const T_COGNITIVE = secToFrame(getCutWordStartSec("cut3", "cognitive"), OFFSET);
const T_ZERO = secToFrame(getCutWordStartSec("cut3", "zero"), OFFSET);
const T_HINDSIGHT = secToFrame(getCutWordStartSec("cut3", "hindsight"), OFFSET);
const T_BAND = secToFrame(getCutWordStartSec("cut3", "band"), OFFSET);

export const Cut3MeetKairo: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const kairoS = cueSpring(frame, 2, fps);
  const winS = cueSpring(frame, T_COGNITIVE, fps);
  const zeroS = cueSpring(frame, T_ZERO, fps);
  const hindsightS = cueSpring(frame, T_HINDSIGHT, fps);
  const bandS = cueSpring(frame, T_BAND, fps);

  return (
    <SceneChrome
      beatIndex={2}
      beatLabel="CUT 03 / MEET KAIRO"
      beatTitle="Cognitive Ops Agent · Zero Setup Complexity"
      accentColor={COLORS.emerald}
    >
      <Audio from={OFFSET} src={staticFile("audio/cuts/cut3.mp3")} />
      <Audio from={2} src={staticFile("assets/sfx/shutter-modern.wav")} volume={0.25} />

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "500px 1fr",
          gap: 38,
          height: "100%",
          alignItems: "center",
        }}
      >
        {/* LEFT: KAIRO AVATAR PRESENTING THE PRODUCT */}
        <div style={{position: "relative", display: "flex", justifyContent: "center"}}>
          <AvatarActor
            src="avatar-agent-hero.jpg"
            width={480}
            height={680}
            enterProgress={kairoS}
            active
            accentColor={COLORS.emerald}
            badge="COGNITIVE OPS AGENT"
            label="Kairo"
            sublabel="FINANCIAL MEMORY + DECISION COUNCIL"
            leanDeg={interpolate(winS, [0, 1], [-1.5, 1.2])}
          />

          {/* Speech callout */}
          <div
            style={{
              position: "absolute",
              bottom: 108,
              right: -22,
              padding: "12px 16px",
              borderRadius: 14,
              backgroundColor: "rgba(16, 185, 129, 0.16)",
              border: `1px solid ${COLORS.emerald}`,
              backdropFilter: "blur(8px)",
              opacity: zeroS,
              scale: `${interpolate(zeroS, [0, 1], [0.8, 1])}`,
            }}
          >
            <div
              style={{
                ...TABULAR_MONO_STYLE,
                fontSize: 12,
                fontWeight: 700,
                color: COLORS.emerald,
              }}
            >
              &ldquo;NO ERP. JUST REAL TECH.&rdquo;
            </div>
          </div>
        </div>

        {/* RIGHT: LIVE PRODUCT WINDOW */}
        <div
          style={{
            height: 680,
            opacity: winS,
            translate: `${interpolate(winS, [0, 1], [40, 0])}px 0px`,
          }}
        >
          <ProductWindow
            title="Council of Minds · Solo Founder Workspace"
            badge="ZERO-CONFIG ONBOARDING"
          >
            <div
              style={{
                display: "flex",
                flexDirection: "column",
                justifyContent: "space-between",
                height: "100%",
                gap: 20,
              }}
            >
              <div>
                <div
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 12,
                    letterSpacing: "0.14em",
                    color: COLORS.emerald,
                    marginBottom: 8,
                  }}
                >
                  COGNITIVE INFRASTRUCTURE FOR BUILDERS
                </div>
                <h2
                  style={{
                    fontFamily: FONTS.display,
                    fontSize: 38,
                    fontWeight: 700,
                    margin: 0,
                    lineHeight: 1.12,
                  }}
                >
                  Your AI Financial &amp; Decision Co-Pilot—built for{" "}
                  <span style={{color: COLORS.emerald}}>zero complexity</span>.
                </h2>
              </div>

              {/* 1-Click Tool Connectors (Brand SVGs) */}
              <div
                style={{
                  padding: "18px 20px",
                  borderRadius: 14,
                  backgroundColor: "#0D0D10",
                  border: `1px solid ${COLORS.border}`,
                  opacity: zeroS,
                }}
              >
                <div
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 11,
                    color: COLORS.textDim,
                    marginBottom: 14,
                  }}
                >
                  1-CLICK CONTEXT SYNC · DROP CSV OR LINK TOOLS
                </div>
                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(4, 1fr)",
                    gap: 12,
                  }}
                >
                  {[
                    {name: "Stripe", icon: "stripe.svg"},
                    {name: "Linear", icon: "linear.svg"},
                    {name: "Notion", icon: "notion.svg"},
                    {name: "GitHub", icon: "github.svg"},
                  ].map((b) => (
                    <div
                      key={b.name}
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: 10,
                        padding: "12px 14px",
                        borderRadius: 10,
                        backgroundColor: COLORS.card,
                        border: `1px solid ${COLORS.borderStrong}`,
                      }}
                    >
                      <Img
                        src={staticFile(`assets/icons/brands/${b.icon}`)}
                        style={{
                          width: 20,
                          height: 20,
                          filter: "brightness(0) invert(1)",
                        }}
                      />
                      <span
                        style={{
                          fontFamily: FONTS.sans,
                          fontSize: 15,
                          fontWeight: 600,
                        }}
                      >
                        {b.name}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Powered By Hindsight + Band AI Desktop */}
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "1fr 1fr",
                  gap: 16,
                }}
              >
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 14,
                    padding: "18px 20px",
                    borderRadius: 14,
                    backgroundColor: COLORS.emeraldSoft,
                    border: `1px solid ${COLORS.emeraldBorder}`,
                    opacity: hindsightS,
                    scale: `${interpolate(hindsightS, [0, 1], [0.92, 1])}`,
                  }}
                >
                  <Img
                    src={staticFile("assets/3dicons/fluent/brain_3d.png")}
                    style={{width: 44, height: 44}}
                  />
                  <div>
                    <div
                      style={{
                        fontFamily: FONTS.display,
                        fontSize: 20,
                        fontWeight: 700,
                      }}
                    >
                      Hindsight Memory
                    </div>
                    <div
                      style={{
                        ...TABULAR_MONO_STYLE,
                        fontSize: 12,
                        color: COLORS.emerald,
                      }}
                    >
                      PERSISTENT VECTORIZE RECALL
                    </div>
                  </div>
                </div>

                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 14,
                    padding: "18px 20px",
                    borderRadius: 14,
                    backgroundColor: "rgba(59,130,246,0.14)",
                    border: "1px solid rgba(59,130,246,0.4)",
                    opacity: bandS,
                    scale: `${interpolate(bandS, [0, 1], [0.92, 1])}`,
                  }}
                >
                  <Img
                    src={staticFile("assets/3dicons/fluent/laptop_3d.png")}
                    style={{width: 44, height: 44}}
                  />
                  <div>
                    <div
                      style={{
                        fontFamily: FONTS.display,
                        fontSize: 20,
                        fontWeight: 700,
                      }}
                    >
                      Band AI Desktop
                    </div>
                    <div
                      style={{
                        ...TABULAR_MONO_STYLE,
                        fontSize: 12,
                        color: "#60A5FA",
                      }}
                    >
                      LOCAL CO-PILOT RUNTIME
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </ProductWindow>
        </div>
      </div>
    </SceneChrome>
  );
};
