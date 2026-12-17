import React from "react";
import {
  AbsoluteFill,
  Easing,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import {C, MONO, PRODUCT, SANS, SPRING, clamp} from "./theme";

export const usd = (n: number) => "$" + Math.round(n).toLocaleString("en-US");

export const useEnter = (delay = 0) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  return spring({frame: frame - delay, fps, config: SPRING});
};

export const Stage: React.FC<{children: React.ReactNode}> = ({children}) => {
  return (
    <AbsoluteFill
      style={{backgroundColor: C.bg, fontFamily: SANS, color: C.text}}
    >
      <AbsoluteFill
        style={{
          backgroundImage: `linear-gradient(${C.grid} 1px, transparent 1px), linear-gradient(90deg, ${C.grid} 1px, transparent 1px)`,
          backgroundSize: "64px 64px",
        }}
      />
      <AbsoluteFill>{children}</AbsoluteFill>
    </AbsoluteFill>
  );
};

export const Pop: React.FC<{
  delay?: number;
  y?: number;
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({delay = 0, y = 24, children, style}) => {
  const s = useEnter(delay);
  return (
    <div
      style={{
        opacity: Math.min(1, s),
        transform: `translateY(${(1 - s) * y}px) scale(${0.96 + 0.04 * s})`,
        ...style,
      }}
    >
      {children}
    </div>
  );
};

export const Counter: React.FC<{
  from: number;
  to: number;
  start?: number;
  duration?: number;
  format?: (n: number) => string;
  style?: React.CSSProperties;
}> = ({
  from,
  to,
  start = 0,
  duration = 30,
  format = (n) => n.toFixed(0),
  style,
}) => {
  const frame = useCurrentFrame();
  const p = interpolate(frame, [start, start + duration], [0, 1], {
    ...clamp,
    easing: Easing.out(Easing.cubic),
  });
  return (
    <span
      style={{
        fontFamily: MONO,
        fontVariantNumeric: "tabular-nums",
        ...style,
      }}
    >
      {format(from + (to - from) * p)}
    </span>
  );
};

export const Typewriter: React.FC<{
  text: string;
  start?: number;
  cps?: number;
  style?: React.CSSProperties;
}> = ({text, start = 0, cps = 45, style}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  if (frame < start) return null;
  const n = Math.floor(((frame - start) / fps) * cps);
  const done = n >= text.length;
  const caretOn = !done || Math.floor(frame / 15) % 2 === 0;
  return (
    <span style={style}>
      {text.slice(0, n)}
      <span style={{opacity: caretOn ? 0.7 : 0}}>▍</span>
    </span>
  );
};

export const Card: React.FC<{
  children: React.ReactNode;
  glow?: string;
  style?: React.CSSProperties;
}> = ({children, glow, style}) => (
  <div
    style={{
      background: C.card,
      border: `1px solid ${glow ?? C.border}`,
      borderRadius: 20,
      padding: 28,
      boxShadow: glow ? `0 0 48px ${glow}33` : "none",
      ...style,
    }}
  >
    {children}
  </div>
);

export const Tag: React.FC<{children: React.ReactNode; color?: string}> = ({
  children,
  color = C.muted,
}) => (
  <div
    style={{
      display: "inline-block",
      fontFamily: MONO,
      fontSize: 18,
      letterSpacing: 2,
      textTransform: "uppercase",
      color,
      border: `1px solid ${color}55`,
      borderRadius: 999,
      padding: "6px 14px",
      marginBottom: 14,
    }}
  >
    {children}
  </div>
);

const NAV = ["Overview", "Ledger", "Memory", "Simulate"];

export const AppFrame: React.FC<{
  active: string;
  layer: string;
  title: string;
  children: React.ReactNode;
}> = ({active, layer, title, children}) => {
  const s = useEnter(0);
  return (
    <div
      style={{
        position: "absolute",
        left: 44,
        top: 36,
        width: 1832,
        height: 1008,
        background: "#0F0F0F",
        border: `1px solid ${C.border}`,
        borderRadius: 24,
        overflow: "hidden",
        display: "flex",
        flexDirection: "column",
        opacity: Math.min(1, s),
        boxShadow: "0 40px 120px rgba(0,0,0,0.6)",
      }}
    >
      <div
        style={{
          height: 54,
          display: "flex",
          alignItems: "center",
          gap: 10,
          padding: "0 22px",
          borderBottom: `1px solid ${C.border}`,
        }}
      >
        {["#FF5F57", "#FEBC2E", "#28C840"].map((c) => (
          <div
            key={c}
            style={{width: 14, height: 14, borderRadius: 7, background: c}}
          />
        ))}
        <div
          style={{
            marginLeft: 20,
            color: C.muted,
            fontSize: 20,
            fontFamily: MONO,
          }}
        >
          {PRODUCT.toLowerCase()}.app / {active.toLowerCase()}
        </div>
      </div>
      <div style={{flex: 1, display: "flex"}}>
        <div
          style={{
            width: 220,
            borderRight: `1px solid ${C.border}`,
            padding: 26,
            display: "flex",
            flexDirection: "column",
            gap: 8,
          }}
        >
          <div style={{fontWeight: 800, fontSize: 28, marginBottom: 22}}>
            {PRODUCT}
          </div>
          {NAV.map((n) => (
            <div
              key={n}
              style={{
                padding: "12px 16px",
                borderRadius: 12,
                fontSize: 22,
                background: n === active ? "#1F1F1F" : "transparent",
                color: n === active ? C.text : C.muted,
              }}
            >
              {n}
            </div>
          ))}
        </div>
        <div style={{flex: 1, padding: "32px 48px", position: "relative"}}>
          <Tag color={C.blue}>{layer}</Tag>
          <div
            style={{
              fontSize: 48,
              fontWeight: 800,
              letterSpacing: -1,
              margin: "4px 0 26px",
            }}
          >
            {title}
          </div>
          {children}
        </div>
      </div>
    </div>
  );
};
