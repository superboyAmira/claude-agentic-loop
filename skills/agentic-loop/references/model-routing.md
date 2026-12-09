# Model routing — Default profile

`model-routing*.md` are the only files that name concrete models; skills and agents refer to roles.

Profiles:
- `model-routing.md` — default (`./install.sh`)
- `model-routing.wb.md` — WB corporate gateway (`./install.sh --company wb`)

After editing a map: `python3 bin/check-models.py --fix && ./install.sh` (or `./install.sh --company wb`).

## Role map

```text
# role              = model                             effort   # 1M in / 128k out
planner             = claude-opus-5-5|claude-fable-5-2  high     # parent steps 0-2 (both accepted at Step 0)
plan-reviewer       = claude-opus-5-5                   high     # step 3
external-reviewer   = claude-opus-5-5                   high     # step 7
reviewer            = claude-sonnet-5-5                 medium   # steps 5, 6, 8
executor            = claude-sonnet-5-5                 medium   # step 4 implementer + fixer
cheap               = claude-haiku-5-5                  low      # step -1 bootstrap + step 9 docs
```

`modelA|modelB` sets `modelA` as primary while accepting either at the Step 0 parent model gate.

## Alias map

```text
claude-fable-5-2  = fable
claude-opus-5-5   = opus
claude-sonnet-5-5 = sonnet
claude-haiku-5-5  = haiku
```

## Agent map

```text
agentic-loop-bootstrap        -> cheap
agentic-loop-plan-review      -> plan-reviewer
agentic-loop-implementer      -> executor
agentic-loop-quality          -> reviewer
agentic-loop-implementation   -> reviewer
agentic-loop-testing          -> reviewer
agentic-loop-documentation    -> reviewer
agentic-loop-simplification   -> reviewer
agentic-loop-smells           -> reviewer
agentic-loop-fixer            -> executor
agentic-loop-external-review  -> external-reviewer
agentic-loop-docs             -> cheap
```

## Runtime rules

- **Step 0 parent gate (steps 0–2 only):** run `python3 ~/.claude/agentic-loop/bin/check-models.py --resolve --sync`. If the parent model is not in `parent_allowed_models`, stop and ask the user to run `/model claude-opus-5-5` (or `/model claude-fable-5-2`). Skip on `from-plan`, `review-only`, `pr-only`, `resume` past step 2, `eval`, or explicit user opt-out.
- **Pinned subagents:** `model:` and `effort:` are compiled into `~/.claude/agents/agentic-loop-*.md` frontmatter (reloaded on new Claude Code sessions). Omit `model` in `Agent` tool calls unless `check-models.py --resolve` returns a non-null `pass_model_override`.
