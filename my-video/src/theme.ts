import {loadFont as loadInter} from "@remotion/google-fonts/Inter";
import {loadFont as loadJetBrainsMono} from "@remotion/google-fonts/JetBrainsMono";
import {loadFont as loadSpaceGrotesk} from "@remotion/google-fonts/SpaceGrotesk";
import {spring} from "remotion";

const {fontFamily: sansFont} = loadInter("normal", {
  weights: ["400", "500", "600", "700"],
  subsets: ["latin"],
});

const {fontFamily: displayFont} = loadSpaceGrotesk("normal", {
  weights: ["500", "600", "700"],
  subsets: ["latin"],
});

const {fontFamily: monoFont} = loadJetBrainsMono("normal", {
  weights: ["400", "500", "600", "700"],
  subsets: ["latin"],
});

export const FONTS = {
  sans: sansFont,
  display: displayFont,
  mono: monoFont,
} as const;

export const COLORS = {
  bg: "#0A0A0A",
  card: "#141414",
  cardElevated: "#19191C",
  border: "rgba(255, 255, 255, 0.09)",
  borderStrong: "rgba(255, 255, 255, 0.16)",
  text: "#FAFAFA",
  textMuted: "#A1A1AA",
  textDim: "#71717A",
  danger: "#EF4444",
  dangerSoft: "rgba(239, 68, 68, 0.14)",
  dangerBorder: "rgba(239, 68, 68, 0.36)",
  emerald: "#10B981",
  emeraldSoft: "rgba(16, 185, 129, 0.14)",
  emeraldBorder: "rgba(16, 185, 129, 0.36)",
  amber: "#F59E0B",
  amberSoft: "rgba(245, 158, 11, 0.14)",
  blue: "#3B82F6",
  blueSoft: "rgba(59, 130, 246, 0.14)",
} as const;

export const FPS = 30;
export const TRANSITION_FRAMES = 12;

export const SPRING_CONFIG = {
  damping: 14,
  stiffness: 120,
} as const;

export const BEAT_LAYOUT = {
  beat1: {audioOffset: 8, durationInFrames: 566},
  beat2: {audioOffset: 14, durationInFrames: 519},
  beat3: {audioOffset: 14, durationInFrames: 836},
  beat4: {audioOffset: 14, durationInFrames: 625},
} as const;

export const CUT_TRANSITION_FRAMES = 8;

export const CUT_LAYOUT = {
  cut1: {audioOffset: 6, durationInFrames: 181},
  cut2: {audioOffset: 10, durationInFrames: 242},
  cut3: {audioOffset: 10, durationInFrames: 231},
  cut4: {audioOffset: 10, durationInFrames: 285},
  cut5: {audioOffset: 10, durationInFrames: 338},
  cut6: {audioOffset: 10, durationInFrames: 281},
  cut7: {audioOffset: 10, durationInFrames: 174},
  cut8: {audioOffset: 10, durationInFrames: 273},
  cut9: {audioOffset: 10, durationInFrames: 143},
} as const;

export const TOTAL_CUT_DURATION_FRAMES =
  Object.values(CUT_LAYOUT).reduce((acc, c) => acc + c.durationInFrames, 0) -
  8 * CUT_TRANSITION_FRAMES;

export const TOTAL_DURATION_FRAMES =
  BEAT_LAYOUT.beat1.durationInFrames +
  BEAT_LAYOUT.beat2.durationInFrames +
  BEAT_LAYOUT.beat3.durationInFrames +
  BEAT_LAYOUT.beat4.durationInFrames -
  3 * TRANSITION_FRAMES;

export const secToFrame = (sec: number, audioOffset: number): number =>
  audioOffset + Math.round(sec * FPS);

export const cueSpring = (
  frame: number,
  triggerFrame: number,
  fps = FPS,
  config: {damping?: number; stiffness?: number; mass?: number} = SPRING_CONFIG,
): number =>
  spring({
    frame: Math.max(0, frame - triggerFrame),
    fps,
    config,
  });

export const TABULAR_MONO_STYLE = {
  fontFamily: monoFont,
  fontVariantNumeric: "tabular-nums" as const,
};
