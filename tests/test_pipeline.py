#!/usr/bin/env python3
"""Smoke and regression tests for claude-agentic-loop scripts (Python 3.8+, stdlib only)."""
from __future__ import annotations

import ast
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BIN = REPO / "bin"
HOOKS = REPO / "hooks"

sys.path.insert(0, str(BIN))
sys.path.insert(0, str(HOOKS))


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _find_node() -> str | None:
    for cand in (shutil.which("node"), "/opt/homebrew/bin/node", "/usr/local/bin/node"):
        if cand and os.access(cand, os.X_OK):
            return cand
    return None


def _git_env(extra: dict | None = None) -> dict:
    env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null")
    if extra:
        env.update(extra)
    return env


def _init_git_repo(path: Path, commit: bool = True) -> None:
    env = _git_env()
    subprocess.run(["git", "init", "-q"], cwd=path, env=env, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=path, env=env, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=path, env=env, check=True)
    if commit:
        (path / "README.md").write_text("# test\n")
        subprocess.run(["git", "add", "README.md"], cwd=path, env=env, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=path, env=env, check=True)


class TestPython38Compatibility(unittest.TestCase):
    def test_all_scripts_parse_under_python_38(self):
        files = sorted(
            list(BIN.glob("*.py"))
            + list(HOOKS.glob("*.py"))
            + list((REPO / "tests").glob("*.py"))
        )
        self.assertTrue(files)
        for f in files:
            ast.parse(f.read_text(), filename=str(f), feature_version=(3, 8))


class TestCheckModelsAndWB(unittest.TestCase):
    def test_installed_wb_resolve_works_without_root_flag(self):
        with tempfile.TemporaryDirectory() as td:
            ch = Path(td) / "claude_home"
            env = _git_env({"CLAUDE_HOME": str(ch)})
            r_inst = subprocess.run(
                ["bash", str(REPO / "install.sh"), "--company", "wb", "--no-hooks"],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(r_inst.returncode, 0, r_inst.stderr)
            self.assertIn("--no-hooks disables automatic SessionStart MSK window sync", r_inst.stderr)
            # Duplicate company file must not remain next to active model-routing.md
            self.assertFalse((ch / "skills" / "agentic-loop" / "references" / "model-routing.wb.md").exists())

            installed_cm = ch / "agentic-loop" / "bin" / "check-models.py"
            r_res = subprocess.run(
                [sys.executable, str(installed_cm), "--resolve", "--sync", "--at-msk", "2026-12-09T12:00:00"],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(r_res.returncode, 0, r_res.stderr)
            data = json.loads(r_res.stdout)
            self.assertEqual(data["company"], "wb")
            self.assertEqual(data["window"], "peak")
            self.assertEqual(data["roles"]["plan-reviewer"]["model"], "coder-medium")

    def test_wb_multisession_and_boot_window_override(self):
        with tempfile.TemporaryDirectory() as td:
            ch = Path(td) / "claude_home"
            env = _git_env({"CLAUDE_HOME": str(ch)})
            subprocess.run(
                ["bash", str(REPO / "install.sh"), "--company", "wb", "--no-hooks"],
                env=env, capture_output=True, text=True, check=True,
            )
            cm = ch / "agentic-loop" / "bin" / "check-models.py"

            # Pin installed agents to peak (12:00 MSK)
            subprocess.run(
                [sys.executable, str(cm), "--fix", "--at-msk", "2026-12-09T12:00:00"],
                env=env, capture_output=True, text=True, check=True,
            )
            # Session A starts at 18:50 MSK (peak)
            subprocess.run(
                [sys.executable, str(cm), "--sync-session", "--session-id", "sess-A", "--at-msk", "2026-12-09T18:50:00"],
                env=env, capture_output=True, text=True, check=True,
            )
            # Session B starts at 19:05 MSK (offpeak) while disk was STILL peak -> boots with peak, rewrites disk to offpeak
            subprocess.run(
                [sys.executable, str(cm), "--sync-session", "--session-id", "sess-B", "--at-msk", "2026-12-09T19:05:00"],
                env=env, capture_output=True, text=True, check=True,
            )
            # Session C starts at 19:10 MSK (offpeak) when disk is ALREADY offpeak
            subprocess.run(
                [sys.executable, str(cm), "--sync-session", "--session-id", "sess-C", "--at-msk", "2026-12-09T19:10:00"],
                env=env, capture_output=True, text=True, check=True,
            )

            # At 19:15 (offpeak): Session A & B both booted with peak -> need override 'fable'; Session C needs no override
            for sid, want_override, want_changed in [
                ("sess-A", "fable", True),
                ("sess-B", "fable", True),
                ("sess-C", None, False),
            ]:
                r = subprocess.run(
                    [sys.executable, str(cm), "--resolve", "--session-id", sid, "--at-msk", "2026-12-09T19:15:00"],
                    env=env, capture_output=True, text=True, check=True,
                )
                d = json.loads(r.stdout)
                self.assertEqual(d["window_changed_mid_session"], want_changed, sid)
                self.assertEqual(d["roles"]["plan-reviewer"]["pass_model_override"], want_override, sid)

    def test_telemetry_collect_only_syncs_routing_on_session_start(self):
        with tempfile.TemporaryDirectory() as td:
            ch = Path(td) / "claude_home"
            proj = Path(td) / "proj"
            proj.mkdir()
            env = _git_env({"CLAUDE_HOME": str(ch)})
            subprocess.run(
                ["bash", str(REPO / "install.sh"), "--company", "wb", "--no-hooks"],
                env=env, capture_output=True, text=True, check=True,
            )
            rt = ch / "agentic-loop" / "runtime-routing.json"
            if rt.exists():
                rt.unlink()

            collector = ch / "agentic-loop" / "hooks" / "telemetry-collect.py"
            # Stop event must NOT recreate runtime-routing.json
            stop_payload = json.dumps({"hook_event_name": "Stop", "session_id": "s1", "cwd": str(proj)})
            subprocess.run([sys.executable, str(collector)], input=stop_payload, env=env, text=True, check=True)
            self.assertFalse(rt.exists())

            # SessionStart MUST create runtime-routing.json with session_id entry
            start_payload = json.dumps({"hook_event_name": "SessionStart", "session_id": "s1", "cwd": str(proj)})
            subprocess.run([sys.executable, str(collector)], input=start_payload, env=env, text=True, check=True)
            self.assertTrue(rt.is_file())
            data = json.loads(rt.read_text())
            self.assertIn("s1", data.get("sessions", {}))

    def test_validate_profile_catches_missing_dynamic_alias(self):
        cm_mod = _load_mod("_cm_test", BIN / "check-models.py")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "agents").mkdir(parents=True)
            (root / "agents" / "agentic-loop-plan-review.md").write_text("---\nmodel: foo\n---\n")
            rpath = root / "skills" / "agentic-loop" / "references" / "model-routing.custom.md"
            rpath.parent.mkdir(parents=True)
            rpath.write_text(
                "## Role map\n```text\nplan-reviewer = msk(weird-peak, weird-offpeak) high\n```\n"
                "## Alias map\n```text\nweird-peak = opus\n```\n"
                "## Agent map\n```text\nagentic-loop-plan-review -> plan-reviewer\n```\n"
            )
            probs = cm_mod.validate_profile_file(root, rpath, "peak")
            self.assertTrue(any("weird-offpeak" in p and "Alias map" in p for p in probs), probs)


class TestLoopStateAndVerifyGate(unittest.TestCase):
    def test_step0_init_before_baseline_records_verify_gate(self):
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            proj.mkdir()
            _init_git_repo(proj)
            env = _git_env()
            (proj / ".llm").mkdir()
            (proj / ".llm" / "verify.json").write_text(json.dumps({
                "schema": 1, "timeout_s": 30,
                "steps": [{"name": "ok", "cmd": "true"}],
            }))
            subprocess.run(
                [sys.executable, str(BIN / "loop-state.py"), "--root", str(proj), "init", "--session", "20261209-s0"],
                env=env, capture_output=True, check=True,
            )
            subprocess.run(
                [sys.executable, str(BIN / "verify-gate.py"), "--root", str(proj), "run", "--label", "0"],
                env=env, capture_output=True, check=True,
            )
            st = json.loads((proj / ".llm" / "loop-state.json").read_text())
            self.assertEqual(st["verify"]["status"], "pass")
            self.assertIn("verify@0", st["gates_passed"])

    def test_replan_resets_downstream_steps_for_resume(self):
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            proj.mkdir()
            _init_git_repo(proj)
            env = _git_env()
            ls = [sys.executable, str(BIN / "loop-state.py"), "--root", str(proj)]
            subprocess.run(ls + ["init", "--session", "20261209-replan"], env=env, capture_output=True, check=True)
            for cmd in [
                ["step", "4", "done"],
                ["step", "4.5", "done"],
                ["step", "5", "done"],
                ["step", "4", "in_progress"],
                ["step", "4", "done"],
            ]:
                subprocess.run(ls + cmd, env=env, capture_output=True, check=True)
            r = subprocess.run(ls + ["show"], env=env, capture_output=True, text=True, check=True)
            self.assertIn("next         : Step 4.5", r.stdout)
            st = json.loads((proj / ".llm" / "loop-state.json").read_text())
            self.assertTrue(st.get("replan_history"))
            self.assertEqual(st["replan_history"][0]["cleared"], ["4.5", "5"])

    def test_block_syncs_current_step_status(self):
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            proj.mkdir()
            _init_git_repo(proj)
            env = _git_env()
            ls = [sys.executable, str(BIN / "loop-state.py"), "--root", str(proj)]
            subprocess.run(ls + ["init", "--session", "20261209-blk"], env=env, capture_output=True, check=True)
            subprocess.run(ls + ["step", "4", "in_progress"], env=env, capture_output=True, check=True)
            subprocess.run(ls + ["block", "cap hit"], env=env, capture_output=True, check=True)
            st = json.loads((proj / ".llm" / "loop-state.json").read_text())
            self.assertEqual(st["steps"]["4"]["status"], "blocked")

    def test_verify_gate_stdout_includes_compact_failed_hints(self):
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            proj.mkdir()
            _init_git_repo(proj)
            env = _git_env()
            (proj / ".llm").mkdir()
            (proj / ".llm" / "verify.json").write_text(json.dumps({
                "schema": 1, "timeout_s": 30,
                "steps": [{"name": "test", "cmd": "echo '--- FAIL: TestAuth (0.01s)'; echo 'FAIL\tpkg/auth/auth_test.go'; exit 1"}],
            }))
            r = subprocess.run(
                [sys.executable, str(BIN / "verify-gate.py"), "--root", str(proj), "run", "--label", "4"],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(r.returncode, 1)
            brief = json.loads(r.stdout)
            step = brief["steps"][0]
            self.assertIn("failed_hints", step)
            self.assertNotIn("tail", step)
            self.assertTrue(any("TestAuth" in h for h in step["failed_hints"]))
            self.assertTrue(any("pkg/auth/auth_test.go" in h for h in step["failed_hints"]))

    def test_tree_fingerprint_without_head_detects_unstaged_edits(self):
        import _common
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            proj.mkdir()
            _init_git_repo(proj, commit=False)
            env = _git_env()
            (proj / "a.py").write_text("x = 1\n")
            subprocess.run(["git", "add", "a.py"], cwd=proj, env=env, check=True)
            old_env = os.environ.get("GIT_CONFIG_GLOBAL")
            os.environ["GIT_CONFIG_GLOBAL"] = "/dev/null"
            try:
                fp1 = _common.tree_fingerprint(proj)
                (proj / "a.py").write_text("x = 2\n")
                fp2 = _common.tree_fingerprint(proj)
            finally:
                if old_env is None:
                    os.environ.pop("GIT_CONFIG_GLOBAL", None)
                else:
                    os.environ["GIT_CONFIG_GLOBAL"] = old_env
            self.assertNotEqual(fp1, fp2)


class TestLedgerTelemetryAndAnalytics(unittest.TestCase):
    def test_ledger_migrates_fallback_when_llm_created(self):
        import _ledger
        with tempfile.TemporaryDirectory() as td:
            ch = Path(td) / "claude_home"
            proj = Path(td) / "proj"
            proj.mkdir()
            old_ch = os.environ.get("CLAUDE_HOME")
            old_td = os.environ.pop("CLAUDE_LOOP_TELEMETRY_DIR", None)
            os.environ["CLAUDE_HOME"] = str(ch)
            try:
                fb = _ledger.ensure_dir(_ledger.resolve_dir(proj))
                self.assertNotEqual(fb, proj / ".llm" / "telemetry")
                (fb / "session.json").write_text(json.dumps({"session_id": "pre-llm-sess"}))
                (fb / "events.jsonl").write_text(json.dumps({"type": "mark", "label": "Step -1"}) + "\n")

                # Step -1 creates .llm/
                (proj / ".llm").mkdir()
                tgt = _ledger.ensure_dir(_ledger.resolve_dir(proj))
                self.assertEqual(tgt, proj / ".llm" / "telemetry")
                self.assertEqual(json.loads((tgt / "session.json").read_text())["session_id"], "pre-llm-sess")
                self.assertIn("Step -1", (tgt / "events.jsonl").read_text())

                # Second resolve must not duplicate events
                _ledger.resolve_dir(proj)
                self.assertEqual(len((tgt / "events.jsonl").read_text().splitlines()), 1)
            finally:
                if old_ch is None:
                    os.environ.pop("CLAUDE_HOME", None)
                else:
                    os.environ["CLAUDE_HOME"] = old_ch
                if old_td is not None:
                    os.environ["CLAUDE_LOOP_TELEMETRY_DIR"] = old_td

    def test_findings_total_zero_without_accepted_and_validation(self):
        with tempfile.TemporaryDirectory() as td:
            env = _git_env({
                "CLAUDE_HOME": str(Path(td) / "ch"),
                "CLAUDE_LOOP_TELEMETRY_DIR": str(Path(td) / "led"),
            })
            tr = [sys.executable, str(HOOKS / "telemetry-report.py"), "findings", "--step", "3", "--reviewer", "plan-review-scope"]
            r_ok = subprocess.run(tr + ["--total", "0"], env=env, capture_output=True, text=True)
            self.assertEqual(r_ok.returncode, 0, r_ok.stderr)
            self.assertIn("0/0 accepted", r_ok.stdout)

            r_miss = subprocess.run(tr + ["--total", "2"], env=env, capture_output=True, text=True)
            self.assertEqual(r_miss.returncode, 2)

            r_neg = subprocess.run(tr + ["--total", "-1", "--accepted", "0"], env=env, capture_output=True, text=True)
            self.assertEqual(r_neg.returncode, 2)

    def test_in_window_half_open_boundary(self):
        tr = _load_mod("_tr_test", HOOKS / "telemetry-report.py")
        self.assertFalse(tr._in_window(100.0, 50.0, 100.0))
        self.assertTrue(tr._in_window(100.0, 100.0, 200.0))
        self.assertTrue(tr._in_window(100.0, 100.0, None))

    def test_summary_scopes_to_current_loop_and_all_history(self):
        with tempfile.TemporaryDirectory() as td:
            led = Path(td) / "led"
            led.mkdir()
            env = _git_env({"CLAUDE_LOOP_TELEMETRY_DIR": str(led)})
            (led / "events.jsonl").write_text(
                json.dumps({"type": "loop_init", "run_id": "aaaa1111aaaa", "ts": 1000.0}) + "\n"
                + json.dumps({"type": "mark", "label": "Step 4 · Plan Exec", "ts": 1001.0}) + "\n"
                + json.dumps({"type": "loop_init", "run_id": "bbbb2222bbbb", "ts": 90000.0}) + "\n"
                + json.dumps({"type": "mark", "label": "Step 4 · Plan Exec", "ts": 90001.0}) + "\n"
            )
            r_cur = subprocess.run(
                [sys.executable, str(HOOKS / "telemetry-report.py"), "summary", "--json"],
                env=env, capture_output=True, text=True, check=True,
            )
            self.assertEqual(len(json.loads(r_cur.stdout)["steps"]), 1)

            r_all = subprocess.run(
                [sys.executable, str(HOOKS / "telemetry-report.py"), "summary", "--json", "--all-history"],
                env=env, capture_output=True, text=True, check=True,
            )
            self.assertEqual(len(json.loads(r_all.stdout)["steps"]), 2)

    def test_analytics_since_version_semver(self):
        with tempfile.TemporaryDirectory() as td:
            ana = Path(td) / "ana"
            ana.mkdir()
            env = _git_env({"CLAUDE_LOOP_ANALYTICS_DIR": str(ana)})
            (ana / "loops.jsonl").write_text(
                json.dumps({"run_id": "111111111111", "recorded_ts": 1, "skill_version": "1.1.1", "status": "done", "tokens": {"available": False}}) + "\n"
                + json.dumps({"run_id": "222222222222", "recorded_ts": 2, "skill_version": "1.10.0", "status": "done", "tokens": {"available": False}}) + "\n"
                + json.dumps({"run_id": "333333333333", "recorded_ts": 3, "skill_version": "unknown", "status": "done", "tokens": {"available": False}}) + "\n"
            )
            r = subprocess.run(
                [sys.executable, str(HOOKS / "telemetry-report.py"), "analytics", "--since-version", "1.2.0", "--json"],
                env=env, capture_output=True, text=True, check=True,
            )
            versions = [x["skill_version"] for x in json.loads(r.stdout)["loops"]]
            self.assertEqual(versions, ["1.10.0"])

    def test_analytics_skipped_steps_hit_loops_and_sanitizers(self):
        import _analytics
        self.assertEqual(_analytics._sanitize_model("claude-opus-5-5"), "claude-opus-5-5")
        self.assertEqual(_analytics._sanitize_model("coder-medium"), "coder-medium")
        self.assertEqual(_analytics._sanitize_model("acme-payments-internal-v2"), "custom")
        self.assertEqual(_analytics._sanitize_scope("4-batch-2"), "4-batch-2")
        self.assertEqual(_analytics._sanitize_scope("secret-branch"), "other")

        rec1 = {
            "run_id": "aaaa1111aaaa", "recorded_ts": 1, "skill_version": "1.1.1", "status": "blocked",
            "eval": False, "tokens": {"available": False},
            "verify_gate": {"runs_total": 0, "runs_red": 0, "duration_total_s": 0.0},
            "counters": {"task_retries": {"task-1": 2}},
            "limit_hits": [
                {"counter": "task_retries", "scope": "task-1", "value": 2, "limit": 1},
                {"counter": "task_retries", "scope": "task-2", "value": 2, "limit": 1},
                {"counter": "task_retries", "scope": "task-3", "value": 2, "limit": 1},
            ],
            "steps": [{"step": "3", "name": "Plan Review", "status": "skipped", "segments": 0, "wall_s": None, "sub_agents": 0, "verify_runs": 0, "verify_red": 0, "verify_duration_s": 0.0}],
        }
        rec2 = {
            "run_id": "bbbb2222bbbb", "recorded_ts": 2, "skill_version": "1.1.1", "status": "done",
            "eval": False, "tokens": {"available": False},
            "verify_gate": {"runs_total": 0, "runs_red": 0, "duration_total_s": 0.0},
            "counters": {}, "limit_hits": [],
            "steps": [{"step": "3", "name": "Plan Review", "status": "done", "segments": 1, "wall_s": 60.0, "sub_agents": 2, "verify_runs": 0, "verify_red": 0, "verify_duration_s": 0.0}],
        }
        md = _analytics.render_summary_md([rec1, rec2])
        # Skipped step excluded -> Loops=1, Avg Subagents=2.0 (not 1.0 across 2 loops)
        self.assertIn("| 3 | Plan Review | 1 | 1m 0s | 1m 0s | 100% | 2.0 |", md)
        # Distinct loops count (1/2 loop(s)), not 3/2 loop(s)
        self.assertIn("hit in 1/2 loop(s) (3 event(s))", md)
        self.assertNotIn("3/2 loop(s)", md)

    def test_analytics_record_loop_concurrent_safe(self):
        with tempfile.TemporaryDirectory() as td:
            ana = Path(td) / "ana"
            ana.mkdir()
            procs = []
            for i in range(4):
                proj = Path(td) / f"proj-{i}"
                (proj / ".llm").mkdir(parents=True)
                rid = f"{i:012x}"
                (proj / ".llm" / "loop-state.json").write_text(json.dumps({
                    "schema": 1, "run_id": rid, "session": f"20261209-p{i}",
                    "entry": "full", "status": "done", "steps": {}, "counters": {},
                    "limits": {}, "open_findings": [], "created": "2026-12-09T10:00:00+03:00",
                }))
                env = _git_env({
                    "CLAUDE_LOOP_ANALYTICS_DIR": str(ana),
                    "CLAUDE_LOOP_TELEMETRY_DIR": str(proj / ".llm" / "telemetry"),
                })
                procs.append(subprocess.Popen(
                    [sys.executable, str(HOOKS / "telemetry-report.py"), "record-loop", "--root", str(proj), "--quiet"],
                    env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                ))
            for p in procs:
                _, err = p.communicate(timeout=30)
                self.assertEqual(p.returncode, 0, err)
            rids = {json.loads(ln)["run_id"] for ln in (ana / "loops.jsonl").read_text().splitlines() if ln.strip()}
            self.assertEqual(rids, {f"{i:012x}" for i in range(4)})


class TestInstallAndSync(unittest.TestCase):
    def test_install_merges_analytics_without_data_loss(self):
        with tempfile.TemporaryDirectory() as td:
            ch = Path(td) / "claude_home"
            bk = ch / "agentic-loop" / "analytics"
            inst = ch / "skills" / "agentic-loop" / "analytics"
            bk.mkdir(parents=True)
            inst.mkdir(parents=True)
            (bk / "loops.jsonl").write_text(json.dumps({"run_id": "aaaa1111aaaa", "recorded_ts": 1, "status": "done", "tokens": {"available": False}}) + "\n")
            (inst / "loops.jsonl").write_text(json.dumps({"run_id": "bbbb2222bbbb", "recorded_ts": 2, "status": "done", "tokens": {"available": False}}) + "\n")

            env = _git_env({"CLAUDE_HOME": str(ch)})
            r = subprocess.run(["bash", str(REPO / "install.sh"), "--no-hooks"], env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            lines = (inst / "loops.jsonl").read_text().splitlines()
            rids = {json.loads(ln)["run_id"] for ln in lines if ln.strip()}
            self.assertTrue({"aaaa1111aaaa", "bbbb2222bbbb"}.issubset(rids), rids)

    def test_sync_from_local_tracks_loop_hud_and_wb_profile(self):
        with tempfile.TemporaryDirectory() as td:
            ch = Path(td) / "claude_home"
            env = _git_env({"CLAUDE_HOME": str(ch)})
            subprocess.run(
                ["bash", str(REPO / "install.sh"), "--company", "wb", "--no-hooks"],
                env=env, capture_output=True, text=True, check=True,
            )
            # Modify installed loop-hud.mjs and active model-routing.md
            hud = ch / "agentic-loop" / "bin" / "loop-hud.mjs"
            hud.write_text(hud.read_text() + "// test edit\n")
            mr = ch / "skills" / "agentic-loop" / "references" / "model-routing.md"
            mr.write_text(mr.read_text() + "\n<!-- dry-run marker -->\n")

            r = subprocess.run(
                ["bash", str(REPO / "sync-from-local.sh"), "--dry-run"],
                cwd=REPO, env=env, capture_output=True, text=True,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("would update: bin/loop-hud.mjs", r.stdout)
            self.assertIn("would update: skills/agentic-loop/references/model-routing.wb.md", r.stdout)
            # Must appear only once (not duplicated by rsync + cp clash)
            self.assertEqual(r.stdout.count("model-routing.wb.md"), 1)


class TestLoopHud(unittest.TestCase):
    def setUp(self):
        self.node = _find_node()
        if not self.node:
            self.skipTest("node binary not available")

    def _run_hud(self, cwd: Path) -> subprocess.CompletedProcess:
        return subprocess.run([self.node, str(BIN / "loop-hud.mjs")], cwd=cwd, capture_output=True, text=True)

    def test_hud_edge_cases(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "repo"
            (root / ".llm").mkdir(parents=True)

            # 1. steps=null must not crash
            (root / ".llm" / "loop-state.json").write_text(json.dumps({"status": "in_progress", "steps": None}))
            r = self._run_hud(root)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout, "")

            # 2. awaiting_user renders '?'
            (root / ".llm" / "loop-state.json").write_text(json.dumps({
                "status": "awaiting_user", "current_step": "2",
                "steps": {"0": {"status": "done"}, "1": {"status": "done"}, "2": {"status": "in_progress"}},
            }))
            r = self._run_hud(root)
            self.assertEqual(r.returncode, 0)
            self.assertIn("?", r.stdout)
            self.assertIn("Plan Make", r.stdout)

            # 3. from-plan skipped count uses active steps (5/8, not 5/13) and preserves !2
            (root / ".llm" / "loop-state.json").write_text(json.dumps({
                "status": "in_progress", "current_step": "8",
                "steps": {
                    "-1": {"status": "skipped"}, "0": {"status": "skipped"}, "1": {"status": "skipped"},
                    "2": {"status": "skipped"}, "3": {"status": "skipped"},
                    "4": {"status": "done"}, "4.5": {"status": "done"}, "5": {"status": "done"},
                    "6": {"status": "done"}, "7": {"status": "done"}, "8": {"status": "in_progress"},
                },
                "open_findings": [{"n": 1, "status": "open"}, {"n": 2, "status": "open"}],
            }))
            r = self._run_hud(root)
            self.assertIn("5/8", r.stdout)
            self.assertTrue(r.stdout.strip().endswith("!2"), r.stdout)

            # 4. Stale blocked step does not override active in_progress step
            (root / ".llm" / "loop-state.json").write_text(json.dumps({
                "status": "in_progress", "current_step": "5",
                "steps": {"4": {"status": "blocked"}, "5": {"status": "in_progress"}},
            }))
            r = self._run_hud(root)
            self.assertNotIn("blocked at", r.stdout)
            self.assertIn("Agent Review", r.stdout)

            # 5. Long step name & emoji reason preserve !N within 50 codepoints
            (root / ".llm" / "loop-state.json").write_text(json.dumps({
                "status": "in_progress", "current_step": "very-long-custom-step-name-overflow",
                "steps": {"4": {"status": "in_progress"}},
                "open_findings": [{"n": 1, "status": "open"}, {"n": 2, "status": "open"}],
            }))
            r = self._run_hud(root)
            out = r.stdout.rstrip("\n")
            self.assertTrue(out.endswith("!2"), out)
            self.assertLessEqual(len(out), 50)

            # 5b. Blocked reason with emoji preserves !3 without splitting UTF-16 surrogates
            (root / ".llm" / "loop-state.json").write_text(json.dumps({
                "status": "blocked", "current_step": "4.5",
                "blocked_reason": "verify_repairs limit hit " + ("🚨" * 20),
                "steps": {"4.5": {"status": "blocked"}},
                "open_findings": [{"n": 1, "status": "open"}, {"n": 2, "status": "open"}, {"n": 3, "status": "open"}],
            }))
            r = self._run_hud(root)
            out = r.stdout.rstrip("\n")
            self.assertTrue(out.endswith("!3"), out)
            self.assertLessEqual(len(out), 50)
            out.encode("utf-8")  # fails on unpaired surrogates

            # 6. Stops walking up at .git boundary
            child_repo = root / "nested-repo"
            (child_repo / ".git").mkdir(parents=True)
            sub = child_repo / "src"
            sub.mkdir()
            r = self._run_hud(sub)
            self.assertEqual(r.returncode, 0)
            self.assertEqual(r.stdout, "")


if __name__ == "__main__":
    unittest.main()
