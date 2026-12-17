import {linearTiming, TransitionSeries} from "@remotion/transitions";
import {fade} from "@remotion/transitions/fade";
import React from "react";
import {Beat1SurvivalCliff} from "./scenes/Beat1SurvivalCliff";
import {Beat2StatelessFlaw} from "./scenes/Beat2StatelessFlaw";
import {Beat3HindsightMemory} from "./scenes/Beat3HindsightMemory";
import {Beat4HackathonClose} from "./scenes/Beat4HackathonClose";
import {BEAT_LAYOUT, TRANSITION_FRAMES} from "./theme";

export const PitchVideo: React.FC = () => {
  const transitionTiming = linearTiming({durationInFrames: TRANSITION_FRAMES});

  return (
    <TransitionSeries>
      <TransitionSeries.Sequence
        name="Beat 1 · Why Startups Die"
        durationInFrames={BEAT_LAYOUT.beat1.durationInFrames}
      >
        <Beat1SurvivalCliff />
      </TransitionSeries.Sequence>

      <TransitionSeries.Transition
        presentation={fade()}
        timing={transitionTiming}
      />

      <TransitionSeries.Sequence
        name="Beat 2 · The Stateless Flaw"
        durationInFrames={BEAT_LAYOUT.beat2.durationInFrames}
      >
        <Beat2StatelessFlaw />
      </TransitionSeries.Sequence>

      <TransitionSeries.Transition
        presentation={fade()}
        timing={transitionTiming}
      />

      <TransitionSeries.Sequence
        name="Beat 3 · Hindsight Financial Memory"
        durationInFrames={BEAT_LAYOUT.beat3.durationInFrames}
      >
        <Beat3HindsightMemory />
      </TransitionSeries.Sequence>

      <TransitionSeries.Transition
        presentation={fade()}
        timing={transitionTiming}
      />

      <TransitionSeries.Sequence
        name="Beat 4 · Hackathon Alignment Close"
        durationInFrames={BEAT_LAYOUT.beat4.durationInFrames}
      >
        <Beat4HackathonClose />
      </TransitionSeries.Sequence>
    </TransitionSeries>
  );
};
