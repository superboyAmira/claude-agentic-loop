---
name: agentic-loop-review
description: >-
  Multi-phase post-implementation review behind a deterministic verify gate:
  5 parallel agents (Quality, Implementation, Testing, Documentation,
  Simplification) -> Fixer loop, then code smells, external review
  (independent brief), critical-only; the gate re-runs after every fixer and
  review yield is recorded per reviewer. Use when the user says
  agentic-loop-review, review, agentic review, code smells, external review,
  critical review, or when agentic-loop-plan-exec / agentic-loop reaches the
  review phases.
---

# Multi-Phase Review (Steps 5–8)

```bash
L=~/.claude/agentic-loop
G="python3 $L/bin/verify-gate.py"; S="python3 $L/bin/loop-state.py"; T="python3 $L/hooks/telemetry-report.py"
```

Before each phase (5, 6, 7, 8): `$S step N in_progress` + `$T mark "Step N · <Name>"`. After each phase: `$S step N done`, 1-line summary to `docs/agentic/<session>/progress.md` (if present), and Stage report (`~/.claude/skills/agentic-loop/references/stage-report.md`) including `gate` and `findings`.

## Setup

1. **State:** if `.llm/loop-state.json` is missing (standalone or `review-only`), run `$S init --session <yyyymmdd>-<branch> --entry review-only`.
2. Resolve default branch (`main` / `master` / `trunk`).
3. **Stat-only check in parent:** run `git diff --stat <default>` (or `git diff --stat HEAD` if on `<default>`) **and** `git status --short --untracked-files=normal` (so both branch commits, uncommitted edits, and new untracked files are covered). **Never** run full `git diff` in the parent session or paste diffs into prompts — reviewers run `git diff` and `git ls-files --others --exclude-standard` themselves.
4. **Gate precondition:** `$G check --label 4.5`; if non-zero, run `$G run --label 4.5` + repair loop (`~/.claude/skills/agentic-loop/references/verify-gate.md`). Reviews never start on red.

## Shared mechanics

- **Fan-out & impartiality:** spawn reviewers strictly from the **orchestrator** (never nested subagents). Never dismiss findings as "pre-existing" in the orchestrator — pass verbatim findings to the fixer and let the fixer decide.
- **Reviewer inputs (compact refs/paths only):** `DEFAULT_BRANCH` (reviewers run `git diff DEFAULT_BRANCH` — or `git diff HEAD` if on `DEFAULT_BRANCH` — plus `git ls-files --others --exclude-standard` for untracked files), `PLAN_FILE_PATH` (or `none`), `REJECTED` (one-line IDs/reasons from earlier iterations of this phase, or `none`), and `MODE: critical-only` in Step 8.
- **Reviewer output:** `<= 15` one-line findings (`<ID> <SEVERITY> <path>:<line> | <problem> | <fix>`) or `NO ISSUES FOUND`. Drop exact repeats of `REJECTED` before calling the fixer (count them as rejected).
- **Fixer + Gate + Yield:** spawn `agentic-loop-fixer` (fallback: [references/fixer.md](references/fixer.md)) with verbatim one-line findings, `REJECTED`, `PLAN_FILE_PATH`, `DEFAULT_BRANCH`, and show its `FIXES:` summary to the user. After fixes, run `$G run --label <step>` (red -> `$S bump verify_repairs --scope <step>`, `agentic-loop-fixer` with failed step names `G1…` + `failed_hints` + `.llm/verify/last.json` path, re-run; `exit 3` -> escalate). Then record yield for **every** reviewer that ran (clean ones `--total 0 --accepted 0 --severe-accepted 0`):
  `$T findings --step <step> --reviewer <name> --iteration <i> --total N --accepted A --rejected R --severe-accepted S`.
- **Plan-level rejections (`needs-plan-change`):** record `$S open add --step <step> --severity MAJOR "<summary>"`; ask user at step end (`+` tasks & re-enter Step 4 / defer / stop).

## Phase 1 (Step 5) — Agent Review (5 parallel -> Fixer loop)

Before each round: `$S bump review_iterations --scope 5` (`exit 3` -> stop cycling).

1. Launch **all 5** pinned reviewers in **one** message (`run_in_background: false`; fallback: [references/reviewers.md](references/reviewers.md)):
   - `agentic-loop-quality` (`Q`) · `agentic-loop-implementation` (`I`) · `agentic-loop-testing` (`T`) · `agentic-loop-documentation` (`D`) · `agentic-loop-simplification` (`S`)
2. All 5 `NO ISSUES FOUND` -> record `$T findings --step 5 --reviewer <name> --iteration <i> --total 0 --accepted 0 --severe-accepted 0` for all 5 reviewers -> phase done.
3. Else -> `agentic-loop-fixer` -> `$G run --label 5` -> `$T findings` for all 5 reviewers.
4. **Stop early** if the fixer accepted `0` findings (no progress) **or** the round had only `MINOR`/`NIT` findings (fixed once); otherwise next round.
5. Any unresolved `CRITICAL`/`MAJOR` left when stopping -> list to user and record via `$S open add --step 5`.

## Phase 2 (Step 6) — Code Smells (single pass)

Spawn **`agentic-loop-smells`** (`SM`; fallback: `general-purpose` + [references/reviewers.md](references/reviewers.md)). If findings -> fixer -> `$G run --label 6` -> `$T findings --step 6 --reviewer smells ...` (if clean: `--total 0 --accepted 0 --severe-accepted 0`).

## Phase 3 (Step 7) — External Review (adversarial loop)

Dynamic profiles only: follow the profile's `pass_model_override` rule (static: omit `model`). Before each round: `$S bump external_iterations --scope 7` (`exit 3` -> stop).

1. Spawn **`agentic-loop-external-review`** (`X`, severities `CRITICAL` / `MAJOR` / `MINOR`).
2. `NO ISSUES FOUND` -> record `$T findings --step 7 --reviewer external --iteration <i> --total 0 --accepted 0 --severe-accepted 0` -> done.
3. Else -> fixer -> `$G run --label 7` -> `$T findings --step 7 --reviewer external ...`.
4. **Stop early** if the round raised no `CRITICAL`/`MAJOR` (only `MINOR`, fixed once) **or** the fixer accepted `0` findings; if a `CRITICAL`/`MAJOR` was fixed and `external_iterations` allows, run a confirmation round.

## Phase 4 (Step 8) — Critical Only (single pass)

Spawn `agentic-loop-quality` (`CQ1…`) + `agentic-loop-implementation` (`CI1…`) in parallel with `MODE: critical-only` (report `CRITICAL`/`MAJOR` only, distinct ID prefixes `CQ` / `CI` so fixer responses stay attributable). If findings -> fixer -> `$G run --label 8`. Record `$T findings` for `critical-quality` and `critical-implementation` (clean: `--total 0 --accepted 0 --severe-accepted 0`). Step 8 ends with `$G check` green.
