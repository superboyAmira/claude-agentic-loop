#!/usr/bin/env bash
# Pull your locally-installed copy (~/.claude/skills, ~/.claude/agents,
# ~/.claude/agentic-loop/{hooks,bin}) back into this repo, so edits you made
# while testing an installed skill/agent/script get published instead of lost.
#
# Mirror of the Cursor original's sync-from-local.sh. No path rewriting is
# needed here (unlike the Cursor version): every reference in these skill
# files is already the absolute ~/.claude/... path, so the file content is
# identical whether it lives in ~/.claude or in this repo.
#
#   ./sync-from-local.sh              # stage changes, show diff, ask before commit
#   ./sync-from-local.sh --commit "msg"   # stage + commit with this message
#   ./sync-from-local.sh --commit "msg" --push   # also push to origin
#   ./sync-from-local.sh --dry-run    # show what would change, touch nothing
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
CLAUDE_HOME="${CLAUDE_HOME:-$HOME/.claude}"
SRC_SKILLS="$CLAUDE_HOME/skills"
SRC_AGENTS="$CLAUDE_HOME/agents"
SRC_HOOKS="$CLAUDE_HOME/agentic-loop/hooks"
SRC_BIN="$CLAUDE_HOME/agentic-loop/bin"

DRY_RUN=0
COMMIT_MSG=""
DO_PUSH=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=1; shift ;;
    --commit) COMMIT_MSG="${2:-}"; shift 2 ;;
    --push) DO_PUSH=1; shift ;;
    -h|--help) sed -n '2,14p' "$0"; exit 0 ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done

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
HOOK_FILES=(
  telemetry-collect.sh
  telemetry-collect.py
  telemetry-report.py
  merge-hooks.py
  _ledger.py
  _analytics.py
  hooks.template.json
)
BIN_FILES=(
  _common.py
  verify-gate.py
  loop-state.py
  check-models.py
  eval.py
  loop-hud.mjs
)

INSTALLED_COMPANY="default"
if [[ -f "$CLAUDE_HOME/agentic-loop/company" ]]; then
  INSTALLED_COMPANY="$(tr -d '[:space:]' < "$CLAUDE_HOME/agentic-loop/company")"
  [[ -z "$INSTALLED_COMPANY" ]] && INSTALLED_COMPANY="default"
fi

RSYNC_FLAGS=(-a -c --delete --exclude='analytics/*.jsonl*' --exclude='analytics/summary.md' --exclude='analytics/.analytics.lock' --exclude='references/model-routing.default.md')
if [[ "$INSTALLED_COMPANY" != "default" ]]; then
  # When ~/.claude uses a company profile (e.g. wb), its active model-routing.md is the company copy.
  RSYNC_FLAGS+=(--exclude='references/model-routing.md' --exclude="references/model-routing.$INSTALLED_COMPANY.md")
fi
[[ "$DRY_RUN" -eq 1 ]] && RSYNC_FLAGS+=(--dry-run -i)

echo "→ pulling installed copy from $CLAUDE_HOME (profile: $INSTALLED_COMPANY)"

missing=0
for name in "${SKILLS[@]}"; do
  if [[ ! -d "$SRC_SKILLS/$name" ]]; then
    echo "  ! not installed, skipping: skills/$name" >&2
    missing=1
    continue
  fi
  if [[ "$DRY_RUN" -eq 1 ]]; then
    out="$(rsync "${RSYNC_FLAGS[@]}" "$SRC_SKILLS/$name/" "$ROOT/skills/$name/" | grep -v '/$' || true)"
    [[ -n "$out" ]] && echo "$out" | sed "s|^|  would update: skills/$name/|"
  else
    rsync "${RSYNC_FLAGS[@]}" "$SRC_SKILLS/$name/" "$ROOT/skills/$name/" >/dev/null
  fi
done

if [[ "$INSTALLED_COMPANY" != "default" && -f "$SRC_SKILLS/agentic-loop/references/model-routing.md" ]]; then
  COMPANY_DST="$ROOT/skills/agentic-loop/references/model-routing.$INSTALLED_COMPANY.md"
  if [[ "$DRY_RUN" -eq 1 ]]; then
    diff -q "$SRC_SKILLS/agentic-loop/references/model-routing.md" "$COMPANY_DST" >/dev/null 2>&1 \
      || echo "  would update: skills/agentic-loop/references/model-routing.$INSTALLED_COMPANY.md"
  else
    cp "$SRC_SKILLS/agentic-loop/references/model-routing.md" "$COMPANY_DST"
  fi
fi

if [[ "$DRY_RUN" -eq 0 ]] && [[ -f "$SRC_SKILLS/agentic-loop/analytics/loops.jsonl" ]] && command -v python3 >/dev/null 2>&1; then
  python3 - "$SRC_SKILLS/agentic-loop/analytics" "$ROOT/skills/agentic-loop/analytics" "$ROOT/hooks" <<'PY'
import json, sys
from pathlib import Path
src_d, dst_d, hooks_d = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, str(hooks_d))
from _analytics import _atomic_write_text, load_all_records, render_summary_md
from _ledger import ensure_analytics_dir
merged = load_all_records([dst_d, src_d])
if merged:
    ensure_analytics_dir(dst_d)
    _atomic_write_text(dst_d / "loops.jsonl", "".join(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n" for r in merged))
    _atomic_write_text(dst_d / "summary.md", render_summary_md(merged, include_evals=False))
PY
fi

for name in "${AGENTS[@]}"; do
  if [[ ! -f "$SRC_AGENTS/$name.md" ]]; then
    echo "  ! not installed, skipping: agents/$name.md" >&2
    missing=1
    continue
  fi
  if [[ "$DRY_RUN" -eq 1 ]]; then
    diff -q "$SRC_AGENTS/$name.md" "$ROOT/agents/$name.md" >/dev/null 2>&1 || echo "  would update: agents/$name.md"
  else
    cp "$SRC_AGENTS/$name.md" "$ROOT/agents/$name.md"
  fi
done

if [[ "$DRY_RUN" -eq 0 && "$INSTALLED_COMPANY" != "default" ]] && command -v python3 >/dev/null 2>&1; then
  # Keep prompt body edits from ~/.claude/agents, while restoring default profile frontmatter in the repo.
  python3 "$ROOT/bin/check-models.py" --root "$ROOT" --company default --fix >/dev/null
fi

for f in "${HOOK_FILES[@]}"; do
  if [[ ! -f "$SRC_HOOKS/$f" ]]; then
    echo "  ! not installed, skipping: hooks/$f" >&2
    missing=1
    continue
  fi
  if [[ "$DRY_RUN" -eq 1 ]]; then
    diff -q "$SRC_HOOKS/$f" "$ROOT/hooks/$f" >/dev/null 2>&1 || echo "  would update: hooks/$f"
  else
    cp "$SRC_HOOKS/$f" "$ROOT/hooks/$f"
  fi
done

for f in "${BIN_FILES[@]}"; do
  if [[ ! -f "$SRC_BIN/$f" ]]; then
    echo "  ! not installed, skipping: bin/$f" >&2
    missing=1
    continue
  fi
  if [[ "$DRY_RUN" -eq 1 ]]; then
    diff -q "$SRC_BIN/$f" "$ROOT/bin/$f" >/dev/null 2>&1 || echo "  would update: bin/$f"
  else
    cp "$SRC_BIN/$f" "$ROOT/bin/$f"
  fi
done

if [[ "$missing" -eq 1 ]]; then
  echo "  (some pieces aren't installed locally — run ./install.sh first if that's unexpected)" >&2
fi

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "→ dry run only, nothing written"
  exit 0
fi

cd "$ROOT"
CHANGED="$(git status --porcelain -- skills agents hooks bin)"
if [[ -z "$CHANGED" ]]; then
  echo "→ no changes — installed copy already matches the repo"
  exit 0
fi

echo
echo "→ changes pulled in:"
echo "$CHANGED"

git add skills agents hooks bin

if ! python3 bin/check-models.py --root "$ROOT"; then
  echo "  ! model-routing drift pulled in - fix with: python3 bin/check-models.py --fix" >&2
fi

echo
echo "→ diff summary:"
git --no-pager diff --cached --stat -- skills agents hooks bin

if [[ -z "$COMMIT_MSG" ]]; then
  echo
  echo "Staged but not committed. Review with 'git diff --cached', then:"
  echo "  git commit -m 'your message'"
  echo "  git push"
  exit 0
fi

git commit -m "$COMMIT_MSG"
echo "→ committed: $COMMIT_MSG"

if [[ "$DO_PUSH" -eq 1 ]]; then
  git push
  echo "→ pushed to $(git remote get-url origin)"
else
  echo "→ not pushed. Run: git push"
fi
