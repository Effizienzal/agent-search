#!/usr/bin/env python3
"""Excess-token attribution vs arm_1a from Dual-JSONL telemetry (§5 Unit 1).

Reads trials.jsonl + tool_calls.jsonl, pairs each ags arm trial against its
matched (task_id, cache_cell, run_index) arm_1a baseline, and decomposes total
excess tokens into 4 mutually exclusive, additive buckets:
  1. retries          — tokens from retry calls (retry_of != None)
  2. oversized_output — excess output tokens above the §3.2 cap (4,800 B ~ 1,200 tok)
  3. extra_calls      — tokens from non-retry calls beyond arm_1a's non-retry call count
  4. other            — exact residual (prompt/card diff, reasoning, framing, cache effects)

Invariant: retries + oversized_output + extra_calls + other == total_excess
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

# §3.2 default output cap: B = 1,200 tokens ≈ 4,800 UTF-8 bytes.
DEFAULT_CAP_BYTES = 4800
BYTES_PER_TOKEN = 4.0


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s:
            continue
        rows.append(json.loads(s))
    return rows


def _trial_tokens(trial: dict[str, Any]) -> int:
    if "total_model_tokens" in trial:
        return int(trial["total_model_tokens"])
    toks = trial.get("tokens") or {}
    return int(toks.get("in", 0)) + int(toks.get("out", 0)) + int(toks.get("reasoning", 0))


def _call_token_cost(call: dict[str, Any], fallback_per_call: float) -> float:
    st = int(call.get("step_total_tokens") or 0)
    if st > 0:
        return float(st)
    out_b = int(call.get("stdout_bytes") or 0) + int(call.get("stderr_bytes") or 0)
    if out_b > 0:
        return max(out_b / BYTES_PER_TOKEN, 1.0)
    return fallback_per_call


def _trial_components(
    trial: dict[str, Any],
    calls: list[dict[str, Any]],
    cap_bytes: int = DEFAULT_CAP_BYTES,
) -> dict[str, float]:
    """Compute per-trial oversized output tokens, retry tokens, and normal call stats.

    Oversized output (> cap_bytes) is attributed first (including the measured
    next-step input-token jump caused when the model ingests an oversized dump),
    so retries never absorb oversized-output blowups and buckets never double-count.
    """
    total_tok = float(_trial_tokens(trial))
    n_calls = len(calls)
    fallback = (total_tok / n_calls) if n_calls > 0 else 0.0

    # Per-call oversized output tokens (allocated to the step that pays for it).
    oversized_by_call = [0.0] * n_calls
    paid_on_next = [0.0] * n_calls
    for i, c in enumerate(calls):
        out_b = int(c.get("stdout_bytes") or 0) + int(c.get("stderr_bytes") or 0)
        if out_b <= cap_bytes:
            continue
        excess_ratio = (out_b - cap_bytes) / float(out_b)
        byte_est = (out_b - cap_bytes) / BYTES_PER_TOKEN
        # Check if the immediately following step's input tokens jumped from ingesting this dump.
        jump_est = 0.0
        if i + 1 < n_calls:
            cur_in = int(c.get("step_input_tokens") or 0)
            nxt_in = int(calls[i + 1].get("step_input_tokens") or 0)
            if nxt_in > cur_in and nxt_in > 0:
                jump_est = (nxt_in - cur_in) * excess_ratio
        if jump_est > byte_est and i + 1 < n_calls:
            paid_on_next[i + 1] += jump_est
            oversized_by_call[i] = jump_est
        else:
            c_tok = _call_token_cost(c, fallback)
            oversized_by_call[i] = min(byte_est, c_tok)

    retry_tok = 0.0
    oversized_tok = sum(oversized_by_call)
    non_retry_calls = 0
    non_retry_normal_tok = 0.0

    for i, c in enumerate(calls):
        is_retry = c.get("retry_of") is not None
        c_tok = _call_token_cost(c, fallback)
        # Subtract any oversized-output tokens already charged to this step.
        own_over = oversized_by_call[i] if (i + 1 >= n_calls or paid_on_next[i + 1] == 0.0) else 0.0
        rem_tok = max(0.0, c_tok - own_over - paid_on_next[i])
        if is_retry:
            retry_tok += rem_tok
        else:
            non_retry_calls += 1
            non_retry_normal_tok += rem_tok

    # Cap sum(retry + oversized) to trial total so attribution stays bounded.
    claimed = retry_tok + oversized_tok
    if claimed > total_tok and claimed > 0:
        scale = total_tok / claimed
        retry_tok *= scale
        oversized_tok *= scale

    avg_normal_call = (non_retry_normal_tok / non_retry_calls) if non_retry_calls > 0 else 0.0
    return {
        "total_tokens": total_tok,
        "retry_tokens": retry_tok,
        "oversized_tokens": oversized_tok,
        "non_retry_calls": float(non_retry_calls),
        "avg_normal_call_tokens": avg_normal_call,
    }


def decompose_excess(
    trials: list[dict[str, Any]],
    tool_calls: list[dict[str, Any]],
    *,
    target_arm: str = "arm_2",
    baseline_arm: str = "arm_1a",
    cap_bytes: int = DEFAULT_CAP_BYTES,
) -> dict[str, Any]:
    """Compute exact additive decomposition of excess tokens (target_arm - baseline_arm)."""
    calls_by_trial: dict[str, list[dict[str, Any]]] = {}
    for c in tool_calls:
        tid = c.get("trial_id")
        if tid:
            calls_by_trial.setdefault(str(tid), []).append(c)

    by_key: dict[tuple[str, str, int], dict[str, dict[str, Any]]] = {}
    for t in trials:
        arm = t.get("arm")
        if arm not in (target_arm, baseline_arm):
            continue
        key = (
            str(t.get("task_id", "")),
            str(t.get("cache_cell") or t.get("run_type") or "cold"),
            int(t.get("run_index", 1)),
        )
        by_key.setdefault(key, {})[arm] = t

    paired_keys = sorted(
        k for k, v in by_key.items() if target_arm in v and baseline_arm in v
    )

    sum_total_excess = 0.0
    sum_retries = 0.0
    sum_oversized = 0.0
    sum_extra_calls = 0.0
    sum_other = 0.0
    sum_target_tok = 0.0
    sum_base_tok = 0.0
    per_pair: list[dict[str, Any]] = []

    for key in paired_keys:
        t_tgt = by_key[key][target_arm]
        t_base = by_key[key][baseline_arm]
        c_tgt = calls_by_trial.get(str(t_tgt.get("trial_id", "")), [])
        c_base = calls_by_trial.get(str(t_base.get("trial_id", "")), [])

        comp_tgt = _trial_components(t_tgt, c_tgt, cap_bytes=cap_bytes)
        comp_base = _trial_components(t_base, c_base, cap_bytes=cap_bytes)

        excess = comp_tgt["total_tokens"] - comp_base["total_tokens"]
        d_retries = comp_tgt["retry_tokens"] - comp_base["retry_tokens"]
        d_oversized = comp_tgt["oversized_tokens"] - comp_base["oversized_tokens"]

        call_diff = comp_tgt["non_retry_calls"] - comp_base["non_retry_calls"]
        if call_diff > 0:
            d_extra = call_diff * comp_tgt["avg_normal_call_tokens"]
        elif call_diff < 0:
            d_extra = call_diff * comp_base["avg_normal_call_tokens"]
        else:
            d_extra = 0.0

        d_other = excess - d_retries - d_oversized - d_extra

        sum_target_tok += comp_tgt["total_tokens"]
        sum_base_tok += comp_base["total_tokens"]
        sum_total_excess += excess
        sum_retries += d_retries
        sum_oversized += d_oversized
        sum_extra_calls += d_extra
        sum_other += d_other

        per_pair.append({
            "task_id": key[0],
            "cell": key[1],
            "run_index": key[2],
            "target_tokens": round(comp_tgt["total_tokens"]),
            "baseline_tokens": round(comp_base["total_tokens"]),
            "excess_tokens": round(excess),
            "retries": round(d_retries),
            "oversized_output": round(d_oversized),
            "extra_calls": round(d_extra),
            "other": round(excess) - round(d_retries) - round(d_oversized) - round(d_extra),
        })

    # Integer-rounded totals with exact additivity preserved in `other`.
    r_total = round(sum_total_excess)
    r_retries = round(sum_retries)
    r_oversized = round(sum_oversized)
    r_extra = round(sum_extra_calls)
    r_other = r_total - r_retries - r_oversized - r_extra

    def _pct(v: int) -> float:
        return round((v / r_total) * 100.0, 1) if r_total != 0 else 0.0

    # Propose ranking of Units 2-5 based on dominant excess drivers.
    # Unit 2 = Output caps (oversized_output)
    # Unit 3 = Surface + errors (retries + extra_calls)
    # Unit 4 = Lazy graph (graph timeouts / graph_index_ms)
    # Unit 5 = Adoption (drop-in harness integration)
    unit_scores = [
        ("Unit 2 (Output caps)", max(0, r_oversized)),
        ("Unit 3 (Surface + errors)", max(0, r_retries) + max(0, r_extra)),
    ]
    unit_scores.sort(key=lambda x: x[1], reverse=True)
    proposed_order = [u for u, _ in unit_scores] + [
        "Unit 4 (Lazy graph)",
        "Unit 5 (Adoption)",
    ]

    return {
        "target_arm": target_arm,
        "baseline_arm": baseline_arm,
        "paired_trials": len(paired_keys),
        "target_total_tokens": round(sum_target_tok),
        "baseline_total_tokens": round(sum_base_tok),
        "excess_total_tokens": r_total,
        "buckets": {
            "retries": {"tokens": r_retries, "pct": _pct(r_retries)},
            "oversized_output": {"tokens": r_oversized, "pct": _pct(r_oversized)},
            "extra_calls": {"tokens": r_extra, "pct": _pct(r_extra)},
            "other": {"tokens": r_other, "pct": _pct(r_other)},
        },
        "proposed_unit_order": proposed_order,
        "per_pair": per_pair,
    }


def format_markdown_table(report: dict[str, Any]) -> str:
    b = report["buckets"]
    tot = report["excess_total_tokens"]
    lines = [
        f"### Excess Token Decomposition ({report['target_arm']} vs {report['baseline_arm']}, n={report['paired_trials']} paired trials)",
        "",
        f"- `{report['target_arm']}` total tokens: `{report['target_total_tokens']:,}`",
        f"- `{report['baseline_arm']}` total tokens: `{report['baseline_total_tokens']:,}`",
        f"- **Total excess tokens:** `{tot:+,}`",
        "",
        "| Bucket | Excess Tokens | Share of Total |",
        "| :--- | ---: | ---: |",
        f"| Retries | `{b['retries']['tokens']:+,}` | `{b['retries']['pct']:.1f}%` |",
        f"| Oversized output (>4,800 B) | `{b['oversized_output']['tokens']:+,}` | `{b['oversized_output']['pct']:.1f}%` |",
        f"| Extra calls | `{b['extra_calls']['tokens']:+,}` | `{b['extra_calls']['pct']:.1f}%` |",
        f"| Other (residual) | `{b['other']['tokens']:+,}` | `{b['other']['pct']:.1f}%` |",
        f"| **Total** | **`{tot:+,}`** | **`100.0%`** |",
        "",
        f"**Proposed order for Units 2–5:** {' → '.join(report['proposed_unit_order'])}",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Decompose excess tokens vs arm_1a.")
    p.add_argument("--trials", required=True, help="Path to trials.jsonl")
    p.add_argument("--calls", required=True, help="Path to tool_calls.jsonl")
    p.add_argument("--target-arm", default="arm_2")
    p.add_argument("--baseline-arm", default="arm_1a")
    p.add_argument("--json", action="store_true", help="Emit JSON instead of markdown")
    args = p.parse_args(argv)

    trials = _load_jsonl(Path(args.trials))
    calls = _load_jsonl(Path(args.calls))
    report = decompose_excess(
        trials, calls, target_arm=args.target_arm, baseline_arm=args.baseline_arm
    )
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(format_markdown_table(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
