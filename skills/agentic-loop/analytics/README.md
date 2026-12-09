# Skill-Level Anonymized Loop Analytics

Stores strictly anonymized post-loop metrics across all projects (`~/.claude/skills/agentic-loop/analytics/` and mirrored to `skills/agentic-loop/analytics/` via `.source-repo`) so this skill can be tuned without accessing working repositories.

## Files (gitignored via `.gitignore`)

- `loops.jsonl` — one JSON object per loop run, upserted idempotently by random 12-char `run_id`.
- `summary.md` — auto-refreshed Markdown dashboard (per-step wall/token shares, verify-gate load, cap pressure, reviewer yield, subagent cost, ecosystem stats, auto-detected optimization signals).

**Strict whitelist (`hooks/_analytics.py`):** never records project names, paths, git remotes/branches, session slugs, plan text/paths, filenames, raw mark labels, custom commands/agents/MCP names, or finding text.

## Commands

Recorded automatically on `loop-state.py done` / `block` and explicitly at loop end:

```bash
T=~/.claude/agentic-loop/hooks/telemetry-report.py
python3 $T record-loop [--status stopped]
python3 $T analytics [--last 20] [--since-version 1.1.1] [--json]
```
