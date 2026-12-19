# CFO-Memory | Backend architecture brief for Gemini

Act as the lead backend architect. Read the full attached Notion export, including tables and examples. It is the source of truth for the product. Design the backend for **every feature in the first demo**. Use the feature IDs or headings to track coverage. Avoid repeating the product brief. Flag missing or contradictory requirements and state any assumptions.

Produce one self-contained Markdown architecture and implementation plan that Claude can use alongside the export. Stop at design. No application code, scaffolding, migrations, API endpoints, request or response schemas, or OpenAPI. Another agent is building the frontend in parallel. Leave the final interface contract for a joint review.

## Hackathon context

The theme is AI Agents That Learn Using Hindsight. The organizers require Hindsight for persistent memory and require participants to download and use Band AI Desktop. Treat Band as a participation requirement unless a product integration is separately justified. Any LLM is allowed.

Judging weights are innovation 30%, Hindsight memory 25%, technical implementation 20%, user experience 15% and real-world impact 10%. The judges should see within 60 seconds how experience changes a real business decision across sessions. The team needs a documented GitHub repository, demo video, live demo and explanation of Hindsight usage. Each member also has article, social post and video requirements under the content guide. Use these to inform the evidence and demo plan. Do not produce the submission materials.

[Hackathon brief](https://docs.google.com/document/d/1A4ezag02em823ZzYF34DiUVHUNLWI5ztm70QvWidWoQ/edit?tab=t.0)

## Design priority — show learning through action

Our team constraint is to avoid a conventional RAG chatbot. Do not add a separate vector database, document chunking pipeline or chat replay as the memory solution. Hindsight's native retrieval is expected. Explain what the system actively records, checks, revises and does over time that simply retrieving a past document would leave undone. Avoid claiming that every possible RAG system is incapable of this.

Choose a scenario from the export and trace it from initial decision through observed outcome, review and the next decision in a fresh session. Include a later correction or conflicting outcome. Identify the trigger, responsible component, evidence, state transition and resulting action at each step. Show where the agent initiates follow-up without a new user prompt, asks for missing information, invokes a tool or seeks approval. Distinguish learning from experience from retraining model weights.

## Required design decisions

1. **Stack and deployment.** Research current [official Hindsight documentation](https://hindsight.ai/oss/developer/api/quickstart). Compare up to three plausible stacks for SDK coverage, background work, numerical correctness, reliability and hackathon setup. Choose one and justify it. Select cloud or self-hosted Hindsight. Cite the relevant documentation, versions or dates checked, and flag anything Claude must verify. Prefer the simplest architecture that meets the requirements.

2. **Architecture and coverage.** Draw a Mermaid component diagram showing module boundaries, dependencies, external services, trust boundaries and synchronous versus background work. Map every feature to a module, data source, trigger, output, Hindsight role if applicable, demo dependency and observable acceptance test. Sequence implementation without silently dropping features. Identify which external integrations need credentials and how to demonstrate them transparently with fixtures if unavailable. Keep Hindsight live in the judged workflow.

3. **Persistence and correctness.** Make Hindsight the durable store for business experiences, reasoning, assumptions, outcomes and evolving observations. Decide where authoritative financial records, permissions and pending jobs belong. Justify every additional store. Specify logical entities, stable identifiers, relationships, invariants, timestamps, lifecycle states and restart behavior. Preserve original expectations separately from verified outcomes. Keep arithmetic and numerical validation deterministic. Define formulas, input provenance, rounding, missing-data behavior and test cases. Flag rules that need jurisdiction-specific validation.

4. **Hindsight integration in depth.** Give a table for retain, recall, reflect and background consolidation. For each, explain the trigger, input example, scope, expected result, downstream decision and failure path. Distinguish native Hindsight behavior from work the application must implement. Verify how memory banks, tags, document updates, evidence references, observations and optional mental models work in the chosen version. Show sample memory entries linked to the original records. Explain how corrections propagate, how a repeated summary avoids becoming independent evidence, and how proposed or simulated events stay separate from actual outcomes.

5. **Reliability, privacy and agent permissions.** Cover duplicate and late events, retries, interrupted writes across stores, consolidation delays, stale or unavailable memory, reconciliation and safe degradation. Explain what the user sees in each case. Define business isolation, role permissions for raw and derived memories, data minimization, deletion, secrets and redacted logs. Treat incoming documents and messages as untrusted data. Specify which actions need human approval. Include cost, latency and observability tradeoffs.

6. **Frontend coordination.** List the business actions, information needed from users, results, evidence, progress, empty states, errors and recovery behavior that the frontend agent should anticipate. Identify decisions to make together later. Keep these transport-independent.

## Prove the design and hand it off

Use the same current inputs, model and calculation tools for a controlled comparison with and without prior Hindsight experience. Add a simple retrieval-only comparison using the same historical evidence. Explain what each can legitimately do. Demonstrate a meaningful difference in tool choice, follow-up, risk evaluation or recommendation, with evidence references. Include a new session after restart and a test that unrelated businesses cannot access each other's memories. Never hardcode the desired outcome or invent execution results.

Provide sequence diagrams for the main learning cycle and a failure or correction path. Include a 60-second centerpiece demo, a walkthrough covering the remaining features, and a checklist of observable evidence for judges. End with ordered work packages for Claude, dependencies, acceptance tests, definitions of done, assumptions and remaining decisions. Make the plan actionable without requiring Claude to redesign the system. Ask questions only for genuine blockers.
