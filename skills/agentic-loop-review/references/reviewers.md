# Reviewer prompts (fallback when pinned `agentic-loop-*` agents are unavailable)

Read-only (`Agent` tool, `subagent_type: general-purpose`, `model: <reviewer>`). Inputs: `DEFAULT_BRANCH` (or `"working-tree"` -> `git diff HEAD`), `PLAN_FILE_PATH` (or `none`), `REJECTED` (or `none`). Run `git diff` and read `PLAN_FILE_PATH` yourself — never edit files.

Output contract:
- `<= 15` lines, most severe first: `<ID> <CRITICAL|MAJOR|MINOR|NIT> <path>:<line> | <problem> | <fix>` (extras: `+N more MINOR/NIT omitted`)
- Do not re-raise `REJECTED` items without new evidence
- Clean -> `NO ISSUES FOUND`

## Dimensions
- **`quality` (`Q`):** correctness, edge cases, error handling, races, resource leaks, security, API breaks (ignore pure style nits).
- **`implementation` (`I`):** diff vs `PLAN_FILE_PATH` & `Constraints` — missing requirements, scope creep, wrong layer.
- **`testing` (`T`):** missing success/error/branch coverage, brittle tests, deleted/skipped/weakened tests (`>= MAJOR`).
- **`documentation` (`D`):** stale/misleading comments, missing docs for behavior changes (skip trivial renames).
- **`simplification` (`S`):** dead code, unnecessary abstractions, YAGNI violations.
- **`smells` (`SM`):** project conventions (`CLAUDE.md`, `AGENTS.md`, `.claude/rules`), duplication vs abstraction, naming/layout/logging.
- **`external` (`X`):** independent adversarial review (`CRITICAL` / `MAJOR` / `MINOR` only).
- **`critical` (`C`):** `quality` + `implementation` reporting `CRITICAL` and `MAJOR` only.
