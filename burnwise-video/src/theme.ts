import {loadFont as loadInter} from "@remotion/google-fonts/Inter";
import {loadFont as loadMono} from "@remotion/google-fonts/JetBrainsMono";

export const SANS = loadInter("normal", {
  weights: ["400", "500", "700", "800"],
  subsets: ["latin"],
}).fontFamily;
export const MONO = loadMono("normal", {
  weights: ["400", "700"],
  subsets: ["latin"],
}).fontFamily;

export const C = {
  bg: "#0A0A0A",
  card: "#141414",
  border: "#262626",
  grid: "#141414",
  text: "#FAFAFA",
  muted: "#8A8A8A",
  red: "#EF4444",
  green: "#10B981",
  amber: "#F59E0B",
  blue: "#60A5FA",
};

export const SPRING = {damping: 14, stiffness: 120, mass: 1};
export const PRODUCT = "Burnwise";
export const VO_ENABLED = true; // true after running generate-vo.mjs
export const MUSIC_ENABLED = false; // true after adding public/music.mp3
export const USE_STUDIO_SVGS = false; // true once public/bots/<face>.svg files exist
export const clamp = {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
} as const;
