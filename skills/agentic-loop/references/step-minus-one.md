# Step -1 — Project markup bootstrap

Run **only** when `.llm/manifest.json`, `CLAUDE.md`, and `AGENTS.md` are all missing (or empty stubs). If `.llm/manifest.json` exists, skip Step -1.

## Execution (always isolated)

Spawn **`agentic-loop-bootstrap`** (`Agent` tool, `subagent_type: agentic-loop-bootstrap`, `cheap` role; fallback: `general-purpose`, `model: <cheap>`). **Never** scan the repository inline in the parent session.

`agentic-loop-bootstrap` creates `.llm/manifest.json` and `.llm/verify.json` (`verify-gate.py init`), updates `.gitignore`, and returns `<= 15 lines`. Confirm the detected `.llm/verify.json` steps with the user, emit the Step -1 Stage report, and continue to Step 0.

## Invariant manifest & `.gitignore` rules (apply whenever adding docs later)

1. `.gitignore` must exclude runtime state — never `.llm/` as a whole:
   ```gitignore
   .llm/telemetry/
   .llm/verify/
   .llm/loop-state.json
   .llm/loop-state.*.json
   ```
2. `.llm/manifest.json` and `.llm/verify.json` must remain git-trackable (`git check-ignore -v -- .llm/manifest.json .llm/verify.json` empty).
3. **Never** put gitignored paths (such as `docs/agentic/...` scratch) into `.llm/manifest.json` (`git check-ignore -v -- <path>` must be empty for every `documents[].path`).
4. If a durable business/operator doc lands under an ignored `/docs/` tree, un-ignore that subtree using `/docs/*` + `!/docs/business/` + `!/docs/business/**`, then add it to `.llm/manifest.json`.
