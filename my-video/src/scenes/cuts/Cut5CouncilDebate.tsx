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

const OFFSET = CUT_LAYOUT.cut5.audioOffset;
const T_STRAT = secToFrame(getCutWordStartSec("cut5", "strategist"), OFFSET);
const T_DEVIL = secToFrame(getCutWordStartSec("cut5", "devil"), OFFSET);
const T_VALUES = secToFrame(getCutWordStartSec("cut5", "values"), OFFSET);

export const Cut5CouncilDebate: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const stratS = cueSpring(frame, T_STRAT, fps);
  const devilS = cueSpring(frame, T_DEVIL, fps);
  const valuesS = cueSpring(frame, T_VALUES, fps);

  const activeSeat =
    frame >= T_VALUES ? 3 : frame >= T_DEVIL ? 2 : frame >= T_STRAT ? 1 : 0;

  const members = [
    {
      id: 1,
      img: "council-strategist.jpg",
      role: "FIRST-PRINCIPLES STRATEGIST",
      name: "The Strategist",
      color: COLORS.blue,
      icon: "light_bulb_3d.png",
      quote:
        "Fix onboarding retention first. Your funnel leaks 42% of signups before Day 3.",
      tag: "PRODUCT LEVERAGE",
      s: stratS,
    },
    {
      id: 2,
      img: "council-devils-advocate.jpg",
      role: "RISK & DEVIL'S ADVOCATE",
      name: "Devil's Advocate",
      color: COLORS.danger,
      icon: "warning_3d.png",
      quote:
        "Last time you scaled ads early, CAC doubled in 14 days and burned $2.4k.",
      tag: "MEMORY AUDIT: Q1",
      s: devilS,
    },
    {
      id: 3,
      img: "council-values-anchor.jpg",
      role: "VALUES & RUNWAY ANCHOR",
      name: "Values Anchor",
      color: COLORS.emerald,
      icon: "shield_3d.png",
      quote:
        "Clear-headed you set a hard floor: never drop below 12 months of peace-of-mind runway.",
      tag: "PRINCIPLE LOCKED",
      s: valuesS,
    },
  ];

  return (
    <SceneChrome
      beatIndex={3}
      beatLabel="CUT 05 / COUNCIL OF MINDS"
      beatTitle="Multi-Agent Debate Backed by Your Past Decisions"
      accentColor={COLORS.blue}
    >
      <Audio from={OFFSET} src={staticFile("audio/cuts/cut5.mp3")} />
      <Audio from={T_STRAT} src={staticFile("assets/sfx/switch.wav")} volume={0.22} />
      <Audio from={T_DEVIL} src={staticFile("assets/sfx/switch.wav")} volume={0.22} />
      <Audio from={T_VALUES} src={staticFile("assets/sfx/ding.wav")} volume={0.22} />

      <ProductWindow
        title="Council of Minds · Active Deliberation"
        badge="3 PERSPECTIVES · LIVE SYNTHESIS"
        badgeColor={COLORS.blue}
      >
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(3, 1fr)",
            gap: 24,
            height: "100%",
            alignItems: "stretch",
          }}
        >
          {members.map((m) => {
            const isSpeaking = activeSeat === m.id;
            const visible = m.s;
            return (
              <div
                key={m.id}
                style={{
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "space-between",
                  padding: 18,
                  borderRadius: 18,
                  backgroundColor: COLORS.card,
                  border: `1.5px solid ${
                    isSpeaking ? m.color : "rgba(255,255,255,0.08)"
                  }`,
                  boxShadow: isSpeaking
                    ? `0 0 36px ${m.color}28`
                    : "none",
                  opacity: interpolate(visible, [0, 1], [0.28, 1]),
                  scale: `${isSpeaking ? 1.015 : 0.99}`,
                }}
              >
                <div style={{display: "flex", justifyContent: "center"}}>
                  <AvatarActor
                    src={m.img}
                    width={460}
                    height={390}
                    objectPosition="center 46%"
                    enterProgress={Math.max(0.4, visible)}
                    active={isSpeaking}
                    accentColor={m.color}
                    badge={isSpeaking ? "SPEAKING" : m.role}
                    label={m.name}
                    floatAmp={isSpeaking ? 4 : 1.5}
                  />
                </div>

                {/* Speech Bubble Card */}
                <div
                  style={{
                    marginTop: 14,
                    flex: 1,
                    padding: "16px 18px",
                    borderRadius: 14,
                    backgroundColor: "#0D0D10",
                    border: `1px solid ${
                      isSpeaking ? `${m.color}66` : COLORS.border
                    }`,
                    display: "flex",
                    flexDirection: "column",
                    justifyContent: "space-between",
                    gap: 12,
                  }}
                >
                  <div
                    style={{
                      fontFamily: FONTS.sans,
                      fontSize: 19,
                      lineHeight: 1.4,
                      fontWeight: 500,
                      color: COLORS.text,
                    }}
                  >
                    &ldquo;{m.quote}&rdquo;
                  </div>

                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                    }}
                  >
                    <span
                      style={{
                        ...TABULAR_MONO_STYLE,
                        fontSize: 12,
                        fontWeight: 700,
                        color: m.color,
                      }}
                    >
                      {m.tag}
                    </span>
                    <Img
                      src={staticFile(`assets/3dicons/fluent/${m.icon}`)}
                      style={{width: 28, height: 28}}
                    />
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </ProductWindow>
    </SceneChrome>
  );
};
