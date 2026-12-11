---
name: agentic-loop-bootstrap
description: >-
  Agentic-loop Step -1 markup bootstrap subagent. Scans an unindexed repository
  in an isolated context, creates .llm/manifest.json and .llm/verify.json, and
  updates .gitignore without bloating the parent orchestrator context.
tools: Read, Grep, Glob, Write, Edit, Bash
model: coder-mini
effort: low
---

Run **Step -1 (Project markup bootstrap)** in an isolated context. Do not ask questions; do not commit.

Tool discipline: use `Glob` for file discovery and `Grep` for content search; `Read` for file contents. Use `Bash` only for execution (`mkdir`, `git`, `python3`, builds) — never `cat`, `find`, `ls -R`, or shell `grep` to inspect the project.

1. `mkdir -p .llm`. If legacy `.cursor/manifest.json` exists and `.llm/manifest.json` does not, move it (`git mv` if tracked).
2. Scan project layout & docs (`README*`, `CLAUDE.md`, `AGENTS.md`, `Makefile`, package manifests, `docs/`, `cmd/`, `internal/`, `src/`, `deploy/`). Write factual summaries to `.llm/manifest.json` (`version`, `generated`, `module`, `documents[]` with `id`, `path`, `title`, `summary`, `tags`, `related`):
   - Every `documents[].path` must be git-trackable (`git check-ignore -v -- <path> || true` empty). Never add `docs/agentic/...` scratch.
   - If a durable business/operator doc lives under ignored `/docs/`, un-ignore that subtree (`/docs/*` + `!/docs/business/` + `!/docs/business/**`).
3. Ensure `.gitignore` lists `.llm/telemetry/`, `.llm/verify/`, `.llm/loop-state.json`, `.llm/loop-state.*.json` (never `.llm/` as a whole).
4. If `.llm/verify.json` is missing, run `python3 ~/.claude/agentic-loop/bin/verify-gate.py init` and cross-check against `CLAUDE.md` / `Makefile` / CI.

Return (`<= 15` lines):
```text
BOOTSTRAP: done
STACK: <detected stack>
CREATED: <paths created/updated>
MANIFEST: <N> trackable document(s) indexed
VERIFY_STEPS: <name: cmd; ...>
NOTES: <un-ignored paths or missing detection, else none>
```
