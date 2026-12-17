import React from "react";
import {AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig} from "remotion";
import {COLORS, FONTS, TABULAR_MONO_STYLE} from "../theme";

type ChromeProps = {
  readonly beatLabel: string;
  readonly beatTitle: string;
  readonly beatIndex: 1 | 2 | 3 | 4;
  readonly accentColor?: string;
  readonly children: React.ReactNode;
};

export const SceneChrome: React.FC<ChromeProps> = ({
  beatLabel,
  beatTitle,
  beatIndex,
  accentColor = COLORS.emerald,
  children,
}) => {
  const frame = useCurrentFrame();
  const {durationInFrames, fps} = useVideoConfig();
  const elapsedSec = (frame / fps).toFixed(1);

  return (
    <AbsoluteFill style={{backgroundColor: COLORS.bg, color: COLORS.text}}>
      {/* Precision 64px dark terminal grid */}
      <AbsoluteFill
        style={{
          backgroundImage:
            "linear-gradient(rgba(255,255,255,0.032) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.032) 1px, transparent 1px)",
          backgroundSize: "64px 64px",
          maskImage:
            "radial-gradient(ellipse 90% 85% at 50% 45%, black 35%, transparent 100%)",
        }}
      />

      {/* Subtle corner glow matching beat semantics */}
      <div
        style={{
          position: "absolute",
          width: 900,
          height: 900,
          borderRadius: "50%",
          top: -420,
          right: -240,
          background: `radial-gradient(circle, ${accentColor}20 0%, transparent 65%)`,
          pointerEvents: "none",
        }}
      />

      {/* Top HUD Bar */}
      <div
        style={{
          position: "absolute",
          top: 34,
          left: 64,
          right: 64,
          height: 44,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          borderBottom: `1px solid ${COLORS.border}`,
          paddingBottom: 14,
          zIndex: 20,
        }}
      >
        <div style={{display: "flex", alignItems: "center", gap: 14}}>
          <div
            style={{
              width: 9,
              height: 9,
              borderRadius: "50%",
              backgroundColor: accentColor,
              boxShadow: `0 0 14px ${accentColor}`,
            }}
          />
          <span
            style={{
              ...TABULAR_MONO_STYLE,
              fontSize: 15,
              fontWeight: 600,
              letterSpacing: "0.14em",
              color: accentColor,
              textTransform: "uppercase",
            }}
          >
            {beatLabel}
          </span>
          <span style={{color: COLORS.textDim, fontSize: 15}}>/</span>
          <span
            style={{
              fontFamily: FONTS.sans,
              fontSize: 15,
              fontWeight: 500,
              color: COLORS.textMuted,
              letterSpacing: "0.01em",
            }}
          >
            {beatTitle}
          </span>
        </div>

        <div style={{display: "flex", alignItems: "center", gap: 22}}>
          {/* Beat stepper pills */}
          <div style={{display: "flex", alignItems: "center", gap: 6}}>
            {([1, 2, 3, 4] as const).map((idx) => (
              <div
                key={idx}
                style={{
                  width: idx === beatIndex ? 28 : 10,
                  height: 6,
                  borderRadius: 999,
                  backgroundColor:
                    idx === beatIndex
                      ? accentColor
                      : idx < beatIndex
                        ? "rgba(255,255,255,0.35)"
                        : "rgba(255,255,255,0.12)",
                }}
              />
            ))}
          </div>

          <div
            style={{
              ...TABULAR_MONO_STYLE,
              fontSize: 14,
              color: COLORS.textDim,
              padding: "4px 10px",
              borderRadius: 6,
              backgroundColor: COLORS.card,
              border: `1px solid ${COLORS.border}`,
            }}
          >
            FINOPS-AGENT · +{elapsedSec}s
          </div>
        </div>
      </div>

      {/* Main Content Stage */}
      <AbsoluteFill
        style={{
          padding: "102px 64px 56px 64px",
        }}
      >
        {children}
      </AbsoluteFill>

      {/* Bottom micro progress hairline */}
      <div
        style={{
          position: "absolute",
          bottom: 0,
          left: 0,
          right: 0,
          height: 3,
          backgroundColor: "rgba(255,255,255,0.06)",
        }}
      >
        <div
          style={{
            height: "100%",
            width: "100%",
            transformOrigin: "left center",
            backgroundColor: accentColor,
            scale: `${interpolate(frame, [0, durationInFrames], [0, 1], {
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
            })} 1`,
          }}
        />
      </div>
    </AbsoluteFill>
  );
};
