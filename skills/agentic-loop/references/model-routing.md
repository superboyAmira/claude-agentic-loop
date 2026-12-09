# Model routing (agentic-loop)

**This file is the only place that names models.** Every skill, agent prompt and the README refer
to a *role*; the Role map below resolves roles to models once. Models change every couple of
months; changing one means editing one line here.

To change a model:

1. Edit the Role map (and the Agent map if an agent changes role).
2. In the repo: `python3 bin/check-models.py --fix` - rewrites the `model:` and `effort:` lines of
   the pinned agents in `agents/*.md` (Claude Code needs literal values there, so they are
   generated from this map).
3. `./install.sh`.

`check-models.py` also fails when a skill, agent prompt or README line names a model outside this
file. `install.sh` warns on drift; `release.sh` refuses to release with drift.

## Role map

```text
# role              = model            effort   # used for
planner             = claude-opus-5-5  max      # parent for steps 0-2 (user switches with /model)
plan-reviewer       = claude-opus-5-5  max      # step 3 plan review
executor            = claude-opus-5-5  max      # step 4 task implementers, the fixer; parent in steps 3-10
reviewer            = claude-opus-5-5  max      # steps 5, 6, 8 reviewers
external-reviewer   = claude-fable-5-1          # step 7 adversarial review on a different model
cheap               = claude-opus-5-5  max      # step -1 markup bootstrap, step 9 docs/PR
```

The model column is a full model ID or an alias. The effort column is optional
(`low` | `medium` | `high` | `xhigh` | `max` or an integer); when present it becomes the pinned
agent's `effort:` frontmatter line, when absent the agent gets no `effort:` line.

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

## Steps -> roles

| Steps | Role | Mechanism |
|-------|------|-----------|
| **-1** | `cheap` | `agentic-loop-bootstrap` (pinned) — **always** in a subagent for context isolation, never inline |
| **0-2** | `planner` | Parent. The user runs `/model <planner>`; the loop asks for it at Step 0 |
| **3** | `plan-reviewer` | `agentic-loop-plan-review` (pinned) |
| **4** | `executor` | `agentic-loop-implementer` (pinned, one fresh subagent per task); `agentic-loop-fixer` (pinned) |
| **4.5** | - | `verify-gate.py`: no model involved (`agentic-loop-fixer` only on red repair) |
| **5-6, 8** | `reviewer` (+ `executor` fixer) | `agentic-loop-{quality,implementation,testing,documentation,simplification,smells}` (all pinned) |
| **7** | `external-reviewer` | `agentic-loop-external-review` (pinned) |
| **9** | `cheap` | `agentic-loop-docs` (pinned) for docs pass & PR draft; parent runs gate check, user confirmation, push & `gh pr create` |
| **10** | - | Parent handoff + `loop-state.py done` + `telemetry-report.py record-loop` |

When a skill says `model: <executor>`, the subagent should run the model the Role map gives for
that role. The `model` argument of the `Agent` tool takes aliases only (`opus`, `sonnet`, `haiku`,
`fable`), so it can pin neither a version nor an effort:

- if the parent already runs the role's model, omit `model`: the subagent then uses the default
  subagent model when one is configured, else the parent's model;
- otherwise pass the family alias (`opus` for `claude-opus-5-5`, `fable` for `claude-fable-5-1`)
  and say in the Stage report that the version and effort were not pinned.

## Can Claude Code switch models by itself?

| Layer | Can agent switch? | How |
|-------|-------------------|-----|
| **Parent chat** | **No** | User picks with `/model`. |
| **Subagents (`Agent` tool)** | **Yes** | `model` in `~/.claude/agents/*.md` frontmatter (alias, full model ID or `inherit`), or the `model` arg to the `Agent` tool (aliases only: `opus`, `sonnet`, `haiku`, `fable`). |
| **Effort** | **Pinned agents only** | `effort:` in `~/.claude/agents/*.md` frontmatter (`low` / `medium` / `high` / `xhigh` / `max` or an integer). The `Agent` tool call has no effort argument; the parent's effort is the user's session setting. |
| **Context window** | **No** | No per-call context-window knob for subagents. |

A running session keeps the agent definitions it loaded at start: after `check-models.py --fix` and
`./install.sh`, pinned agents change model only in a new session. Until then, pass the `model`
argument of the `Agent` tool (it overrides the frontmatter) and check the model in the Stage report
(`models_subagents`).

## Step 7 external-review caveat

The Cursor original routes Step 7 to a **different model family** (Gemini) for a genuinely
independent perspective. Claude Code only has Claude models, so `agentic-loop-external-review`
runs on the `external-reviewer` role, which the Role map points at a different Claude model than
the one that wrote and reviewed the code, with a strict "you did not write this code, be
adversarial" brief. It is still worth running - a fresh context on another model with an
adversarial brief catches real issues - but it is *not* a cross-vendor check. If another vendor's CLI is available, run it by hand on
`git diff <default>...HEAD` and feed its findings to the fixer as an extra pass. Whether step 7
earns its cost is exactly what the review-yield telemetry answers (`telemetry-report.py yield`).

## Parent gate for planning (steps 0-2)

If steps 0-2 (deep brainstorm / plan-make) are about to run, the parent is not on the `planner`
model, and the user has not explicitly opted in:

1. **Stop** before deep design / plan authoring (Step -1 bootstrap on `cheap` is fine).
2. Ask the user to run `/model <planner>`.
3. Do not silently continue deep planning on a smaller model.

Exceptions: `skip model gate`, `from-plan`, `review-only`, `resume` past step 2, `eval`.

## Steps 0-2: no subagent fan-out

| Allowed | Forbidden |
|---------|-----------|
| Parent (`planner`) tools: Read/Glob/Grep/Bash | `Agent` fan-out to "map the repo" during brainstorm/plan-make |
| Optional `Agent` on the `planner` model only, synthesized in the parent | Parallel research subagents on smaller models during 0-2 |
| `agentic-loop-plan-review` at step 3 | — |

Step **-1** is the exception: markup bootstrap **must** run in `agentic-loop-bootstrap` (`cheap`) so
repo scanning stays out of the parent context.

If a role's model is unavailable, announce the fallback and use the other model of the Role map
(`claude-opus-5-5` <-> `claude-fable-5-1`); only if both are unavailable, go down a tier.
