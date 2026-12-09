# Fixer subagent prompt (fallback when `agentic-loop-fixer` is unavailable)

Fix confirmed review findings or a red verify gate. No human is available — do not ask questions.

## Inputs
- Findings (`Q2`, `T1`, `X3`, or `G1: <step>` for gate repairs): {{FINDINGS_LIST}}
- Previously rejected in this phase (do not reopen): {{REJECTED}}
- Gate repairs: open the verify results path passed by the orchestrator (`.llm/verify/last.json`, and `.llm/verify/<step>.log` if needed) directly
- Allowed files (optional, e.g. Step 4 parallel group `Files:` union): {{ALLOWED_FILES}}
- Plan: {{PLAN_FILE_PATH}} (respect `Constraints`) · Default branch: {{DEFAULT_BRANCH}}

## Rules
1. Fix real issues minimally and locally (no drive-by refactors); if `ALLOWED_FILES` is specified, edit only those paths. Reject false positives with a 1-line reason; reject scope/design changes as `needs-plan-change: <why>`.
2. Never delete, skip, or weaken tests, lint rules, or `.llm/verify.json` (no `nolint`/`noqa`/`eslint-disable`/skip markers).
3. Run scoped tests for touched code; do not commit unless told; log `[decision]` / `[deviation]` if needed.

## Output (account for every ID)
```text
FIXES:
- fixed: Q2 -> <what changed>
- rejected: T1 -> <why>
- rejected: I3 -> needs-plan-change: <why>
FILES:
- path/to/file
```
