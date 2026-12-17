import {Composition} from "remotion";
import {CouncilPitchVideo} from "./CouncilPitchVideo";
import {PitchVideo} from "./PitchVideo";
import {FPS, TOTAL_CUT_DURATION_FRAMES, TOTAL_DURATION_FRAMES} from "./theme";
import {TitleCard} from "./TitleCard";

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="CouncilOfMindsPitch"
        component={CouncilPitchVideo}
        durationInFrames={TOTAL_CUT_DURATION_FRAMES}
        fps={FPS}
        width={1920}
        height={1080}
      />
      <Composition
        id="StartupFinOpsPitch"
        component={PitchVideo}
        durationInFrames={TOTAL_DURATION_FRAMES}
        fps={FPS}
        width={1920}
        height={1080}
      />
      <Composition
        id="TitleCard"
        component={TitleCard}
        durationInFrames={300}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          title: "Your First Video",
          subtitle: "Made with React. Rendered to MP4.",
          kicker: "Remotion · 001",
        }}
      />
    </>
  );
};
