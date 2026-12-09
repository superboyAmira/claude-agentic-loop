"""Anonymized cross-project loop analytics stored inside the skill directory.

Writes one strictly anonymized JSON record per loop run into:
  ~/.claude/skills/agentic-loop/analytics/loops.jsonl   (+ auto-refreshed summary.md)
and mirrors to <repo>/skills/agentic-loop/analytics/ when installed from a local clone.

Privacy contract (whitelist-only):
  NEVER writes project names, paths, branch names, git remotes, session slugs, plan titles,
  touched filenames, custom verify commands, custom MCP/agent names, or free-text reasons/findings.
"""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import json
import os
import re
import statistics
import sys
import time
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows / non-POSIX
    fcntl = None

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "bin"))

from _common import (  # noqa: E402
    STEP_NAMES, STEP_ORDER, llm_dir, load_limits, now_iso, project_root, read_json,
)
from _ledger import analytics_dirs, claude_home_dir, ensure_analytics_dir, resolve_dir  # noqa: E402

SCHEMA_VERSION = 1

ALLOWED_ENTRIES = {"full", "from-plan", "review-only", "pr-only", "resume", "eval", "standalone"}
ALLOWED_STATUSES = {"done", "blocked", "awaiting_user", "in_progress", "stopped"}
ALLOWED_STEP_STATUSES = {"done", "skipped", "blocked", "in_progress"}
ALLOWED_SEVERITIES = ("CRITICAL", "MAJOR", "MINOR", "NIT")
ALLOWED_COUNTERS = (
    "plan_review_rounds", "task_retries", "task_loop_iterations",
    "verify_repairs", "review_iterations", "external_iterations", "replan_cycles",
)
ALLOWED_REVIEWERS = {
    "quality", "implementation", "testing", "documentation", "simplification",
    "smells", "external", "critical", "critical-quality", "critical-implementation",
    "plan-review-completeness", "plan-review-scope",
}
ALLOWED_SUBAGENTS = {
    "agentic-loop-bootstrap", "agentic-loop-plan-review", "agentic-loop-implementer",
    "agentic-loop-quality", "agentic-loop-implementation", "agentic-loop-testing",
    "agentic-loop-documentation", "agentic-loop-simplification", "agentic-loop-smells",
    "agentic-loop-fixer", "agentic-loop-external-review", "agentic-loop-docs",
    "general-purpose", "Explore", "Plan", "claude-code-guide", "statusline-setup", "subagent",
}
ALLOWED_TOOLS = {
    "Read", "Write", "Edit", "MultiEdit", "NotebookEdit", "Bash", "Glob", "Grep",
    "Agent", "Task", "TodoWrite", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet",
    "AskUserQuestion", "WebFetch", "WebSearch", "Skill", "ToolSearch",
    "ExitPlanMode", "EnterPlanMode",
}

_HEX_ID = re.compile(r"^[0-9a-f]{8,32}$")
_TASK_SCOPE = re.compile(r"^(?:task-\d+|4-batch-\d+|batch-\d+)$")
_SAFE_MODEL = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")
_KNOWN_MODEL = re.compile(
    r"^(?:claude-|gpt-|gemini-|grok-|codex|o[134](?:-|$)|"
    r"(?:opus|sonnet|haiku|fable)(?:$|[-.])|"
    r"coder(?:-(?:mini|medium))?$)",
    re.IGNORECASE,
)
_SAFE_VER = re.compile(r"^[0-9A-Za-z._+-]{1,32}$")
_PLAN_TASK_HDR = re.compile(r"^###\s+(?:Task|Iteration)\b", re.IGNORECASE)
_PLAN_CB_ANY = re.compile(r"^\s*-\s*\[[ xX]\]")
_PLAN_CB_DONE = re.compile(r"^\s*-\s*\[[xX]\]")


def _load_reporter():
    mod = sys.modules.get("telemetry_report_mod")
    if mod is not None:
        return mod
    spec = importlib.util.spec_from_file_location("telemetry_report_mod", HERE / "telemetry-report.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["telemetry_report_mod"] = mod
    spec.loader.exec_module(mod)
    return mod


def _skill_version() -> str:
    for cand in (HERE.parent / "VERSION", claude_home_dir() / "agentic-loop" / "VERSION"):
        try:
            if cand.exists():
                v = cand.read_text().strip()
                if _SAFE_VER.match(v):
                    return v
        except OSError:
            pass
    return "unknown"


def _sanitize_scope(scope) -> str:
    s = str(scope or "loop")
    if s == "loop" or s in STEP_ORDER or _TASK_SCOPE.match(s):
        return s
    return "other"


def _sanitize_model(name) -> str:
    s = str(name or "").strip()
    if not s or s == "<synthetic>":
        return ""
    if _SAFE_MODEL.match(s) and _KNOWN_MODEL.match(s):
        return s
    return "custom"


def _sanitize_subagent(name) -> str:
    s = str(name or "subagent").strip()
    return s if s in ALLOWED_SUBAGENTS else "custom"


def _sanitize_tool(name) -> str:
    s = str(name or "?").strip()
    if s in ALLOWED_TOOLS:
        return s
    if s.startswith("mcp__") or s.startswith("mcp_"):
        return "mcp"
    return "other"


def _sanitize_reviewer(name) -> str:
    s = str(name or "").strip().lower()
    return s if s in ALLOWED_REVIEWERS else "other"


def _sanitize_verify_cat(name) -> str:
    s = str(name or "").strip().lower()
    if s in ("build", "compile"):
        return "build"
    if s == "vet":
        return "vet"
    if s in ("typecheck", "mypy", "tsc", "pyright"):
        return "typecheck"
    if s in ("lint", "clippy", "cargo-clippy", "ruff", "golangci-lint", "eslint", "flake8"):
        return "lint"
    if s in ("test", "tests", "pytest", "unit", "integration", "e2e"):
        return "test"
    return "other"


def _detect_stack(root: Path) -> str:
    tags = []
    if (root / "go.mod").exists():
        tags.append("go")
    if (root / "Cargo.toml").exists():
        tags.append("rust")
    if (root / "package.json").exists():
        tags.append("node")
    if any((root / f).exists() for f in ("pyproject.toml", "setup.py", "setup.cfg", "requirements.txt")):
        tags.append("python")
    if not tags and (root / "Makefile").exists():
        tags.append("make")
    return "+".join(tags[:2]) if tags else "other"


def _plan_counts(root: Path, plan_rel) -> dict | None:
    if not plan_rel or not isinstance(plan_rel, str):
        return None
    try:
        root_res = root.resolve()
        p = (root / plan_rel).resolve()
        p.relative_to(root_res)
        if not p.is_file():
            return None
        lines = p.read_text(errors="replace").splitlines()
    except (OSError, ValueError):
        return None
    tasks = sum(1 for ln in lines if _PLAN_TASK_HDR.match(ln))
    cb_tot = sum(1 for ln in lines if _PLAN_CB_ANY.match(ln))
    cb_done = sum(1 for ln in lines if _PLAN_CB_DONE.match(ln))
    return {"tasks": tasks, "checkboxes_total": cb_tot, "checkboxes_done": cb_done}


def _step_from_label(label: str, step_re) -> str:
    m = step_re.search(label or "")
    if m and m.group(1) in STEP_ORDER:
        return m.group(1)
    return "other"


def _loop_since_ts(events: list, state: dict, reporter) -> float | None:
    run_id = state.get("run_id")
    init_ts = None
    if run_id:
        for e in events:
            if e.get("type") == "loop_init" and e.get("run_id") == run_id and e.get("ts"):
                init_ts = e["ts"]
                break
    if init_ts is None:
        inits = [e["ts"] for e in events if e.get("type") == "loop_init" and e.get("ts")]
        if inits:
            init_ts = inits[-1]
    if init_ts is None and state.get("created"):
        init_ts = reporter.iso_to_epoch(state.get("created"))

    ms = reporter.marks(events)
    if init_ts is not None:
        start = init_ts
        # Include Step -1 / Step 0 marks recorded just before `loop-state.py init` ran.
        for m in ms:
            mts = m.get("ts")
            if mts and (init_ts - 1800) <= mts <= init_ts:
                st_id = _step_from_label(m.get("label", ""), reporter.STEP_IN_LABEL)
                if st_id in ("-1", "0"):
                    start = min(start, mts)
        return max(0.0, start - 2.0)

    if not ms:
        return None
    # Fallback without loop-state: start at the last step-order reset.
    start_idx = 0
    prev_pos = -1
    for i, m in enumerate(ms):
        st_id = _step_from_label(m.get("label", ""), reporter.STEP_IN_LABEL)
        pos = STEP_ORDER.index(st_id) if st_id in STEP_ORDER else -1
        if pos >= 0 and prev_pos >= 0 and pos < prev_pos:
            start_idx = i
        if pos >= 0:
            prev_pos = pos
    ts = ms[start_idx].get("ts")
    return max(0.0, ts - 2.0) if ts else None


def _derive_run_id(root: Path, state: dict, since_ts: float | None) -> str:
    rid = state.get("run_id")
    if isinstance(rid, str) and _HEX_ID.match(rid):
        return rid
    seed = f"{root.resolve()}|{state.get('created') or ''}|{state.get('session') or ''}|{since_ts or ''}"
    return hashlib.sha256(seed.encode()).hexdigest()[:12]


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    tmp.write_text(text)
    os.replace(tmp, path)


def collect_loop_record(root: Path | None = None, status_override: str | None = None, reporter=None) -> dict:
    """Build a 100% anonymized telemetry record for the current loop in `root`."""
    rep = reporter or _load_reporter()
    proj = project_root(root)
    state = read_json(llm_dir(proj) / "loop-state.json", {}) or {}
    if not isinstance(state, dict):
        state = {}

    ledger_dir = resolve_dir(proj)
    events = rep.read_events(ledger_dir / "events.jsonl")
    since_ts = _loop_since_ts(events, state, rep)
    loop_events = [e for e in events if since_ts is None or e.get("ts") is None or e.get("ts") >= since_ts]
    tps = rep.all_transcripts(loop_events, ledger_dir / "session.json")

    run_id = _derive_run_id(proj, state, since_ts)
    raw_entry = str(state.get("entry") or ("eval" if os.environ.get("AGENTIC_LOOP_EVAL") == "1" else "standalone"))
    entry = raw_entry if raw_entry in ALLOWED_ENTRIES else "other"

    raw_status = str(status_override or state.get("status") or "done")
    status = raw_status if raw_status in ALLOWED_STATUSES else "stopped"

    # Limits & counters (sanitized scopes only)
    raw_limits = state.get("limits") or {}
    if not raw_limits:
        try:
            raw_limits = load_limits()
        except SystemExit:
            raw_limits = {}
    limits = {k: int(raw_limits[k]) for k in ALLOWED_COUNTERS if isinstance(raw_limits.get(k), (int, float))}
    if isinstance(raw_limits.get("context_warn_tokens"), (int, float)):
        limits["context_warn_tokens"] = int(raw_limits["context_warn_tokens"])

    counters = {}
    for k, scopes in (state.get("counters") or {}).items():
        if k not in ALLOWED_COUNTERS or not isinstance(scopes, dict):
            continue
        slot = {}
        for sc, val in scopes.items():
            if isinstance(val, (int, float)):
                ssc = _sanitize_scope(sc)
                slot[ssc] = slot.get(ssc, 0) + int(val)
        if slot:
            counters[k] = slot

    limit_hits = []
    for e in loop_events:
        if e.get("type") == "limit_hit" and e.get("counter") in ALLOWED_COUNTERS:
            limit_hits.append({
                "counter": e["counter"],
                "scope": _sanitize_scope(e.get("scope")),
                "value": int(e.get("value") or 0),
                "limit": int(e.get("limit") or 0),
            })

    if status == "done":
        stop_reason = "completed"
    elif limit_hits:
        stop_reason = f"limit_hit:{limit_hits[-1]['counter']}"
    elif (state.get("verify") or {}).get("status") == "fail":
        stop_reason = "verify_red"
    elif status == "blocked":
        stop_reason = "blocked"
    elif status == "awaiting_user":
        stop_reason = "user_gate"
    else:
        stop_reason = "stopped"

    # Open findings counts by severity (no text!)
    open_counts = {sev: 0 for sev in ALLOWED_SEVERITIES}
    for f in (state.get("open_findings") or []):
        if isinstance(f, dict) and f.get("status") == "open":
            sev = f.get("severity")
            if sev in open_counts:
                open_counts[sev] += 1

    # Verify gate summary across this loop
    verifies = [e for e in loop_events if e.get("type") == "verify"]
    failed_cats = {}
    gate_dur_total = 0.0
    gate_dur_max = 0.0
    for v in verifies:
        d_s = float(v.get("duration_s") or 0.0)
        gate_dur_total += d_s
        gate_dur_max = max(gate_dur_max, d_s)
        for fn in (v.get("failed") or []):
            cat = _sanitize_verify_cat(fn)
            failed_cats[cat] = failed_cats.get(cat, 0) + 1
    verify_cfg = read_json(llm_dir(proj) / "verify.json", {}) or {}
    verify_summary = {
        "steps_configured": len(verify_cfg.get("steps") or []) if isinstance(verify_cfg, dict) else 0,
        "runs_total": len(verifies),
        "runs_red": sum(1 for v in verifies if v.get("status") != "pass"),
        "runs_partial": sum(1 for v in verifies if v.get("partial")),
        "duration_total_s": round(gate_dur_total, 1),
        "duration_max_s": round(gate_dur_max, 1),
        "failed_categories": failed_cats,
    }

    # Reviewer yield across this loop
    findings_evts = [e for e in loop_events if e.get("type") == "findings"]
    review_yield = {}
    for f in findings_evts:
        rev = _sanitize_reviewer(f.get("reviewer"))
        slot = review_yield.setdefault(rev, {
            "calls": 0, "iterations_max": 0, "total": 0,
            "accepted": 0, "rejected": 0, "severe_accepted": 0,
        })
        slot["calls"] += 1
        slot["iterations_max"] = max(slot["iterations_max"], int(f.get("iteration") or 1))
        slot["total"] += int(f.get("total") or 0)
        slot["accepted"] += int(f.get("accepted") or 0)
        slot["rejected"] += int(f.get("rejected") or 0)
        slot["severe_accepted"] += int(f.get("severe_accepted") or 0)

    # Full-window transcript scan
    tokens = {
        "available": bool(tps),
        "parent_in": 0, "parent_out": 0, "parent_uncached_in": 0,
        "parent_cache_read": 0, "parent_cache_write": 0, "parent_messages": 0,
        "subagents_count": 0, "subagents_in": 0, "subagents_out": 0, "total": 0,
    }
    context_peak = 0
    files_touched_count = 0
    parent_models = {}
    subagent_models = []
    subagents_by_type = {}
    tools_counts = {}
    first_turn_ts = last_turn_ts = None

    if tps:
        agg, sub = rep.scan_all(tps, since_ts)
        p_in = rep.total_in(agg)
        tokens.update(
            parent_in=p_in, parent_out=agg["out"], parent_uncached_in=agg["in"],
            parent_cache_read=agg["cache_read"], parent_cache_write=agg["cache_write"],
            parent_messages=agg["turns"],
            subagents_count=sub["agents"], subagents_in=sub["in"], subagents_out=sub["out"],
            total=p_in + agg["out"] + sub["in"] + sub["out"],
        )
        context_peak = agg["context_peak"]
        files_touched_count = len(agg["files"])
        first_turn_ts, last_turn_ts = agg["first_ts"], agg["last_ts"]
        for m, cnt in agg["model_counts"].items():
            sm = _sanitize_model(m)
            if sm:
                parent_models[sm] = parent_models.get(sm, 0) + int(cnt)
        subagent_models = sorted({sm for m in sub["models"] if (sm := _sanitize_model(m))})
        for kind, v in sub["by_type"].items():
            sk = _sanitize_subagent(kind)
            slot = subagents_by_type.setdefault(sk, {"count": 0, "tokens_in": 0, "tokens_out": 0})
            slot["count"] += int(v["agents"])
            slot["tokens_in"] += int(v["in"])
            slot["tokens_out"] += int(v["out"])
        for tname, cnt in agg["tools"].items():
            st_tool = _sanitize_tool(tname)
            tools_counts[st_tool] = tools_counts.get(st_tool, 0) + int(cnt)

    # Per-step breakdown (collapsed by canonical step ID; raw mark labels are dropped)
    ms = rep.marks(loop_events)
    step_map = {}
    state_steps = state.get("steps") if isinstance(state.get("steps"), dict) else {}

    for i, m in enumerate(ms):
        nxt = ms[i + 1].get("ts") if i + 1 < len(ms) else None
        mts = m.get("ts")
        sid = _step_from_label(m.get("label", ""), rep.STEP_IN_LABEL)
        slot = step_map.setdefault(sid, {
            "step": sid,
            "name": STEP_NAMES.get(sid, "Other"),
            "status": "done",
            "segments": 0,
            "wall_s": 0.0,
            "has_wall": False,
            "parent_in": 0, "parent_out": 0, "messages": 0,
            "sub_agents": 0, "sub_in": 0, "sub_out": 0,
            "context_peak": 0,
            "verify_runs": 0, "verify_red": 0, "verify_duration_s": 0.0,
            "findings_total": 0, "findings_accepted": 0, "findings_severe_accepted": 0,
        })
        slot["segments"] += 1
        fnd = rep.events_between(loop_events, "findings", mts, nxt)
        slot["findings_total"] += sum(int(x.get("total") or 0) for x in fnd)
        slot["findings_accepted"] += sum(int(x.get("accepted") or 0) for x in fnd)
        slot["findings_severe_accepted"] += sum(int(x.get("severe_accepted") or 0) for x in fnd)
        ver = rep.events_between(loop_events, "verify", mts, nxt)
        slot["verify_runs"] += len(ver)
        slot["verify_red"] += sum(1 for x in ver if x.get("status") != "pass")
        slot["verify_duration_s"] = round(
            slot["verify_duration_s"] + sum(float(x.get("duration_s") or 0.0) for x in ver), 1
        )
        if tps:
            s_agg, s_sub = rep.scan_all(tps, mts, nxt)
            if s_agg["first_ts"] and s_agg["last_ts"]:
                slot["wall_s"] += max(0.0, s_agg["last_ts"] - s_agg["first_ts"])
                slot["has_wall"] = True
            elif mts and nxt:
                slot["wall_s"] += max(0.0, nxt - mts)
                slot["has_wall"] = True
            slot["parent_in"] += rep.total_in(s_agg)
            slot["parent_out"] += s_agg["out"]
            slot["messages"] += s_agg["turns"]
            slot["sub_agents"] += s_sub["agents"]
            slot["sub_in"] += s_sub["in"]
            slot["sub_out"] += s_sub["out"]
            slot["context_peak"] = max(slot["context_peak"], s_agg["context_peak"])
        elif mts and nxt:
            slot["wall_s"] += max(0.0, nxt - mts)
            slot["has_wall"] = True

    for sid, sv in state_steps.items():
        if sid not in STEP_ORDER or not isinstance(sv, dict):
            continue
        raw_st = str(sv.get("status") or "done")
        st_clean = raw_st if raw_st in ALLOWED_STEP_STATUSES else "done"
        if sid in step_map:
            step_map[sid]["status"] = st_clean
        else:
            step_map[sid] = {
                "step": sid, "name": STEP_NAMES[sid], "status": st_clean,
                "segments": 0, "wall_s": None,
                "parent_in": 0, "parent_out": 0, "messages": 0,
                "sub_agents": 0, "sub_in": 0, "sub_out": 0, "context_peak": 0,
                "verify_runs": 0, "verify_red": 0, "verify_duration_s": 0.0,
                "findings_total": 0, "findings_accepted": 0, "findings_severe_accepted": 0,
            }

    order_list = list(STEP_ORDER) + ["other"]
    steps_out = []
    for sid in order_list:
        if sid not in step_map:
            continue
        s = dict(step_map[sid])
        has_wall = s.pop("has_wall", s.get("wall_s") is not None)
        s["wall_s"] = round(s["wall_s"], 1) if has_wall and s["wall_s"] is not None else None
        steps_out.append(s)

    # Wall clock calculation
    ts_candidates_start = [x for x in (
        ms[0].get("ts") if ms else None,
        rep.iso_to_epoch(state.get("created")) if state.get("created") else None,
        first_turn_ts,
    ) if x]
    ts_candidates_end = [x for x in (
        loop_events[-1].get("ts") if loop_events else None,
        rep.iso_to_epoch(state.get("updated")) if state.get("updated") else None,
        last_turn_ts,
    ) if x]
    session_wall_s = None
    if ts_candidates_start:
        end_ts = max(ts_candidates_end) if ts_candidates_end else time.time()
        session_wall_s = round(max(0.0, end_ts - min(ts_candidates_start)), 1)

    known_step_walls = [s["wall_s"] for s in steps_out if s["wall_s"] is not None]
    active_steps_wall_s = round(sum(known_step_walls), 1) if known_step_walls else None

    now_ts = time.time()
    return {
        "schema": SCHEMA_VERSION,
        "run_id": run_id,
        "recorded_at": now_iso(),
        "recorded_ts": round(now_ts, 3),
        "skill_version": _skill_version(),
        "eval": os.environ.get("AGENTIC_LOOP_EVAL") == "1" or entry == "eval",
        "entry": entry,
        "status": status,
        "stop_reason": stop_reason,
        "stack": _detect_stack(proj),
        "plan": _plan_counts(proj, state.get("plan")),
        "session_wall_s": session_wall_s,
        "active_steps_wall_s": active_steps_wall_s,
        "transcripts_count": len(tps),
        "context_peak_tokens": context_peak,
        "files_touched_count": files_touched_count,
        "tokens": tokens,
        "models": {"parent": parent_models, "subagents": subagent_models},
        "subagents_by_type": subagents_by_type,
        "tools": tools_counts,
        "limits": limits,
        "counters": counters,
        "limit_hits": limit_hits,
        "limit_resets_count": len(state.get("resets") or []) if isinstance(state.get("resets"), list) else 0,
        "verify_gate": verify_summary,
        "open_findings_end": open_counts,
        "review_yield": review_yield,
        "steps": steps_out,
    }


def load_all_records(dirs: list[Path] | None = None) -> list[dict]:
    """Load and deduplicate anonymized loop records across all skill analytics dirs."""
    targets = dirs if dirs is not None else analytics_dirs()
    by_id = {}
    anon_seq = 0
    for d in targets:
        p = d / "loops.jsonl"
        if not p.is_file():
            continue
        try:
            lines = p.read_text(errors="replace").splitlines()
        except OSError:
            continue
        for ln in lines:
            ln = ln.strip()
            if not ln:
                continue
            try:
                rec = json.loads(ln)
            except ValueError:
                continue
            if not isinstance(rec, dict):
                continue
            rid = rec.get("run_id")
            if not rid:
                anon_seq += 1
                rid = f"legacy-{anon_seq}"
                rec["run_id"] = rid
            prev = by_id.get(rid)
            if prev is None or (rec.get("recorded_ts") or 0) >= (prev.get("recorded_ts") or 0):
                by_id[rid] = rec
    return sorted(by_id.values(), key=lambda r: (r.get("recorded_ts") or 0, r.get("run_id") or ""))


def _fmt_dur(seconds) -> str:
    if seconds is None:
        return "n/a"
    seconds = int(round(seconds))
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}h {m}m {s}s"
    if m:
        return f"{m}m {s}s"
    return f"{s}s"


def _fmt_tok(n) -> str:
    if n is None:
        return "n/a"
    n = int(round(n))
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 10_000:
        return f"{n / 1_000:.0f}k"
    return f"{n:,}"


def render_summary_md(records: list[dict], include_evals: bool = False) -> str:
    """Render an actionable Markdown report for optimizing the skill without project access."""
    rows = [r for r in records if include_evals or not r.get("eval")]
    out = [
        "# Anonymized Skill Telemetry Summary",
        "",
        "Auto-generated after each loop from `loops.jsonl` inside the skill directory.",
        "Contains **zero** project names, file paths, git branches, plan text, or code.",
        "",
    ]
    if not rows:
        out.append("_No anonymized loop runs recorded yet._")
        out.append("")
        return "\n".join(out)

    n = len(rows)
    by_status = {}
    versions = set()
    for r in rows:
        st = r.get("status") or "unknown"
        by_status[st] = by_status.get(st, 0) + 1
        if r.get("skill_version"):
            versions.add(r["skill_version"])

    walls = [r["session_wall_s"] for r in rows if isinstance(r.get("session_wall_s"), (int, float))]
    act_walls = [r["active_steps_wall_s"] for r in rows if isinstance(r.get("active_steps_wall_s"), (int, float))]
    gate_durs = [(r.get("verify_gate") or {}).get("duration_total_s", 0.0) for r in rows]
    gate_runs = [(r.get("verify_gate") or {}).get("runs_total", 0) for r in rows]
    gate_reds = [(r.get("verify_gate") or {}).get("runs_red", 0) for r in rows]

    tok_rows = [r["tokens"] for r in rows if (r.get("tokens") or {}).get("available") and (r["tokens"].get("total") or 0) > 0]
    tok_totals = [t["total"] for t in tok_rows]
    p_tok_sum = sum(t.get("parent_in", 0) + t.get("parent_out", 0) for t in tok_rows)
    s_tok_sum = sum(t.get("subagents_in", 0) + t.get("subagents_out", 0) for t in tok_rows)
    all_tok_sum = p_tok_sum + s_tok_sum
    p_in_sum = sum(t.get("parent_in", 0) for t in tok_rows)
    p_cache_sum = sum(t.get("parent_cache_read", 0) for t in tok_rows)

    peaks = [r.get("context_peak_tokens", 0) for r in rows if (r.get("context_peak_tokens") or 0) > 0]
    over_warn = sum(
        1 for r in rows
        if (r.get("context_peak_tokens") or 0) > ((r.get("limits") or {}).get("context_warn_tokens") or 150000)
    )
    multi_sess = sum(1 for r in rows if (r.get("transcripts_count") or 0) > 1)
    plans = [r["plan"] for r in rows if isinstance(r.get("plan"), dict) and r["plan"].get("tasks")]

    status_str = ", ".join(f"{k}: {v}" for k, v in sorted(by_status.items()))
    out.append("## Overview")
    out.append(f"- **Recorded loops**: {n} ({status_str}) · versions: {', '.join(sorted(versions)) or 'unknown'}")
    if walls:
        out.append(
            f"- **Session wall (median / mean / max)**: "
            f"{_fmt_dur(statistics.median(walls))} / {_fmt_dur(statistics.mean(walls))} / {_fmt_dur(max(walls))}"
            + (f" (active steps mean: {_fmt_dur(statistics.mean(act_walls))})" if act_walls else "")
        )
    mean_gate_dur = statistics.mean(gate_durs) if gate_durs else 0.0
    mean_act = statistics.mean(act_walls) if act_walls else 0.0
    gate_share = f"{100 * mean_gate_dur / mean_act:.0f}%" if mean_act > 0 else "n/a"
    tot_gr = sum(gate_runs)
    red_pct = f"{100 * sum(gate_reds) / tot_gr:.0f}%" if tot_gr else "0%"
    out.append(
        f"- **Verify gate load**: mean {_fmt_dur(mean_gate_dur)}/loop ({gate_share} of active step time), "
        f"mean {statistics.mean(gate_runs):.1f} runs/loop (red rate {red_pct})"
    )
    if tok_totals:
        p_share = f"{100 * p_tok_sum / all_tok_sum:.0f}%" if all_tok_sum else "0%"
        s_share = f"{100 * s_tok_sum / all_tok_sum:.0f}%" if all_tok_sum else "0%"
        cache_rate = f"{100 * p_cache_sum / p_in_sum:.0f}%" if p_in_sum else "0%"
        out.append(
            f"- **Tokens/loop (median / mean / max)**: "
            f"{_fmt_tok(statistics.median(tok_totals))} / {_fmt_tok(statistics.mean(tok_totals))} / {_fmt_tok(max(tok_totals))} "
            f"(parent {p_share}, subagents {s_share}; parent cache-read {cache_rate})"
        )
    if peaks:
        out.append(
            f"- **Parent context peak (mean / max)**: {_fmt_tok(statistics.mean(peaks))} / {_fmt_tok(max(peaks))} "
            f"(exceeded `context_warn_tokens` in {over_warn}/{n} loops; multi-session loops: {multi_sess}/{n})"
        )
    if plans:
        out.append(
            f"- **Plan granularity (mean)**: {statistics.mean(p['tasks'] for p in plans):.1f} tasks "
            f"({statistics.mean(p['checkboxes_total'] for p in plans):.1f} checkboxes) across {len(plans)} plan-backed loop(s)"
        )
    out.append("")

    # Per-step bottlenecks
    step_agg = {}
    total_step_wall_all = 0.0
    for r in rows:
        for s in (r.get("steps") or []):
            if s.get("status") == "skipped" and (s.get("segments") or 0) == 0:
                continue
            sid = s.get("step", "other")
            g = step_agg.setdefault(sid, {
                "name": s.get("name") or STEP_NAMES.get(sid, "Other"),
                "loops": 0, "walls": [], "subs": [], "toks": [],
                "gruns": [], "greds": [], "gdurs": [],
            })
            g["loops"] += 1
            if isinstance(s.get("wall_s"), (int, float)):
                g["walls"].append(s["wall_s"])
                total_step_wall_all += s["wall_s"]
            g["subs"].append(int(s.get("sub_agents") or 0))
            st_tok = int(s.get("parent_in") or 0) + int(s.get("parent_out") or 0) + int(s.get("sub_in") or 0) + int(s.get("sub_out") or 0)
            if st_tok > 0:
                g["toks"].append(st_tok)
            g["gruns"].append(int(s.get("verify_runs") or 0))
            g["greds"].append(int(s.get("verify_red") or 0))
            g["gdurs"].append(float(s.get("verify_duration_s") or 0.0))

    if step_agg:
        out.append("## Per-Step Bottlenecks")
        out.append("| Step | Name | Loops | Avg Wall | Max Wall | Share of Active Wall | Avg Subagents | Avg Tokens | Avg Gate Runs (red) | Avg Gate Time |")
        out.append("|------|------|-------|----------|----------|----------------------|---------------|------------|---------------------|---------------|")
        for sid in list(STEP_ORDER) + ["other"]:
            if sid not in step_agg:
                continue
            g = step_agg[sid]
            avg_w = _fmt_dur(statistics.mean(g["walls"])) if g["walls"] else "n/a"
            max_w = _fmt_dur(max(g["walls"])) if g["walls"] else "n/a"
            share = f"{100 * sum(g['walls']) / total_step_wall_all:.0f}%" if total_step_wall_all > 0 and g["walls"] else "-"
            avg_sub = f"{statistics.mean(g['subs']):.1f}"
            avg_tok = _fmt_tok(statistics.mean(g["toks"])) if g["toks"] else "n/a"
            gr_mean = statistics.mean(g["gruns"])
            gred_mean = statistics.mean(g["greds"])
            g_col = f"{gr_mean:.1f} ({gred_mean:.1f})" if sum(g["gruns"]) else "-"
            gd_col = _fmt_dur(statistics.mean(g["gdurs"])) if sum(g["gdurs"]) > 0 else "-"
            out.append(f"| {sid} | {g['name']} | {g['loops']} | {avg_w} | {max_w} | {share} | {avg_sub} | {avg_tok} | {g_col} | {gd_col} |")
        out.append("")

    # Iteration & Cap usage
    cap_agg = {}
    try:
        cur_limits = load_limits()
    except SystemExit:
        cur_limits = {}
    for k in ALLOWED_COUNTERS:
        vals = []
        hits = 0
        hit_loops = 0
        for r in rows:
            sc_map = (r.get("counters") or {}).get(k)
            if isinstance(sc_map, dict) and sc_map:
                # For scoped counters (verify_repairs, task_retries), track max per scope in that loop
                vals.append(max(sc_map.values()))
            loop_hits = sum(1 for h in (r.get("limit_hits") or []) if h.get("counter") == k)
            hits += loop_hits
            if loop_hits > 0:
                hit_loops += 1
        if vals or hits:
            cap_agg[k] = {"vals": vals, "hits": hits, "hit_loops": hit_loops, "cap": cur_limits.get(k, "?")}

    if cap_agg:
        out.append("## Iteration & Cap Pressure")
        out.append("| Counter | Current Cap | Loops Active | Avg Peak/Loop | Max Peak | `LIMIT HIT` Count |")
        out.append("|---------|-------------|--------------|---------------|----------|-------------------|")
        for k in ALLOWED_COUNTERS:
            if k not in cap_agg:
                continue
            c = cap_agg[k]
            avg_v = f"{statistics.mean(c['vals']):.2f}" if c["vals"] else "0"
            max_v = str(max(c["vals"])) if c["vals"] else "0"
            out.append(f"| `{k}` | {c['cap']} | {len(c['vals'])} | {avg_v} | {max_v} | {c['hits']} |")
        out.append("")

    # Reviewer yield
    rev_agg = {}
    for r in rows:
        for rev, rv in (r.get("review_yield") or {}).items():
            g = rev_agg.setdefault(rev, {"loops": 0, "calls": 0, "total": 0, "accepted": 0, "severe": 0})
            g["loops"] += 1
            g["calls"] += int(rv.get("calls") or 0)
            g["total"] += int(rv.get("total") or 0)
            g["accepted"] += int(rv.get("accepted") or 0)
            g["severe"] += int(rv.get("severe_accepted") or 0)

    if rev_agg:
        out.append("## Reviewer Yield (across loops)")
        out.append("| Reviewer | Loops | Calls | Findings | Accepted | Accept Rate | Accepted/Call | CRIT+MAJOR Accepted |")
        out.append("|----------|-------|-------|----------|----------|-------------|---------------|---------------------|")
        for rev in sorted(rev_agg):
            g = rev_agg[rev]
            rate = f"{100 * g['accepted'] / g['total']:.0f}%" if g["total"] else "n/a"
            per_call = f"{g['accepted'] / g['calls']:.2f}" if g["calls"] else "0.00"
            out.append(f"| {rev} | {g['loops']} | {g['calls']} | {g['total']} | {g['accepted']} | {rate} | {per_call} | {g['severe']} |")
        out.append("")

    # Subagent token share
    sub_agg = {}
    total_sub_tok = 0
    for r in rows:
        for kind, sv in (r.get("subagents_by_type") or {}).items():
            g = sub_agg.setdefault(kind, {"calls": 0, "tok": 0})
            g["calls"] += int(sv.get("count") or 0)
            t = int(sv.get("tokens_in") or 0) + int(sv.get("tokens_out") or 0)
            g["tok"] += t
            total_sub_tok += t

    if sub_agg:
        out.append("## Subagent Cost Breakdown")
        out.append("| Subagent Type | Calls/Loop | Total Calls | Avg Tokens/Call | Share of Subagent Tokens |")
        out.append("|---------------|------------|-------------|-----------------|--------------------------|")
        for kind, g in sorted(sub_agg.items(), key=lambda kv: -kv[1]["tok"]):
            avg_c = f"{g['calls'] / n:.1f}"
            avg_t = _fmt_tok(g["tok"] / g["calls"]) if g["calls"] else "n/a"
            share = f"{100 * g['tok'] / total_sub_tok:.0f}%" if total_sub_tok else "-"
            out.append(f"| `{kind}` | {avg_c} | {g['calls']} | {avg_t} | {share} |")
        out.append("")

    # Stack breakdown
    stack_agg = {}
    for r in rows:
        stk = r.get("stack") or "other"
        g = stack_agg.setdefault(stk, {"loops": 0, "walls": [], "gdurs": [], "gruns": 0, "greds": 0, "toks": []})
        g["loops"] += 1
        if isinstance(r.get("session_wall_s"), (int, float)):
            g["walls"].append(r["session_wall_s"])
        vg = r.get("verify_gate") or {}
        g["gdurs"].append(float(vg.get("duration_total_s") or 0.0))
        g["gruns"] += int(vg.get("runs_total") or 0)
        g["greds"] += int(vg.get("runs_red") or 0)
        if (r.get("tokens") or {}).get("total"):
            g["toks"].append(r["tokens"]["total"])

    if stack_agg:
        out.append("## Ecosystem Breakdown")
        out.append("| Stack | Loops | Avg Wall | Avg Gate Time | Gate Red Rate | Avg Tokens |")
        out.append("|-------|-------|----------|---------------|---------------|------------|")
        for stk, g in sorted(stack_agg.items(), key=lambda kv: -kv[1]["loops"]):
            aw = _fmt_dur(statistics.mean(g["walls"])) if g["walls"] else "n/a"
            ag = _fmt_dur(statistics.mean(g["gdurs"])) if g["gdurs"] else "0s"
            rr = f"{100 * g['greds'] / g['gruns']:.0f}%" if g["gruns"] else "0%"
            at = _fmt_tok(statistics.mean(g["toks"])) if g["toks"] else "n/a"
            out.append(f"| `{stk}` | {g['loops']} | {aw} | {ag} | {rr} | {at} |")
        out.append("")

    # Models observed (marked <!-- models-ok --> so check-models.py never flags telemetry output)
    p_models, s_models = {}, set()
    for r in rows:
        for m, cnt in ((r.get("models") or {}).get("parent") or {}).items():
            p_models[m] = p_models.get(m, 0) + int(cnt)
        for m in ((r.get("models") or {}).get("subagents") or []):
            s_models.add(m)
    if p_models or s_models:
        out.append("## Observed Models")
        if p_models:
            pm_str = ", ".join(f"`{m}` ({c} turns)" for m, c in sorted(p_models.items(), key=lambda kv: -kv[1]))
            out.append(f"- **Parent**: {pm_str} <!-- models-ok -->")
        if s_models:
            sm_str = ", ".join(f"`{m}`" for m in sorted(s_models))
            out.append(f"- **Subagents**: {sm_str} <!-- models-ok -->")
        out.append("")

    # Data-driven optimization hints
    hints = []
    if total_step_wall_all > 0:
        for sid, g in step_agg.items():
            share_val = sum(g["walls"]) / total_step_wall_all if g["walls"] else 0.0
            if share_val >= 0.35:
                hints.append(
                    f"**Step {sid} ({g['name']})** consumes **{100 * share_val:.0f}%** of active step wall time "
                    f"(avg {_fmt_dur(statistics.mean(g['walls']))}) — primary target for model/effort or iteration tuning."
                )
    if mean_act > 0 and (mean_gate_dur / mean_act) >= 0.30:
        hints.append(
            f"**Verify gate** takes **{100 * mean_gate_dur / mean_act:.0f}%** of active time "
            f"({statistics.mean(gate_runs):.1f} runs/loop) — consider grouping disjoint Step 4 tasks into `Parallel group` batches "
            f"(one gate per batch) and relying on `verify-gate.py check` before Step 4.5 / Step 9."
        )
    for rev, g in sorted(rev_agg.items()):
        rate_val = (g["accepted"] / g["total"]) if g["total"] else 0.0
        if g["calls"] >= 5 and rate_val < 0.10 and g["severe"] == 0:
            hints.append(
                f"**Reviewer `{rev}`** has low yield ({g['accepted']}/{g['total']} accepted, 0 CRIT/MAJOR over {g['calls']} calls) "
                f"— candidate to cut, merge, or re-prompt."
            )
    for k, c in cap_agg.items():
        if c["hit_loops"] > 0 and (c["hit_loops"] / n) >= 0.20:
            hints.append(
                f"**Cap `{k}`** hit in {c['hit_loops']}/{n} loop(s) ({c['hits']} event(s)) — check whether tasks/prompts need adjustment or if the cap is too tight."
            )
    if over_warn > 0:
        hints.append(
            f"**Parent context** exceeded `context_warn_tokens` in {over_warn}/{n} loop(s) — enforce earlier `/compact` or fresh-session resume after Step 3 / Step 4.5."
        )

    if hints:
        out.append("## Auto-Detected Optimization Signals")
        for h in hints:
            out.append(f"- {h}")
        out.append("")

    return "\n".join(out)


@contextlib.contextmanager
def _analytics_locks(dirs: list[Path]):
    """Acquire advisory locks in canonical path order to prevent concurrent read-modify-write races."""
    if fcntl is None:
        yield
        return
    fhs = []
    try:
        for d in sorted(dirs, key=lambda p: str(p)):
            try:
                ensure_analytics_dir(d)
                fh = (d / ".analytics.lock").open("a+")
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
                fhs.append(fh)
            except OSError:
                continue
        yield
    finally:
        for fh in reversed(fhs):
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                fh.close()
            except OSError:
                pass


def record_loop(root: Path | None = None, status_override: str | None = None, reporter=None) -> tuple[dict, list[Path]]:
    """Collect anonymized record for `root`, upsert into all skill analytics dirs, refresh summary.md."""
    rec = collect_loop_record(root=root, status_override=status_override, reporter=reporter)
    targets = analytics_dirs()
    written = []
    with _analytics_locks(targets):
        existing = {r["run_id"]: r for r in load_all_records(targets)}
        existing[rec["run_id"]] = rec
        ordered = sorted(existing.values(), key=lambda r: (r.get("recorded_ts") or 0, r.get("run_id") or ""))
        jsonl_body = "".join(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n" for r in ordered)
        summary_md = render_summary_md(ordered, include_evals=False)

        for d in targets:
            try:
                ensure_analytics_dir(d)
                _atomic_write_text(d / "loops.jsonl", jsonl_body)
                _atomic_write_text(d / "summary.md", summary_md)
                written.append(d)
            except OSError:
                continue
    return rec, written
