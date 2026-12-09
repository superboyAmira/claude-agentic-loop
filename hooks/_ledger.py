"""Shared ledger-location logic for the agentic-loop telemetry collector + reporter."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

ROTATE_BYTES = 20 * 1024 * 1024


def _fallback_dir(base: Path) -> Path:
    h = hashlib.sha1(str(base.resolve()).encode()).hexdigest()[:12]
    name = base.name or "root"
    return claude_home_dir() / "agentic-loop" / "telemetry" / f"{name}-{h}"


def _migrate_fallback_ledger(base: Path, target: Path) -> None:
    """When .llm/ is created mid-loop (Step -1), carry over pre-.llm session.json & events.jsonl once."""
    fb = _fallback_dir(base)
    marker = fb / ".migrated"
    if not fb.is_dir() or marker.exists():
        return
    try:
        fb_sess = fb / "session.json"
        fb_evts = fb / "events.jsonl"
        if not fb_sess.is_file() and not fb_evts.is_file():
            return
        target.mkdir(parents=True, exist_ok=True)
        tgt_sess = target / "session.json"
        if fb_sess.is_file() and not tgt_sess.exists():
            tgt_sess.write_bytes(fb_sess.read_bytes())
        tgt_evts = target / "events.jsonl"
        if fb_evts.is_file():
            fb_text = fb_evts.read_text(errors="replace")
            if fb_text:
                existing = tgt_evts.read_text(errors="replace") if tgt_evts.is_file() else ""
                tmp = tgt_evts.with_name(f".{tgt_evts.name}.tmp-{os.getpid()}")
                tmp.write_text(fb_text + existing)
                os.replace(tmp, tgt_evts)
        marker.write_text(str(target) + "\n")
    except OSError:
        pass


def resolve_dir(cwd=None):
    """Where the telemetry ledger for this project lives.

    Priority:
      1. $CLAUDE_LOOP_TELEMETRY_DIR
      2. <cwd>/.llm/telemetry   (when <cwd>/.llm exists — Step -1 creates it)
      3. ~/.claude/agentic-loop/telemetry/<hash of cwd>
    """
    env = os.environ.get("CLAUDE_LOOP_TELEMETRY_DIR")
    if env:
        return Path(env).expanduser()

    base = Path(cwd) if cwd else Path.cwd()
    llm = base / ".llm"
    if llm.is_dir():
        target = llm / "telemetry"
        _migrate_fallback_ledger(base, target)
        return target

    return _fallback_dir(base)


def claude_home_dir() -> Path:
    home = os.environ.get("CLAUDE_HOME")
    return Path(home).expanduser() if home else Path.home() / ".claude"


def yield_path():
    """User-wide review-yield log: one line per reviewer invocation, across projects and runs."""
    return claude_home_dir() / "agentic-loop" / "telemetry" / "review-yield.jsonl"


def source_repo_marker() -> Path:
    """Written by install.sh so installed hooks can also mirror anonymized analytics to the skill repo."""
    return claude_home_dir() / "agentic-loop" / ".source-repo"


def analytics_dirs() -> list[Path]:
    """Skill-level directories holding anonymized cross-project loop analytics (loops.jsonl, summary.md).

    Priority / mirroring:
      1. $CLAUDE_LOOP_ANALYTICS_DIR (exclusive override, used for isolated tests)
      2. ~/.claude/skills/agentic-loop/analytics/ (installed skill directory)
      3. <repo>/skills/agentic-loop/analytics/ (via .source-repo marker or running from repo clone)
    """
    env = os.environ.get("CLAUDE_LOOP_ANALYTICS_DIR")
    if env:
        return [Path(env).expanduser()]

    candidates = []
    installed_skill = claude_home_dir() / "skills" / "agentic-loop"
    if installed_skill.is_dir():
        candidates.append(installed_skill / "analytics")

    marker = source_repo_marker()
    if marker.is_file():
        try:
            repo_root = Path(marker.read_text().strip()).expanduser()
            if (repo_root / "skills" / "agentic-loop").is_dir():
                candidates.append(repo_root / "skills" / "agentic-loop" / "analytics")
        except OSError:
            pass

    local_skill = Path(__file__).resolve().parent.parent / "skills" / "agentic-loop"
    if local_skill.is_dir():
        candidates.append(local_skill / "analytics")

    out, seen = [], set()
    for c in candidates:
        try:
            key = c.resolve()
        except OSError:
            key = c
        if key not in seen:
            seen.add(key)
            out.append(c)
    return out or [installed_skill / "analytics"]


def ensure_analytics_dir(d: Path) -> Path:
    d.mkdir(parents=True, exist_ok=True)
    gi = d / ".gitignore"
    if not gi.exists():
        try:
            gi.write_text("*.jsonl\n*.jsonl.*\nsummary.md\n.analytics.lock\n")
        except OSError:
            pass
    return d


def ensure_dir(d):
    d.mkdir(parents=True, exist_ok=True)
    gi = d / ".gitignore"
    if not gi.exists():
        try:
            gi.write_text("*\n")
        except OSError:
            pass
    return d


def rotate(path):
    try:
        if path.exists() and path.stat().st_size > ROTATE_BYTES:
            path.rename(path.with_suffix(path.suffix + ".1"))
    except OSError:
        pass
