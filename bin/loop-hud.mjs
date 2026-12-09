#!/usr/bin/env node
// agentic-loop pipeline renderer for claude-hud's --extra-cmd.
// Reads .llm/loop-state.json from the current project and prints one compact label:
//   loop ✓✓✓✓→········ 3/13 · Plan Review
// Glyphs: ✓ done, → in progress, - skipped, ⚠ blocked, · not started.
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

const findState = (dir) => {
  for (let d = dir; ; d = path.dirname(d)) {
    const candidate = path.join(d, '.llm', 'loop-state.json');
    try {
      if (fs.statSync(candidate).isFile()) return candidate;
    } catch { /* no state here, keep walking up */ }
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
if (!st || typeof st !== 'object' || typeof st.steps !== 'object') process.exit(0);

const steps = st.steps;
const glyph = (id) => {
  switch (steps[id]?.status) {
    case 'done': return '✓';
    case 'skipped': return '-';
    case 'in_progress': return '→';
    case 'blocked': return '⚠';
    default: return '·';
  }
};

let label;
if (st.status === 'done') {
  label = 'loop ✓ done';
} else {
  const row = ORDER.map(glyph).join('');
  const done = ORDER.filter((id) => steps[id]?.status === 'done').length;
  const blocked = ORDER.find((id) => steps[id]?.status === 'blocked');
  if (st.status === 'blocked' || blocked) {
    const reason = typeof st.blocked_reason === 'string' && st.blocked_reason ? ` ${st.blocked_reason}` : '';
    label = `loop ⚠ blocked at ${blocked ?? st.current_step ?? '?'}${reason}`;
  } else {
    const name = st.current_step ? ` · ${NAMES[st.current_step] ?? st.current_step}` : '';
    label = `loop ${row} ${done}/${ORDER.length}${name}`;
  }
}
process.stdout.write(label.slice(0, LABEL_MAX) + '\n');
