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

const OFFSET = CUT_LAYOUT.cut1.audioOffset;
const T_BURN = secToFrame(getCutWordStartSec("cut1", "burn"), OFFSET);
const T_MONEY = secToFrame(getCutWordStartSec("cut1", "money"), OFFSET);
const T_MIDNIGHT = secToFrame(getCutWordStartSec("cut1", "midnight"), OFFSET);

export const Cut1MidnightBurnout: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const avatarS = cueSpring(frame, 0, fps);
  const burnS = cueSpring(frame, T_BURN, fps);
  const moneyS = cueSpring(frame, T_MONEY, fps);
  const midnightS = cueSpring(frame, T_MIDNIGHT, fps);

  const alerts = [
    {
      time: "00:41 AM",
      msg: "Stripe churn ticked up +3.4% — pause ads?",
      icon: "chart_decreasing_3d.png",
      s: burnS,
    },
    {
      time: "00:49 AM",
      msg: "AWS GPU bill spiked +$420 while idle",
      icon: "fire_3d.png",
      s: moneyS,
    },
    {
      time: "00:58 AM",
      msg: "Decision fatigue: zero clarity on next hire",
      icon: "warning_3d.png",
      s: midnightS,
    },
  ];

  return (
    <SceneChrome
      beatIndex={1}
      beatLabel="CUT 01 / THE REAL PAIN"
      beatTitle="Solo Founders Making Calls Alone"
      accentColor={COLORS.danger}
    >
      <Audio from={OFFSET} src={staticFile("audio/cuts/cut1.mp3")} />
      <Audio from={2} src={staticFile("assets/sfx/whoosh.wav")} volume={0.28} />

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "560px 1fr",
          gap: 48,
          height: "100%",
          alignItems: "center",
        }}
      >
        {/* Left: Founder Avatar + Floating 3D Stressors */}
        <div style={{position: "relative", display: "flex", justifyContent: "center"}}>
          <AvatarActor
            src="avatar-founder-overwhelmed.jpg"
            width={520}
            height={700}
            enterProgress={avatarS}
            active={burnS > 0.3}
            accentColor={COLORS.danger}
            badge="00:58 AM · SOLO BUILDER"
            label="Drowning in Context"
            sublabel="NO CO-FOUNDER · NO CFO · NO MEMORY"
            floatAmp={4}
          />

          {/* Floating 3D Warning Badge */}
          <div
            style={{
              position: "absolute",
              top: 26,
              right: -12,
              display: "flex",
              alignItems: "center",
              gap: 10,
              padding: "10px 16px",
              borderRadius: 14,
              backgroundColor: "rgba(20,20,24,0.92)",
              border: `1px solid ${COLORS.dangerBorder}`,
              boxShadow: "0 14px 30px rgba(0,0,0,0.5)",
              opacity: burnS,
              scale: `${interpolate(burnS, [0, 1], [0.7, 1])}`,
              translate: `0px ${Math.sin(frame / 7) * 5}px`,
            }}
          >
            <LottieBadge
              file="alertTriangle.json"
              size={30}
              tintFilter="invert(42%) sepia(93%) saturate(3000%) hue-rotate(338deg) brightness(98%) contrast(95%)"
            />
            <span
              style={{
                ...TABULAR_MONO_STYLE,
                fontSize: 13,
                fontWeight: 700,
                color: COLORS.danger,
              }}
            >
              DECISION FATIGUE
            </span>
          </div>
        </div>

        {/* Right: Kinetic Headline + Live Midnight Alert Feed */}
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            justifyContent: "center",
            gap: 28,
          }}
        >
          <div>
            <div
              style={{
                ...TABULAR_MONO_STYLE,
                fontSize: 13,
                letterSpacing: "0.14em",
                color: COLORS.danger,
                marginBottom: 12,
              }}
            >
              NOT A CODE PROBLEM
            </div>
            <h1
              style={{
                fontFamily: FONTS.display,
                fontSize: 64,
                fontWeight: 700,
                lineHeight: 1.04,
                letterSpacing: "-0.035em",
                margin: 0,
              }}
            >
              Solo founders burn out making{" "}
              <span style={{color: COLORS.danger}}>high-stakes calls</span>{" "}
              alone.
            </h1>
          </div>

          <div style={{display: "flex", flexDirection: "column", gap: 14}}>
            {alerts.map((a) => (
              <div
                key={a.time}
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  padding: "18px 22px",
                  borderRadius: 16,
                  backgroundColor: COLORS.card,
                  border: `1px solid ${
                    a.s > 0.3 ? COLORS.dangerBorder : COLORS.border
                  }`,
                  opacity: interpolate(a.s, [0, 1], [0.2, 1]),
                  translate: `${interpolate(a.s, [0, 1], [28, 0])}px 0px`,
                }}
              >
                <div style={{display: "flex", alignItems: "center", gap: 16}}>
                  <Img
                    src={staticFile(`assets/3dicons/fluent/${a.icon}`)}
                    style={{width: 40, height: 40}}
                  />
                  <span
                    style={{
                      fontFamily: FONTS.sans,
                      fontSize: 21,
                      fontWeight: 600,
                      color: COLORS.text,
                    }}
                  >
                    {a.msg}
                  </span>
                </div>
                <span
                  style={{
                    ...TABULAR_MONO_STYLE,
                    fontSize: 13,
                    color: COLORS.danger,
                    fontWeight: 600,
                  }}
                >
                  {a.time}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </SceneChrome>
  );
};
