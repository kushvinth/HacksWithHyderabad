import React from "react";
import {Img, staticFile} from "remotion";
import {COLORS, FONTS, TABULAR_MONO_STYLE} from "../theme";

type ProductWindowProps = {
  readonly title: string;
  readonly badge?: string;
  readonly badgeColor?: string;
  readonly children: React.ReactNode;
};

export const ProductWindow: React.FC<ProductWindowProps> = ({
  title,
  badge = "HINDSIGHT MEMORY ACTIVE",
  badgeColor = COLORS.emerald,
  children,
}) => {
  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        width: "100%",
        height: "100%",
        backgroundColor: "#111114",
        borderRadius: 20,
        border: `1px solid ${COLORS.borderStrong}`,
        boxShadow: "0 24px 70px rgba(0,0,0,0.65)",
        overflow: "hidden",
      }}
    >
      {/* App Titlebar */}
      <div
        style={{
          height: 52,
          padding: "0 20px",
          backgroundColor: "#16161A",
          borderBottom: `1px solid ${COLORS.border}`,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexShrink: 0,
        }}
      >
        <div style={{display: "flex", alignItems: "center", gap: 16}}>
          <div style={{display: "flex", gap: 7}}>
            <span
              style={{
                width: 11,
                height: 11,
                borderRadius: "50%",
                backgroundColor: "#EF4444",
                opacity: 0.85,
              }}
            />
            <span
              style={{
                width: 11,
                height: 11,
                borderRadius: "50%",
                backgroundColor: "#F59E0B",
                opacity: 0.85,
              }}
            />
            <span
              style={{
                width: 11,
                height: 11,
                borderRadius: "50%",
                backgroundColor: "#10B981",
                opacity: 0.85,
              }}
            />
          </div>

          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              padding: "4px 10px",
              borderRadius: 8,
              backgroundColor: "rgba(255,255,255,0.04)",
              border: `1px solid ${COLORS.border}`,
            }}
          >
            <Img
              src={staticFile("assets/3dicons/fluent/brain_3d.png")}
              style={{width: 18, height: 18}}
            />
            <span
              style={{
                fontFamily: FONTS.sans,
                fontSize: 14,
                fontWeight: 600,
                color: COLORS.text,
              }}
            >
              {title}
            </span>
          </div>
        </div>

        <div style={{display: "flex", alignItems: "center", gap: 12}}>
          <span
            style={{
              ...TABULAR_MONO_STYLE,
              fontSize: 11,
              color: COLORS.textDim,
            }}
          >
            BAND AI DESKTOP
          </span>
          <span
            style={{
              ...TABULAR_MONO_STYLE,
              fontSize: 11,
              fontWeight: 700,
              padding: "4px 10px",
              borderRadius: 6,
              backgroundColor: `${badgeColor}20`,
              border: `1px solid ${badgeColor}55`,
              color: badgeColor,
            }}
          >
            ● {badge}
          </span>
        </div>
      </div>

      {/* App Content */}
      <div
        style={{
          flex: 1,
          padding: 24,
          display: "flex",
          flexDirection: "column",
          minHeight: 0,
        }}
      >
        {children}
      </div>
    </div>
  );
};
