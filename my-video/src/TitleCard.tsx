import {loadFont as loadJetBrainsMono} from "@remotion/google-fonts/JetBrainsMono";
import {loadFont as loadSpaceGrotesk} from "@remotion/google-fonts/SpaceGrotesk";
import React from "react";
import {
  AbsoluteFill,
  Easing,
  Interactive,
  interpolate,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

const {fontFamily: displayFont} = loadSpaceGrotesk("normal", {
  weights: ["500", "700"],
  subsets: ["latin"],
});

const {fontFamily: monoFont} = loadJetBrainsMono("normal", {
  weights: ["500"],
  subsets: ["latin"],
});

type TitleCardProps = {
  readonly title: string;
  readonly subtitle: string;
  readonly kicker: string;
};

// Decorative backdrop: deep charcoal, drifting grid, warm corner glows.
const Backdrop: React.FC = () => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();

  return (
    <AbsoluteFill style={{backgroundColor: "#08080C"}}>
      <AbsoluteFill
        style={{
          backgroundImage:
            "linear-gradient(rgba(255,255,255,0.045) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.045) 1px, transparent 1px)",
          backgroundSize: "96px 96px",
          translate: interpolate(
            frame,
            [0, durationInFrames],
            ["0px 0px", "96px 96px"],
          ),
          maskImage:
            "radial-gradient(ellipse 80% 75% at 50% 50%, black 20%, transparent 100%)",
        }}
      />

      <div
        style={{
          position: "absolute",
          width: 1100,
          height: 1100,
          borderRadius: "50%",
          background:
            "radial-gradient(circle, rgba(255, 92, 58, 0.42) 0%, rgba(255, 92, 58, 0) 62%)",
          top: -420,
          right: -260,
          translate: interpolate(
            frame,
            [0, durationInFrames],
            ["0px 0px", "-90px 70px"],
          ),
          opacity: interpolate(
            frame,
            [0, 45, durationInFrames],
            [0.25, 0.9, 0.6],
            {extrapolateLeft: "clamp", extrapolateRight: "clamp"},
          ),
        }}
      />

      <div
        style={{
          position: "absolute",
          width: 900,
          height: 900,
          borderRadius: "50%",
          background:
            "radial-gradient(circle, rgba(64, 110, 255, 0.28) 0%, rgba(64, 110, 255, 0) 65%)",
          bottom: -460,
          left: -200,
          translate: interpolate(
            frame,
            [0, durationInFrames],
            ["0px 0px", "100px -60px"],
          ),
          opacity: interpolate(frame, [0, 60], [0.2, 0.85], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
          }),
        }}
      />

      <AbsoluteFill
        style={{
          background:
            "radial-gradient(ellipse at center, rgba(8,8,12,0) 45%, rgba(8,8,12,0.78) 100%)",
        }}
      />
    </AbsoluteFill>
  );
};

const Kicker: React.FC<{readonly kicker: string}> = ({kicker}) => {
  const frame = useCurrentFrame();

  return (
    <Interactive.Div
      name="Kicker"
      style={{
        display: "flex",
        alignItems: "center",
        gap: 20,
        fontFamily: monoFont,
        fontSize: 26,
        fontWeight: 500,
        letterSpacing: "0.34em",
        textTransform: "uppercase",
        color: "#FF8A6B",
        opacity: interpolate(frame, [8, 34], [0, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        }),
        translate: interpolate(frame, [8, 38], ["0px 18px", "0px 0px"], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        }),
      }}
    >
      <div
        style={{
          width: 12,
          height: 12,
          borderRadius: "50%",
          backgroundColor: "#FF5C3A",
          boxShadow: "0 0 22px rgba(255, 92, 58, 0.9)",
        }}
      />
      {kicker}
    </Interactive.Div>
  );
};

const Title: React.FC<{readonly title: string}> = ({title}) => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();

  return (
    <Interactive.Div
      name="Title"
      style={{
        fontFamily: displayFont,
        fontSize: 184,
        fontWeight: 700,
        letterSpacing: "-0.035em",
        lineHeight: 1,
        color: "#F7F4EE",
        whiteSpace: "nowrap",
        textAlign: "center",
        opacity: interpolate(frame, [14, 44], [0, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        }),
        translate: interpolate(frame, [14, 58], ["0px 70px", "0px 0px"], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        }),
        scale: interpolate(
          frame,
          [14, durationInFrames],
          [0.96, 1.035],
          {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
            easing: Easing.bezier(0.16, 1, 0.3, 1),
          },
        ),
      }}
    >
      {title}
    </Interactive.Div>
  );
};

const AccentBar: React.FC = () => {
  const frame = useCurrentFrame();

  return (
    <Interactive.Div
      name="Accent bar"
      style={{
        height: 10,
        width: 220,
        borderRadius: 999,
        background:
          "linear-gradient(90deg, #FF5C3A 0%, #FFB199 60%, rgba(255, 177, 153, 0) 100%)",
        transformOrigin: "left center",
        scale: interpolate(frame, [44, 84], [0, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
          easing: Easing.bezier(0.16, 1, 0.3, 1),
        }),
      }}
    />
  );
};

const Subtitle: React.FC<{readonly subtitle: string}> = ({subtitle}) => {
  const frame = useCurrentFrame();

  return (
    <Interactive.Div
      name="Subtitle"
      style={{
        fontFamily: displayFont,
        fontSize: 46,
        fontWeight: 500,
        letterSpacing: "0.01em",
        color: "#ABA69E",
        opacity: interpolate(frame, [58, 88], [0, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        }),
        translate: interpolate(frame, [58, 94], ["0px 26px", "0px 0px"], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        }),
      }}
    >
      {subtitle}
    </Interactive.Div>
  );
};

const Footer: React.FC = () => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();

  return (
    <AbsoluteFill
      style={{
        justifyContent: "flex-end",
        alignItems: "center",
        paddingBottom: 64,
        opacity: interpolate(frame, [92, 122], [0, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        }),
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 28,
          fontFamily: monoFont,
          fontSize: 22,
          letterSpacing: "0.22em",
          color: "#6F6A64",
          textTransform: "uppercase",
        }}
      >
        <span>React</span>
        <span style={{color: "#FF5C3A"}}>→</span>
        <span>MP4</span>
        <span style={{opacity: 0.4}}>/</span>
        <span>1920 × 1080</span>
        <span style={{opacity: 0.4}}>/</span>
        <span>30 FPS</span>
      </div>

      <div
        style={{
          position: "absolute",
          bottom: 0,
          left: 0,
          height: 4,
          width: "100%",
          transformOrigin: "left center",
          background: "#FF5C3A",
          opacity: 0.7,
          scale: interpolate(frame, [0, durationInFrames], [0, 1], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
          }),
        }}
      />
    </AbsoluteFill>
  );
};

export const TitleCard: React.FC<TitleCardProps> = ({
  title,
  subtitle,
  kicker,
}) => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();

  return (
    <AbsoluteFill style={{backgroundColor: "#08080C"}}>
      <Backdrop />

      <AbsoluteFill
        style={{
          justifyContent: "center",
          alignItems: "center",
          padding: "0 100px",
          opacity: interpolate(
            frame,
            [durationInFrames - 30, durationInFrames - 2],
            [1, 0],
            {extrapolateLeft: "clamp", extrapolateRight: "clamp"},
          ),
        }}
      >
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 44,
          }}
        >
          <Kicker kicker={kicker} />
          <Title title={title} />
          <AccentBar />
          <Subtitle subtitle={subtitle} />
        </div>
      </AbsoluteFill>

      <Footer />
    </AbsoluteFill>
  );
};
