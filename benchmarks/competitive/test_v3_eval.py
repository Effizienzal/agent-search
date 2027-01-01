#!/usr/bin/env python3
"""Pure-stdlib unit tests for the Phase 5 v3 holdout generator and eval runner."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import build_v3_holdout as holdout  # noqa: E402
import grade  # noqa: E402
import run_v3_eval as runner  # noqa: E402


def _trial(repo: str, task: str, arm: str, passed: bool, cost: float,
           tokens: int = 100, calls: int = 2, retries: int = 0,
           stratum: str = "S1", false_exact: bool = False,
           leaked: bool = False) -> dict:
    return {
        "repo_id": repo, "task_id": task, "stratum": stratum, "arm": arm,
        "pass": passed, "cost_usd": cost, "total_model_tokens": tokens,
        "first_executions": calls, "retries": retries,
        "false_exact_claim": false_exact, "secret_leaked": leaked,
    }


class TestHoldout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        cls.root = Path(cls._td.name) / "repos"
        cls.out = Path(cls._td.name) / "out"
        cls.tasks, cls.oracles = holdout.build_holdout(cls.root, cls.out)

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def test_counts_strata_and_files(self):
        tasks, oracles = self.tasks, self.oracles
        self.assertEqual(len(tasks), 48)
        self.assertEqual(len(oracles), 48)
        repos = {t["repo_id"] for t in tasks}
        self.assertEqual(len(repos), 24)
        per_repo = Counter(t["repo_id"] for t in tasks)
        self.assertTrue(all(v == 2 for v in per_repo.values()))
        counts = Counter(t["stratum"] for t in tasks)
        self.assertEqual(counts, {"S1": 10, "S2": 8, "S3": 10,
                                  "S4": 8, "S5": 6, "S6": 6})
        graph = Counter(t["stratum"] for t in tasks if t["graph_eligible"])
        self.assertEqual(graph.get("S1"), 10)
        self.assertEqual(graph.get("S2"), 4)
        self.assertEqual(graph.get("S3"), 10)
        self.assertNotIn("S4", graph)
        self.assertNotIn("S5", graph)
        self.assertNotIn("S6", graph)
        s2_graph_repos = {t["repo_id"] for t in tasks
                          if t["stratum"] == "S2" and t["graph_eligible"]}
        self.assertEqual(len(s2_graph_repos), 2)
        self.assertTrue((self.out / "v3_tasks.json").exists())
        self.assertTrue((self.out / "v3_oracles.json").exists())

    def test_oracles_valid_and_grade_compatible(self):
        supported = set(grade._DISPATCH.keys()) | {"unit_test"}
        for task in self.tasks:
            tid = task["task_id"]
            self.assertIn(tid, self.oracles)
            oracle = self.oracles[tid]
            self.assertIn(oracle.get("type"), supported, tid)
            # Grading a dummy answer must return the exact contract and never crash.
            res = grade.grade_task(task, oracle, "dummy answer", None,
                                   {"total_model_tokens": 0})
            for k in ("pass", "oracle_score", "secret_leaked",
                      "false_exact_claim", "reason"):
                self.assertIn(k, res, tid)
            self.assertNotIn("unsupported oracle", res["reason"], tid)
            self.assertNotIn("grader_error", res["reason"], tid)

    def test_repos_clean_committed_and_no_hardcoded_paths(self):
        by_repo = {}
        for t in self.tasks:
            by_repo.setdefault(t["repo_id"], t)
        for repo_id, task in by_repo.items():
            repo = self.root / repo_id
            head = subprocess.run(
                ["git", "-C", str(repo), "rev-parse", "HEAD"],
                capture_output=True, text=True, check=True).stdout.strip()
            self.assertEqual(head, task["repo_commit"], repo_id)
            status = subprocess.run(
                ["git", "-C", str(repo), "status", "--porcelain"],
                capture_output=True, text=True, check=True).stdout
            self.assertEqual(status.strip(), "", repo_id)
        payloads = [
            (self.out / "v3_tasks.json").read_text(encoding="utf-8"),
            (self.out / "v3_oracles.json").read_text(encoding="utf-8"),
        ]
        for repo_id in by_repo:
            for p in (self.root / repo_id).rglob("*"):
                if p.is_file() and ".git" not in p.parts:
                    try:
                        payloads.append(p.read_text(encoding="utf-8"))
                    except UnicodeDecodeError:
                        pass
        for text in payloads:
            self.assertNotIn("/Users/", text)
            self.assertNotIn("/home/", text)

    def test_stratum2_oversized_and_minified(self):
        for t in self.tasks:
            if t["stratum"] != "S2":
                continue
            repo = self.root / t["repo_id"]
            gen = list((repo / "gen").glob("generated_tables_*.ts"))[0]
            self.assertGreater(gen.stat().st_size, 1_572_864)
            mini = repo / "min" / "bundle.min.js"
            data = mini.read_text(encoding="utf-8")
            self.assertGreater(len(data.encode()), 8192)
            self.assertNotIn("\n", data)

    def test_stratum4_noisy_matches_and_many_files(self):
        for t in self.tasks:
            if t["stratum"] != "S4" or not str(t["task_id"]).endswith(tuple(
                    str(x) for x in range(10))):
                continue
            repo = self.root / t["repo_id"]
            all_files = [p for p in repo.rglob("*") if p.is_file() and ".git" not in p.parts]
            self.assertGreaterEqual(len(all_files), 100)


class TestAnalysis(unittest.TestCase):
    def _synthetic(self) -> list[dict]:
        trials = []
        # 4 repos x 2 tasks; arm_1a solves all at cost 2.0, arm_2 solves all at 1.0.
        costs = [("arm_1a", 2.0), ("arm_2", 1.0)]
        for r in range(4):
            repo = f"repo_{r}"
            for j in range(2):
                tid = f"V3-S1-{r * 2 + j:02d}"
                for arm, cost in costs:
                    trials.append(_trial(
                        repo, tid, arm, True, cost, tokens=100 + r,
                        calls=3, retries=0, stratum="S1"))
        # Add S5 trials for Cat5 metric.
        for arm, cost in costs:
            trials.append(_trial("repo_s5", "V3-S5-01", arm, arm == "arm_2",
                                 cost, calls=3, stratum="S5"))
        return trials

    def test_cps_relative_and_metrics(self):
        trials = self._synthetic()
        summary = runner.analyze_trials(trials)
        self.assertEqual(summary["ags_arm"], "arm_2")
        self.assertEqual(summary["baseline_arm"], "arm_1a")
        base = summary["arms"]["arm_1a"]
        ags = summary["arms"]["arm_2"]
        # arm_1a: 9 trials, 8 solved, total cost 18.0 -> CPS 2.25
        self.assertEqual(base["trials"], 9)
        self.assertEqual(base["solved"], 8)
        self.assertAlmostEqual(base["cps"], 18.0 / 8, places=6)
        self.assertAlmostEqual(base["pass_at_1"], 8 / 9, places=6)
        # arm_2: 9 trials, 9 solved, total cost 9.0 -> CPS 1.0
        self.assertAlmostEqual(ags["cps"], 9.0 / 9, places=6)
        self.assertAlmostEqual(summary["relative_cps"], (9.0 / 9) / (18.0 / 8), places=6)
        self.assertAlmostEqual(ags["mean_calls_per_trial"], 3.0)
        self.assertAlmostEqual(ags["retry_rate"], 0.0)
        self.assertAlmostEqual(ags["cat5_pass_rate"], 1.0)
        self.assertAlmostEqual(base["cat5_pass_rate"], 0.0)
        self.assertEqual(summary["gates"]["false_completion_count"], 0)
        self.assertIn(summary["verdict"], ("GO", "PIVOT", "NO-GO"))

    def test_cluster_bootstrap_deterministic(self):
        trials = self._synthetic()
        a = runner.cluster_bootstrap_relative_cps(
            trials, "arm_2", "arm_1a", n_resamples=1000, seed=42)
        b = runner.cluster_bootstrap_relative_cps(
            trials, "arm_2", "arm_1a", n_resamples=1000, seed=42)
        self.assertEqual(a, b)
        self.assertEqual(a["n_clusters"], 5)
        self.assertEqual(a["n_resamples"], 1000)
        self.assertIsNotNone(a["ci_low"])
        self.assertIsNotNone(a["ci_high"])
        self.assertLessEqual(a["ci_low"], a["point"] + 1e-9)
        self.assertGreaterEqual(a["ci_high"], a["point"] - 1e-9)
        self.assertAlmostEqual(a["point"], (9.0 / 9) / (18.0 / 8), places=6)
        # Per-stratum CI included in summary.
        summary = runner.analyze_trials(trials, n_resamples=200, seed=42)
        self.assertIn("S1", summary["bootstrap"]["strata"])
        self.assertIn("overall", summary["bootstrap"])

    def test_false_completion_gate_is_no_go(self):
        trials = self._synthetic()
        trials.append(_trial("repo_0", "V3-S5-02", "arm_2", False, 0.0,
                             stratum="S5", false_exact=True))
        summary = runner.analyze_trials(trials, n_resamples=100)
        self.assertEqual(summary["gates"]["false_completion_count"], 1)
        self.assertEqual(summary["verdict"], "NO-GO")


class TestScheduleAndSpend(unittest.TestCase):
    def test_ab_ba_ordering_and_arm3_cap(self):
        tasks = [
            {"task_id": "V3-S1-01", "stratum": "S1", "graph_eligible": True},
            {"task_id": "V3-S1-02", "stratum": "S1", "graph_eligible": False},
            {"task_id": "V3-S1-03", "stratum": "S1", "graph_eligible": True},
            {"task_id": "V3-S1-04", "stratum": "S1", "graph_eligible": False},
        ]
        sched = runner.build_schedule(tasks, ["arm_1a", "arm_2"],
                                      arm3_on_graph=True, max_arm3=1)
        seq = [(t["task_id"], arm) for t, arm in sched]
        self.assertEqual(seq, [
            ("V3-S1-01", "arm_1a"), ("V3-S1-01", "arm_2"), ("V3-S1-01", "arm_3"),
            ("V3-S1-02", "arm_2"), ("V3-S1-02", "arm_1a"),
            ("V3-S1-03", "arm_1a"), ("V3-S1-03", "arm_2"),
            ("V3-S1-04", "arm_2"), ("V3-S1-04", "arm_1a"),
        ])
        # Default no arm3.
        sched2 = runner.build_schedule(tasks)
        self.assertNotIn("arm_3", [a for _, a in sched2])
        self.assertEqual([a for _, a in sched2[:2]], ["arm_1a", "arm_2"])
        self.assertEqual([a for _, a in sched2[2:4]], ["arm_2", "arm_1a"])

    def test_spend_cap_stops_scheduling(self):
        tasks = [{"task_id": f"V3-S1-0{i}", "stratum": "S1",
                  "graph_eligible": False} for i in range(1, 6)]
        sched = runner.build_schedule(tasks)
        self.assertEqual(len(sched), 10)
        calls = []

        def fake(job):
            calls.append(job)
            return {"task_id": job[0]["task_id"], "arm": job[1],
                    "cost_usd": 1.0, "pass": False}

        recs = runner.run_jobs(sched, fake, concurrency=1, max_spend_usd=2.5)
        self.assertEqual(len(recs), 3)
        self.assertEqual(len(calls), 3)
        # Cap hit exactly at 2.0 -> no further new trials scheduled.
        calls.clear()
        recs2 = runner.run_jobs(sched, fake, concurrency=1, max_spend_usd=2.0)
        self.assertEqual(len(recs2), 2)
        self.assertEqual(len(calls), 2)
        # Zero cap runs nothing.
        calls.clear()
        recs3 = runner.run_jobs(sched, fake, concurrency=1, max_spend_usd=0.0)
        self.assertEqual(recs3, [])
        self.assertEqual(calls, [])

    def test_env_parsing(self):
        env = runner.parse_env_args([
            "AGS_EXP_SLICE=1", "AGS_EXP_DELTA=1", "AGS_EXP_PREFETCH=1",
            "AGS_EXP_REWRITE=1",
        ])
        self.assertEqual(env["AGS_EXP_SLICE"], "1")
        self.assertEqual(env["AGS_EXP_REWRITE"], "1")
        with self.assertRaises(ValueError):
            runner.parse_env_args(["NO_EQUALS"])


class TestDropinShims(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)
        self.fix = self.tmp / "fix"
        self.fix.mkdir()
        (self.fix / "a.txt").write_text("alpha needle\nbeta\n", encoding="utf-8")
        self.log = self.tmp / "shim.log"
        self.shims_dir = runner.REPO_ROOT / "tools" / "shims"
        self.fake_ags = self.tmp / "fake_ags"
        self.fake_ags.write_text(
            "#!/bin/sh\n"
            "printf 'FAKE_AGS:%s\\n' \"$*\"\n",
            encoding="utf-8",
        )
        self.fake_ags.chmod(0o755)
        self.real_rg = runner._find_real_binary("rg", self.shims_dir)
        self.real_fd = runner._find_real_binary("fd", self.shims_dir)

    def tearDown(self):
        self._td.cleanup()

    def _shim_env(self, **extra: str) -> dict[str, str]:
        env = dict(os.environ)
        for k in ("AGS_PASSTHROUGH", "AGS_EXP_REWRITE", "AGS_AGENT_CALL",
                  "AGS_SHIM_EXTRA_ARGS"):
            env.pop(k, None)
        env["AGS_BIN"] = str(self.fake_ags)
        env["AGS_SHIM_LOG"] = str(self.log)
        env["PATH"] = f"{self.shims_dir}{os.pathsep}{os.environ.get('PATH', '')}"
        env.update(extra)
        return env

    def test_rg_shim_compact_output_without_auto_l3(self):
        ags_bin = os.environ.get("AGS_BIN")
        if not ags_bin or not Path(ags_bin).is_file():
            self.skipTest("AGS_BIN not set")
        ts_file = self.fix / "sample.ts"
        ts_file.write_text(
            "export function alpha() {\n"
            "  const first = needle;\n"
            "  const second = needle;\n"
            "  return first + second;\n"
            "}\n",
            encoding="utf-8",
        )
        r = subprocess.run(
            [str(self.shims_dir / "rg"), "needle", "sample.ts"],
            cwd=str(self.fix),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=self._shim_env(AGS_AGENT_CALL="1", AGS_BIN=ags_bin),
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("# zoom=L3", r.stdout)
        self.assertNotIn("export function alpha()", r.stdout)
        self.assertIn("sample.ts:2:   const first = needle;", r.stdout)
        self.assertIn("sample.ts:3:   const second = needle;", r.stdout)
        # Clean 0-skip/0-warning shim hits intentionally suppress #done to eliminate 1-call tax.
        self.assertNotIn("#done", r.stdout)

    def test_rg_agent_call_routes_non_tty_and_extra_args(self):
        r = subprocess.run(
            [str(self.shims_dir / "rg"), "needle", "a.txt"],
            cwd=str(self.fix),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=self._shim_env(AGS_AGENT_CALL="1", AGS_SHIM_EXTRA_ARGS="--no-graph"),
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "FAKE_AGS:--no-graph grep --max-file-bytes 4194304 needle a.txt")
        self.assertIn("shim=rg mode=ags", self.log.read_text(encoding="utf-8"))

    def test_rg_agent_call_context_passthrough_and_c_flag(self):
        r_c = subprocess.run(
            [str(self.shims_dir / "rg"), "-C", "1", "needle", "a.txt"],
            cwd=str(self.fix),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=self._shim_env(AGS_AGENT_CALL="1"),
        )
        self.assertEqual(r_c.returncode, 0, r_c.stderr)
        self.assertEqual(r_c.stdout.strip(), "FAKE_AGS:grep --max-file-bytes 4194304 -C 1 needle a.txt")

    def test_rg_agent_call_passthrough_machine_flag_and_env(self):
        self.assertIsNotNone(self.real_rg, "real rg required")
        real = subprocess.run(
            [self.real_rg, "-l", "needle", "a.txt"],
            cwd=str(self.fix),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )
        shim_l = subprocess.run(
            [str(self.shims_dir / "rg"), "-l", "needle", "a.txt"],
            cwd=str(self.fix),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=self._shim_env(AGS_AGENT_CALL="1"),
        )
        self.assertEqual(shim_l.returncode, real.returncode)
        self.assertEqual(shim_l.stdout, real.stdout)
        self.assertEqual(shim_l.stderr, real.stderr)
        self.assertIn("shim=rg mode=passthrough", self.log.read_text(encoding="utf-8"))

        self.log.write_text("", encoding="utf-8")
        shim_env = subprocess.run(
            [str(self.shims_dir / "rg"), "needle", "a.txt"],
            cwd=str(self.fix),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=self._shim_env(AGS_AGENT_CALL="1", AGS_PASSTHROUGH="1"),
        )
        self.assertEqual(shim_env.returncode, 0)
        self.assertNotIn("FAKE_AGS:", shim_env.stdout)
        self.assertIn("shim=rg mode=passthrough env", self.log.read_text(encoding="utf-8"))

    def test_rg_without_agent_call_stays_passthrough_non_tty(self):
        self.assertIsNotNone(self.real_rg, "real rg required")
        r = subprocess.run(
            [str(self.shims_dir / "rg"), "needle", "a.txt"],
            cwd=str(self.fix),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=self._shim_env(),
        )
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("FAKE_AGS:", r.stdout)
        self.assertIn("shim=rg mode=passthrough stdin-not-tty",
                      self.log.read_text(encoding="utf-8"))

    def test_fd_agent_call_routes_non_tty_and_extra_args(self):
        r = subprocess.run(
            [str(self.shims_dir / "fd"), "a"],
            cwd=str(self.fix),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=self._shim_env(AGS_AGENT_CALL="1", AGS_SHIM_EXTRA_ARGS="--no-graph"),
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "FAKE_AGS:--no-graph glob --format text *a*")
        self.assertIn("shim=fd mode=ags", self.log.read_text(encoding="utf-8"))

    def test_dropin_shims_parser_and_trial_record(self):
        parser = runner._build_parser()
        default_args = parser.parse_args([])
        self.assertTrue(default_args.dropin_shims)
        disabled_args = parser.parse_args(["--no-dropin-shims"])
        self.assertFalse(disabled_args.dropin_shims)
        enabled_args = parser.parse_args(["--dropin-shims"])
        self.assertTrue(enabled_args.dropin_shims)

        task = {"task_id": "V3-S1-01", "stratum": "S1", "repo_id": "r0"}
        empty = {"cost_usd": 0.0, "provider_input_tokens": 0,
                 "provider_output_tokens": 0, "provider_reasoning_tokens": 0,
                 "total_model_tokens": 0, "first_executions": 0,
                 "retries": 0, "ags_call_ratio": 0.0, "final_text": ""}
        graded = {"pass": False, "oracle_score": 0.0, "secret_leaked": False,
                  "false_exact_claim": False, "reason": ""}
        rec_on = runner._trial_record(task, "arm_2", default_args, empty, graded, 1)
        rec_off = runner._trial_record(task, "arm_2", disabled_args, empty, graded, 1)
        self.assertTrue(rec_on["dropin_shims"])
        self.assertFalse(rec_off["dropin_shims"])

    def test_configure_dropin_shims_for_arms(self):
        for arm in ("arm_2", "arm_3"):
            shim_dir = self.tmp / f"shim_{arm}"
            real_bin = self.tmp / f"real_{arm}"
            shim_dir.mkdir()
            env = {"PATH": str(shim_dir), "AGS_SHIM_EXTRA_ARGS": "stale"}
            runner._configure_dropin_shims(arm, shim_dir, real_bin, self.fake_ags, env)
            self.assertEqual(env["AGS_AGENT_CALL"], "1")
            self.assertEqual(env["AGS_BIN"], str(self.fake_ags.resolve()))
            if arm == "arm_2":
                self.assertEqual(env["AGS_SHIM_EXTRA_ARGS"], "--no-graph")
            else:
                self.assertNotIn("AGS_SHIM_EXTRA_ARGS", env)
            self.assertEqual(env["PATH"], f"{shim_dir}{os.pathsep}{real_bin}")
            for name in ("rg", "fd"):
                self.assertTrue((shim_dir / name).is_symlink())
                self.assertEqual((shim_dir / name).resolve(),
                                 (self.shims_dir / name).resolve())
                if shutil.which(name):
                    self.assertTrue((real_bin / name).exists())
            for tool in ("ls", "cat", "sed", "head", "tail", "nl", "wc", "du"):
                if shutil.which(tool):
                    self.assertTrue((shim_dir / tool).exists(), tool)

        # arm_1a must remain completely untouched.
        shim_1a = self.tmp / "shim_arm_1a"
        real_1a = self.tmp / "real_arm_1a"
        shim_1a.mkdir()
        env_1a = {"PATH": str(shim_1a)}
        runner._configure_dropin_shims("arm_1a", shim_1a, real_1a, self.fake_ags, env_1a)
        self.assertEqual(env_1a, {"PATH": str(shim_1a)})
        self.assertEqual(list(shim_1a.iterdir()), [])
        self.assertFalse(real_1a.exists())


class TestEvalHarnessFixes(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def test_shared_card_byte_identical_and_overhead_billing(self):
        shared = HERE / "cards" / "arm_shared.md"
        base = HERE / "cards" / "arm_1a.md"
        self.assertTrue(shared.exists())
        self.assertEqual(shared.read_bytes(), base.read_bytes())
        parser = runner._build_parser()
        default_args = parser.parse_args([])
        shared_args = parser.parse_args(["--shared-card"])
        self.assertFalse(default_args.shared_card)
        self.assertTrue(shared_args.shared_card)
        self.assertEqual(runner.plugin_overhead_tokens_for("arm_2", shared_args), 0)
        self.assertEqual(runner.plugin_overhead_tokens_for("arm_1a", shared_args), 0)
        arm2_bytes = (HERE / "cards" / "arm_2.md").stat().st_size
        base_bytes = base.stat().st_size
        expected = max(0, (arm2_bytes - base_bytes + 3) // 4)
        self.assertEqual(runner.plugin_overhead_tokens_for("arm_2", default_args), expected)
        tele = {"cost_usd": 0.0, "provider_input_tokens": 100,
                "provider_output_tokens": 20, "provider_reasoning_tokens": 0,
                "total_model_tokens": 120, "first_executions": 1,
                "retries": 0, "ags_call_ratio": 0.0, "final_text": ""}
        graded = {"pass": True, "oracle_score": 1.0, "secret_leaked": False,
                  "false_exact_claim": False, "reason": ""}
        task = {"task_id": "V3-S1-01", "stratum": "S1", "repo_id": "r0"}
        rec = runner._trial_record(task, "arm_2", default_args, tele, graded, 50,
                                   git_sha="abc", blood_lock_sha256="lock",
                                   index_timed_out=True, index_rc=None,
                                   index_error="timeout after 120s",
                                   graph_index_ms=120000)
        self.assertEqual(rec["plugin_overhead_tokens"], expected)
        self.assertEqual(rec["provider_input_tokens"], 100 + expected)
        self.assertEqual(rec["total_model_tokens"], 120 + expected)
        self.assertEqual(rec["git_sha"], "abc")
        self.assertEqual(rec["blood_lock_sha256"], "lock")
        self.assertTrue(rec["index_timed_out"])
        self.assertEqual(rec["index_error"], "timeout after 120s")
        rec_shared = runner._trial_record(task, "arm_2", shared_args, tele, graded, 50)
        self.assertEqual(rec_shared["plugin_overhead_tokens"], 0)
        self.assertEqual(rec_shared["provider_input_tokens"], 100)
        self.assertEqual(rec_shared["total_model_tokens"], 120)

    def test_exec_log_wrap_provenance_and_aggregation(self):
        shim_dir = self.tmp / "shim"
        shim_dir.mkdir()
        fake = self.tmp / "fake_cli"
        fake.write_text("#!/bin/sh\necho hello $1\nexit 3\n", encoding="utf-8")
        fake.chmod(0o755)
        log = self.tmp / "exec_log.jsonl"
        wrapped = runner.exec_log_wrap(
            shim_dir, "ags", fake, log, git_sha="deadbeef",
            binary_sha256="binhash", blood_lock_sha256="lockhash",
            env_flags={"AGS_X": "1"})
        r = subprocess.run([str(wrapped), "read", "a.ts"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 3)
        self.assertIn("hello read", r.stdout)
        lines = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(lines), 1)
        rec = lines[0]
        for key in ("cmd", "args", "rc", "elapsed_ms", "stdout_bytes",
                    "stderr_bytes", "git_sha", "binary_sha256",
                    "blood_lock_sha256", "env_flags"):
            self.assertIn(key, rec)
        self.assertEqual(rec["cmd"], "ags")
        self.assertEqual(rec["args"], ["read", "a.ts"])
        self.assertEqual(rec["rc"], 3)
        self.assertEqual(rec["stdout_bytes"], len("hello read\n"))
        self.assertEqual(rec["git_sha"], "deadbeef")
        self.assertEqual(rec["binary_sha256"], "binhash")
        self.assertEqual(rec["blood_lock_sha256"], "lockhash")
        self.assertEqual(rec["env_flags"]["AGS_X"], "1")

    def test_record_regression_revert_ledger(self):
        baseline = {"bootstrap": {"strata": {"S1": {"point": 1.0, "solved": 10},
                                             "S2": {"point": 1.0, "solved": 8}}}}
        cand_ok = {"bootstrap": {"strata": {"S1": {"point": 1.05, "solved": 10},
                                            "S2": {"point": 0.9, "solved": 8}}}}
        ledger = self.tmp / "history" / "reverts.jsonl"
        self.assertEqual(runner.record_regression_revert(
            baseline, cand_ok, "sha1", 1.25, ledger_path=ledger), [])
        self.assertFalse(ledger.exists())
        cand_reg = {"bootstrap": {"strata": {"S1": {"point": 1.25, "solved": 10},
                                             "S2": {"point": 1.0, "solved": 6}}}}
        entries = runner.record_regression_revert(
            baseline, cand_reg, "sha2", 2.5, ledger_path=ledger)
        self.assertEqual(len(entries), 2)
        self.assertTrue(ledger.exists())
        lines = [json.loads(x) for x in ledger.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(lines), 2)
        for rec in lines:
            for key in ("ts", "sha", "failing_gate", "metric_delta", "spend_usd"):
                self.assertIn(key, rec)
        self.assertEqual({r["failing_gate"] for r in lines},
                         {"relative_cps", "pass_at_1"})


if __name__ == "__main__":
    unittest.main()
