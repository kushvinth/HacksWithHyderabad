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

const OFFSET = CUT_LAYOUT.cut7.audioOffset;
const T_CRASH = secToFrame(getCutWordStartSec("cut7", "eight"), OFFSET);
const T_KAIRO = secToFrame(getCutWordStartSec("cut7", "kairo"), OFFSET);
const T_RESCUE = secToFrame(getCutWordStartSec("cut7", "rescues"), OFFSET);

const CRASH_CURVE: readonly [number, number][] = [
  [0, 100],
  [2, 82],
  [4, 58],
  [6, 31],
  [8.5, 0],
  [13, 0],
];

const RESCUED_CURVE: readonly [number, number][] = [
  [0, 100],
  [2, 86],
  [4, 72],
  [6, 56],
  [8.5, 36],
  [13, 0],
];

export const Cut7RunwayRescue: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const crashS = cueSpring(frame, T_CRASH, fps);
  const kairoS = cueSpring(frame, T_KAIRO, fps);
  const rescueS = cueSpring(frame, T_RESCUE, fps);

  const monthsDisplay = interpolate(rescueS, [0, 1], [8.5, 13.0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const svgW = 860;
  const svgH = 330;
  const padL = 56;
  const padR = 32;
  const padT = 26;
  const padB = 42;
  const plotW = svgW - padL - padR;
  const plotH = svgH - padT - padB;
  const toX = (m: number) => padL + (m / 14) * plotW;
  const toY = (p: number) => padT + ((100 - p) / 100) * plotH;

  const crashPath = CRASH_CURVE.map(
    ([m, p], i) => `${i === 0 ? "M" : "L"} ${toX(m).toFixed(1)} ${toY(p).toFixed(1)}`,
  ).join(" ");

  const rescuedPath = RESCUED_CURVE.map(([m, p], i) => {
    const blendedP = interpolate(rescueS, [0, 1], [CRASH_CURVE[i][1], p]);
    return `${i === 0 ? "M" : "L"} ${toX(m).toFixed(1)} ${toY(blendedP).toFixed(1)}`;
  }).join(" ");

  return (
    <SceneChrome
      beatIndex={4}
      beatLabel="CUT 07 / THE PAYOFF"
      beatTitle="Burn Spike Blocked · Runway Rescued"
      accentColor={COLORS.emerald}
    >
      <Audio from={OFFSET} src={staticFile("audio/cuts/cut7.mp3")} />
      <Audio from={T_KAIRO} src={staticFile("assets/sfx/ding.wav")} volume={0.32} />

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "1fr 480px",
          gap: 36,
          height: "100%",
          alignItems: "center",
        }}
      >
        {/* LEFT: RUNWAY REBOUND CHART */}
        <div style={{height: 690}}>
          <ProductWindow
            title="Runway Protection Simulator"
            badge={rescueS > 0.4 ? "SHIELD ACTIVE · +4.5 MO SAVED" : "BURN ALERT"}
            badgeColor={rescueS > 0.4 ? COLORS.emerald : COLORS.danger}
          >
            <div
              style={{
                display: "flex",
                flexDirection: "column",
                justifyContent: "space-between",
                height: "100%",
                gap: 18,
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
                      color: COLORS.textDim,
                    }}
                  >
                    PROJECTED RUNWAY
                  </div>
                  <div
                    style={{
                      display: "flex",
                      alignItems: "baseline",
                      gap: 12,
                      marginTop: 6,
                    }}
                  >
                    <span
                      style={{
                        ...TABULAR_MONO_STYLE,
                        fontSize: 68,
                        fontWeight: 700,
                        lineHeight: 1,
                        color: rescueS > 0.4 ? COLORS.emerald : COLORS.danger,
                      }}
                    >
                      {monthsDisplay.toFixed(1)}
                    </span>
                    <span
                      style={{
                        ...TABULAR_MONO_STYLE,
                        fontSize: 22,
                        color: COLORS.textMuted,
                      }}
                    >
                      MONTHS
                    </span>
                  </div>
                </div>

                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 12,
                    padding: "14px 18px",
                    borderRadius: 14,
                    backgroundColor:
                      rescueS > 0.4 ? COLORS.emeraldSoft : COLORS.dangerSoft,
                    border: `1px solid ${
                      rescueS > 0.4 ? COLORS.emeraldBorder : COLORS.dangerBorder
                    }`,
                    opacity: Math.max(crashS, rescueS),
                  }}
                >
                  <Img
                    src={staticFile(
                      `assets/3dicons/fluent/${
                        rescueS > 0.4 ? "shield_3d.png" : "warning_3d.png"
                      }`,
                    )}
                    style={{width: 40, height: 40}}
                  />
                  <div>
                    <div
                      style={{
                        ...TABULAR_MONO_STYLE,
                        fontSize: 14,
                        fontWeight: 700,
                        color: rescueS > 0.4 ? COLORS.emerald : COLORS.danger,
                      }}
                    >
                      {rescueS > 0.4 ? "+4.5 MO RECOVERED" : "8.5 MO CLIFF"}
                    </div>
                    <div
                      style={{
                        fontFamily: FONTS.sans,
                        fontSize: 14,
                        color: COLORS.textMuted,
                      }}
                    >
                      {rescueS > 0.4
                        ? "Blocked ad trap + idle GPU"
                        : "Unchecked Q1 mistake repeat"}
                    </div>
                  </div>
                </div>
              </div>

              {/* SVG Chart */}
              <svg viewBox={`0 0 ${svgW} ${svgH}`} style={{width: "100%"}}>
                {[100, 50, 0].map((v) => (
                  <line
                    key={v}
                    x1={padL}
                    y1={toY(v)}
                    x2={svgW - padR}
                    y2={toY(v)}
                    stroke="rgba(255,255,255,0.08)"
                    strokeDasharray={v === 0 ? undefined : "4 6"}
                  />
                ))}
                {[0, 2, 4, 6, 8, 10, 12, 13].map((m) => (
                  <text
                    key={m}
                    x={toX(m)}
                    y={svgH - 12}
                    textAnchor="middle"
                    fill={COLORS.textDim}
                    fontSize={13}
                    fontFamily={FONTS.mono}
                  >
                    M{m}
                  </text>
                ))}

                {/* Old Crash Dashed Path */}
                <path
                  d={crashPath}
                  fill="none"
                  stroke={COLORS.danger}
                  strokeWidth={2.5}
                  strokeDasharray="7 5"
                  opacity={0.55}
                />

                {/* Rescued Path */}
                <path
                  d={rescuedPath}
                  fill="none"
                  stroke={rescueS > 0.4 ? COLORS.emerald : COLORS.danger}
                  strokeWidth={4.5}
                  strokeLinecap="round"
                />

                <circle
                  cx={toX(13)}
                  cy={toY(0)}
                  r={7}
                  fill={COLORS.emerald}
                  opacity={rescueS}
                />
                {rescueS > 0.25 && (
                  <g opacity={rescueS}>
                    <rect
                      x={toX(13) - 70}
                      y={toY(0) - 44}
                      width={136}
                      height={28}
                      rx={7}
                      fill={COLORS.bg}
                      stroke={COLORS.emerald}
                    />
                    <text
                      x={toX(13) - 2}
                      y={toY(0) - 25}
                      textAnchor="middle"
                      fill={COLORS.emerald}
                      fontSize={13}
                      fontWeight={700}
                      fontFamily={FONTS.mono}
                    >
                      13.0 MO SAFE
                    </text>
                  </g>
                )}
              </svg>
            </div>
          </ProductWindow>
        </div>

        {/* RIGHT: KAIRO VERIFIED AVATAR */}
        <AvatarActor
          src="avatar-agent-verified.jpg"
          width={480}
          height={690}
          enterProgress={kairoS}
          active={rescueS > 0.2}
          accentColor={COLORS.emerald}
          badge="DECISION VERIFIED"
          label="Runway Protected"
          sublabel="KAIRO · HINDSIGHT GUARDRAIL"
          floatAmp={5}
        />
      </div>
    </SceneChrome>
  );
};
