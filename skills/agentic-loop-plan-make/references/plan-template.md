# [Plan Title]

## Overview
- What changes and why
- How it integrates with the existing system
- Session docs: `docs/agentic/yyyymmdd-<slug>/`

## Context
- Files/components involved:
- Related patterns & dependencies:

## Constraints
- [Every constraint from brainstorm/planning, one line each — passed verbatim to task subagents]

## Development & Testing Approach
- **Testing**: [TDD / Code-first] — every implementation task includes unit tests (and integration/e2e where applicable)
- Complete tasks sequentially; verify gate must be green before the next task (mark intentional TDD intermediate states `(fails until Task N)`)
- Never delete, skip, or weaken existing tests or lint rules

## Verification
- Gate (`.llm/verify.json`): [list steps, e.g. build · vet · lint · test]

## Solution & Technical Details
- Chosen approach, key decisions, data structures / API / flow changes

## Implementation Steps
*(Mark `[x]` immediately when done; prefix newly discovered tasks with `+`, blockers with `!`)*

### Task 1: [specific name]
**Files:**
- Create / Modify: `path/to/file`

- [ ] implementation step
- [ ] write success & error/edge-case tests
- [ ] run scoped tests — pass

### Task N-1: Verify acceptance criteria
- [ ] verify Overview & Constraints requirements met
- [ ] run full verify gate (`verify-gate.py run`) — green

### Task N: Documentation
- [ ] update `README` / `CLAUDE.md` / `AGENTS.md` / project docs if needed

## Post-Completion (manual / external — no checkboxes)
- Manual verification, deploy/config notes, unresolved items from `needs-documenting.md`
