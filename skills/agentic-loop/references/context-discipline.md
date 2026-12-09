# Context discipline

A 1M-token window is not 1M useful tokens: recall degrades well before the window is full
("context rot"). The loop manages context instead of buying more of it. Aim for the smallest
set of high-signal tokens per agent.

## Orchestrator vs Subagent Boundary

From Step 3 onward (and at Step -1), the parent session is a **thin dispatcher and state coordinator**:
it owns user gates, `loop-state.py`, `verify-gate.py`, and `telemetry-report.py`, while **every
repository scan, code edit, diff review, gate repair, and documentation pass runs in a fresh,
pinned `agentic-loop-*` subagent**.

| Step | Parent orchestrator does (in parent context) | Subagent does (in isolated context) | Max returned to parent |
|------|----------------------------------------------|-------------------------------------|------------------------|
| **-1** | Checks if `.llm/manifest.json` / `CLAUDE.md` / `AGENTS.md` exist; spawns `agentic-loop-bootstrap`; confirms verify steps with user | `agentic-loop-bootstrap`: scans repo, writes `.llm/manifest.json`, `.llm/verify.json`, `.gitignore` | `<= 15 lines` |
| **0–2** | Coherent design & planning dialogue (`Index`, `Brainstorm`, `Plan Make`); writes `docs/agentic/<session>/*` and `docs/plans/*.md` | None (no research fan-out during design) | — |
| **3** | Passes paths (`PLAN_FILE_PATH`, `SESSION_DIR`, `.llm/verify.json`) to `agentic-loop-plan-review`; updates plan if needed | `agentic-loop-plan-review`: reads plan & session docs, checks quality | `<= 15 findings` + `VERDICT` |
| **4** | Locates next `[ ]` task section (targeted `Grep` + bounded `Read`); spawns `agentic-loop-implementer`; runs `verify-gate.py`; logs 1 line/task; 1 Stage report at Step 4 end | `agentic-loop-implementer`: reads task files, codes, tests, marks `[x]`, appends `[decision]`/`[deviation]` to `progress.md` | `<= 15 lines` |
| **4.5** | Runs `verify-gate.py check --label 4.5` (else `run --label 4.5`); on red passes failing step names + `.llm/verify/last.json` path to `agentic-loop-fixer` | `agentic-loop-fixer`: opens `.llm/verify/last.json` & failing `.log` directly, fixes root cause | `<= 15 lines` |
| **5–8** | Runs `git diff --stat <default>...HEAD` **only**; fans out pinned `agentic-loop-*` reviewers with `DEFAULT_BRANCH`, `PLAN_FILE_PATH`, `REJECTED`; passes one-line findings to `agentic-loop-fixer`; runs `verify-gate.py` & `telemetry-report.py findings` | Pinned read-only reviewers run `git diff DEFAULT_BRANCH...HEAD` themselves; `agentic-loop-fixer` applies confirmed fixes | `<= 15 lines` per reviewer / 1 line per ID from fixer |
| **9** | Spawns `agentic-loop-docs` with paths & summaries; runs `verify-gate.py check --label 9`; confirms commit/push; runs `gh pr create --body-file .llm/verify/pr-body.md` | `agentic-loop-docs`: inspects diff & session docs, updates project docs + manifest, moves plan to `completed/`, writes `.llm/verify/pr-body.md` | `<= 15 lines` |
| **10** | Prints PR URL + distilled decisions, `telemetry-report.py summary`, `loop-state.py done`, `telemetry-report.py record-loop`, stops | None | — |

## Hard prohibitions in the parent session

1. **Never run full `git diff` in the parent session** and never paste diffs into reviewer prompts.
   Use `git diff --stat <default>...HEAD` in the parent; every reviewer runs `git diff` via `Bash`
   inside its own context.
2. **Never read `.llm/verify/*.log` or paste 60-line failure tails in the parent session.**
   `verify-gate.py run` prints a compact JSON summary (`status`, `failed`, `steps[].reason`) to
   stdout. On a red gate or task retry, pass the failing step names and the path
   `.llm/verify/last.json` to `agentic-loop-fixer` / `agentic-loop-implementer` — they open the
   file themselves.
3. **Never run Step -1 or Step 9 inline in the parent**, even when the parent and `cheap` resolve
   to the same model. Subagents provide **context isolation**, not just model switching.
4. **Never re-read already-completed plan tasks or emit per-task Stage reports.** During Step 4,
   locate the next unchecked `- [ ]` via `Grep` and read only that task's section (`Read` with
   `offset`/`limit`) plus `## Constraints`. Emit a one-line progress note per task, and one full
   `Stage report` when Step 4 completes (or pauses/blocks).
5. **Fresh context per plan task.** Every task runs in a new `agentic-loop-implementer` whose
   prompt carries only:
   - `PLAN_FILE_PATH` and **its own** task section (title, `Files:` block, unchecked items);
   - `.llm/manifest.json` entries whose `path` or `tags` match the task's `Files:` block;
   - project rule paths (`CLAUDE.md`, `AGENTS.md`, `.claude/rules/`), by path (not pasted);
   - the plan's `Constraints` section;
   - retry diagnosis (`failed` step names, `.llm/verify/last.json` path, `git diff --stat`) on a retry only.
   Never paste chat history, brainstorm transcripts, other tasks' diffs, or full logs.
6. **Persist before it is lost.** Anything that must survive compaction goes to a file first:
   decisions -> `progress.md`, subtle constraints -> the plan's `Constraints` section, loop
   position -> `loop-state.json`. Compaction silently drops chat details; files do not.
7. **Watch `context:` at natural cut points.** Above `context_warn_tokens` ([limits.md](limits.md))
   — or proactively after **Step 3** (plan approved, before implementation) and **Step 4.5** (gate
   green, before 4 review phases) when `context:` exceeds ~60% of `context_warn_tokens` — recommend
   `/compact` or ending the session and running `/agentic-loop resume` in a fresh one.

## Why sequential tasks, parallel reviews

Plan tasks run one at a time, and Step 5 / Step 8 reviewers are the only parallel fan-out. Coding
tasks share mutable state (files and the build), so parallel implementers create merge conflicts
and duplicated work at several times the token cost. Parallelism is reserved for independent,
read-only review dimensions.
