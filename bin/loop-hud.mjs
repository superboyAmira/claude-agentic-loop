#!/usr/bin/env node
// agentic-loop pipeline renderer for claude-hud's --extra-cmd.
// Reads .llm/loop-state.json from the current project and prints one compact label:
//   loop ✓✓✓✓→········ 4/13 · Plan Review !2
// Glyphs: ✓ done, → in progress, ? awaiting user, - skipped, ⚠ blocked, · not started.
// !N is the open-findings count (omitted when zero, never truncated by LABEL_MAX).
// Prints nothing when there is no loop state (e.g. a repo outside the loop).
import fs from 'node:fs';
import path from 'node:path';

const ORDER = ['-1', '0', '1', '2', '3', '4', '4.5', '5', '6', '7', '8', '9', '10'];
const NAMES = {
  '-1': 'Markup', '0': 'Index', '1': 'Brainstorm', '2': 'Plan Make',
  '3': 'Plan Review', '4': 'Plan Exec', '4.5': 'Verify Gate', '5': 'Agent Review',
  '6': 'Smells', '7': 'External', '8': 'Critical', '9': 'Docs & PR', '10': 'Human',
};
const LABEL_MAX = 50;

const sliceCp = (str, max) => (max <= 0 ? '' : Array.from(str).slice(0, max).join(''));
const fitWithSuffix = (head, suffix, max) => {
  const sLen = Array.from(suffix).length;
  if (sLen >= max) return sliceCp(suffix, max);
  const avail = max - sLen;
  return sliceCp(head, avail) + suffix;
};

const findState = (dir) => {
  for (let d = dir; ; d = path.dirname(d)) {
    const candidate = path.join(d, '.llm', 'loop-state.json');
    try {
      if (fs.statSync(candidate).isFile()) return candidate;
    } catch { /* no state here, keep walking up */ }
    try {
      // Never walk past the repository boundary into an unrelated parent folder.
      if (fs.existsSync(path.join(d, '.git'))) return null;
    } catch { /* ignore */ }
    if (d === path.dirname(d)) return null;
  }
};

const stateFile = findState(process.cwd());
let st;
if (stateFile) {
  try {
    st = JSON.parse(fs.readFileSync(stateFile, 'utf8'));
  } catch {
    process.exit(0);
  }
}
if (!st || typeof st !== 'object' || !st.steps || typeof st.steps !== 'object' || Array.isArray(st.steps)) {
  process.exit(0);
}

const steps = st.steps;
const curStep = typeof st.current_step === 'string' ? st.current_step : null;
const isAwaiting = st.status === 'awaiting_user';
const glyph = (id) => {
  if (isAwaiting && id === curStep) return '?';
  switch (steps[id]?.status) {
    case 'done': return '✓';
    case 'skipped': return '-';
    case 'in_progress': return '→';
    case 'blocked': return '⚠';
    default: return '·';
  }
};

const open = Array.isArray(st.open_findings)
  ? st.open_findings.filter((f) => f && f.status === 'open').length
  : 0;
const findings = open > 0 ? ` !${open}` : '';

let label;
if (st.status === 'done') {
  label = fitWithSuffix('loop ✓ done', findings, LABEL_MAX);
} else {
  const row = ORDER.map(glyph).join('');
  const skipped = ORDER.filter((id) => steps[id]?.status === 'skipped').length;
  const activeTotal = ORDER.length - skipped || ORDER.length;
  const done = ORDER.filter((id) => steps[id]?.status === 'done').length;
  const curBlocked = curStep && steps[curStep]?.status === 'blocked' ? curStep : null;
  if (st.status === 'blocked' || curBlocked) {
    const at = curBlocked ?? curStep ?? ORDER.find((id) => steps[id]?.status === 'blocked') ?? '?';
    const reason = typeof st.blocked_reason === 'string' && st.blocked_reason ? ` ${st.blocked_reason}` : '';
    label = fitWithSuffix(`loop ⚠ blocked at ${at}${reason}`, findings, LABEL_MAX);
  } else {
    const sep = isAwaiting ? ' ? ' : ' · ';
    const name = curStep ? `${sep}${NAMES[curStep] ?? curStep}` : '';
    label = fitWithSuffix(`loop ${row} ${done}/${activeTotal}${name}`, findings, LABEL_MAX);
  }
}
process.stdout.write(label + '\n');
