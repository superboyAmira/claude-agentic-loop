# Context discipline

From Step 3 onward (and at Step -1), the parent session is a **thin state dispatcher** (`loop-state.py`, `verify-gate.py`, `telemetry-report.py`, user gates). All repo scanning, coding, diff review, gate repair, and docs updates run in isolated `agentic-loop-*` subagents.

| Step | Parent orchestrator (parent context) | Subagent (isolated context) | Max return |
|------|--------------------------------------|-----------------------------|------------|
| **-1** | Checks if markup missing; spawns `agentic-loop-bootstrap`; confirms verify steps | Scans repo, writes `.llm/manifest.json`, `.llm/verify.json`, `.gitignore` | `<= 15 lines` |
| **0–2** | Coherent design/planning dialogue; writes `docs/agentic/<session>/*` + plan | None (no research fan-out) | — |
| **3** | Passes paths (`PLAN_FILE_PATH`, `SESSION_DIR`, `.llm/verify.json`) to `agentic-loop-plan-review` | Reads plan & session docs, checks quality | `<= 15 lines` + `VERDICT` |
| **4** | `Grep` + bounded `Read` of next `[ ]` task only; spawns `agentic-loop-implementer`; runs gate; 1 Stage report at Step 4 end | Implements task + tests, marks `[x]`, logs `[decision]`/`[deviation]` in `progress.md` | `<= 15 lines` |
| **4.5** | `verify-gate.py check --label 4.5` (else `run`); on red passes failed step names + `.llm/verify/last.json` path to `agentic-loop-fixer` | Opens `last.json` & `.log` directly, fixes cause | `<= 15 lines` |
| **5–8** | `git diff --stat` only; fans out pinned reviewers with refs/paths; passes 1-line findings to `agentic-loop-fixer`; runs gate & yield | Reviewers run `git diff` themselves; fixer edits files | `<= 15 lines` / reviewer |
| **9** | Spawns `agentic-loop-docs` with paths/summaries; runs `verify-gate.py check --label 9`; confirms push; `gh pr create --body-file .llm/verify/pr-body.md` | Reads diff & session docs, updates docs/manifest, moves plan, writes `.llm/verify/pr-body.md` | `<= 15 lines` |
| **10** | Prints PR URL + decisions, `summary`, `loop-state.py done`, `record-loop` | None | — |

## Hard prohibitions in parent session

1. **Never run full `git diff` in the parent** or paste diffs into prompts — use `git diff --stat <default>...HEAD`.
2. **Never read `.llm/verify/*.log` or paste failure tails in the parent** — pass `.llm/verify/last.json` by path.
3. **Never run Step -1 or Step 9 inline**, even if parent and `cheap` share the same model.
4. **Never re-read completed `[x]` plan tasks or emit per-task Stage reports** — read only the active `[ ]` task section (`offset`/`limit`) + `Constraints`, and emit one Stage report when Step 4 finishes.
5. **Task subagent inputs:** only `PLAN_FILE_PATH` + active task section, `Constraints`, matching `.llm/manifest.json` entries, rule paths (`CLAUDE.md`, `AGENTS.md`, `.claude/rules/`), verify commands, `PROGRESS_FILE`, and retry diagnosis. No chat history.
6. **Persist before compaction:** decisions -> `progress.md`, constraints -> plan `Constraints`, position -> `loop-state.json`.
7. **Cut points:** after **Step 3** and **Step 4.5** (or whenever `context:` exceeds `context_warn_tokens`), recommend `/compact` or a fresh session + `/agentic-loop resume`.
