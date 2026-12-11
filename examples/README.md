# Settings examples for running the loop

Snippets to merge into `~/.claude/settings.json` so `/agentic-loop` runs without
permission prompts. All personal paths are placeholders; nothing here is installed
by `install.sh` (permissions are user-specific, the installer only wires hooks).

## `settings-snippet.json` - manual mode (recommended)

The deterministic path. Merge the `permissions.allow` entries into your
`~/.claude/settings.json`:

- `Agent` - spawn the pinned `agentic-loop-*` subagents without prompts.
- `Bash(python3 ~/.claude/agentic-loop/bin/*)` / `hooks/*` - the loop's own scripts
  (`loop-state.py`, `verify-gate.py`, `check-models.py`, `telemetry-report.py`).
- `Bash(git diff|status|log|ls-files*)` - read-only git used by the orchestrator.
- `Edit(<WORK>/**)` / `Write(<WORK>/**)` - code and doc edits inside your workspace
  (replace `<WORK>` with your repos root, e.g. `~/work`).
- `Read(~/.claude/skills/**)` - the skill's `references/*.md` docs (model-routing,
  limits, context-discipline, stage-report), read at every step. Tilde form is used
  on purpose: it matches the form Claude Code documents for home-scoped rules.

Run the session in `manual` mode (Shift+Tab). Everything else (builds, tests, other
bash, commits, pushes) still prompts, which is intended: the loop's user gates ask
before push/PR anyway.

## `auto-mode-snippet.json` - optional, if you prefer auto mode

Prose rules for the auto-mode classifier (it reads natural language, not tool
patterns). Merge into `autoMode.allow` in `~/.claude/settings.json`, keeping
`"$defaults"`. Same effect zone as the manual rules, but the classifier still runs
on every call: transient errors ("Stage 2 classifier error", "no usable answer")
are infrastructure flakiness these rules do not fix - retry, or approve via
`/permissions` -> Recently blocked. Manual mode with the snippet above is the
deterministic option; this one is for people who want auto mode's smart blocking
elsewhere without it tripping on the loop.

## Notes

- Settings are read at session start; restart Claude Code after merging.
- `Read(~/.claude/skills/**)` is read-only; writing into the skills tree still
  prompts (only `sync-from-local.sh` should change it, via the maintainer flow).
- Deny rules in your settings always win over allow rules; keep secret-file denies
  (`.env`, `*.secret`) in place.