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
- Tasks run one **batch** at a time: a single task, or a `Parallel group` of 2–3 disjoint tasks. Verify gate must be green before the next batch (mark intentional TDD intermediate states `(fails until Task N)`)
- Never delete, skip, or weaken existing tests or lint rules
- `Parallel group: <id>` on a task is opt-in and only for 2–3 **contiguous** tasks whose `Files:` blocks are pairwise-disjoint, with no dependency between them and no `(fails until Task M)` TDD marker (shared build artifact or "needs task N first" -> leave ungrouped). Ungrouped tasks always run alone.

## Verification
- Gate (`.llm/verify.json`): [list steps, e.g. build · vet · lint · test]

## Solution & Technical Details
- Chosen approach, key decisions, data structures / API / flow changes

## Implementation Steps
*(Mark `[x]` immediately when done; prefix newly discovered tasks with `+`, blockers with `!`)*

### Task 1: [specific name]
**Files:**
- Create / Modify: `path/to/file`
Parallel group: <id> *(delete this line if ungrouped — never write `none` or `-`)*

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
