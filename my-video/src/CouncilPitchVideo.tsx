import {linearTiming, TransitionSeries} from "@remotion/transitions";
import {fade} from "@remotion/transitions/fade";
import {slide} from "@remotion/transitions/slide";
import {wipe} from "@remotion/transitions/wipe";
import React from "react";
import {Cut1MidnightBurnout} from "./scenes/cuts/Cut1MidnightBurnout";
import {Cut2EnterpriseGap} from "./scenes/cuts/Cut2EnterpriseGap";
import {Cut3MeetKairo} from "./scenes/cuts/Cut3MeetKairo";
import {Cut4LearningCurve} from "./scenes/cuts/Cut4LearningCurve";
import {Cut5CouncilDebate} from "./scenes/cuts/Cut5CouncilDebate";
import {Cut6HindsightUnderHood} from "./scenes/cuts/Cut6HindsightUnderHood";
import {Cut7RunwayRescue} from "./scenes/cuts/Cut7RunwayRescue";
import {Cut8HackathonFit} from "./scenes/cuts/Cut8HackathonFit";
import {Cut9ClosingCard} from "./scenes/cuts/Cut9ClosingCard";
import {CUT_LAYOUT, CUT_TRANSITION_FRAMES} from "./theme";

export const CouncilPitchVideo: React.FC = () => {
  const cutTiming = linearTiming({durationInFrames: CUT_TRANSITION_FRAMES});

  return (
    <TransitionSeries>
      <TransitionSeries.Sequence
        name="Cut 1 · Midnight Burnout"
        durationInFrames={CUT_LAYOUT.cut1.durationInFrames}
      >
        <Cut1MidnightBurnout />
      </TransitionSeries.Sequence>

      <TransitionSeries.Transition
        presentation={slide({direction: "from-right"})}
        timing={cutTiming}
      />

      <TransitionSeries.Sequence
        name="Cut 2 · Enterprise & Stateless Gap"
        durationInFrames={CUT_LAYOUT.cut2.durationInFrames}
      >
        <Cut2EnterpriseGap />
      </TransitionSeries.Sequence>

      <TransitionSeries.Transition
        presentation={wipe({direction: "from-left"})}
        timing={cutTiming}
      />

      <TransitionSeries.Sequence
        name="Cut 3 · Meet Kairo"
        durationInFrames={CUT_LAYOUT.cut3.durationInFrames}
      >
        <Cut3MeetKairo />
      </TransitionSeries.Sequence>

      <TransitionSeries.Transition
        presentation={slide({direction: "from-bottom"})}
        timing={cutTiming}
      />

      <TransitionSeries.Sequence
        name="Cut 4 · Learning Curve 1 vs 20"
        durationInFrames={CUT_LAYOUT.cut4.durationInFrames}
      >
        <Cut4LearningCurve />
      </TransitionSeries.Sequence>

      <TransitionSeries.Transition
        presentation={wipe({direction: "from-right"})}
        timing={cutTiming}
      />

      <TransitionSeries.Sequence
        name="Cut 5 · Council of Minds Debate"
        durationInFrames={CUT_LAYOUT.cut5.durationInFrames}
      >
        <Cut5CouncilDebate />
      </TransitionSeries.Sequence>

      <TransitionSeries.Transition
        presentation={slide({direction: "from-top"})}
        timing={cutTiming}
      />

      <TransitionSeries.Sequence
        name="Cut 6 · Hindsight Under the Hood"
        durationInFrames={CUT_LAYOUT.cut6.durationInFrames}
      >
        <Cut6HindsightUnderHood />
      </TransitionSeries.Sequence>

      <TransitionSeries.Transition
        presentation={fade()}
        timing={cutTiming}
      />

      <TransitionSeries.Sequence
        name="Cut 7 · Runway Rescue"
        durationInFrames={CUT_LAYOUT.cut7.durationInFrames}
      >
        <Cut7RunwayRescue />
      </TransitionSeries.Sequence>

      <TransitionSeries.Transition
        presentation={slide({direction: "from-right"})}
        timing={cutTiming}
      />

      <TransitionSeries.Sequence
        name="Cut 8 · Hackathon Fit"
        durationInFrames={CUT_LAYOUT.cut8.durationInFrames}
      >
        <Cut8HackathonFit />
      </TransitionSeries.Sequence>

      <TransitionSeries.Transition
        presentation={fade()}
        timing={cutTiming}
      />

      <TransitionSeries.Sequence
        name="Cut 9 · Closing Title Card"
        durationInFrames={CUT_LAYOUT.cut9.durationInFrames}
      >
        <Cut9ClosingCard />
      </TransitionSeries.Sequence>
    </TransitionSeries>
  );
};
