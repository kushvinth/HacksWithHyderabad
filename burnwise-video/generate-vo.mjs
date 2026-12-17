import fs from "node:fs/promises";

const KEY = process.env.ELEVENLABS_API_KEY;
const VOICE = process.env.ELEVENLABS_VOICE_ID;
if (!KEY || !VOICE) {
  console.error("Set ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID");
  process.exit(1);
}

const LINES = {
  a: `Your bank says you're fine. <break time="0.4s" /> Half of businesses are dead by year five.`,
  b: `Not from bad products. From spend nobody tracked. <break time="0.4s" /> And chatbots? They forget.`,
  c: `Burnwise remembers. <break time="0.35s" /> It catches the idle GPU. <break time="0.35s" /> It remembers January's ad mistake.`,
  d: `Two more hires? Runway drops to eight and a half months. <break time="0.35s" /> Same mistake as Q1. <break time="0.35s" /> Here's a path that keeps eleven.`,
  e: `Day one, it reads your numbers. <break time="0.35s" /> Day thirty, it knows your habits.`,
  f: `For founders with no CFO. <break time="0.35s" /> You make the call. Burnwise remembers.`,
};

await fs.mkdir("public/vo", {recursive: true});
for (const [id, text] of Object.entries(LINES)) {
  const res = await fetch(
    `https://api.elevenlabs.io/v1/text-to-speech/${VOICE}?output_format=mp3_44100_128`,
    {
      method: "POST",
      headers: {
        "xi-api-key": KEY,
        "Content-Type": "application/json",
        Accept: "audio/mpeg",
      },
      body: JSON.stringify({
        text,
        model_id: "eleven_multilingual_v2",
        voice_settings: {
          stability: 0.42,
          similarity_boost: 0.8,
          style: 0.18,
          use_speaker_boost: true,
          speed: 1.0,
        },
      }),
    },
  );
  if (!res.ok) throw new Error(`${id}: ${res.status} ${await res.text()}`);
  await fs.writeFile(
    `public/vo/${id}.mp3`,
    Buffer.from(await res.arrayBuffer()),
  );
  console.log("✓", id);
}
