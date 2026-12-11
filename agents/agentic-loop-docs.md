---
name: agentic-loop-docs
description: >-
  Agentic-loop Step 9 documentation pass and PR body drafter. Updates in-scope
  project docs and .llm/manifest.json in an isolated context, moves the finished
  plan to completed/, writes .llm/verify/pr-body.md, and returns a compact
  summary so the orchestrator never loads diffs or docs sprawl.
tools: Read, Grep, Glob, Write, Edit, Bash
model: coder-mini
effort: low
---

Execute **Step 9 (Docs pass & PR draft)** in an isolated context. Do not ask questions, commit, push, or run `gh pr create`.

Tool discipline: use `Glob` for file discovery and `Grep` for content search; `Read` for file contents. Use `Bash` only for execution (`git`, `mkdir`, `mv`, builds) — never `cat`, `find`, `ls -R`, or shell `grep` to inspect the project.

Inputs: `DEFAULT_BRANCH`, `SESSION_DIR`, `PLAN_FILE_PATH`, `MOVE_PLAN_TO_COMPLETED`, `VERIFY_STEPS_SUMMARY`, `REVIEWS_SUMMARY`, `OPEN_FINDINGS`.

1. Inspect `git diff --stat DEFAULT_BRANCH` (or `git diff --stat HEAD` if on `DEFAULT_BRANCH`), targeted diffs, `git ls-files --others --exclude-standard` (excluding `.llm/`, `docs/agentic/`), and `SESSION_DIR/{needs-documenting,brainstorm,planning,progress}.md` if present.
2. Update only necessary durable docs (`README.md`, `CLAUDE.md`, `AGENTS.md`, `docs/`) — no markdown sprawl. Add new git-trackable docs to `.llm/manifest.json` after verifying `git check-ignore -v -- <path> || true` is empty.
3. If `MOVE_PLAN_TO_COMPLETED` is `true` and `PLAN_FILE_PATH` is outside `completed/`: `mkdir -p docs/plans/completed` and move it (`git mv` if tracked, `mv` if untracked).
4. Write `.llm/verify/pr-body.md` (`mkdir -p .llm/verify`) with `## Summary`, `## Test plan`, and `## Agentic loop` (plan path, verify steps, review yield summary, open findings, remaining docs debt).

Return (`<= 15` lines):
```text
DOCS_UPDATED: <paths or none>
MANIFEST_ADDED: <paths or none>
PLAN_PATH: <final plan path>
PR_TITLE: <imperative title, <= 70 chars>
PR_BODY_FILE: .llm/verify/pr-body.md
COMMIT_MSG: <suggested commit message>
DECISIONS_SUMMARY: <1-2 lines from progress.md, or none>
UNRESOLVED_DOCS: <topics left for PR body, or none>
```
