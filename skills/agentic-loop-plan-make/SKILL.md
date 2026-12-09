---
name: agentic-loop-plan-make
description: >-
  Create a structured implementation plan in docs/plans/yyyymmdd-<task>.md,
  persist planning dialogue under docs/agentic/, then plan-review with two
  agentic-loop-plan-review subagents (completeness + scope lenses). Use when
  the user says agentic-loop-plan-make, plan-make, write a plan, or after
  brainstorm's "Write plan".
---

# Plan Make (Steps 2–3)

Author `docs/plans/yyyymmdd-<slug>.md` + session planning docs, then run the Step 3 plan-review gate. No production code is written here.

## Model & custom rules

- Parent (Step 2): **`planner`** role; Step 3 subagent: **`agentic-loop-plan-review`** (`plan-reviewer` role) — resolved in `~/.claude/skills/agentic-loop/references/model-routing.md`.
- Project override (if present): `.claude/planning-rules.md`.

```bash
T=~/.claude/agentic-loop/hooks/telemetry-report.py
```

## Process

1. **Context scan (< ~30s):** `Read` / `Glob` / `Grep` only (no research subagent), `<= ~5` files (manifest, `CLAUDE.md`, `AGENTS.md`, `README.md`, `brainstorm.md`) -> 3–5 bullet summary.
2. **Questions (one at a time, skip any settled in brainstorm):** goal, scope, constraints, testing approach (TDD vs code-first), short slug. Record in `docs/agentic/yyyymmdd-<slug>/planning.md`.
3. **Approaches:** 2–3 options with trade-offs if not already chosen in brainstorm.
4. **Write plan & session docs:**
   - Create `docs/plans/yyyymmdd-<slug>.md` using [references/plan-template.md](references/plan-template.md) (aim for 3–7 cohesive tasks with `Files:` blocks, separate test checkboxes, `## Constraints`, `## Verification` matching `.llm/verify.json`, acceptance + docs tasks). Add `Parallel group: <id>` only where 2–3 tasks have pairwise-disjoint `Files:` and no dependency between them; leave the line off otherwise.
   - Link `docs/agentic/yyyymmdd-<slug>/` in `## Overview`; flush `planning.md` and `needs-documenting.md` (`~/.claude/skills/agentic-loop/references/session-docs.md`).
   - Run `loop-state.py set --plan docs/plans/yyyymmdd-<slug>.md` and emit Step 2 Stage report.
5. **Step 3 — Plan review gate:**
   - **Auto review:** if the active profile is dynamic, follow its `pass_model_override` rule (static profile: omit `model`), then spawn **two** `agentic-loop-plan-review` agents in **one** message (`run_in_background: false`), paths only (`PLAN_FILE_PATH`, `SESSION_DIR`, `.llm/verify.json`) plus `LENS: completeness` and `LENS: scope`. The two lenses are independent read-only passes on the same plan, so they cost parallel wall time, not serial rounds.
   - **Merge:** `NEEDS REVISION` from either lens -> combined verdict `NEEDS REVISION`; merge findings, drop exact repeats, keep both lenses' items (most severe first, `<= 15` lines). After the plan is revised (or accepted), record per-lens yield: `$T findings --step 3 --reviewer plan-review-completeness --total N --accepted A` and the same for `plan-review-scope` (clean lens `--total 0`).
   - On `NEEDS REVISION`: `loop-state.py bump plan_review_rounds --scope 3` (`exit 3` -> escalate), update plan + docs, re-run both lenses. Emit Step 3 Stage report.
   - **Revise with me:** interactive revision.
   - **Implement:** `loop-state.py gate plan-review pass` -> recommend `/compact` or fresh-session `/agentic-loop resume` if `context:` is elevated -> `agentic-loop-plan-exec`.
   - **Done:** stop.
