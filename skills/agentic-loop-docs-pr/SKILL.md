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

# Docs & PR (Steps 9–10)

Delegate the documentation pass and PR draft to **`agentic-loop-docs`** (`cheap` role; fallback: `general-purpose`, `model: <cheap>`) so the parent orchestrator never loads branch diffs or edits markdown sprawl inline.

## Steps

1. **Preconditions:** check `loop-state.py show` (branch, plan, `open_findings`) and confirm reviews are done (or explicitly skipped).
2. **Delegated docs pass (`agentic-loop-docs`):** pass compact paths/summaries only:
   `DEFAULT_BRANCH`, `SESSION_DIR`, `PLAN_FILE_PATH`, `MOVE_PLAN_TO_COMPLETED` (`true` when done & agreed), `VERIFY_STEPS_SUMMARY`, `REVIEWS_SUMMARY` (from `telemetry-report.py summary`), `OPEN_FINDINGS`.
   The subagent updates in-scope docs + `.llm/manifest.json` (`git check-ignore` verified), moves the plan to `docs/plans/completed/`, writes `.llm/verify/pr-body.md`, and returns `<= 15 lines` (`PR_TITLE`, `COMMIT_MSG`, `DECISIONS_SUMMARY`, etc.).
3. **Commit (only with user consent):** one focused commit for docs + plan move (never `--no-verify`).
4. **Gate, push & PR:**
   - Run `python3 ~/.claude/agentic-loop/bin/verify-gate.py check --label 9`; if non-zero, run `verify-gate.py run --label 9` + repair loop. **Never push or open a PR on a red/stale gate.**
   - Ask explicit user confirmation before pushing (never force-push, never merge):
     ```bash
     git push -u origin HEAD
     gh pr create --title "<PR_TITLE>" --body-file .llm/verify/pr-body.md
     ```
     *(GitLab: use `glab mr create` with `.llm/verify/pr-body.md` if available, else return compare URL).*
   - Emit Step 9 Stage report.
5. **Step 10 — Human Review & analytics:**
   - Print PR URL, `DECISIONS_SUMMARY`, and hand off (`Human Review — your turn`).
   - Run `telemetry-report.py summary` (append to `telemetry.md`), `loop-state.py step 10 done`, `loop-state.py done`, and `python3 ~/.claude/agentic-loop/hooks/telemetry-report.py record-loop`.
