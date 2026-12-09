#!/usr/bin/env bash
# Install claude-agentic-loop skills + agents + scripts + telemetry hooks into
# ~/.claude (user-wide, available in every project).
#
#   ./install.sh                  # default Claude models, skills, agents, scripts, hooks
#   ./install.sh --company wb     # WB corporate routing (coder / coder-medium / coder-mini + MSK schedule)
#   ./install.sh --no-hooks       # skip the telemetry hooks
#   ./install.sh --uninstall      # remove everything this installer added
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
CLAUDE_HOME="${CLAUDE_HOME:-$HOME/.claude}"
DEST_SKILLS="$CLAUDE_HOME/skills"
DEST_AGENTS="$CLAUDE_HOME/agents"
DEST_HOOKS="$CLAUDE_HOME/agentic-loop/hooks"
DEST_BIN="$CLAUDE_HOME/agentic-loop/bin"
WITH_HOOKS=1
DO_UNINSTALL=0
COMPANY="default"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --no-hooks) WITH_HOOKS=0; shift ;;
    --uninstall) DO_UNINSTALL=1; shift ;;
    --company)
      [[ $# -ge 2 && -n "${2:-}" ]] || { echo "missing value for --company (e.g. --company wb)" >&2; exit 2; }
      COMPANY="$2"; shift 2 ;;
    --company=*)
      COMPANY="${1#--company=}"; shift ;;
    -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done

if [[ "$DO_UNINSTALL" -eq 0 && "$COMPANY" != "default" ]]; then
  COMPANY_ROUTING="$ROOT/skills/agentic-loop/references/model-routing.$COMPANY.md"
  if [[ ! -f "$COMPANY_ROUTING" ]]; then
    echo "unknown --company profile '$COMPANY' (missing: skills/agentic-loop/references/model-routing.$COMPANY.md)" >&2
    exit 2
  fi
fi

SKILLS=(
  agentic-loop
  agentic-loop-brainstorm
  agentic-loop-plan-make
  agentic-loop-plan-exec
  agentic-loop-review
  agentic-loop-docs-pr
)
AGENTS=(
  agentic-loop-bootstrap
  agentic-loop-plan-review
  agentic-loop-implementer
  agentic-loop-quality
  agentic-loop-implementation
  agentic-loop-testing
  agentic-loop-documentation
  agentic-loop-simplification
  agentic-loop-smells
  agentic-loop-fixer
  agentic-loop-external-review
  agentic-loop-docs
)

if [[ "$DO_UNINSTALL" -eq 1 ]]; then
  if [[ -f "$DEST_SKILLS/agentic-loop/analytics/loops.jsonl" ]]; then
    mkdir -p "$CLAUDE_HOME/agentic-loop/analytics"
    cp "$DEST_SKILLS/agentic-loop/analytics/loops.jsonl" "$CLAUDE_HOME/agentic-loop/analytics/"
    [[ -f "$DEST_SKILLS/agentic-loop/analytics/summary.md" ]] && \
      cp "$DEST_SKILLS/agentic-loop/analytics/summary.md" "$CLAUDE_HOME/agentic-loop/analytics/"
  fi
  echo "→ removing skills"
  for name in "${SKILLS[@]}"; do rm -rf "${DEST_SKILLS:?}/$name" && echo "  ✓ $name"; done
  echo "→ removing agents"
  for name in "${AGENTS[@]}"; do rm -f "$DEST_AGENTS/$name.md" && echo "  ✓ $name"; done
  if [[ -f "$DEST_HOOKS/merge-hooks.py" ]] && command -v python3 >/dev/null 2>&1; then
    echo "→ unwiring hooks"
    python3 "$DEST_HOOKS/merge-hooks.py" --target "$CLAUDE_HOME/settings.json" --uninstall || true
  fi
  rm -rf "${DEST_HOOKS:?}" "${DEST_BIN:?}" \
         "$CLAUDE_HOME/agentic-loop/VERSION" \
         "$CLAUDE_HOME/agentic-loop/.source-repo" \
         "$CLAUDE_HOME/agentic-loop/company" \
         "$CLAUDE_HOME/agentic-loop/runtime-routing.json"
  echo "Done. Kept your data: ~/.claude/agentic-loop/{telemetry,evals,analytics}/ and project .llm/ files."
  exit 0
fi

if command -v python3 >/dev/null 2>&1; then
  echo "→ model routing check"
  python3 "$ROOT/bin/check-models.py" --root "$ROOT" \
    || echo "  ! model-routing drift (see above) - installing anyway; fix with bin/check-models.py --fix" >&2
fi

mkdir -p "$DEST_SKILLS" "$DEST_AGENTS" "$DEST_HOOKS" "$DEST_BIN"

ANALYTICS_TMP=""
if [[ -f "$DEST_SKILLS/agentic-loop/analytics/loops.jsonl" ]] || [[ -f "$CLAUDE_HOME/agentic-loop/analytics/loops.jsonl" ]]; then
  ANALYTICS_TMP="$(mktemp -d)"
  if [[ -f "$CLAUDE_HOME/agentic-loop/analytics/loops.jsonl" ]]; then
    mkdir -p "$ANALYTICS_TMP/backup"
    cp "$CLAUDE_HOME/agentic-loop/analytics/loops.jsonl" "$ANALYTICS_TMP/backup/loops.jsonl"
    [[ -f "$CLAUDE_HOME/agentic-loop/analytics/summary.md" ]] && \
      cp "$CLAUDE_HOME/agentic-loop/analytics/summary.md" "$ANALYTICS_TMP/backup/summary.md"
  fi
  if [[ -f "$DEST_SKILLS/agentic-loop/analytics/loops.jsonl" ]]; then
    mkdir -p "$ANALYTICS_TMP/installed"
    cp "$DEST_SKILLS/agentic-loop/analytics/loops.jsonl" "$ANALYTICS_TMP/installed/loops.jsonl"
    [[ -f "$DEST_SKILLS/agentic-loop/analytics/summary.md" ]] && \
      cp "$DEST_SKILLS/agentic-loop/analytics/summary.md" "$ANALYTICS_TMP/installed/summary.md"
  fi
fi

echo "→ skills → $DEST_SKILLS"
for name in "${SKILLS[@]}"; do
  src="$ROOT/skills/$name"
  [[ -d "$src" ]] || { echo "missing: $src" >&2; exit 1; }
  rm -rf "${DEST_SKILLS:?}/$name"
  cp -R "$src" "$DEST_SKILLS/$name"
  echo "  ✓ $name"
done

if [[ -n "$ANALYTICS_TMP" ]]; then
  mkdir -p "$DEST_SKILLS/agentic-loop/analytics"
  if command -v python3 >/dev/null 2>&1; then
    python3 - "$ANALYTICS_TMP/backup" "$ANALYTICS_TMP/installed" "$DEST_SKILLS/agentic-loop/analytics" "$ROOT/hooks" <<'PY'
import json, sys
from pathlib import Path
bk_d, inst_d, dst_d, hooks_d = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
sys.path.insert(0, str(hooks_d))
from _analytics import _atomic_write_text, load_all_records, render_summary_md
from _ledger import ensure_analytics_dir
merged = load_all_records([bk_d, inst_d, dst_d])
if merged:
    ensure_analytics_dir(dst_d)
    _atomic_write_text(dst_d / "loops.jsonl", "".join(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n" for r in merged))
    _atomic_write_text(dst_d / "summary.md", render_summary_md(merged, include_evals=False))
PY
  else
    for fallback_src in "$ANALYTICS_TMP/backup" "$ANALYTICS_TMP/installed"; do
      [[ -f "$fallback_src/loops.jsonl" ]] && cp "$fallback_src/loops.jsonl" "$DEST_SKILLS/agentic-loop/analytics/loops.jsonl"
      [[ -f "$fallback_src/summary.md" ]] && cp "$fallback_src/summary.md" "$DEST_SKILLS/agentic-loop/analytics/summary.md"
    done
  fi
  rm -rf "$ANALYTICS_TMP"
fi

echo "→ agents → $DEST_AGENTS"
for name in "${AGENTS[@]}"; do
  src="$ROOT/agents/$name.md"
  [[ -f "$src" ]] || { echo "missing: $src" >&2; exit 1; }
  cp "$src" "$DEST_AGENTS/$name.md"
  echo "  ✓ $name"
done

echo "→ hooks → $DEST_HOOKS"
cp "$ROOT/hooks/telemetry-collect.sh" \
   "$ROOT/hooks/telemetry-collect.py" \
   "$ROOT/hooks/telemetry-report.py" \
   "$ROOT/hooks/merge-hooks.py" \
   "$ROOT/hooks/_ledger.py" \
   "$ROOT/hooks/_analytics.py" \
   "$ROOT/hooks/hooks.template.json" \
   "$DEST_HOOKS/"
chmod +x "$DEST_HOOKS/telemetry-collect.sh" "$DEST_HOOKS"/*.py

echo "→ scripts → $DEST_BIN"
cp "$ROOT/bin/_common.py" \
   "$ROOT/bin/verify-gate.py" \
   "$ROOT/bin/loop-state.py" \
   "$ROOT/bin/check-models.py" \
   "$ROOT/bin/eval.py" \
   "$ROOT/bin/loop-hud.mjs" \
   "$DEST_BIN/"
chmod +x "$DEST_BIN"/*.py "$DEST_BIN/loop-hud.mjs"
cp "$ROOT/VERSION" "$CLAUDE_HOME/agentic-loop/VERSION"
printf '%s\n' "$ROOT" > "$CLAUDE_HOME/agentic-loop/.source-repo"
printf '%s\n' "$COMPANY" > "$CLAUDE_HOME/agentic-loop/company"

if [[ "$COMPANY" != "default" ]]; then
  echo "→ activating company routing profile: $COMPANY"
  cp "$DEST_SKILLS/agentic-loop/references/model-routing.md" \
     "$DEST_SKILLS/agentic-loop/references/model-routing.default.md"
  cp "$ROOT/skills/agentic-loop/references/model-routing.$COMPANY.md" \
     "$DEST_SKILLS/agentic-loop/references/model-routing.md"
  rm -f "$DEST_SKILLS/agentic-loop/references/model-routing.$COMPANY.md"
else
  rm -f "$DEST_SKILLS/agentic-loop/references/model-routing.default.md" \
        "$CLAUDE_HOME/agentic-loop/runtime-routing.json"
fi

if command -v python3 >/dev/null 2>&1; then
  python3 "$DEST_BIN/check-models.py" --root "$CLAUDE_HOME" --company "$COMPANY" --fix \
    || echo "  ! model-routing warning in installed copy (see above) - continuing installation" >&2
fi

if [[ "$WITH_HOOKS" -eq 1 ]]; then
  if ! command -v python3 >/dev/null 2>&1; then
    echo "→ hook wiring skipped: python3 not found (collector still copied)" >&2
  else
    python3 "$DEST_HOOKS/merge-hooks.py" \
      --target "$CLAUDE_HOME/settings.json" \
      --command "bash $DEST_HOOKS/telemetry-collect.sh"
    echo "  ✓ telemetry collector active in every project"
  fi
else
  echo "→ hook wiring skipped (--no-hooks). Collector copied to $DEST_HOOKS"
  if [[ "$COMPANY" != "default" ]]; then
    echo "  ! warning: --no-hooks disables automatic SessionStart MSK window sync for --company $COMPANY" >&2
    echo "    run 'python3 $DEST_BIN/check-models.py --sync-session' manually across 10:00/19:00 MSK, or reinstall without --no-hooks" >&2
  fi
fi

cat <<EOF

Done. In any Claude Code session:

  /agentic-loop              full loop (or: full | from-plan | review-only | pr-only | resume)
  /agentic-loop-brainstorm   step 1 only
  /agentic-loop-plan-make    step 2 only
  /agentic-loop-plan-exec    steps 4-4.5 only
  /agentic-loop-review       steps 5-8 only
  /agentic-loop-docs-pr      step 9 only

Scripts: ~/.claude/agentic-loop/bin/{verify-gate,loop-state,check-models,eval}.py, loop-hud.mjs

Reload / restart Claude Code if the skills do not appear yet.
EOF
if [[ "$WITH_HOOKS" -eq 1 ]]; then
  echo
  echo "Telemetry check:  python3 $DEST_HOOKS/telemetry-report.py status"
fi
