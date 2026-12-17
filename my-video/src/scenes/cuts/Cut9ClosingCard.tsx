import {Audio} from "@remotion/media";
import React from "react";
import {
  Img,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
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

const OFFSET = CUT_LAYOUT.cut9.audioOffset;
const T_BUILD = secToFrame(getCutWordStartSec("cut9", "build"), OFFSET);

export const Cut9ClosingCard: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const cardS = cueSpring(frame, 0, fps);
  const ctaS = cueSpring(frame, T_BUILD, fps);

  return (
    <SceneChrome
      beatIndex={4}
      beatLabel="COUNCIL OF MINDS"
      beatTitle="Ready to Build & Ship"
      accentColor={COLORS.emerald}
    >
      <Audio from={OFFSET} src={staticFile("audio/cuts/cut9.mp3")} />
      <Audio from={T_BUILD} src={staticFile("assets/sfx/ding.wav")} volume={0.28} />

      <div
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          height: "100%",
          textAlign: "center",
          gap: 24,
          opacity: cardS,
          scale: `${interpolate(cardS, [0, 1], [0.95, 1])}`,
        }}
      >
        {/* Council Trio Banner */}
        <div
          style={{
            width: 580,
            height: 290,
            borderRadius: 24,
            overflow: "hidden",
            border: `1.5px solid ${COLORS.emeraldBorder}`,
            boxShadow: `0 0 50px ${COLORS.emerald}22`,
          }}
        >
          <Img
            src={staticFile("assets/avatars/avatar-council-trio.jpg")}
            style={{width: "100%", height: "100%", objectFit: "cover"}}
          />
        </div>

        <h1
          style={{
            fontFamily: FONTS.display,
            fontSize: 68,
            fontWeight: 700,
            lineHeight: 1.06,
            letterSpacing: "-0.035em",
            margin: 0,
            maxWidth: 1200,
          }}
        >
          Council of Minds: Financial Ops Agent
        </h1>

        <p
          style={{
            fontFamily: FONTS.sans,
            fontSize: 24,
            color: COLORS.textMuted,
            margin: 0,
          }}
        >
          Cognitive Infrastructure for Solo Founders · Powered by{" "}
          <span style={{color: COLORS.emerald, fontWeight: 600}}>
            Hindsight
          </span>{" "}
          &amp; Band AI
        </p>

        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 14,
            padding: "14px 28px",
            borderRadius: 999,
            backgroundColor: COLORS.emeraldSoft,
            border: `1.5px solid ${COLORS.emerald}`,
            opacity: ctaS,
            scale: `${interpolate(ctaS, [0, 1], [0.88, 1])}`,
          }}
        >
          <Img
            src={staticFile("assets/3dicons/fluent/rocket_3d.png")}
            style={{width: 28, height: 28}}
          />
          <span
            style={{
              ...TABULAR_MONO_STYLE,
              fontSize: 18,
              fontWeight: 700,
              letterSpacing: "0.14em",
              color: COLORS.emerald,
            }}
          >
            LET&apos;S BUILD &amp; SHIP
          </span>
        </div>
      </div>
    </SceneChrome>
  );
};
