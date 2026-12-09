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
L=~/.claude/agentic-loop
S="python3 $L/bin/loop-state.py"; T="python3 $L/hooks/telemetry-report.py"
```

## Process

1. **Context scan (< ~30s):** `Read` / `Glob` / `Grep` only (no research subagent), `<= ~5` files (manifest, `CLAUDE.md`, `AGENTS.md`, `README.md`, `brainstorm.md`) -> 3–5 bullet summary.
2. **Questions (one at a time, skip any settled in brainstorm):** goal, scope, constraints, testing approach (TDD vs code-first), short slug. Record in `docs/agentic/yyyymmdd-<slug>/planning.md`.
3. **Approaches:** 2–3 options with trade-offs if not already chosen in brainstorm.
4. **Write plan & session docs:**
   - Create `docs/plans/yyyymmdd-<slug>.md` using [references/plan-template.md](references/plan-template.md) (aim for 3–7 cohesive tasks with `Files:` blocks, separate test checkboxes, `## Constraints`, `## Verification` matching `.llm/verify.json`, acceptance + docs tasks). Add `Parallel group: <id>` only where 2–3 **contiguous** tasks have pairwise-disjoint `Files:`, no dependency between them, and no `(fails until Task M)` marker; omit the line otherwise (never write `none` or `-`).
   - Link `docs/agentic/yyyymmdd-<slug>/` in `## Overview`; flush `planning.md` and `needs-documenting.md` (`~/.claude/skills/agentic-loop/references/session-docs.md`).
   - Run `$S set --plan docs/plans/yyyymmdd-<slug>.md`, `$S step 2 done`, and emit Step 2 Stage report.
5. **Step 3 — Plan review gate:**
   - **Auto review:** run `$S step 3 in_progress` and `$T mark "Step 3 · Plan Review"`. If the active profile is dynamic, follow its `pass_model_override` rule (static profile: omit `model`), then spawn **two** `agentic-loop-plan-review` agents in **one** message (`run_in_background: false`), paths only (`PLAN_FILE_PATH`, `SESSION_DIR`, `.llm/verify.json`, plus `REJECTED` on subsequent rounds) with `LENS: completeness` and `LENS: scope`.
   - **Merge:** `NEEDS REVISION` (triggered only by `CRITICAL`/`MAJOR` findings) from either lens -> combined verdict `NEEDS REVISION`; merge findings, drop exact repeats, keep both lenses' items (most severe first, `<= 15` lines). After the plan is revised (or accepted), record per-lens yield for every lens that ran:
     `$T findings --step 3 --reviewer plan-review-completeness --iteration <i> --total N --accepted A --severe-accepted S` (and same for `plan-review-scope`; clean lens: `--total 0 --accepted 0 --severe-accepted 0`).
   - On `APPROVE`: run `$S gate plan-review pass`, `$S step 3 done`, emit Step 3 Stage report, then ask user: **Implement** / **Revise with me** / **Done**.
   - On `NEEDS REVISION`: `$S bump plan_review_rounds --scope 3` (`exit 3` -> escalate), update plan + docs, record any rejected/conflicting cross-lens findings in `REJECTED`, and re-run only the lens(es) that returned `NEEDS REVISION` (or both lenses if tasks, `Files:`, or `Parallel group:` changed structurally).
   - **Revise with me:** interactive revision (then re-offer Auto review / Implement / Done).
   - **Implement:** if Auto review did not run, record `$S gate plan-review skipped --note "user chose Implement directly"` and `$S step 3 skipped` (never record `pass` without review). Recommend `/compact` or fresh-session `/agentic-loop resume` if `context:` is elevated, then run `agentic-loop-plan-exec`.
   - **Done:** stop.
