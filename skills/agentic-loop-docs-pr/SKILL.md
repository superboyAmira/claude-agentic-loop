---
name: agentic-loop-docs-pr
description: >-
  Finalize documentation and open a pull request after agentic-loop or
  agentic-loop-plan-exec. Delegates the docs pass and PR body draft to the
  isolated agentic-loop-docs subagent, verifies the gate, pushes with user
  consent, and creates the PR via gh. Use when the user says
  agentic-loop-docs-pr, docs-pr, open PR, create PR after the loop, or
  agentic-loop reaches Docs & PR.
---

# Docs & PR

Finalize docs and create a PR after implementation + reviews.
Maps to diagram step **9 · Docs & PR** before human review.

## Model & context isolation

By Step 9 the parent orchestrator's context is near its peak. **Do not** run `git diff` or rewrite
project documentation inline in the parent session. Delegate the documentation pass and PR body
draft to the pinned **`agentic-loop-docs`** subagent (`Agent` tool, `subagent_type: agentic-loop-docs`,
pinned to the `cheap` role in `~/.claude/skills/agentic-loop/references/model-routing.md`; fallback
if unavailable: `subagent_type: general-purpose`, `model: <cheap>`).

The parent orchestrator only runs `loop-state.py show`, spawns `agentic-loop-docs`, verifies
`verify-gate.py check --label 9`, asks user confirmation before commit/push, runs `gh pr create
--body-file .llm/verify/pr-body.md`, and closes the loop.

## Preconditions

- Feature branch with the intended changes (or ask the user whether to commit)
- Reviews from `agentic-loop-review` done (or the user explicitly skips)
- `loop-state.py show`: check `open_findings`, session directory, and plan path

## Steps

### 1. Delegated docs pass + PR draft (`agentic-loop-docs`)

Spawn **`agentic-loop-docs`** with compact metadata/paths only (no pasted diffs or docs):

- `DEFAULT_BRANCH`: `main` / `master` / `trunk`
- `SESSION_DIR`: `docs/agentic/<session>` (if present)
- `PLAN_FILE_PATH`: `docs/plans/<plan>.md` (if present)
- `MOVE_PLAN_TO_COMPLETED`: `true` if all tasks and reviews are done and user agrees, else `false`
- `VERIFY_STEPS_SUMMARY`: step names from `.llm/verify.json`
- `REVIEWS_SUMMARY`: accepted/total findings summary from `telemetry-report.py summary`
- `OPEN_FINDINGS`: open findings from `loop-state.py show`, or `none`

`agentic-loop-docs` inspects the diff and `needs-documenting.md` in its own isolated context,
updates only needed project docs (`README`, `CLAUDE.md`, `AGENTS.md`, `docs/`) + `.llm/manifest.json`
(`git check-ignore` verified), moves the finished plan to `docs/plans/completed/`, writes the full
PR body to `.llm/verify/pr-body.md`, and returns at most ~15 lines (`DOCS_UPDATED`, `MANIFEST_ADDED`,
`PLAN_PATH`, `PR_TITLE`, `PR_BODY_FILE`, `COMMIT_MSG`, `DECISIONS_SUMMARY`, `UNRESOLVED_DOCS`).

### 2. Commit (only if the user asks or explicitly opted in)

Follow the repo's commit rules / user git rules. Prefer one focused commit for docs + plan
move using `COMMIT_MSG`. Never `--no-verify`. Never push until step 3 confirms.

### 3. Gate, then push + PR

1. `python3 ~/.claude/agentic-loop/bin/verify-gate.py check --label 9`. Not green (the docs pass or
   a commit touched tracked non-excluded files, or the last run was red) ->
   `verify-gate.py run --label 9` + repair loop (verify-gate.md). **No push and no PR from a red or
   stale gate.**
2. Ask before push if not already confirmed in this session.

```bash
git push -u origin HEAD
gh pr create --title "<PR_TITLE>" --body-file .llm/verify/pr-body.md
```

Use `gh` for GitHub. If a GitLab remote, use `glab mr create --title "<PR_TITLE>" --description "$(cat .llm/verify/pr-body.md)"` only if available; otherwise give the user the compare URL and `.llm/verify/pr-body.md`.

### 4. Hand off (step 10)

Return:

- PR URL
- `DECISIONS_SUMMARY` (distilled decisions/deviations from `progress.md`, if any)
- Explicit: **Human Review** — your turn; the agent stops unless asked to address review
  comments

Then `loop-state.py step 10 done`, `loop-state.py done`, and
`python3 ~/.claude/agentic-loop/hooks/telemetry-report.py record-loop` (deduplicated anonymized
post-loop record inside `~/.claude/skills/agentic-loop/analytics/`).

## Do not

- Run full `git diff` or edit docs inline in the parent orchestrator session
- Force-push
- Merge the PR
- Skip tests "to get the PR up" if the branch is red - the gate blocks it; escalate instead

## Telemetry

Emit a Stage report after Step 9 (`stage-report.md`), then the **Loop cost summary**
(`telemetry-report.py summary`) and the anonymized skill analytics record
(`telemetry-report.py record-loop`).
