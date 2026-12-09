---
name: agentic-loop-plan-exec
description: >-
  Execute a docs/plans/*.md plan one batch at a time using isolated Agent
  subagents (2-3 in parallel only inside a plan `Parallel group`), with a
  deterministic verify gate after every batch and before reviews, then
  run multi-phase review via agentic-loop-review. Use when the user says
  agentic-loop-plan-exec, plan-exec, execute plan, run plan, or implement the
  plan autonomously.
---

# Plan Exec (Steps 4–4.5)

Execute a plan file one **batch** at a time. A batch is a single task, or the 2–3 tasks that share a `Parallel group:` with pairwise-disjoint `Files:`; those fan out as implementers in one message behind a single gate. You are the **orchestrator** — subagents write/fix code; you manage state and run `verify-gate.py`.

## Subagents & config

- Task implementer: **`agentic-loop-implementer`** (`executor` role; fallback: `general-purpose`, `model: <executor>` + [references/task-prompt.md](references/task-prompt.md)).
- Gate repair: **`agentic-loop-fixer`** (`executor` role).
- Caps (`task_retries`, `task_loop_iterations`, `verify_repairs`) enforced via `loop-state.py bump` (`~/.claude/skills/agentic-loop/references/limits.md`).
- `commit_per_task`: `false` by default (ask once at start).

```bash
L=~/.claude/agentic-loop/bin
```

## Process

1. **Resolve plan & state:** if no path given, check `docs/plans/*.md` (excluding `completed/`). Read plan header + `## Constraints` + `## Verification`, and locate `### Task N:` / `### Iteration N:` headings via `Grep`. If `.llm/loop-state.json` is missing, run `python3 $L/loop-state.py init --session <plan stem> --entry from-plan`. Run `loop-state.py set --plan <path>` and `loop-state.py step 4 in_progress`. Ensure `.llm/verify.json` exists (`verify-gate.py init` + user confirmation if missing).
2. **Branch & git rules:** ask once whether to stay on current branch or create/switch to `<slug>` feature branch in-place (`loop-state.py set --branch <b>`), and whether `commit_per_task` is enabled. Never push.
3. **Tracking:** create todo items (one per Task + `Verify gate` + `Reviews` + `Docs & PR`) and create `docs/agentic/<session>/progress.md` header.
4. **Task loop** (until no `- [ ]` remain in any Task section) — one **batch** per iteration (number batches `1, 2, ...`):
   - `python3 $L/loop-state.py bump task_loop_iterations --scope 4` (`exit 3` -> escalate). One batch = one bump, whether it runs one task or a parallel group.
   - Locate the first Task section with `- [ ]` via `Grep` and `Read` **only the pending tasks' sections** (`offset`/`limit`) — never re-read completed `[x]` tasks.
   - **Form the batch:** if that task carries a non-empty `Parallel group: <id>` (ignore placeholders like `none`/`-`/`n/a`) and has no `(fails until Task M)` marker, take **contiguous** pending siblings with the same id (in plan order, max 3) whose `Files:` are pairwise-disjoint, have no stated dependency on each other, and carry no `(fails until Task M)`. Any overlap, non-contiguous gap, or no group -> the batch is that single task. Say which batch is running.
   - Spawn **one fresh `agentic-loop-implementer` per batch task in one message** (`run_in_background: false`), passing only: `PLAN_FILE_PATH` + that task's section (never a sibling's), `Constraints`, `.llm/manifest.json` entries matching its `Files:`, rule file paths (`CLAUDE.md`, `AGENTS.md`, `.claude/rules/`), verify commands, `PROGRESS_FILE`, and `RETRY_NOTES` (retries only). Never paste chat history, other tasks' diffs, or logs. A group batch also gets `PARALLEL: true`: members must not write `PLAN_FILE_PATH` or `PROGRESS_FILE` (two agents in one plan file race) and return their notes instead; after the batch gate is green, you mark their checkboxes `[x]` and append their notes.
   - **Batch gate & repair sub-loop** (stays inside this batch until green or escalated — **never** re-spawn already-`done` siblings):
     1. Run `python3 $L/verify-gate.py run --label 4` **once per batch** (read compact JSON stdout — `status`, `failed`, `results`, `steps[].failed_hints` — never open `.llm/verify/*.log` in parent). For a parallel group, also run `git status --porcelain` / `git diff --name-only` to verify edits stayed inside the group's `Files:` union (flag any stray edit).
     2. **Green & all batch members `done`:** Single-task batch: verify its `[x]` checkboxes with `Grep`. Group batch: mark `[x]` on all batch members' checkboxes and append their returned `LOGGED:` notes to `progress.md`. If `commit_per_task` is `true`, create one focused commit from the orchestrator (never from parallel implementers). Exit the batch sub-loop and log 1 line to chat + `progress.md` per task (`Task N completed (gate green)`; for a group also `Group <id> green (tasks N, M)`).
     3. **TDD red-by-design exception (single-task batch only):** task specifies `(fails until Task M)` and `failed_hints` confirm only those new tests failed -> `loop-state.py open add --step 4 --severity MINOR "red by design until Task M"` (remember `#N`), exit batch sub-loop, and close `#N` when Task M passes.
     4. **Failure attribution & retry:**
        - **Group contract broken** (a member reports needing a sibling's edits): remove `Parallel group:` from that task in the plan; finish/verify the remaining members first, then run that task alone in its own batch.
        - **Single culprit** (exactly one member returned `TASK: ... - partial`, or `failed_hints` match exactly one member's `Files:`): `loop-state.py bump task_retries --scope task-N` (`exit 3` -> record already-`done` batch members in `progress.md` and escalate) and re-spawn a fresh `agentic-loop-implementer` for `task-N` alone (keeping `PARALLEL: true` if part of an unfinished group so only the orchestrator writes the plan) with `RETRY_NOTES` = unchecked items, failed step names + `failed_hints`, `results` path (`.llm/verify/last.json`), and `git diff --stat`. Then loop back to sub-step 1 (`verify-gate.py run --label 4`).
        - **Unattributable or multi-member failure:** `loop-state.py bump verify_repairs --scope 4-batch-<B>` (`exit 3` -> record already-`done` batch members in `progress.md` and escalate) and spawn one `agentic-loop-fixer` with `ALLOWED_FILES` = the group's `Files:` union, failed step names `G1…` + `failed_hints`, and `.llm/verify/last.json`. Then loop back to sub-step 1 (`verify-gate.py run --label 4`).
5. **Step 4.5 — Blocking verify gate:**
   - `loop-state.py step 4 done` -> emit **one** Stage report for Step 4 (do not emit Stage reports per task) -> `loop-state.py step 4.5 in_progress`.
   - Run `python3 $L/verify-gate.py check --label 4.5`; if non-zero, run `python3 $L/verify-gate.py run --label 4.5`.
   - Red -> repair loop (`bump verify_repairs --scope 4.5` -> `agentic-loop-fixer` with failed step names `G1…` + path `.llm/verify/last.json` -> re-run gate; `exit 3` -> escalate).
   - Green -> `loop-state.py step 4.5 done`, Stage report (recommend `/compact` or fresh-session `resume` if `context:` is elevated), then run `~/.claude/skills/agentic-loop-review/SKILL.md`.
6. **Completion (after reviews):** show `[decision]` / `[deviation]` lines from `progress.md` and ask whether to run `agentic-loop-docs-pr` (do not move the plan to `completed/` until reviews finish and user agrees). If user stops here: print `telemetry-report.py summary` and run `telemetry-report.py record-loop --status stopped`.
