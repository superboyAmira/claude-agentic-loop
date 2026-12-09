---
name: agentic-loop-plan-exec
description: >-
  Execute a docs/plans/*.md plan task-by-task using isolated Agent subagents,
  with a deterministic verify gate after every task and before reviews, then
  run multi-phase review via agentic-loop-review. Use when the user says
  agentic-loop-plan-exec, plan-exec, execute plan, run plan, or implement the
  plan autonomously.
---

# Plan Exec (Steps 4–4.5)

Execute a plan file sequentially, one isolated task subagent at a time. You are the **orchestrator** — subagents write/fix code; you manage state and run `verify-gate.py`.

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
4. **Sequential task loop** (until no `- [ ]` remain in any Task section):
   - `python3 $L/loop-state.py bump task_loop_iterations --scope 4` (`exit 3` -> escalate).
   - Locate first Task section with `- [ ]` via `Grep` and `Read` **only that task's section** (`offset`/`limit`) — never re-read completed `[x]` tasks.
   - Announce task title + unchecked items, then spawn one fresh **`agentic-loop-implementer`** passing only: `PLAN_FILE_PATH` + active task section, `Constraints`, `.llm/manifest.json` entries matching `Files:`, rule file paths (`CLAUDE.md`, `AGENTS.md`, `.claude/rules/`), verify commands, `PROGRESS_FILE`, and `RETRY_NOTES` (retries only). Never paste chat history, other tasks' diffs, or logs.
   - Run `python3 $L/verify-gate.py run --label 4` (read compact JSON stdout only — never open `.llm/verify/*.log` in parent).
   - Done = task checkboxes are `[x]` **and** gate is green. Otherwise:
     - Exception: task specifies `(fails until Task M)` and only those new tests fail -> `loop-state.py open add --step 4 --severity MINOR "red by design until Task M"`, continue, and close when Task M passes.
     - Otherwise `loop-state.py bump task_retries --scope task-N` (`exit 3` -> escalate) and spawn a fresh `agentic-loop-implementer` with `RETRY_NOTES` = unchecked items, failed step names/reasons from stdout, `.llm/verify/last.json` path (subagent opens it directly), and `git diff --stat`.
   - Log 1 line to chat + `progress.md`: `Task N completed (gate green)`.
5. **Step 4.5 — Blocking verify gate:**
   - `loop-state.py step 4 done` -> emit **one** Stage report for Step 4 (do not emit Stage reports per task) -> `loop-state.py step 4.5 in_progress`.
   - Run `python3 $L/verify-gate.py check --label 4.5`; if non-zero, run `python3 $L/verify-gate.py run --label 4.5`.
   - Red -> repair loop (`bump verify_repairs --scope 4.5` -> `agentic-loop-fixer` with failed step names `G1…` + path `.llm/verify/last.json` -> re-run gate; `exit 3` -> escalate).
   - Green -> `loop-state.py step 4.5 done`, Stage report (recommend `/compact` or fresh-session `resume` if `context:` is elevated), then run `~/.claude/skills/agentic-loop-review/SKILL.md`.
6. **Completion (after reviews):** show `[decision]` / `[deviation]` lines from `progress.md` and ask whether to run `agentic-loop-docs-pr`. If user stops here: print `telemetry-report.py summary` and run `telemetry-report.py record-loop --status stopped`.
