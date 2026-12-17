import {Audio} from "@remotion/media";
import React from "react";
import {Sequence, Series, staticFile} from "remotion";
import {
  Ask,
  Balance,
  Chatbot,
  Close,
  Day30,
  Facts,
  Fix,
  Half,
  Judges,
  Killers,
  Logo,
  Memory,
  Runway,
  Warning,
} from "./Scenes";
import {MUSIC_ENABLED, VO_ENABLED} from "./theme";

type SceneDef = {id: string; frames: number; C: React.FC};

const SCENES: SceneDef[] = [
  {id: "balance", frames: 90, C: Balance},
  {id: "half", frames: 120, C: Half},
  {id: "killers", frames: 120, C: Killers},
  {id: "chatbot", frames: 150, C: Chatbot},
  {id: "logo", frames: 75, C: Logo},
  {id: "facts", frames: 165, C: Facts},
  {id: "memory", frames: 165, C: Memory},
  {id: "ask", frames: 90, C: Ask},
  {id: "runway", frames: 150, C: Runway},
  {id: "warning", frames: 105, C: Warning},
  {id: "fix", frames: 120, C: Fix},
  {id: "day30", frames: 135, C: Day30},
  {id: "close", frames: 195, C: Close},
];
const TEAM: SceneDef[] = [...SCENES, {id: "judges", frames: 150, C: Judges}];

// Each VO line matches its cut group with generous reading hold
const VO = [
  {id: "a", from: 0},
  {id: "b", from: 210},
  {id: "c", from: 480},
  {id: "d", from: 885},
  {id: "e", from: 1350},
  {id: "f", from: 1490},
];

const total = (s: SceneDef[]) => s.reduce((a, b) => a + b.frames, 0);
export const PITCH_FRAMES = total(SCENES); // 1680 = 56s
export const TEAM_FRAMES = total(TEAM); // 1830 = 61s

const Cut: React.FC<{scenes: SceneDef[]}> = ({scenes}) => (
  <>
    <Series>
      {scenes.map((s) => (
        <Series.Sequence key={s.id} durationInFrames={s.frames}>
          <s.C />
        </Series.Sequence>
      ))}
    </Series>
    {VO_ENABLED &&
      VO.map((v) => (
        <Sequence key={v.id} from={v.from}>
          <Audio src={staticFile(`vo/${v.id}.mp3`)} />
        </Sequence>
      ))}
    {MUSIC_ENABLED && <Audio src={staticFile("music.mp3")} volume={0.12} />}
  </>
);

export const Pitch: React.FC = () => <Cut scenes={SCENES} />;
export const TeamPitch: React.FC = () => <Cut scenes={TEAM} />;
