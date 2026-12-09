# Limits and termination (agentic-loop)

Every repeatable action has a hard cap enforced by `loop-state.py bump` exit codes, not model memory.

## Caps

Single source of truth parsed by `loop-state.py` (rows `` | `key` | number | ``):

| Key | Cap | Counts | `--scope` | On hit |
|-----|-----|--------|-----------|--------|
| `plan_review_rounds` | 2 | step 3 `NEEDS REVISION` -> revise -> re-review rounds (both lenses run in parallel inside one round) | `3` | escalate |
| `task_retries` | 1 | fresh-subagent retries of one plan task | `task-N` | escalate |
| `task_loop_iterations` | 20 | batches in step 4 (a parallel group of 2–3 tasks counts once) | `4` | escalate |
| `verify_repairs` | 2 | fixer runs spent turning a red gate green | gate label (`4-batch-N`, `4.5`, `5`…`9`) | escalate |
| `review_iterations` | 2 | step 5 reviewers -> fixer cycles | `5` | stop cycling, record leftovers, continue |
| `external_iterations` | 2 | step 7 review -> fixer cycles | `7` | stop cycling, record leftovers, continue |
| `replan_cycles` | 1 | returns from reviews to step 4 for new `+` tasks | `loop` | escalate |
| `context_warn_tokens` | 150000 | parent prompt size threshold (from Stage report `context:`) | - | recommend `/compact` or fresh session + `resume` |

Bump **before** each attempt (`exit 0`: proceed; `exit 3`: `LIMIT HIT` -> escalate immediately):

```bash
python3 ~/.claude/agentic-loop/bin/loop-state.py bump verify_repairs --scope 4.5
```

## Termination conditions

| Step | Done when | Also ends when |
|------|-----------|----------------|
| -1 | manifest + `.llm/verify.json` written, `.gitignore` updated | - |
| 0 | index summary written, loop state initialised, baseline gate recorded | red baseline -> user gate |
| 1 | user picks Write plan / Start now / Done, and `brainstorm.md` written | user stops |
| 2 | plan file + `planning.md` written | user stops |
| 3 | plan review `APPROVE`, or user overrides | `plan_review_rounds` -> escalate |
| 4 | every plan checkbox is `[x]` **and** the last batch gate is green | `task_retries` / `task_loop_iterations` -> escalate |
| 4.5 | `verify-gate.py check` exits 0 | `verify_repairs[4.5]` -> escalate |
| 5 | all 5 clean, **or** only `MINOR`/`NIT` in round (fixed once), **or** fixer accepted 0, **or** `review_iterations`; gate green | `verify_repairs[5]` -> escalate |
| 6 | one smells pass (+ fixer if needed); gate green | `verify_repairs[6]` -> escalate |
| 7 | no `CRITICAL`/`MAJOR` left, **or** no progress, **or** `external_iterations`; gate green | `verify_repairs[7]` -> escalate |
| 8 | one critical-only pass (+ fixer if needed); gate green | `verify_repairs[8]` -> escalate |
| 9 | `verify-gate.py check` green and PR created, or user stops | `verify_repairs[9]` -> escalate |
| 10 | handoff + analytics recorded; agent stops | - |

## Anti-repetition & plan-change findings

- **No progress or minor-only = stop:** in steps 5 and 7, if the fixer accepted 0 findings or the round raised only `MINOR`/`NIT` (fixed once), end that phase.
- **Do not re-send rejected findings:** pass rejected IDs/reasons to next round reviewers ("already rejected — do not re-raise without new evidence") and drop exact repeats before calling the fixer.
- **Retries must differ:** carry failure diagnosis (`failed` steps, `.llm/verify/last.json` path, `git diff --stat`).
- **Scope/design findings (`needs-plan-change`):** fixer rejects with `needs-plan-change: <why>`; orchestrator records `loop-state.py open add --step N --severity MAJOR "<summary>"` and asks user at step end: add `+` tasks & re-enter Step 4 (`bump replan_cycles`), defer, or stop.

## Escalation protocol

1. `loop-state.py block "<counter/condition>: <reason>"` + Stage report (`status: blocked`).
2. Present what hit the cap, what was tried, and ask the user:
   - grant more tries -> `loop-state.py reset <counter> --scope X --reason "<user's words>"`
   - skip gate -> `loop-state.py gate <name> skipped --note "<user's words>"` (explicit instruction only)
   - stop -> leave `blocked` for `/agentic-loop resume`.
3. In `eval` mode: block and stop immediately.
