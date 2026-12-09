#!/usr/bin/env python3
"""Append one scalar-only line per Claude Code hook event to the project ledger.

Never raises, never prints anything the agent must read, always exits 0.
Whitelists scalar fields only — never prompt text, thinking text, diffs, or tool output.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _ledger import ensure_dir, resolve_dir, rotate  # noqa: E402

SCALAR_KEYS = (
    "hook_event_name", "session_id", "source", "reason", "trigger",
    "stop_hook_active", "cwd", "transcript_path", "permission_mode",
)


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except (ValueError, TypeError):
        return 0
    if not isinstance(payload, dict):
        return 0

    cwd = payload.get("cwd")
    try:
        d = ensure_dir(resolve_dir(cwd))
    except OSError:
        return 0

    event = {k: payload[k] for k in SCALAR_KEYS if k in payload}
    event["ts"] = time.time()

    evt_name = payload.get("hook_event_name", "")
    _sync_company_routing_on_session_start(evt_name)

    # SessionStart / any event carrying a transcript path: refresh session.json so
    # the reporter can find the live transcript without a hook of its own.
    tp = payload.get("transcript_path")
    if tp:
        try:
            (d / "session.json").write_text(json.dumps({
                "transcript_path": tp,
                "session_id": payload.get("session_id"),
                "cwd": cwd,
                "updated": time.time(),
            }, indent=2))
        except OSError:
            pass

    ledger = d / "events.jsonl"
    rotate(ledger)
    try:
        with ledger.open("a") as fh:
            fh.write(json.dumps(event, separators=(",", ":")) + "\n")
    except OSError:
        pass

    return 0


def _sync_company_routing_on_session_start(evt_name: str) -> None:
    """On SessionStart under a company profile (e.g. wb), refresh ~/.claude/agents/*.md for current MSK time."""
    try:
        from _ledger import claude_home_dir
        ch = claude_home_dir()
        comp_file = ch / "agentic-loop" / "company"
        if not comp_file.is_file():
            return
        company = comp_file.read_text().strip().lower()
        if company in ("", "default"):
            return
        rt_file = ch / "agentic-loop" / "runtime-routing.json"
        if evt_name != "SessionStart" and rt_file.is_file():
            return
        check_script = ch / "agentic-loop" / "bin" / "check-models.py"
        if not check_script.is_file():
            check_script = Path(__file__).resolve().parent.parent / "bin" / "check-models.py"
        if not check_script.is_file():
            return
        import importlib.util
        spec = importlib.util.spec_from_file_location("_check_models_hook", check_script)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        dt = mod.msk_now()
        win = mod.resolve_window("auto", dt)
        rpath = mod.routing_path_for(ch, company)
        if not rpath.is_file():
            return
        roles, _, efforts, agents, _ = mod.parse_routing_file(rpath, win)
        mod.sync_agents_for_window(ch, roles, efforts, agents)
        mod._write_runtime_state(ch, {
            "company": company,
            "session_start_window": win,
            "updated_at": dt.isoformat(timespec="seconds"),
        })
    except Exception:
        pass


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
