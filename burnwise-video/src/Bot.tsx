import React, {useId} from "react";
import {
  Easing,
  Img,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import {USE_STUDIO_SVGS, clamp} from "./theme";

export type Face =
  | "neutral"
  | "happy"
  | "excited"
  | "surprised"
  | "scared"
  | "suspicious"
  | "unimpressed"
  | "angry"
  | "sad"
  | "proud";
export type Anim =
  | "none"
  | "pop"
  | "jump"
  | "squash"
  | "shake"
  | "wink"
  | "nod"
  | "spin"
  | "orbit"
  | "tilt";
export type Clay = "grey" | "green" | "red";

const CLAY: Record<Clay, [string, string, string]> = {
  grey: ["#E2E3E6", "#A8ABB1", "#6F7279"],
  green: ["#BDF0D6", "#5FCB98", "#2E8A61"],
  red: ["#FFC9C9", "#EF7B7B", "#B23A3A"],
};
const INK = "#1D1E21";

const squircle = (cx: number, cy: number, r: number, n = 4.2, steps = 120) => {
  let d = "";
  for (let i = 0; i <= steps; i++) {
    const t = (i / steps) * Math.PI * 2;
    const c = Math.cos(t);
    const s = Math.sin(t);
    const x = cx + r * Math.sign(c) * Math.pow(Math.abs(c), 2 / n);
    const y = cy + r * Math.sign(s) * Math.pow(Math.abs(s), 2 / n);
    d += `${i ? "L" : "M"}${x.toFixed(2)} ${y.toFixed(2)} `;
  }
  return d + "Z";
};
const BODY = squircle(100, 100, 82);

const Eye: React.FC<{
  cx: number;
  cy: number;
  k: number;
  w?: number;
  h?: number;
}> = ({cx, cy, k, w = 16, h = 24}) => (
  <g transform={`translate(${cx} ${cy}) scale(1 ${k}) translate(${-cx} ${-cy})`}>
    <rect
      x={cx - w / 2}
      y={cy - h / 2}
      width={w}
      height={h}
      rx={Math.min(w, h) / 2}
      fill={INK}
    />
    <circle cx={cx + 3} cy={cy - h / 4} r={2.4} fill="#fff" opacity={0.8} />
  </g>
);

const arc = (x: number, y: number, up: boolean) =>
  `M${x - 9} ${y + (up ? 4 : -2)} Q${x} ${y + (up ? -8 : 8)} ${x + 9} ${y + (up ? 4 : -2)}`;

export const Bot: React.FC<{
  face?: Face;
  anim?: Anim;
  animStart?: number;
  size?: number;
  color?: Clay;
  look?: {x: number; y: number};
  talking?: boolean;
}> = ({
  face = "neutral",
  anim = "none",
  animStart = 0,
  size = 280,
  color = "grey",
  look = {x: 0, y: 0},
  talking = false,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const id = useId().replace(/:/g, "");
  const t = frame - animStart;

  let tx = 0,
    ty = 0,
    rot = 0,
    sx = 1,
    sy = 1,
    shadow = 1;
  const breathe = Math.sin(frame / 12) * 0.015;
  sx -= breathe * 0.5;
  sy += breathe;

  switch (anim) {
    case "pop": {
      const s = spring({frame: t, fps, config: {damping: 9, stiffness: 160}});
      sx *= s;
      sy *= s;
      shadow = s;
      break;
    }
    case "jump": {
      const p = interpolate(t, [0, 20], [0, 1], clamp);
      ty = -110 * Math.sin(Math.PI * p);
      const land = interpolate(t, [20, 24, 30], [0, 1, 0], clamp);
      sx *= 1 + 0.12 * land;
      sy *= 1 - 0.12 * land;
      shadow = 1 - 0.5 * Math.sin(Math.PI * p);
      break;
    }
    case "squash": {
      const q = interpolate(t, [0, 5, 12, 20], [0, 1, -0.5, 0], clamp);
      sx *= 1 + 0.15 * q;
      sy *= 1 - 0.15 * q;
      break;
    }
    case "shake": {
      const d = t < 0 ? 0 : interpolate(t, [0, 24], [1, 0], clamp);
      tx = Math.sin(t * 1.8) * 16 * d;
      rot = Math.sin(t * 1.8) * 4 * d;
      break;
    }
    case "nod": {
      const p = interpolate(t, [0, 24], [0, 1], clamp);
      ty = Math.abs(Math.sin(p * Math.PI * 2)) * 14;
      rot = Math.sin(p * Math.PI * 2) * 3;
      break;
    }
    case "spin": {
      const p = interpolate(t, [0, 22], [0, 1], {
        ...clamp,
        easing: Easing.inOut(Easing.cubic),
      });
      sx *= Math.cos(p * Math.PI * 2);
      break;
    }
    case "orbit": {
      const a = (Math.max(0, t) / 40) * Math.PI * 2;
      tx = Math.cos(a) * 40 - 40;
      ty = Math.sin(a) * 14;
      break;
    }
    case "tilt":
      rot = interpolate(t, [0, 8], [0, -12], clamp);
      break;
  }

  const blink = frame % 84 > 79 ? 0.1 : 1;
  const kL = blink;
  const kR = anim === "wink" && t >= 0 && t < 10 ? 0.1 : blink;
  const lx = look.x * 8;
  const ly = look.y * 5;
  const talk = talking ? (Math.sin(frame / 2.3) + 1) / 2 : 0;
  const k = size / 200;
  const [c0, c1, c2] = CLAY[color];
  const sp = {
    fill: "none",
    stroke: INK,
    strokeWidth: 4.5,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
  };
  const [x1, y1, x2, y2] = [76 + lx, 96 + ly, 124 + lx, 96 + ly];

  let eyes: React.ReactNode = (
    <>
      <Eye cx={x1} cy={y1} k={kL} />
      <Eye cx={x2} cy={y2} k={kR} />
    </>
  );
  let mouth: React.ReactNode = <path d="M90 128 Q100 133 110 128" {...sp} />;
  let extra: React.ReactNode = null;
  let blush = false;

  switch (face) {
    case "happy":
      eyes = (
        <>
          <path d={arc(x1, y1, true)} {...sp} />
          <path d={arc(x2, y2, true)} {...sp} />
        </>
      );
      mouth = <path d="M84 124 Q100 140 116 124" {...sp} />;
      blush = true;
      break;
    case "excited":
      eyes = (
        <>
          <Eye cx={x1} cy={y1} k={kL} w={18} h={28} />
          <Eye cx={x2} cy={y2} k={kR} w={18} h={28} />
        </>
      );
      mouth = <path d="M84 121 Q100 146 116 121 Z" fill={INK} />;
      blush = true;
      break;
    case "surprised":
      eyes = (
        <>
          <ellipse cx={x1} cy={y1} rx={10} ry={10 * kL} fill={INK} />
          <ellipse cx={x2} cy={y2} rx={10} ry={10 * kR} fill={INK} />
        </>
      );
      mouth = <ellipse cx={100} cy={130} rx={7} ry={9} fill={INK} />;
      break;
    case "scared":
      eyes = (
        <>
          <ellipse cx={x1} cy={y1} rx={8} ry={8 * kL} fill={INK} />
          <ellipse cx={x2} cy={y2} rx={8} ry={8 * kR} fill={INK} />
        </>
      );
      mouth = (
        <path
          d="M82 132 q4.5 -6 9 0 t9 0 t9 0 t9 0"
          {...sp}
          strokeWidth={3.5}
        />
      );
      extra = (
        <path d="M154 58 Q161 72 154 77 Q147 72 154 58 Z" fill="#9FD3FF" />
      );
      break;
    case "suspicious":
      eyes = (
        <>
          <Eye cx={x1} cy={y1} k={kL} w={18} h={9} />
          <Eye cx={x2} cy={y2} k={kR} w={18} h={9} />
        </>
      );
      extra = (
        <line
          x1={64 + lx}
          y1={80 + ly}
          x2={88 + lx}
          y2={85 + ly}
          {...sp}
        />
      );
      mouth = <path d="M90 130 L112 127" {...sp} />;
      break;
    case "unimpressed":
      eyes = (
        <>
          <Eye cx={x1} cy={y1 + 3} k={kL} w={20} h={10} />
          <Eye cx={x2} cy={y2 + 3} k={kR} w={20} h={10} />
        </>
      );
      mouth = <path d="M88 130 L112 130" {...sp} />;
      break;
    case "angry":
      extra = (
        <>
          <line
            x1={64 + lx}
            y1={78 + ly}
            x2={87 + lx}
            y2={87 + ly}
            {...sp}
          />
          <line
            x1={136 + lx}
            y1={78 + ly}
            x2={113 + lx}
            y2={87 + ly}
            {...sp}
          />
        </>
      );
      mouth = <path d="M86 134 Q100 122 114 134" {...sp} />;
      break;
    case "sad":
      eyes = (
        <>
          <Eye cx={x1} cy={y1} k={kL} w={14} h={20} />
          <Eye cx={x2} cy={y2} k={kR} w={14} h={20} />
        </>
      );
      extra = (
        <>
          <line
            x1={64 + lx}
            y1={86 + ly}
            x2={86 + lx}
            y2={79 + ly}
            {...sp}
          />
          <line
            x1={136 + lx}
            y1={86 + ly}
            x2={114 + lx}
            y2={79 + ly}
            {...sp}
          />
        </>
      );
      mouth = <path d="M88 134 Q100 126 112 134" {...sp} />;
      break;
    case "proud":
      eyes = (
        <>
          <path d={arc(x1, y1, false)} {...sp} />
          <path d={arc(x2, y2, false)} {...sp} />
        </>
      );
      mouth = <path d="M88 126 Q102 138 116 122" {...sp} />;
      blush = true;
      break;
  }
  if (talking)
    mouth = (
      <ellipse cx={100} cy={129} rx={9} ry={2.5 + talk * 7} fill={INK} />
    );

  return (
    <div style={{position: "relative", width: size, height: size * 1.02}}>
      <div
        style={{
          position: "absolute",
          left: "50%",
          top: size * 0.9,
          width: size * 0.6 * shadow,
          height: size * 0.07,
          marginLeft: -size * 0.3 * shadow,
          borderRadius: "50%",
          background: "rgba(0,0,0,0.45)",
          filter: "blur(6px)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: 0,
          top: 0,
          width: size,
          height: size,
          transformOrigin: "50% 91%",
          transform: `translate(${tx * k}px, ${ty * k}px) rotate(${rot}deg) scale(${sx}, ${sy})`,
        }}
      >
        {USE_STUDIO_SVGS ? (
          <Img
            src={staticFile(`bots/${face}.svg`)}
            style={{width: "100%", height: "100%"}}
          />
        ) : (
          <svg
            viewBox="0 0 200 200"
            width={size}
            height={size}
            style={{overflow: "visible"}}
          >
            <defs>
              <radialGradient id={`${id}g`} cx="38%" cy="30%" r="78%">
                <stop offset="0" stopColor={c0} />
                <stop offset="0.55" stopColor={c1} />
                <stop offset="1" stopColor={c2} />
              </radialGradient>
              <filter id={`${id}b`} x="-50%" y="-50%" width="200%" height="200%">
                <feGaussianBlur stdDeviation="5" />
              </filter>
              <clipPath id={`${id}c`}>
                <path d={BODY} />
              </clipPath>
            </defs>
            <path d={BODY} fill={`url(#${id}g)`} />
            <g clipPath={`url(#${id}c)`}>
              <path
                d={BODY}
                fill="none"
                stroke="#000"
                strokeOpacity={0.18}
                strokeWidth={10}
                filter={`url(#${id}b)`}
                transform="translate(0 6)"
              />
              <ellipse
                cx={66}
                cy={50}
                rx={30}
                ry={14}
                fill="#fff"
                opacity={0.45}
                filter={`url(#${id}b)`}
                transform="rotate(-24 66 50)"
              />
            </g>
            {blush && (
              <>
                <ellipse
                  cx={60}
                  cy={118}
                  rx={10}
                  ry={6}
                  fill="#FF8A8A"
                  opacity={0.35}
                />
                <ellipse
                  cx={140}
                  cy={118}
                  rx={10}
                  ry={6}
                  fill="#FF8A8A"
                  opacity={0.35}
                />
              </>
            )}
            {eyes}
            {mouth}
            {extra}
          </svg>
        )}
      </div>
    </div>
  );
};
