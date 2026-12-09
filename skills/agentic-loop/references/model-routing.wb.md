# Model routing — WB profile (`./install.sh --company wb`)

Installed as `~/.claude/skills/agentic-loop/references/model-routing.md` when `--company wb` is used.

## Role map

```text
# role              = model                        effort   # context (in/out)
planner             = msk(coder-medium, coder)     high     # 524k/16k peak | 512k/16k offpeak · parent steps 0-2
plan-reviewer       = msk(coder-medium, coder)     high     # 524k/16k peak | 512k/16k offpeak · step 3
external-reviewer   = msk(coder-medium, coder)     high     # 524k/16k peak | 512k/16k offpeak · step 7
reviewer            = coder-medium                 medium   # 524k/16k · steps 5, 6, 8
executor            = coder-mini                   medium   # 256k/16k · step 4 implementer + fixer
cheap               = coder-mini                   low      # 256k/16k · step -1 bootstrap + step 9 docs
```

`msk(peak, offpeak)` resolves by `Europe/Moscow` (`UTC+3`):
- **Peak (`coder-medium`):** Mon–Fri `10:00–19:00` MSK.
- **Off-peak (`coder`):** `19:00–10:00` MSK and Sat–Sun (4x RPM, `coder` open on base token).
- Override: `CLAUDE_LOOP_WB_WINDOW=offpeak|peak|auto` (default `auto`).

## Alias map

Matches `ANTHROPIC_DEFAULT_{FABLE,OPUS,SONNET}_MODEL` for live mid-session `Agent(model=...)` overrides:

```text
coder        = fable
coder-medium = opus
coder-mini   = sonnet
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

- **`SessionStart` hook** records the boot window per `session_id` in `~/.claude/agentic-loop/runtime-routing.json` (before rewriting) and refreshes `model:` in `~/.claude/agents/*.md` for the current MSK window so parallel sessions never clobber each other.
- **Before Step 0, Step 3, and Step 7**, run `python3 ~/.claude/agentic-loop/bin/check-models.py --resolve --sync` (auto-detects `~/.claude` root and active `session_id`):
  - Step 0 (when steps 0–2 run): parent must match `parent_allowed_models` (`/model coder` off-peak, `/model coder-medium` peak).
  - Steps 3 & 7: omit `model` on `Agent` calls when `pass_model_override` is `null`; pass `model: <pass_model_override>` (`fable` or `opus`) if the session crossed `10:00`/`19:00` MSK without restart.
- **16k max output limit:** all three WB models cap output at `16k` tokens — prefer targeted `Edit` over large full-file `Write` calls.
