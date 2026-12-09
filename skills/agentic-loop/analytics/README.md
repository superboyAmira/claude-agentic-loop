# Skill-Level Anonymized Loop Analytics

This directory (`skills/agentic-loop/analytics/`, installed at
`~/.claude/skills/agentic-loop/analytics/`) stores **strictly anonymized** post-loop telemetry
collected across every project where `agentic-loop` runs.

Its purpose is to let you (or an AI agent optimizing this skill) inspect real loop bottlenecks —
wall times per step, verify-gate overhead, iteration cap pressure, subagent token shares, context
peaks, and reviewer acceptance rates — **directly inside the skill directory, without opening or
analyzing any working project repositories**.

## Runtime files (gitignored)

- `loops.jsonl` — one JSON object per loop run, upserted idempotently by opaque `run_id`.
- `summary.md` — auto-regenerated Markdown dashboard after every recorded loop, including
  per-step bottlenecks, cap pressure, reviewer yield, subagent cost share, ecosystem breakdown, and
  auto-detected optimization signals.

`install.sh` preserves existing `loops.jsonl` and `summary.md` across reinstalls and writes
`~/.claude/agentic-loop/.source-repo`, so completed loops mirror anonymized records into both
`~/.claude/skills/agentic-loop/analytics/` and this repo's `skills/agentic-loop/analytics/`.

## Privacy & anonymization contract (strict whitelist)

Every record is built via a scalar/enum whitelist in `hooks/_analytics.py`. The following are
**never** written here:

- project names, directory paths, git remotes, or branch names
- session slugs, transcript paths, or plan titles / paths
- touched file paths or package names
- custom verify commands or custom Makefile target names (normalized to `build | vet | typecheck | lint | test | other`)
- custom subagent names (normalized to `custom`) or MCP tool names (normalized to `mcp`)
- raw step-mark labels, finding summaries, rejection notes, or `blocked_reason` text

## When records are written

1. **Automatically** when `loop-state.py done` or `loop-state.py block` runs.
2. **Explicitly** at the end-of-loop analytics point (Step 10 handoff, or when stopping after
   `review-only` / `from-plan`):

```bash
T=~/.claude/agentic-loop/hooks/telemetry-report.py
python3 $T record-loop                    # upsert current loop's anonymized record + refresh summary.md
python3 $T record-loop --status stopped   # when the user stops cleanly before Step 10
```

Because records are keyed by `run_id` (a 12-char random hex ID stored in `.llm/loop-state.json`),
recording a blocked loop and later finishing and re-recording it updates the single entry in place
rather than double-counting.

## Inspecting analytics to optimize the skill

From anywhere (including this skill repository, with no working project open):

```bash
python3 ~/.claude/agentic-loop/hooks/telemetry-report.py analytics
python3 ~/.claude/agentic-loop/hooks/telemetry-report.py analytics --last 20
python3 ~/.claude/agentic-loop/hooks/telemetry-report.py analytics --since-version 1.1.1
python3 ~/.claude/agentic-loop/hooks/telemetry-report.py analytics --json
```

Or simply read `summary.md` and `loops.jsonl` directly in this folder.
