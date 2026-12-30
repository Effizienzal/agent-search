#!/usr/bin/env python3
"""Pure-stdlib unit tests for the Phase 5 v3 holdout generator and eval runner."""
from __future__ import annotations

import json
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


if __name__ == "__main__":
    unittest.main()
