#!/usr/bin/env python3
"""Unit tests for Unit 1 Dual-JSONL telemetry, symmetric retry detector, and excess-token attribution."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import diagnose_excess  # noqa: E402
import run_suite  # noqa: E402
import telemetry  # noqa: E402


def _tool_event(
    call_id: str,
    tool: str,
    inp: dict,
    output: str,
    *,
    status: str = "completed",
    exit_code: int | None = None,
    stderr: str = "",
    start_ms: int = 1000,
    end_ms: int = 1050,
) -> dict:
    meta: dict = {}
    if exit_code is not None:
        meta["exitCode"] = exit_code
    if stderr:
        meta["stderr"] = stderr
    return {
        "type": "tool_use",
        "part": {
            "callID": call_id,
            "tool": tool,
            "state": {
                "status": status,
                "input": inp,
                "output": output,
                "metadata": meta,
                "time": {"start": start_ms, "end": end_ms},
            },
        },
    }


def _step_finish(in_tok: int, out_tok: int, cost: float = 0.001, reasoning: int = 0) -> dict:
    return {
        "type": "step_finish",
        "part": {
            "tokens": {
                "input": in_tok,
                "output": out_tok,
                "reasoning": reasoning,
                "cache": {"read": 0, "write": 0},
            },
            "cost": cost,
        },
    }


class TestSymmetricRetryDetector(unittest.TestCase):
    def test_arm1a_shell_nonzero_exit_retry_detected(self) -> None:
        """arm_1a rg/sed non-zero exit followed by corrected call is detected as a retry."""
        events = [
            _tool_event(
                "c1",
                "shell",
                {"command": "rg --bad-flag foo src/"},
                "rg: unrecognized option '--bad-flag'",
                exit_code=2,
            ),
            _step_finish(500, 50),
            _tool_event(
                "c2",
                "shell",
                {"command": "rg -F foo src/"},
                "src/a.ts:10:const foo = 1;",
                exit_code=0,
            ),
            _step_finish(600, 60),
        ]
        tel = run_suite.parse_telemetry(events, trial_id="T1.1__arm_1a__cold__r1")
        calls = tel["call_records"]
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]["tool"], "rg")
        self.assertEqual(calls[0]["exit_code"], 2)
        self.assertEqual(calls[0]["error_taxonomy"], "INVALID_ARGS")
        self.assertIsNone(calls[0]["retry_of"])
        self.assertEqual(calls[1]["retry_of"], 0)
        self.assertEqual(tel["retries"], 1)

    def test_arm2_ags_error_and_truncation_retry_detected(self) -> None:
        """arm_2 ags PATTERN_COMPLEXITY and tr:true followed by retry are both linked."""
        events = [
            _tool_event(
                "c1",
                "shell",
                {"command": "ags grep '(unclosed' src/"},
                "error[PATTERN_COMPLEXITY]: unclosed group",
                exit_code=2,
            ),
            _step_finish(400, 40),
            _tool_event(
                "c2",
                "shell",
                {"command": "ags grep -F '(unclosed' src/"},
                "@src/a.ts:10\n=foo\n#done c:false t:1 tr:true",
                exit_code=0,
            ),
            _step_finish(800, 60),
            _tool_event(
                "c3",
                "shell",
                {"command": "ags grep -F '(unclosed' src/a.ts"},
                "@src/a.ts:10\n=foo\n#done c:true t:1 tr:false",
                exit_code=0,
            ),
            _step_finish(500, 50),
        ]
        tel = run_suite.parse_telemetry(events, trial_id="T1.1__arm_2__cold__r1")
        calls = tel["call_records"]
        self.assertEqual(calls[0]["error_taxonomy"], "PATTERN_COMPLEXITY")
        self.assertEqual(calls[1]["retry_of"], 0)
        self.assertTrue(calls[1]["truncated"])
        self.assertEqual(calls[1]["trunc_trigger"], "tr:true")
        self.assertEqual(calls[2]["retry_of"], 1)
        self.assertEqual(tel["retries"], 2)

    def test_arm1b_native_empty_output_and_repeated_call(self) -> None:
        """Native tool empty output and repeated near-identical calls are flagged symmetrically."""
        events = [
            _tool_event("c1", "grep", {"pattern": "missingSym", "path": "src"}, "", exit_code=0),
            _step_finish(300, 30),
            _tool_event("c2", "grep", {"pattern": "missingSym", "path": "src/lib"}, "src/lib/a.ts:1:x", exit_code=0),
            _step_finish(350, 30),
            _tool_event("c3", "read", {"filePath": "src/lib/a.ts", "offset": 1, "limit": 40}, "1: x", exit_code=0),
            _step_finish(400, 40),
            _tool_event("c4", "read", {"filePath": "src/lib/a.ts", "offset": 1, "limit": 40}, "1: x", exit_code=0),
            _step_finish(400, 40),
        ]
        tel = run_suite.parse_telemetry(events, trial_id="T1.1__arm_1b__cold__r1")
        calls = tel["call_records"]
        self.assertEqual(calls[0]["error_taxonomy"], "EMPTY_RESULT")
        self.assertEqual(calls[1]["retry_of"], 0)
        self.assertIsNone(calls[2]["retry_of"])
        self.assertEqual(calls[3]["retry_of"], 2)
        self.assertEqual(calls[3]["error_taxonomy"], "REPEATED_CALL")
        self.assertEqual(tel["retries"], 2)

    def test_clean_distinct_calls_have_zero_retries(self) -> None:
        """Distinct successful calls across different files/symbols produce 0 retries."""
        events = [
            _tool_event("c1", "shell", {"command": "rg -n validateToken src/auth"}, "src/auth/jwt.ts:12:fn", exit_code=0),
            _step_finish(300, 30),
            _tool_event("c2", "shell", {"command": "sed -n '1,40p' src/auth/jwt.ts"}, "1: export ...", exit_code=0),
            _step_finish(400, 40),
        ]
        tel = run_suite.parse_telemetry(events, trial_id="T1.1__arm_1a__cold__r1")
        self.assertEqual(tel["retries"], 0)
        for c in tel["call_records"]:
            self.assertIsNone(c["retry_of"])
            self.assertEqual(c["latency_ms"], 50)

    def test_ags_jsonl_truncated_false_and_help_not_misclassified(self) -> None:
        """JSONL 'truncated':false and '--help' output must not trigger false truncation or INVALID_ARGS."""
        events = [
            _tool_event(
                "c1",
                "shell",
                {"command": "ags --no-graph grep MAX_RETRIES src/"},
                '{"type":"match","path":"src/a.ts","line":3}\n{"type":"meta","truncated":false,"total":1}',
                exit_code=0,
            ),
            _step_finish(400, 40),
            _tool_event(
                "c2",
                "shell",
                {"command": "ags --no-graph read src/a.ts:1-20"},
                '{"type":"content","text":"const MAX_RETRIES = 3;"}\n{"type":"meta","truncated":false}',
                exit_code=0,
            ),
            _step_finish(450, 45),
            _tool_event(
                "c3",
                "shell",
                {"command": "ags --no-graph glob --help"},
                "Usage: ags glob [PATTERN...]",
                exit_code=0,
            ),
            _step_finish(300, 30),
        ]
        tel = run_suite.parse_telemetry(events, trial_id="T5.3__arm_2__cold__r1")
        calls = tel["call_records"]
        self.assertFalse(calls[0]["truncated"])
        self.assertIsNone(calls[0]["error_taxonomy"])
        self.assertFalse(calls[1]["truncated"])
        self.assertIsNone(calls[1]["retry_of"])
        self.assertIsNone(calls[2]["error_taxonomy"])
        self.assertEqual(tel["retries"], 0)


class TestV2SchemaAndExcessDecomposition(unittest.TestCase):
    def test_v2_trial_schema_fields_present(self) -> None:
        events = [
            _tool_event("c1", "shell", {"command": "ags grep foo"}, "@a.ts:1\n=foo\n#done c:true t:1 tr:false", exit_code=0),
            _step_finish(1000, 100, cost=0.002),
        ]
        tel = run_suite.parse_telemetry(events, trial_id="T1.1__arm_2__cold__r1")
        v2 = telemetry.build_trial_v2_fields(
            trial_id="T1.1__arm_2__cold__r1",
            task={"task_id": "T1.1"},
            arm="arm_2",
            cell="cold",
            commit_sha="deadbeef",
            wall_ms=1234,
            graph_index_ms=None,
            rss_peak_mb=9.5,
            telemetry=tel,
            graded={"pass": True, "oracle_score": 1.0, "secret_leaked": False, "false_exact_claim": False},
            call_records=tel["call_records"],
        )
        for key in (
            "trial_id", "stratum", "weight", "run_type", "cached_baseline_ref",
            "commit_sha", "wall_ms", "rss_peak_mb", "tokens", "tool_choice_ratio",
            "oracle", "error_taxonomy", "early_stop",
        ):
            self.assertIn(key, v2)
        self.assertEqual(v2["stratum"], "cat1")
        self.assertEqual(v2["tokens"]["in"], 1000)
        self.assertEqual(v2["oracle"]["pass"], True)

    def test_excess_token_buckets_add_up_exactly(self) -> None:
        trials = [
            {
                "trial_id": "T2.4__arm_1a__cold__r1",
                "task_id": "T2.4",
                "arm": "arm_1a",
                "cache_cell": "cold",
                "run_index": 1,
                "total_model_tokens": 2000,
            },
            {
                "trial_id": "T2.4__arm_2__cold__r1",
                "task_id": "T2.4",
                "arm": "arm_2",
                "cache_cell": "cold",
                "run_index": 1,
                "total_model_tokens": 10000,
            },
        ]
        tool_calls = [
            # arm_1a: 1 normal call, 1200 B output
            {"trial_id": "T2.4__arm_1a__cold__r1", "call_idx": 0, "stdout_bytes": 1200, "stderr_bytes": 0, "retry_of": None, "step_total_tokens": 1500},
            # arm_2: 1 oversized call (24,800 B -> 20,000 B over cap -> 5,000 tok), 1 retry (1,200 tok), 1 extra normal call (1,000 tok)
            {"trial_id": "T2.4__arm_2__cold__r1", "call_idx": 0, "stdout_bytes": 24800, "stderr_bytes": 0, "retry_of": None, "step_total_tokens": 6000},
            {"trial_id": "T2.4__arm_2__cold__r1", "call_idx": 1, "stdout_bytes": 400, "stderr_bytes": 0, "retry_of": 0, "step_total_tokens": 1200},
            {"trial_id": "T2.4__arm_2__cold__r1", "call_idx": 2, "stdout_bytes": 800, "stderr_bytes": 0, "retry_of": None, "step_total_tokens": 1000},
        ]
        rep = diagnose_excess.decompose_excess(trials, tool_calls)
        b = rep["buckets"]
        bucket_sum = (
            b["retries"]["tokens"]
            + b["oversized_output"]["tokens"]
            + b["extra_calls"]["tokens"]
            + b["other"]["tokens"]
        )
        self.assertEqual(rep["excess_total_tokens"], 8000)
        self.assertEqual(bucket_sum, rep["excess_total_tokens"])
        self.assertEqual(b["retries"]["tokens"], 1200)
        self.assertEqual(b["oversized_output"]["tokens"], 5000)
        self.assertEqual(b["extra_calls"]["tokens"], 1000)
        self.assertEqual(b["other"]["tokens"], 800)
        self.assertEqual(rep["proposed_unit_order"][0], "Unit 2 (Output caps)")


class TestUniformExitCodeAndTimeout(unittest.TestCase):
    def test_uniform_exit_code_retry_symmetry(self) -> None:
        """arm_1a shell nonzero and arm_2 ags nonzero are retried symmetrically by exit code."""
        arm1a_events = [
            _tool_event("c1", "shell", {"command": "rg missing src/"},
                         "", exit_code=1, stderr=""),
            _step_finish(300, 30),
            _tool_event("c2", "shell", {"command": "rg missing src/lib/"},
                         "src/lib/a.ts:1:hit", exit_code=0),
            _step_finish(300, 30),
        ]
        arm2_events = [
            _tool_event("c1", "shell", {"command": "ags grep missing src"},
                         "no matches", exit_code=1),
            _step_finish(300, 30),
            _tool_event("c2", "shell", {"command": "ags grep missing src -F"},
                         "@src/lib/a.ts:1\n=hit\n#done tr:false", exit_code=0),
            _step_finish(300, 30),
        ]
        t1 = run_suite.parse_telemetry(arm1a_events, trial_id="T1__arm_1a__r1")
        t2 = run_suite.parse_telemetry(arm2_events, trial_id="T1__arm_2__r1")
        self.assertEqual(t1["retries"], 1)
        self.assertEqual(t2["retries"], 1)
        self.assertEqual(t1["exit_code_retries"], 1)
        self.assertEqual(t2["exit_code_retries"], 1)
        self.assertEqual(t1["timeout_retries"], 0)
        self.assertEqual(t2["timeout_retries"], 0)

    def test_timeout_counted_and_defective(self) -> None:
        events = [
            _tool_event("c1", "shell", {"command": "ags grep slow src"},
                         "", status="error", exit_code=1,
                         stderr="timed out after 120s"),
            _step_finish(300, 30),
            _tool_event("c2", "shell", {"command": "ags grep slow src -F"},
                         "@src/a.ts:1\n=x\n#done", exit_code=0),
            _step_finish(300, 30),
        ]
        tel = run_suite.parse_telemetry(events, trial_id="T1__arm_2__r1")
        self.assertTrue(tel["call_records"][0]["timed_out"])
        self.assertEqual(tel["timeout_retries"], 1)
        self.assertEqual(tel["retries"], 1)


if __name__ == "__main__":
    unittest.main()
