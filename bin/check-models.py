#!/usr/bin/env python3
"""Keep model routing in one place: skills/agentic-loop/references/model-routing*.md.

Profiles:
  - default: skills/agentic-loop/references/model-routing.md
  - wb:      skills/agentic-loop/references/model-routing.wb.md (installed via `./install.sh --company wb`)

Supports static models (`claude-sonnet-5-5`), multi-allowed parent models (`claude-opus-5-5|claude-fable-5-2`),
and Moscow-time dynamic models (`msk(coder-medium, coder)`: weekdays 10:00-19:00 MSK -> peak model,
19:00-10:00 MSK & weekends -> off-peak model).

Commands:
  check-models.py                          report drift, exit 1 if any
  check-models.py --fix                    rewrite agents/*.md `model:` / `effort:` from the role map
  check-models.py --company wb --fix       compile agents/*.md using the WB profile
  check-models.py --resolve [--sync]       print live runtime routing JSON (incl. mid-session MSK override)
  check-models.py --sync-session           SessionStart hook entrypoint: refresh installed agents for current MSK time
  check-models.py --print                  print resolved role/agent maps as JSON
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REF_DIR = Path("skills") / "agentic-loop" / "references"
ROUTING_DEFAULT = REF_DIR / "model-routing.md"
MSK_TZ = timezone(timedelta(hours=3), name="MSK")
SESSION_TTL_DAYS = 7


def default_root() -> Path:
    """Resolve skill-pack root in both repo layout and installed ~/.claude layout."""
    here = Path(__file__).resolve().parent
    parent = here.parent
    if parent.name == "agentic-loop" and (parent.parent / REF_DIR).is_dir():
        return parent.parent
    return parent

MODEL_WORDS = re.compile(
    r"\b(opus|sonnet|haiku|fable|gemini|grok|codex|gpt-[\w.]+|coder(?:-(?:mini|medium))?)\b",
    re.IGNORECASE,
)
ROLE_LINE = re.compile(r"^([a-z][a-z-]*)\s*=\s*(msk\([^)]+\)|\S+)(?:\s+(\S+))?\s*$")
ALIAS_LINE = re.compile(r"^(\S+)\s*=\s*(opus|sonnet|haiku|fable)\s*$")
AGENT_LINE = re.compile(r"^(agentic-loop-[a-z-]+)\s*->\s*([a-z][a-z-]*)")
MSK_EXPR = re.compile(r"^msk\(\s*([^,\s]+)\s*,\s*([^,\s]+)\s*\)$")
FM_MODEL = re.compile(r"^model:\s*(\S+)\s*$")
FM_EFFORT = re.compile(r"^effort:\s*(\S+)\s*$")
EFFORTS = {"low", "medium", "high", "xhigh", "max"}
EXEMPT = "<!-- models-ok -->"


def msk_now(at_msk: str | None = None) -> datetime:
    if at_msk:
        dt = datetime.fromisoformat(at_msk.replace("Z", "+00:00"))
        return dt.replace(tzinfo=MSK_TZ) if dt.tzinfo is None else dt.astimezone(MSK_TZ)
    return datetime.now(MSK_TZ)


def resolve_window(window_arg: str = "auto", dt_msk: datetime | None = None) -> str:
    mode = (window_arg or "auto").strip().lower()
    if mode == "auto":
        mode = os.environ.get("CLAUDE_LOOP_WB_WINDOW", "auto").strip().lower() or "auto"
    if mode in ("peak", "offpeak"):
        return mode
    dt = dt_msk or msk_now()
    if dt.weekday() < 5 and 10 <= dt.hour < 19:
        return "peak"
    return "offpeak"


def detect_company(root: Path, company_arg: str | None) -> str:
    if company_arg and company_arg != "auto":
        return company_arg.strip().lower()
    marker = root / "agentic-loop" / "company"
    if marker.is_file():
        try:
            val = marker.read_text().strip().lower()
            if val:
                return val
        except OSError:
            pass
    return "default"


def routing_path_for(root: Path, company: str) -> Path:
    if company in ("default", ""):
        return root / ROUTING_DEFAULT
    cand = root / REF_DIR / f"model-routing.{company}.md"
    # In an installed ~/.claude layout, install.sh also copies model-routing.<company>.md onto model-routing.md;
    # prefer model-routing.md if the user edited the installed active file directly, unless running in the repo.
    if (root / "agentic-loop" / "company").is_file() and (root / ROUTING_DEFAULT).is_file():
        return root / ROUTING_DEFAULT
    return cand


def fenced_block(text: str, heading: str) -> list[str]:
    """Lines of the first ``` block after the given '## heading'."""
    lines = text.splitlines()
    try:
        start = next(i for i, ln in enumerate(lines) if ln.strip().lower() == heading.lower())
    except StopIteration:
        return []
    out, inside = [], False
    for line in lines[start + 1:]:
        if line.startswith("```"):
            if inside:
                break
            inside = True
            continue
        if inside:
            out.append(line.split("#", 1)[0].strip())
        elif line.startswith("## "):
            break
    return [ln for ln in out if ln]


def parse_model_expr(expr: str, window: str) -> dict:
    m = MSK_EXPR.match(expr.strip())
    if m:
        peak_m, offpeak_m = m.group(1), m.group(2)
        active = peak_m if window == "peak" else offpeak_m
        allowed = [peak_m] if window == "peak" else [offpeak_m, peak_m]
        return {
            "expr": expr.strip(),
            "active": active,
            "allowed": allowed,
            "variants": [peak_m, offpeak_m],
            "dynamic": True,
        }
    parts = [p.strip() for p in expr.split("|") if p.strip()]
    return {
        "expr": expr.strip(),
        "active": parts[0],
        "allowed": parts,
        "variants": parts,
        "dynamic": False,
    }


def _infer_alias(model_id: str, aliases: dict[str, str]) -> str | None:
    if model_id in aliases:
        return aliases[model_id]
    low = model_id.lower()
    for fam in ("fable", "opus", "sonnet", "haiku"):
        if fam in low:
            return fam
    return None


def parse_routing_file(path: Path, window: str) -> tuple[dict, dict, dict, dict, dict]:
    """Return (roles_active, roles_meta, efforts, agents, aliases)."""
    text = path.read_text()
    role_matches = [m for m in map(ROLE_LINE.match, fenced_block(text, "## Role map")) if m]
    roles_meta = {m.group(1): parse_model_expr(m.group(2), window) for m in role_matches}
    roles_active = {k: v["active"] for k, v in roles_meta.items()}
    efforts = {m.group(1): m.group(3) for m in role_matches}
    agents = dict(m.groups() for m in map(AGENT_LINE.match, fenced_block(text, "## Agent map")) if m)
    aliases = dict(m.groups() for m in map(ALIAS_LINE.match, fenced_block(text, "## Alias map")) if m)
    return roles_active, roles_meta, efforts, agents, aliases


def valid_effort(value) -> bool:
    return value is None or value in EFFORTS or value.isdigit()


def frontmatter_lines(path: Path):
    """Return (lines, model line index, model, effort line index, effort, closing '---' index)."""
    lines = path.read_text().splitlines()
    m_idx = m_val = e_idx = e_val = end = None
    if not lines or lines[0].strip() != "---":
        return lines, m_idx, m_val, e_idx, e_val, end
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            end = i
            break
        m = FM_MODEL.match(line)
        if m:
            m_idx, m_val = i, m.group(1)
            continue
        m = FM_EFFORT.match(line)
        if m:
            e_idx, e_val = i, m.group(1)
    return lines, m_idx, m_val, e_idx, e_val, end


def fix_frontmatter(path: Path, model: str, effort) -> bool:
    """Rewrite the `model:` / `effort:` lines; False when the file has no frontmatter."""
    lines, m_idx, _, e_idx, _, end = frontmatter_lines(path)
    if end is None:
        return False
    if m_idx is None:
        lines.insert(end, f"model: {model}")
        m_idx = end
        e_idx = e_idx + 1 if e_idx is not None and e_idx >= end else e_idx
    else:
        lines[m_idx] = f"model: {model}"
    if effort is None and e_idx is not None:
        del lines[e_idx]
    elif effort is not None and e_idx is not None:
        lines[e_idx] = f"effort: {effort}"
    elif effort is not None:
        lines.insert(m_idx + 1, f"effort: {effort}")
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    tmp.write_text("\n".join(lines) + "\n")
    os.replace(tmp, path)
    return True


def _runtime_state_path(root: Path) -> Path | None:
    d = root / "agentic-loop"
    return (d / "runtime-routing.json") if d.is_dir() else None


def _read_runtime_state(root: Path) -> dict:
    p = _runtime_state_path(root)
    if p and p.is_file():
        try:
            data = json.loads(p.read_text())
            if isinstance(data, dict):
                return data
        except (OSError, ValueError):
            pass
    return {}


def _write_runtime_state(root: Path, data: dict) -> None:
    p = _runtime_state_path(root)
    if not p:
        return
    try:
        tmp = p.with_name(f".{p.name}.tmp-{os.getpid()}")
        tmp.write_text(json.dumps(data, indent=2) + "\n")
        os.replace(tmp, p)
    except OSError:
        pass


def detect_agents_window(root: Path, roles_meta: dict, agents: dict) -> str | None:
    """Infer which MSK window ('peak' or 'offpeak') the on-disk agents/*.md are currently pinned to."""
    for agent, role in agents.items():
        meta = roles_meta.get(role)
        if not meta or not meta.get("dynamic"):
            continue
        path = root / "agents" / f"{agent}.md"
        if not path.is_file():
            continue
        _, _, cur_m, _, _, end = frontmatter_lines(path)
        if end is None or not cur_m:
            continue
        variants = meta.get("variants") or []
        if len(variants) == 2:
            if cur_m == variants[0]:
                return "peak"
            if cur_m == variants[1]:
                return "offpeak"
    return None


def _prune_sessions(sessions: dict, now_dt: datetime) -> dict:
    cutoff = now_dt - timedelta(days=SESSION_TTL_DAYS)
    kept = {}
    for sid, info in sessions.items():
        if not isinstance(info, dict):
            continue
        ts_raw = info.get("updated_at")
        if ts_raw:
            try:
                dt = datetime.fromisoformat(str(ts_raw).replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=MSK_TZ)
                if dt < cutoff:
                    continue
            except ValueError:
                pass
        kept[sid] = info
    return kept


def sync_session_state(
    root: Path,
    company: str,
    window: str,
    dt_msk: datetime,
    roles_active: dict,
    roles_meta: dict,
    efforts: dict,
    agents: dict,
    session_id: str | None = None,
) -> list[str]:
    """Record the window this session booted with, then sync agents/*.md for future sessions.

    Capturing on-disk window *before* rewriting agents/*.md handles both startup orders:
    if Claude Code cached agents before SessionStart ran, `start_window` reflects what the
    live session actually loaded so `--resolve` emits `pass_model_override`.
    """
    boot_window = detect_agents_window(root, roles_meta, agents) or window
    changed = sync_agents_for_window(root, roles_active, efforts, agents)
    rt = _read_runtime_state(root)
    sessions = _prune_sessions(rt.get("sessions") if isinstance(rt.get("sessions"), dict) else {}, dt_msk)
    iso_now = dt_msk.isoformat(timespec="seconds")
    if session_id:
        sessions[str(session_id)] = {
            "company": company,
            "start_window": boot_window,
            "updated_at": iso_now,
        }
    _write_runtime_state(root, {
        "company": company,
        "session_start_window": boot_window,
        "updated_at": iso_now,
        "sessions": sessions,
    })
    return changed


def _infer_current_session_id() -> str | None:
    """Best-effort: read the active project's session_id from its telemetry ledger."""
    try:
        hooks_dir = Path(__file__).resolve().parent.parent / "hooks"
        if hooks_dir.is_dir() and str(hooks_dir) not in sys.path:
            sys.path.insert(0, str(hooks_dir))
        from _ledger import resolve_dir  # noqa: E402
        sess_file = resolve_dir(None) / "session.json"
        if sess_file.is_file():
            data = json.loads(sess_file.read_text())
            sid = data.get("session_id")
            if sid:
                return str(sid)
    except Exception:
        pass
    return None


def sync_agents_for_window(root: Path, roles_active: dict, efforts: dict, agents: dict) -> list[str]:
    changed = []
    for agent, role in agents.items():
        if role not in roles_active:
            continue
        path = root / "agents" / f"{agent}.md"
        if not path.is_file():
            continue
        _, _, cur_m, _, cur_e, end = frontmatter_lines(path)
        want_m, want_e = roles_active[role], efforts.get(role)
        if end is not None and (cur_m != want_m or cur_e != want_e):
            if fix_frontmatter(path, want_m, want_e):
                changed.append(f"{agent}: {cur_m}/{cur_e} -> {want_m}/{want_e}")
    return changed


def scan_mentions(root: Path) -> list[str]:
    files = sorted((root / "skills").glob("agentic-loop*/**/*.md"))
    files += sorted((root / "agents").glob("agentic-loop-*.md"))
    if (root / "README.md").exists():
        files.append(root / "README.md")
    problems = []
    for f in files:
        if f.parent.name == "references" and f.name.startswith("model-routing"):
            continue
        if f.parent.name == "analytics" and f.name != "README.md":
            continue
        in_fm = f.parent.name == "agents"
        for n, line in enumerate(f.read_text().splitlines(), start=1):
            if in_fm and n > 1 and line.strip() == "---":
                in_fm = False
                continue
            if in_fm or EXEMPT in line:
                continue
            m = MODEL_WORDS.search(line)
            if m:
                problems.append(
                    f"{f.relative_to(root)}:{n}: names model '{m.group(0)}' - "
                    f"refer to a role from model-routing.md instead"
                )
    return problems


def validate_profile_file(root: Path, rpath: Path, window: str) -> list[str]:
    problems = []
    roles, roles_meta, efforts, agents, aliases = parse_routing_file(rpath, window)
    rel = rpath.relative_to(root)
    if not roles or not agents:
        problems.append(f"{rel}: could not parse '## Role map' / '## Agent map' blocks")
        return problems
    for role, effort in efforts.items():
        if not valid_effort(effort):
            problems.append(f"{rel}: role '{role}' has invalid effort '{effort}' (one of {sorted(EFFORTS)} or an integer)")
    for role, meta in roles_meta.items():
        if meta.get("dynamic"):
            for variant in meta.get("variants") or []:
                if _infer_alias(variant, aliases) is None:
                    problems.append(
                        f"{rel}: dynamic role '{role}' model '{variant}' has no alias in '## Alias map' "
                        f"(needed for mid-session Agent(model=...) override)"
                    )
    for agent, role in agents.items():
        if role not in roles:
            problems.append(f"{rel}: agent {agent} uses unknown role '{role}'")
        if not (root / "agents" / f"{agent}.md").exists():
            problems.append(f"{rel}: agents/{agent}.md missing (listed in agent map)")
    for path in sorted((root / "agents").glob("agentic-loop-*.md")):
        if path.stem not in agents:
            problems.append(f"{rel}: agents/{path.name} not listed in agent map")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(prog="check-models.py")
    ap.add_argument("--root", default=str(default_root()))
    ap.add_argument("--company", default="auto", help="routing profile: default | wb | auto")
    ap.add_argument("--window", default="auto", choices=("auto", "peak", "offpeak"),
                    help="MSK schedule window override for dynamic roles")
    ap.add_argument("--at-msk", default=None, help="ISO timestamp in MSK for testing schedule resolution")
    ap.add_argument("--session-id", default=None, help="Claude Code session_id for per-session window tracking")
    ap.add_argument("--fix", action="store_true", help="rewrite agents/*.md model/effort lines")
    ap.add_argument("--resolve", action="store_true", help="print live runtime routing JSON (incl. mid-session overrides)")
    ap.add_argument("--sync", action="store_true", help="with --resolve: update agents/*.md for future sessions without resetting session_start_window")
    ap.add_argument("--sync-session", action="store_true", help="SessionStart hook: sync agents/*.md and record session_start_window")
    ap.add_argument("--print", dest="show", action="store_true")
    args = ap.parse_args()

    root = Path(args.root).expanduser().resolve()
    company = detect_company(root, args.company)
    rpath = routing_path_for(root, company)
    if not rpath.exists():
        available = ["default"] + sorted(
            p.name[len("model-routing."):-len(".md")]
            for p in (root / REF_DIR).glob("model-routing.*.md")
            if p.name != "model-routing.default.md"
        )
        print(f"! routing profile '{company}' not found ({rpath}); available: {available}", file=sys.stderr)
        return 2

    dt_msk = msk_now(args.at_msk)
    window = resolve_window(args.window, dt_msk)
    roles, roles_meta, efforts, agents, aliases = parse_routing_file(rpath, window)

    if args.sync_session:
        sync_session_state(root, company, window, dt_msk, roles, roles_meta, efforts, agents, args.session_id)
        return 0

    if args.resolve:
        rt = _read_runtime_state(root)
        sid = args.session_id or _infer_current_session_id()
        start_win = None
        sessions = rt.get("sessions") if isinstance(rt.get("sessions"), dict) else {}
        if sid and sid in sessions and isinstance(sessions[sid], dict):
            s_entry = sessions[sid]
            if s_entry.get("company") in (None, company):
                start_win = s_entry.get("start_window")
        if start_win is None and rt.get("company") == company:
            start_win = rt.get("session_start_window")
        has_dynamic = any(v["dynamic"] for v in roles_meta.values())
        changed_mid = bool(has_dynamic and start_win and start_win != window)
        if args.sync:
            sync_agents_for_window(root, roles, efforts, agents)
        roles_out = {}
        for rname, meta in roles_meta.items():
            act = meta["active"]
            alias = _infer_alias(act, aliases)
            roles_out[rname] = {
                "model": act,
                "allowed_models": meta["allowed"],
                "effort": efforts.get(rname),
                "dynamic": meta["dynamic"],
                "alias": alias,
                "pass_model_override": alias if (changed_mid and meta["dynamic"]) else None,
            }
        planner_meta = roles_meta.get("planner", {"allowed": []})
        out = {
            "company": company,
            "msk_time": dt_msk.isoformat(timespec="seconds"),
            "window": window if has_dynamic else "static",
            "session_id": sid,
            "session_start_window": start_win,
            "window_changed_mid_session": changed_mid,
            "parent_allowed_models": planner_meta["allowed"],
            "roles": roles_out,
        }
        print(json.dumps(out, indent=2))
        return 0

    if args.show:
        print(json.dumps({
            "company": company,
            "window": window,
            "msk_time": dt_msk.isoformat(timespec="seconds"),
            "roles": roles,
            "efforts": efforts,
            "aliases": aliases,
            "agents": agents,
        }, indent=2))
        return 0

    problems = validate_profile_file(root, rpath, window)
    # In the git repo on default check, also validate every companion model-routing.<company>.md profile
    if company == "default" and not (root / "agentic-loop" / "company").is_file():
        for extra in sorted((root / REF_DIR).glob("model-routing.*.md")):
            if extra.name != "model-routing.default.md":
                problems += validate_profile_file(root, extra, window)

    for agent, role in agents.items():
        if role not in roles:
            continue
        path = root / "agents" / f"{agent}.md"
        if not path.exists():
            continue
        _, m_idx, model, _, effort, end = frontmatter_lines(path)
        want_model, want_effort = roles[role], efforts[role]
        allowed_variants = roles_meta[role]["variants"]
        # Without --fix, a dynamic role in an installed layout passes if pinned to current window's model
        if model == want_model and effort == want_effort:
            continue
        if args.fix and fix_frontmatter(path, want_model, want_effort):
            print(f"fixed agents/{agent}.md: model {model} -> {want_model}, "
                  f"effort {effort} -> {want_effort} (role {role}, profile {company})")
            continue
        if end is None:
            problems.append(f"agents/{agent}.md: no frontmatter")
            continue
        if model != want_model:
            note = f" (dynamic variants: {allowed_variants}, current MSK window={window})" if roles_meta[role]["dynamic"] else ""
            problems.append(
                f"agents/{agent}.md: model is '{model}', role '{role}' resolves to '{want_model}'{note}"
                + ("" if m_idx is not None else " (no model: line in frontmatter)")
            )
        if effort != want_effort:
            problems.append(f"agents/{agent}.md: effort is '{effort}', role '{role}' resolves to '{want_effort}'")

    if args.fix and _runtime_state_path(root):
        if any(v["dynamic"] for v in roles_meta.values()):
            prev_rt = _read_runtime_state(root)
            sessions = _prune_sessions(prev_rt.get("sessions") if isinstance(prev_rt.get("sessions"), dict) else {}, dt_msk)
            _write_runtime_state(root, {
                "company": company,
                "session_start_window": window,
                "updated_at": dt_msk.isoformat(timespec="seconds"),
                "sessions": sessions,
            })
        else:
            p_rt = _runtime_state_path(root)
            if p_rt and p_rt.exists():
                p_rt.unlink()

    problems += scan_mentions(root)
    for p in problems:
        print(p)
    if problems:
        print(f"\n{len(problems)} model-routing problem(s). Source of truth: {rpath.relative_to(root)}"
              + ("" if args.fix else " (agent `model:` / `effort:` drift is auto-fixable with --fix)"))
        return 1
    print(f"model routing OK ({company}, window={window}): {len(agents)} agents, roles {sorted(roles)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
