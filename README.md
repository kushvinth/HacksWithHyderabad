# HacksWithHyderabad

Hackathon workspace containing the pitch video assets (`burnwise-video/`, `my-video/`) and the master coding-agent research & build brief for **CFO-Memory**.

## What's Inside
- [`CFO_AGENT_PROMPT.md`](./CFO_AGENT_PROMPT.md) — Complete, copy-paste-ready master prompt for a coding agent to build **CFO-Memory** (13-week cash-flow & working-capital copilot for small businesses / Indian MSMEs powered by LangGraph, FastAPI, PostgreSQL, Polars, Docling, and Hindsight).
- [`scripts/clone_references.sh`](./scripts/clone_references.sh) — Shallow-clones all curated P0, P1, study-pattern, and dev-tool repositories into `./references/` (gitignored).
- [`burnwise-video/`](./burnwise-video) — Remotion pitch videos (`Pitch` & `TeamPitch`) with `Bot` mascot and ElevenLabs narration.
- [`my-video/`](./my-video) — Earlier Remotion multi-cut prototype & asset experiments.

## Quick Start for the Coding Agent
1. Clone reference repos locally (gitignored):
   ```bash
   chmod +x scripts/clone_references.sh
   ./scripts/clone_references.sh
   ```
2. Open [`CFO_AGENT_PROMPT.md`](./CFO_AGENT_PROMPT.md) and pass the prompt body to your coding agent.
