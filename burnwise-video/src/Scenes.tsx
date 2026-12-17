import React from "react";
import {
  AbsoluteFill,
  Easing,
  Sequence,
  interpolate,
  interpolateColors,
  useCurrentFrame,
} from "remotion";
import {evolvePath} from "@remotion/paths";
import {Bot} from "./Bot";
import {C, MONO, PRODUCT, clamp} from "./theme";
import {
  AppFrame,
  Card,
  Counter,
  Pop,
  Stage,
  Tag,
  Typewriter,
  usd,
} from "./ui";

const ease = {...clamp, easing: Easing.inOut(Easing.cubic)};
const months = (n: number) => n.toFixed(1);

const Big: React.FC<{
  children: React.ReactNode;
  size?: number;
  color?: string;
}> = ({children, size = 96, color = C.text}) => (
  <div
    style={{
      fontSize: size,
      fontWeight: 800,
      letterSpacing: -3,
      lineHeight: 1.05,
      color,
    }}
  >
    {children}
  </div>
);
const Center: React.FC<{
  children: React.ReactNode;
  row?: boolean;
  gap?: number;
}> = ({children, row, gap = 60}) => (
  <AbsoluteFill
    style={{
      flexDirection: row ? "row" : "column",
      alignItems: "center",
      justifyContent: "center",
      gap,
    }}
  >
    {children}
  </AbsoluteFill>
);
const Corner: React.FC<{children: React.ReactNode}> = ({children}) => (
  <div style={{position: "absolute", right: 56, bottom: 32}}>{children}</div>
);

/* 1 · 90f (3.0s) */
export const Balance: React.FC = () => (
  <Stage>
    <Center row gap={90}>
      <Bot face="surprised" anim="pop" size={320} />
      <div>
        <Tag>Bank balance</Tag>
        <div style={{fontSize: 176, fontWeight: 800, letterSpacing: -5}}>
          <Counter from={0} to={412380} start={4} duration={38} format={usd} />
        </div>
      </div>
    </Center>
  </Stage>
);

/* 2 · 120f (4.0s) */
export const Half: React.FC = () => (
  <Stage>
    <Center gap={14}>
      <Pop>
        <div
          style={{
            fontFamily: MONO,
            fontSize: 300,
            fontWeight: 700,
            color: C.red,
            lineHeight: 1,
          }}
        >
          1 in 2
        </div>
      </Pop>
      <Pop delay={14}>
        <div style={{fontSize: 56, color: C.muted}}>
          U.S. businesses gone by year 5
        </div>
      </Pop>
      <div
        style={{
          fontSize: 22,
          color: C.muted,
          marginTop: 32,
          fontFamily: MONO,
        }}
      >
        Source: BLS Business Employment Dynamics
      </div>
    </Center>
    <Corner>
      <Bot face="scared" anim="shake" animStart={20} size={210} />
    </Corner>
  </Stage>
);

/* 4 · 120f (4.0s) */
export const Killers: React.FC = () => (
  <Stage>
    <Center gap={54}>
      <Pop>
        <Big size={116}>Not bad products.</Big>
      </Pop>
      <div style={{display: "flex", gap: 28}}>
        {["Early hires", "Idle GPUs", "Ads before retention"].map((k, i) => (
          <Pop key={k} delay={22 + i * 14}>
            <div
              style={{
                fontFamily: MONO,
                fontSize: 42,
                color: C.red,
                border: `2px solid ${C.red}`,
                borderRadius: 999,
                padding: "16px 34px",
              }}
            >
              {k}
            </div>
          </Pop>
        ))}
      </div>
    </Center>
    <Corner>
      <Bot face="sad" size={190} />
    </Corner>
  </Stage>
);

/* 5 · 150f (5.0s) */
export const Chatbot: React.FC = () => (
  <Stage>
    <Center row gap={70}>
      <Pop>
        <Card
          style={{
            width: 1200,
            display: "flex",
            flexDirection: "column",
            gap: 26,
            padding: 36,
          }}
        >
          <Tag>Generic chatbot</Tag>
          <div
            style={{
              alignSelf: "flex-end",
              background: "#1F1F1F",
              borderRadius: 18,
              padding: "18px 26px",
              fontSize: 36,
            }}
          >
            How do we extend runway?
          </div>
          <div style={{fontSize: 42, color: C.muted}}>
            <Typewriter
              start={12}
              cps={44}
              text="Consider reducing unnecessary expenses."
            />
          </div>
          <Pop delay={78}>
            <div style={{fontFamily: MONO, fontSize: 34, color: C.red}}>
              ✗ forgets everything you told it
            </div>
          </Pop>
        </Card>
      </Pop>
      <Bot face="unimpressed" anim="squash" animStart={78} size={240} />
    </Center>
  </Stage>
);

/* 6 · 75f (2.5s) */
export const Logo: React.FC = () => (
  <Stage>
    <Center row gap={60}>
      <Bot face="excited" anim="jump" size={280} />
      <Pop>
        <Big size={200}>{PRODUCT}</Big>
      </Pop>
    </Center>
  </Stage>
);

/* 7 · 165f (5.5s) */
const FlagRow: React.FC<{
  name: string;
  amt: string;
  note: string;
  at: number;
  color: string;
}> = ({name, amt, note, at, color}) => {
  const frame = useCurrentFrame();
  const f = interpolate(frame, [at, at + 12], [0, 1], clamp);
  const alpha = Math.round(f * 30)
    .toString(16)
    .padStart(2, "0");
  return (
    <Pop delay={Math.max(0, at - 12)} y={12}>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "1.4fr 0.6fr 1.6fr",
          alignItems: "center",
          height: 94,
          padding: "0 28px",
          borderRadius: 16,
          fontSize: 34,
          marginBottom: 14,
          background: `${color}${alpha}`,
          border: `1px solid ${C.border}`,
        }}
      >
        <div style={{fontWeight: 600}}>{name}</div>
        <div style={{fontFamily: MONO}}>{amt}</div>
        <div
          style={{
            fontFamily: MONO,
            fontSize: 30,
            color: interpolateColors(f, [0, 1], [C.muted, color]),
          }}
        >
          {f > 0.05 ? `⚑ ${note}` : "scanning…"}
        </div>
      </div>
    </Pop>
  );
};

export const Facts: React.FC = () => (
  <Stage>
    <AppFrame
      active="Ledger"
      layer="Memory · Facts"
      title="It catches the creep."
    >
      <FlagRow
        name="AWS g5.xlarge"
        amt="$1,612"
        note="idle 23 days"
        at={18}
        color={C.red}
      />
      <FlagRow
        name="Vercel Pro"
        amt="$512"
        note="+41% vs 90 days"
        at={38}
        color={C.red}
      />
      <FlagRow
        name="Figma"
        amt="$240"
        note="5 seats unused"
        at={58}
        color={C.amber}
      />
      <Pop delay={72} style={{marginTop: 28}}>
        <div style={{fontSize: 88, fontWeight: 800, color: C.red}}>
          <Counter from={0} to={1899} start={74} duration={44} format={usd} />
          <span style={{fontSize: 40, color: C.muted}}> /mo leaking</span>
        </div>
      </Pop>
    </AppFrame>
    <Corner>
      <Bot face="suspicious" anim="squash" animStart={20} size={190} />
    </Corner>
  </Stage>
);

/* 8 · 165f (5.5s) */
export const Memory: React.FC = () => {
  const chain = [
    ["Jan", "Ads +40%"],
    ["Feb", "CAC 2.1×"],
    ["Mar", "−6 wks runway"],
  ];
  return (
    <Stage>
      <AppFrame
        active="Memory"
        layer="Memory · Experiences"
        title="It remembers what your bets did."
      >
        <div style={{display: "flex", alignItems: "center", gap: 26}}>
          {chain.map(([m, e], i) => (
            <React.Fragment key={m}>
              {i > 0 && (
                <Pop delay={8 + i * 22}>
                  <div style={{fontSize: 60, color: C.red}}>→</div>
                </Pop>
              )}
              <Pop delay={8 + i * 22}>
                <Card glow={C.red} style={{width: 380, padding: 32}}>
                  <div
                    style={{
                      fontFamily: MONO,
                      fontSize: 26,
                      color: C.muted,
                    }}
                  >
                    {m}
                  </div>
                  <div
                    style={{
                      fontFamily: MONO,
                      fontSize: 44,
                      fontWeight: 700,
                      color: C.red,
                      marginTop: 6,
                    }}
                  >
                    {e}
                  </div>
                </Card>
              </Pop>
            </React.Fragment>
          ))}
        </div>
        <Pop delay={76} style={{marginTop: 42}}>
          <Card glow={C.amber} style={{width: 1280, fontSize: 36, padding: 34}}>
            <Tag color={C.amber}>Recalled · Feb 12</Tag>
            <div>Ads were scaled before onboarding was fixed.</div>
          </Card>
        </Pop>
      </AppFrame>
      <Corner>
        <Bot face="proud" anim="nod" animStart={76} size={190} />
      </Corner>
    </Stage>
  );
};

/* 9 · 90f (3.0s) */
export const Ask: React.FC = () => (
  <Stage>
    <Center row gap={60}>
      <div
        style={{
          border: `2px solid ${C.border}`,
          borderRadius: 24,
          padding: "32px 44px",
          fontSize: 64,
          width: 1300,
        }}
      >
        <Typewriter
          start={6}
          cps={34}
          text="Can we afford 2 senior engineers?"
        />
      </div>
      <Bot face="neutral" anim="tilt" look={{x: -1, y: 0}} size={220} />
    </Center>
  </Stage>
);

/* 10 · 150f (5.0s) */
const RX = (m: number) => 50 + m * 62;
const RY = (k: number) => 20 + (1 - k / 412) * 400;
const runwayPath = (z: number) => {
  const pts: string[] = [];
  for (let m = 0; m < z; m += 0.5) {
    const k = 412 * (1 - m / z) + 8 * Math.sin(m * 1.7) * (1 - m / z);
    pts.push(
      `${pts.length ? "L" : "M"}${RX(m).toFixed(1)} ${RY(k).toFixed(1)}`,
    );
  }
  pts.push(`L${RX(z).toFixed(1)} ${RY(0).toFixed(1)}`);
  return pts.join(" ");
};
const P14 = runwayPath(14);
const P85 = runwayPath(8.5);

export const Runway: React.FC = () => {
  const frame = useCurrentFrame();
  const red = evolvePath(interpolate(frame, [14, 92], [0, 1], ease), P85);
  return (
    <Stage>
      <AppFrame
        active="Simulate"
        layer="Memory · Reflection"
        title="It runs it on your real history."
      >
        <div style={{display: "flex", gap: 48, alignItems: "center"}}>
          <svg width={980} height={460} viewBox="0 0 980 460">
            <line
              x1={RX(0)}
              x2={RX(14.5)}
              y1={RY(0)}
              y2={RY(0)}
              stroke={C.red}
              strokeDasharray="6 8"
              opacity={0.6}
            />
            <path d={P14} fill="none" stroke={C.text} strokeWidth={4} opacity={0.4} />
            <path
              d={P85}
              fill="none"
              stroke={C.red}
              strokeWidth={6}
              strokeDasharray={red.strokeDasharray}
              strokeDashoffset={red.strokeDashoffset}
            />
          </svg>
          <div>
            <div style={{fontSize: 28, color: C.muted}}>Runway</div>
            <div
              style={{
                fontSize: 164,
                fontWeight: 800,
                fontFamily: MONO,
                color: interpolateColors(frame, [14, 72], [C.text, C.red]),
              }}
            >
              <Counter
                from={14}
                to={8.5}
                start={14}
                duration={72}
                format={months}
              />
              <span style={{fontSize: 48}}> mo</span>
            </div>
          </div>
        </div>
      </AppFrame>
      <Corner>
        <Bot face="scared" anim="shake" animStart={80} size={190} />
      </Corner>
    </Stage>
  );
};

/* 11 · 105f (3.5s) */
export const Warning: React.FC = () => (
  <Stage>
    <Center row gap={70}>
      <Bot face="angry" anim="shake" animStart={6} size={270} />
      <div>
        <Pop>
          <Big size={116} color={C.red}>
            ⚠ Same mistake as Q1.
          </Big>
        </Pop>
        <Pop delay={18}>
          <div style={{fontSize: 48, color: C.muted, marginTop: 20}}>
            Your last 2 hires took 11 weeks to ramp, not 4.
          </div>
        </Pop>
      </div>
    </Center>
  </Stage>
);

/* 12 · 120f (4.0s) */
export const Fix: React.FC = () => (
  <Stage>
    <Center row gap={70}>
      <Bot face="happy" anim="jump" animStart={42} color="green" size={270} />
      <div>
        <Pop>
          <Big size={80}>Hire 1 now. 1 at $40k MRR.</Big>
        </Pop>
        <div style={{fontSize: 210, fontWeight: 800, color: C.green}}>
          <Counter
            from={8.5}
            to={11.2}
            start={14}
            duration={44}
            format={months}
          />
          <span style={{fontSize: 64}}> mo</span>
        </div>
      </div>
    </Center>
  </Stage>
);

/* 13 · 135f (4.5s) */
export const Day30: React.FC = () => (
  <Stage>
    <Center row gap={44}>
      <Pop style={{opacity: 0.6}}>
        <Card style={{width: 740, height: 430, padding: 38}}>
          <Tag>Day 1</Tag>
          <div style={{fontSize: 56, fontWeight: 700, marginTop: 12}}>
            Burn: $29.4k/mo.
          </div>
        </Card>
      </Pop>
      <Pop delay={24}>
        <Card glow={C.green} style={{width: 860, height: 430, padding: 38}}>
          <Tag color={C.green}>Day 30</Tag>
          <div
            style={{
              fontSize: 56,
              fontWeight: 700,
              lineHeight: 1.2,
              marginTop: 12,
            }}
          >
            84% of new burn is one idle GPU. Kill it.
          </div>
        </Card>
      </Pop>
    </Center>
    <Corner>
      <Bot face="proud" anim="wink" animStart={65} size={190} />
    </Corner>
  </Stage>
);

/* 14 · 195f (6.5s) */
export const Close: React.FC = () => (
  <Stage>
    <Sequence durationInFrames={95}>
      <Center row gap={80}>
        <Bot face="happy" anim="pop" talking size={280} />
        <div>
          <Pop>
            <Big size={108}>For founders with no CFO.</Big>
          </Pop>
          <Pop delay={20}>
            <div
              style={{
                display: "inline-block",
                marginTop: 34,
                fontFamily: MONO,
                fontSize: 56,
                fontWeight: 700,
                color: C.green,
                border: `2px solid ${C.green}`,
                borderRadius: 999,
                padding: "12px 38px",
              }}
            >
              $49/mo
            </div>
          </Pop>
        </div>
      </Center>
    </Sequence>
    <Sequence from={95}>
      <Center gap={18}>
        <Bot face="excited" anim="spin" size={190} />
        <Pop delay={6}>
          <Big size={180}>{PRODUCT}</Big>
        </Pop>
        <Pop delay={16}>
          <div style={{fontSize: 52, color: C.muted}}>
            You make the call. It remembers.
          </div>
        </Pop>
        <Pop delay={28}>
          <div
            style={{
              fontFamily: MONO,
              fontSize: 24,
              color: C.muted,
              marginTop: 22,
            }}
          >
            Built on Hindsight by Vectorize
          </div>
        </Pop>
      </Center>
    </Sequence>
  </Stage>
);

/* Team cut only · 150f (5.0s) */
export const Judges: React.FC = () => (
  <Stage>
    <Center gap={18}>
      {[
        ["Innovation", "30%"],
        ["Hindsight memory", "25%"],
        ["Technical", "20%"],
        ["UX", "15%"],
        ["Impact", "10%"],
      ].map(([k, w], i) => (
        <Pop key={k} delay={i * 10} y={12}>
          <div
            style={{
              display: "flex",
              gap: 32,
              fontSize: 60,
              fontWeight: 700,
              width: 1020,
            }}
          >
            <span style={{color: C.green}}>✓</span>
            <span style={{flex: 1}}>{k}</span>
            <span style={{fontFamily: MONO, color: C.muted}}>{w}</span>
          </div>
        </Pop>
      ))}
    </Center>
    <Corner>
      <Bot face="excited" anim="orbit" size={190} />
    </Corner>
  </Stage>
);
