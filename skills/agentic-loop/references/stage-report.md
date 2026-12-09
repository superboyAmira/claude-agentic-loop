# Stage telemetry (after every step)

After **each** completed step (`-1…10`, including `4.5`) — and with `status: in progress` when pausing for user Q&A — print a **Stage report** in chat and append it to `docs/agentic/<session>/telemetry.md`. Skipping it is a process failure.

## Commands

```bash
T=~/.claude/agentic-loop/hooks/telemetry-report.py
python3 $T mark "Step 6 · Code smells"                # at step start
python3 $T report --step 6 --name "Code smells"       # at step end -> prints pre-filled block
python3 $T findings --step 6 --reviewer smells --iteration 1 --total 4 --accepted 1 --rejected 3 --severe-accepted 0
python3 $T summary                                    # after last step -> chat + telemetry.md
python3 $T record-loop [--status stopped]             # post-loop -> anonymized record in skill dir
python3 $T analytics                                  # cross-project anonymized bottlenecks
```

`report` fills measurable fields from the transcript ledger and leaves `<fill: …>` placeholders for `status`, `cost_notes`, `artifacts`, `next` — replace every placeholder before printing. If hooks are not installed, report `tokens: n/a (hooks not installed)` (never guess numbers).

## Required Stage report format

```markdown
### Stage report — Step N · <Name>
- status: done | in progress | skipped | blocked
- model_parent: <id or unknown>
- models_subagents: [<id>, ...]
- agents_used: [<agentic-loop-*> xN (tokens), ...]
- tools: Read/Grep/Agent/Write/Bash/... (counts)
- files_touched: N (key paths, max 10)
- tokens: <from ledger, else `n/a`>
- context: <parent last prompt size from ledger>
- wall_time: <duration; include user-gate wait, note idle separately>
- gate: <when gate ran: pass | fail (+ failed steps); runs / red runs>
- findings: <review steps: total / accepted / rejected, per reviewer>
- cost_notes: <brief operational note>
- artifacts: <paths written this step>
- next: Step N+1 · <Name> | <next action>
```

## Review yield (steps 3 and 5–8)

After every fixer run (and with `--total 0 --accepted 0 --severe-accepted 0` for clean reviewers), call `telemetry-report.py findings` for **each** reviewer that ran (`--severe-accepted` = accepted `CRITICAL` + `MAJOR`; exact repeats dropped before the fixer count as rejected). Step 3 has no fixer: record one row per lens (`plan-review-completeness`, `plan-review-scope`) with `--iteration`, `--total`, `--accepted`, and `--severe-accepted` for findings adopted into the revised plan.

## Loop cost summary & post-loop anonymized analytics

After the final step of the run (before PR handoff or Stop):
1. Run `python3 $T summary`, print the table in chat, and append it to `docs/agentic/<session>/telemetry.md`.
2. Run `python3 $T record-loop` (`--status stopped` on early user stop) to upsert the strictly anonymized run record into `~/.claude/skills/agentic-loop/analytics/{loops.jsonl,summary.md}` (`loop-state.py done` / `block` also trigger this automatically).
