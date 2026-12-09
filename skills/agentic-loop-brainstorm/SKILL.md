---
name: agentic-loop-brainstorm
description: >-
  Collaborative design dialogue before implementation — idea to approaches to
  design to plan. Writes the full dialogue into docs/agentic/... structured
  docs. Use when the user says agentic-loop-brainstorm, brainstorm, let's
  brainstorm, help me design, explore options for, think through, or wants
  thorough analysis before coding.
---

# Brainstorm (Step 1)

Collaborative design dialogue **before** implementation. No production code is written here.

## Model & context rules

- Parent runs on the **`planner`** role (`~/.claude/skills/agentic-loop/references/model-routing.md`); if on a smaller model, stop and ask the user to switch (`/model`).
- **No research subagent fan-out:** gather context directly in the parent session with `Read` / `Glob` / `Grep` / `Bash`. Do not spawn `Agent` / `Explore` subagents to map the repository.
- Project override (if present): `.claude/brainstorm-rules.md`.

## Process

1. **Understand:** read `.llm/manifest.json`, `CLAUDE.md`, `AGENTS.md`, `README.md`, and `git log --oneline -10`. Ask clarifying questions **one at a time** (prefer multiple choice) covering goal, constraints, success criteria, and integration points.
2. **Explore approaches:** propose **2–3** options with trade-offs (lead with a recommendation; YAGNI) unless obvious or already specified. Wait for user choice.
3. **Validate design:** present concise sections (~200–300 words: architecture, components, data flow, error handling, testing) and validate with the user.
4. **Persist session docs (mandatory before leaving):** per `~/.claude/skills/agentic-loop/references/session-docs.md`, write/update `docs/agentic/yyyymmdd-<slug>/{README,brainstorm,needs-documenting}.md` (capture every Q&A and put passing constraints in `## Constraints`). Chat-only brainstorm = incomplete.
5. **Next step gate:** emit Stage report (`~/.claude/skills/agentic-loop/references/stage-report.md`), then ask:
   - **Write plan** -> `agentic-loop-plan-make`
   - **Start now** -> tiny scope only (session docs still written)
   - **Done** -> stop
