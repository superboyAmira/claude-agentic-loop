# Reviewer prompts (fallback when pinned `agentic-loop-*` agents are unavailable)

Read-only (`Agent` tool, `subagent_type: general-purpose`, `model: <reviewer>`). Inputs: `DEFAULT_BRANCH`, `PLAN_FILE_PATH` (or `none`), `REJECTED` (or `none`). Run `git diff DEFAULT_BRANCH` yourself (or `git diff HEAD` if on `DEFAULT_BRANCH`) **and** `git ls-files --others --exclude-standard` (excluding `.llm/`, `docs/agentic/`) to read any new untracked files, plus read `PLAN_FILE_PATH` — never edit files.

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
- **`critical` (`CQ` / `CI`):** `quality` (`CQ1…`) + `implementation` (`CI1…`) reporting `CRITICAL` and `MAJOR` only.
