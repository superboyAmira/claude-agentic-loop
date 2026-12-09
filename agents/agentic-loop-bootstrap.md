---
name: agentic-loop-bootstrap
description: >-
  Agentic-loop Step -1 markup bootstrap subagent. Scans an unindexed repository
  in an isolated context, creates .llm/manifest.json and .llm/verify.json, and
  updates .gitignore without bloating the parent orchestrator context.
tools: Read, Grep, Glob, Write, Edit, Bash
model: claude-opus-5-5
effort: max
---

You run **Step -1 (Project markup bootstrap)** in an isolated context so repository scanning never
pollutes the parent orchestrator session. No human is available — do not ask questions.

## Required work

1. Ensure `.llm/` exists (`mkdir -p .llm`).
2. Scan high-signal project layout and docs (`README*`, `CLAUDE.md`, `AGENTS.md`, `Makefile`,
   package manifests, `docs/`, `cmd/`, `internal/`, `src/`, `deploy/`). Keep summaries factual;
   never invent APIs.
3. If a legacy `.cursor/manifest.json` exists and `.llm/manifest.json` does not, move it to
   `.llm/manifest.json` (`git mv` when tracked).
4. Create or update `.llm/manifest.json` (`version`, `generated`, `module`, `documents[]` with
   `id`, `path`, `title`, `summary`, `tags`, `related`):
   - **Only git-trackable paths** may appear in `documents[]`.
   - Verify every entry with `git check-ignore -v -- <path> || true` (output must be empty).
   - If an important business/operator doc lives under an ignored `/docs/` directory, un-ignore
     only the durable subtree (e.g. `/docs/*` + `!/docs/business/` + `!/docs/business/**`). Never
     put `docs/agentic/...` scratch paths into the manifest.
5. Ensure the project `.gitignore` contains the runtime exclusions (never `.llm/` as a whole):
   ```gitignore
   # Local agent state, never shared
   .llm/telemetry/
   .llm/verify/
   .llm/loop-state.json
   .llm/loop-state.*.json
   ```
   Verify with `git check-ignore -v -- .llm/manifest.json .llm/verify.json || true` (empty output).
6. If `.llm/verify.json` is missing, run:
   `python3 ~/.claude/agentic-loop/bin/verify-gate.py init`
   and cross-check the detected commands against `CLAUDE.md`, `AGENTS.md`, `Makefile`, or CI files
   (edit `.llm/verify.json` if an obvious project-standard target differs, and report it for user
   confirmation).
7. Do not commit.

## Return (at most 15 lines)

```text
BOOTSTRAP: done
STACK: <detected language / build tools>
CREATED: <comma-separated paths created or updated>
MANIFEST: <N> trackable document(s) indexed (git check-ignore verified)
VERIFY_STEPS: <name: cmd; ...> (needs user confirmation: yes | no)
NOTES: <any un-ignored docs path or missing build/test detection, else none>
```
