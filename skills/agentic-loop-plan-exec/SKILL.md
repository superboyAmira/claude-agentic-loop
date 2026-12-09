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
4. **Task loop** (until no `- [ ]` remain in any Task section) — one **batch** per iteration:
   - `python3 $L/loop-state.py bump task_loop_iterations --scope 4` (`exit 3` -> escalate). One batch = one bump, whether it runs one task or a parallel group.
   - Locate the first Task section with `- [ ]` via `Grep` and `Read` **only the pending tasks' sections** (`offset`/`limit`) — never re-read completed `[x]` tasks.
   - **Form the batch:** if that task carries `Parallel group: <id>`, take its siblings with the same id (in plan order, max 3) whose `Files:` are pairwise-disjoint and which have no stated dependency on each other. Any overlap, or no group -> the batch is that single task. Say which batch is running.
   - Spawn **one fresh `agentic-loop-implementer` per batch task in one message** (`run_in_background: false`), passing only: `PLAN_FILE_PATH` + that task's section (never a sibling's), `Constraints`, `.llm/manifest.json` entries matching its `Files:`, rule file paths (`CLAUDE.md`, `AGENTS.md`, `.claude/rules/`), verify commands, `PROGRESS_FILE`, and `RETRY_NOTES` (retries only). Never paste chat history, other tasks' diffs, or logs. A group batch also gets `PARALLEL: true`: members must not write `PLAN_FILE_PATH` or `PROGRESS_FILE` (two agents in one plan file race) and return their notes instead; after the gate is green you mark their checked items `[x]` and append the notes.
   - Run `python3 $L/verify-gate.py run --label 4` **once per batch** (read compact JSON stdout only — never open `.llm/verify/*.log` in parent).
   - Done = the batch gate is green **and** every batch task reports done. Single-task batch: the implementer already marked its checkboxes `[x]`; verify with `Grep`. Group batch: mark `[x]` for members that returned `TASK: <title> - done` and append their notes. Then log the batch. Otherwise:
     - Exception: task specifies `(fails until Task M)` and only those new tests fail -> `loop-state.py open add --step 4 --severity MINOR "red by design until Task M"`, continue, and close when Task M passes.
     - Otherwise, first attribute the failure. A member that returned `TASK: ... - partial` owns it; otherwise match failing test/package names in the gate stdout against the members' `Files:` blocks. Exactly one match -> `loop-state.py bump task_retries --scope task-N` (`exit 3` -> escalate) and re-spawn a fresh `agentic-loop-implementer` for that task with `RETRY_NOTES` = its unchecked items, failed step names/reasons from stdout, `.llm/verify/last.json` path (subagent opens it directly), and `git diff --stat`. No match or ambiguous -> `loop-state.py bump verify_repairs --scope 4` (`exit 3` -> escalate) and one `agentic-loop-fixer` restricted to the group's `Files:` union.
     - A group contract gone (a member needs a sibling's code) is not fixed by retrying inside the group: mark that member's task ungrouped in the plan and re-run it alone.
   - Log 1 line to chat + `progress.md` per task: `Task N completed (gate green)`; for a group also `Group <id> green (tasks N, M)`. When reviews later ask "which task broke the gate", re-run the gate per task in the reported group before editing.
5. **Step 4.5 — Blocking verify gate:**
   - `loop-state.py step 4 done` -> emit **one** Stage report for Step 4 (do not emit Stage reports per task) -> `loop-state.py step 4.5 in_progress`.
   - Run `python3 $L/verify-gate.py check --label 4.5`; if non-zero, run `python3 $L/verify-gate.py run --label 4.5`.
   - Red -> repair loop (`bump verify_repairs --scope 4.5` -> `agentic-loop-fixer` with failed step names `G1…` + path `.llm/verify/last.json` -> re-run gate; `exit 3` -> escalate).
   - Green -> `loop-state.py step 4.5 done`, Stage report (recommend `/compact` or fresh-session `resume` if `context:` is elevated), then run `~/.claude/skills/agentic-loop-review/SKILL.md`.
6. **Completion (after reviews):** show `[decision]` / `[deviation]` lines from `progress.md` and ask whether to run `agentic-loop-docs-pr`. If user stops here: print `telemetry-report.py summary` and run `telemetry-report.py record-loop --status stopped`.
