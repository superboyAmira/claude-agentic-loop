---
name: agentic-loop-plan-make
description: >-
  Create a structured implementation plan in docs/plans/yyyymmdd-<task>.md,
  persist planning dialogue under docs/agentic/, then plan-review with the
  agentic-loop-plan-review subagent. Use when the user says
  agentic-loop-plan-make, plan-make, write a plan, or after brainstorm's
  "Write plan".
---

# Plan Make (Steps 2–3)

Author `docs/plans/yyyymmdd-<slug>.md` + session planning docs, then run the Step 3 plan-review gate. No production code is written here.

## Model & custom rules

- Parent (Step 2): **`planner`** role; Step 3 subagent: **`agentic-loop-plan-review`** (`plan-reviewer` role) — resolved in `~/.claude/skills/agentic-loop/references/model-routing.md`.
- Project override (if present): `.claude/planning-rules.md`.

## Process

1. **Context scan (< ~30s):** `Read` / `Glob` / `Grep` only (no research subagent), `<= ~5` files (manifest, `CLAUDE.md`, `AGENTS.md`, `README.md`, `brainstorm.md`) -> 3–5 bullet summary.
2. **Questions (one at a time, skip any settled in brainstorm):** goal, scope, constraints, testing approach (TDD vs code-first), short slug. Record in `docs/agentic/yyyymmdd-<slug>/planning.md`.
3. **Approaches:** 2–3 options with trade-offs if not already chosen in brainstorm.
4. **Write plan & session docs:**
   - Create `docs/plans/yyyymmdd-<slug>.md` using [references/plan-template.md](references/plan-template.md) (aim for 3–7 cohesive tasks with `Files:` blocks, separate test checkboxes, `## Constraints`, `## Verification` matching `.llm/verify.json`, acceptance + docs tasks).
   - Link `docs/agentic/yyyymmdd-<slug>/` in `## Overview`; flush `planning.md` and `needs-documenting.md` (`~/.claude/skills/agentic-loop/references/session-docs.md`).
   - Run `loop-state.py set --plan docs/plans/yyyymmdd-<slug>.md` and emit Step 2 Stage report.
5. **Step 3 — Plan review gate:**
   - **Auto review:** check `python3 ~/.claude/agentic-loop/bin/check-models.py --resolve --sync` (pass `model: <override>` to `Agent` only if `roles.plan-reviewer.pass_model_override` is non-null), then spawn `agentic-loop-plan-review` with **paths only** (`PLAN_FILE_PATH`, `SESSION_DIR`, `.llm/verify.json`). On `NEEDS REVISION`: `loop-state.py bump plan_review_rounds --scope 3` (`exit 3` -> escalate), update plan + docs, re-ask. Emit Step 3 Stage report.
   - **Revise with me:** interactive revision.
   - **Implement:** `loop-state.py gate plan-review pass` -> recommend `/compact` or fresh-session `/agentic-loop resume` if `context:` is elevated -> `agentic-loop-plan-exec`.
   - **Done:** stop.
