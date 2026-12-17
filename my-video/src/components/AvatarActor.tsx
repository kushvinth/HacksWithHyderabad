import React from "react";
import {Img, interpolate, staticFile, useCurrentFrame} from "remotion";
import {COLORS, FONTS, TABULAR_MONO_STYLE} from "../theme";

type AvatarActorProps = {
  readonly src: string;
  readonly width: number;
  readonly height: number;
  readonly enterProgress?: number;
  readonly active?: boolean;
  readonly accentColor?: string;
  readonly badge?: string;
  readonly label?: string;
  readonly sublabel?: string;
  readonly floatAmp?: number;
  readonly leanDeg?: number;
  readonly objectPosition?: string;
};

export const AvatarActor: React.FC<AvatarActorProps> = ({
  src,
  width,
  height,
  enterProgress = 1,
  active = false,
  accentColor = COLORS.emerald,
  badge,
  label,
  sublabel,
  floatAmp = 5,
  leanDeg = 0,
  objectPosition = "center top",
}) => {
  const frame = useCurrentFrame();
  const breathY = Math.sin(frame / 9) * floatAmp;
  const microScale = active ? 1 + Math.sin(frame / 6) * 0.012 : 1;

  return (
    <div
      style={{
        position: "relative",
        width,
        height,
        borderRadius: 22,
        overflow: "hidden",
        backgroundColor: COLORS.bg,
        border: `1.5px solid ${
          active ? accentColor : "rgba(255,255,255,0.12)"
        }`,
        boxShadow: active
          ? `0 0 42px ${accentColor}33, 0 20px 50px rgba(0,0,0,0.65)`
          : "0 18px 40px rgba(0,0,0,0.55)",
        opacity: enterProgress,
        scale: `${interpolate(enterProgress, [0, 1], [0.92, 1]) * microScale}`,
        translate: `0px ${interpolate(enterProgress, [0, 1], [24, 0]) + breathY}px`,
        rotate: `${leanDeg}deg`,
      }}
    >
      <Img
        src={staticFile(`assets/avatars/${src}`)}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          objectPosition,
        }}
      />

      {/* Soft dark bottom gradient for crisp label legibility */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "linear-gradient(180deg, rgba(10,10,10,0) 55%, rgba(10,10,10,0.92) 100%)",
          pointerEvents: "none",
        }}
      />

      {badge && (
        <div
          style={{
            position: "absolute",
            top: 14,
            left: 14,
            display: "flex",
            alignItems: "center",
            gap: 8,
            padding: "6px 12px",
            borderRadius: 999,
            backgroundColor: "rgba(10,10,10,0.82)",
            border: `1px solid ${accentColor}66`,
            backdropFilter: "blur(8px)",
          }}
        >
          <span
            style={{
              width: 8,
              height: 8,
              borderRadius: "50%",
              backgroundColor: accentColor,
              boxShadow: `0 0 10px ${accentColor}`,
            }}
          />
          <span
            style={{
              ...TABULAR_MONO_STYLE,
              fontSize: 12,
              fontWeight: 700,
              letterSpacing: "0.1em",
              color: accentColor,
            }}
          >
            {badge}
          </span>
        </div>
      )}

      {(label || sublabel) && (
        <div
          style={{
            position: "absolute",
            bottom: 16,
            left: 18,
            right: 18,
          }}
        >
          {label && (
            <div
              style={{
                fontFamily: FONTS.display,
                fontSize: 22,
                fontWeight: 700,
                color: COLORS.text,
                lineHeight: 1.15,
              }}
            >
              {label}
            </div>
          )}
          {sublabel && (
            <div
              style={{
                ...TABULAR_MONO_STYLE,
                fontSize: 12,
                color: active ? accentColor : COLORS.textMuted,
                marginTop: 4,
              }}
            >
              {sublabel}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
