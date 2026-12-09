# Verify gate (deterministic, blocking)

Reviews (5–8) and PR creation (9) never run on a red or stale tree. Only the orchestrator's `verify-gate.py` result counts.

## Commands

```bash
G=~/.claude/agentic-loop/bin/verify-gate.py
python3 $G init                 # detect commands -> .llm/verify.json (confirm with user)
python3 $G run --label 4.5      # full run -> compact JSON stdout + .llm/verify/last.json (exit 0 green, 1 red, 2 unconfigured)
python3 $G check --label 4.5    # exit 0 if last full run passed AND tree fingerprint is unchanged (records verify@4.5=pass)
python3 $G show                 # print active config
```

In `.llm/verify.json`: `blocking: true` skips later steps when a build fails; `requires` + `optional: true` marks missing tools `skipped` instead of `fail`.

## Where it runs

- **Step 0 (`--label 0`):** red baseline -> ask user: **Fix first** (top task in plan) / **Narrow `.llm/verify.json`** (with user consent + `[deviation]`) / **Stop**.
- **Step 4 (`--label 4`):** after each batch; red -> attribute via `failed_hints` in stdout -> `task_retries` (single culprit) or `verify_repairs --scope 4-batch-<B>` (unattributable group failure).
- **Step 4.5 (`--label 4.5`):** `check --label 4.5` first, else `run --label 4.5`; blocks Step 5.
- **Steps 5–8 (`--label 5`…`8`):** `run` after every fixer edit; blocks next iteration/phase.
- **Step 9 (`--label 9`):** `check --label 9` (else `run --label 9` + repair loop) **before** the final docs commit & push; blocks push/PR.

## Red -> repair loop

1. `loop-state.py bump verify_repairs --scope <label>` (`exit 3` -> escalate per [limits.md](limits.md)).
2. Spawn `agentic-loop-fixer` passing **only** failing step names (`G1: <step> (<reason>)`) + compact `failed_hints` from stdout, path `.llm/verify/last.json` (or `results` path), and `PLAN_FILE_PATH` — do **not** read/paste `.llm/verify/*.log` or 60-line tails in the parent.
3. Re-run `verify-gate.py run --label <label>`; repeat until green or `LIMIT HIT`.

## Unconfigured (`exit 2`)

Ask the user for build/test commands and write `.llm/verify.json`. Docs-only repos with nothing to run: `loop-state.py gate verify@4.5 skipped --note "<user's words>"`.
