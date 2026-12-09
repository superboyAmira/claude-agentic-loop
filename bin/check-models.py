#!/usr/bin/env python3
"""Keep model routing in one place: skills/agentic-loop/references/model-routing.md.

model-routing.md holds the role map (role = model [effort]) and the agent map (agent -> role).
Everything else refers to roles. This script checks that
  1. every agents/agentic-loop-*.md `model:` line equals the model its role resolves to, and its
     `effort:` line equals the role's effort (no `effort:` line when the role has none);
  2. no skill, agent body or README line names a concrete model outside model-routing.md
     (a line carrying `<!-- models-ok -->` is exempt).

  check-models.py              report drift, exit 1 if any
  check-models.py --fix        rewrite the agents' `model:` / `effort:` lines from the role map
  check-models.py --root DIR   repo root or a ~/.claude-style layout (default: repo of this script)
  check-models.py --print      print the resolved role map as JSON
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROUTING = Path("skills") / "agentic-loop" / "references" / "model-routing.md"
MODEL_WORDS = re.compile(r"\b(opus|sonnet|haiku|fable|gemini|grok|codex|gpt-[\w.]+)\b", re.IGNORECASE)
ROLE_LINE = re.compile(r"^([a-z][a-z-]*)\s*=\s*(\S+)(?:\s+(\S+))?\s*$")
AGENT_LINE = re.compile(r"^(agentic-loop-[a-z-]+)\s*->\s*([a-z][a-z-]*)")
FM_MODEL = re.compile(r"^model:\s*(\S+)\s*$")
FM_EFFORT = re.compile(r"^effort:\s*(\S+)\s*$")
EFFORTS = {"low", "medium", "high", "xhigh", "max"}
EXEMPT = "<!-- models-ok -->"


def fenced_block(text: str, heading: str) -> list:
    """Lines of the first ``` block after the given '## heading'."""
    lines = text.splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if l.strip().lower() == heading.lower())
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
    return [l for l in out if l]


def parse_routing(root: Path):
    """Return ({role: model}, {role: effort or None}, {agent: role})."""
    text = (root / ROUTING).read_text()
    matches = [m for m in map(ROLE_LINE.match, fenced_block(text, "## Role map")) if m]
    roles = {m.group(1): m.group(2) for m in matches}
    efforts = {m.group(1): m.group(3) for m in matches}
    agents = dict(m.groups() for m in map(AGENT_LINE.match, fenced_block(text, "## Agent map")) if m)
    return roles, efforts, agents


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
        if (m := FM_MODEL.match(line)):
            m_idx, m_val = i, m.group(1)
        elif (m := FM_EFFORT.match(line)):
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
    path.write_text("\n".join(lines) + "\n")
    return True


def scan_mentions(root: Path) -> list:
    files = sorted((root / "skills").glob("agentic-loop*/**/*.md"))
    files += sorted((root / "agents").glob("agentic-loop-*.md"))
    if (root / "README.md").exists():
        files.append(root / "README.md")
    problems = []
    for f in files:
        if f.resolve() == (root / ROUTING).resolve():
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
                problems.append(f"{f.relative_to(root)}:{n}: names model '{m.group(0)}' - "
                                f"refer to a role from model-routing.md instead")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(prog="check-models.py")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--fix", action="store_true")
    ap.add_argument("--print", dest="show", action="store_true")
    args = ap.parse_args()
    root = Path(args.root).expanduser().resolve()

    if not (root / ROUTING).exists():
        print(f"! {ROUTING} not found under {root}", file=sys.stderr)
        return 2
    roles, efforts, agents = parse_routing(root)
    if args.show:
        print(json.dumps({"roles": roles, "efforts": efforts, "agents": agents}, indent=2))
        return 0

    problems = []
    if not roles or not agents:
        problems.append(f"{ROUTING}: could not parse '## Role map' / '## Agent map' blocks")
    for role, effort in efforts.items():
        if not valid_effort(effort):
            problems.append(f"{ROUTING}: role '{role}' has invalid effort '{effort}' "
                            f"(one of {sorted(EFFORTS)} or an integer)")
    for agent, role in agents.items():
        if role not in roles:
            problems.append(f"{ROUTING}: agent {agent} uses unknown role '{role}'")
            continue
        path = root / "agents" / f"{agent}.md"
        if not path.exists():
            problems.append(f"agents/{agent}.md: missing (listed in the agent map)")
            continue
        _, m_idx, model, _, effort, end = frontmatter_lines(path)
        want_model, want_effort = roles[role], efforts[role]
        if model == want_model and effort == want_effort:
            continue
        if args.fix and fix_frontmatter(path, want_model, want_effort):
            print(f"fixed agents/{agent}.md: model {model} -> {want_model}, "
                  f"effort {effort} -> {want_effort} (role {role})")
            continue
        if end is None:
            problems.append(f"agents/{agent}.md: no frontmatter")
            continue
        if model != want_model:
            problems.append(f"agents/{agent}.md: model is '{model}', role '{role}' resolves to '{want_model}'"
                            + ("" if m_idx is not None else " (no model: line in frontmatter)"))
        if effort != want_effort:
            problems.append(f"agents/{agent}.md: effort is '{effort}', role '{role}' resolves to '{want_effort}'")
    for path in sorted((root / "agents").glob("agentic-loop-*.md")):
        if path.stem not in agents:
            problems.append(f"agents/{path.name}: not listed in the agent map of {ROUTING}")

    problems += scan_mentions(root)
    for p in problems:
        print(p)
    if problems:
        print(f"\n{len(problems)} model-routing problem(s). Source of truth: {ROUTING}"
              + ("" if args.fix else " (agent `model:` / `effort:` drift is auto-fixable with --fix)"))
        return 1
    print(f"model routing OK: {len(agents)} agents, roles {sorted(roles)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
