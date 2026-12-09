# Session documentation (`docs/agentic/yyyymmdd-<slug>/`)

Brainstorm and planning outcomes must be persisted to structured files before leaving Steps 1–2 — chat-only dialogue is incomplete.

## Layout

- `docs/plans/yyyymmdd-<slug>.md` — executable plan (source of truth for `plan-exec`; tracked)
- `docs/agentic/yyyymmdd-<slug>/`:
  - `README.md` — session index
  - `brainstorm.md` — Goal, Context, Q&A table, Approaches (trade-offs), Selected design, `## Constraints`, Open questions, Rejected ideas
  - `planning.md` — Intent, Scope, `## Constraints`, Testing approach, Chosen approach, Plan path, Deviations
  - `needs-documenting.md` — living `- [ ]` checklist of durable docs/manifest/ADR updates needed (processed in Step 9)
  - `progress.md` — short 1-line task completions + `[decision] ... — reason: ...` / `[deviation] ... — reason: ...` (no raw logs)
  - `telemetry.md` — Stage reports + Loop cost summary

## Rules

- Flush user answers and passing constraints (`"no new deps"`, `"backwards-compatible"`) immediately so compaction cannot drop them.
- Link `docs/agentic/yyyymmdd-<slug>/` from the plan's `## Overview`. Match the project's documentation language.
- Session scratch (`docs/agentic/...`) may be gitignored and must **not** be added to `.llm/manifest.json`; durable operator/business docs (`docs/business/...`) must be git-trackable and indexed in `.llm/manifest.json` (see [step-minus-one.md](step-minus-one.md)).
