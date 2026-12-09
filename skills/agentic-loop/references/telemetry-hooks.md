# Telemetry hooks reference

Troubleshooting and storage reference (loaded only when `telemetry-report.py status` shows missing hooks or transcripts).

## Setup & verification

```bash
cd <claude-agentic-loop clone> && ./install.sh            # wires 5 hooks into ~/.claude/settings.json
python3 ~/.claude/agentic-loop/hooks/telemetry-report.py status
python3 ~/.claude/agentic-loop/hooks/merge-hooks.py --uninstall   # remove hook wiring only
```

## Ledger locations (all gitignored)

- `<project>/.llm/telemetry/{events.jsonl,session.json}` when `.llm/` exists; else `~/.claude/agentic-loop/telemetry/<project>-<hash>/` (overridable via `$CLAUDE_LOOP_TELEMETRY_DIR`).
- Reviewer yield log: `~/.claude/agentic-loop/telemetry/review-yield.jsonl`.
- Anonymized cross-project skill analytics: `~/.claude/skills/agentic-loop/analytics/{loops.jsonl,summary.md}` (mirrored to `<repo>/skills/agentic-loop/analytics/` via `.source-repo`; overridable via `$CLAUDE_LOOP_ANALYTICS_DIR`).

## Notes

- `telemetry-report.py` automatically collapses duplicate per-content-block rows by `message.id`, sums `input_tokens + cache_read_input_tokens + cache_creation_input_tokens`, scans `<session>/subagents/agent-*.jsonl`, and merges transcripts across resumed sessions.
- If `session.json` is missing or stale, send one prompt so `SessionStart` refreshes it; in headless/cloud environments without user hooks, report `tokens: n/a (hooks not loaded)`.
