import React from "react";
import {Composition} from "remotion";
import {PITCH_FRAMES, Pitch, TEAM_FRAMES, TeamPitch} from "./Video";

export const RemotionRoot: React.FC = () => (
  <>
    <Composition
      id="Pitch"
      component={Pitch}
      durationInFrames={PITCH_FRAMES}
      fps={30}
      width={1920}
      height={1080}
    />
    <Composition
      id="TeamPitch"
      component={TeamPitch}
      durationInFrames={TEAM_FRAMES}
      fps={30}
      width={1920}
      height={1080}
    />
  </>
);
