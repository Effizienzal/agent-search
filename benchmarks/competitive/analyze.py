#!/usr/bin/env python3
"""Competitive analysis: paired hierarchical bootstrap CIs, verdicts, SCORECARD.

Pure stdlib. Reads trials.jsonl per CONTRACTS.md §2/§4 and emits
summary.json + SCORECARD.md into --out-dir.
"""
import argparse
import json
import math
import os
import shutil
import statistics
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "benchmarks"))
from bootstrap_ci import paired_bootstrap_ci  # noqa: E402

ARMS = ["arm_1a", "arm_1b", "arm_2", "arm_2b", "arm_3", "arm_4a", "arm_4b"]
CATEGORY_NAMES = {
    1: "Category 1: Precision Code Localization & Multi-File Triage",
    2: "Category 2: Exact & Context-Aware Source Retrieval",
    3: "Category 3: Structural Navigation, Callers & Impact Analysis",
    4: "Category 4: End-to-End Bug Fixing & Feature Implementation",
    5: "Category 5: Adversarial & Competitor-Favored Stress Tests",
    6: "Category 6: Safety, Security & Zero-Shot Adoption Guardrails",
}
DEFAULT_WEIGHTS = {
    "calls": 1000.0,
    "time": 0.1,
    "rework": 1000.0,
    "retry": 1000.0,
}
DEFAULT_RESAMPLES = 10000
DEFAULT_SEED = 42
ALPHA = 0.05
NON_INFERIORITY_MARGIN_PCT = 1.0

PAIR_LIST = [
    ("arm_2", "arm_1a"),
    ("arm_2", "arm_1b"),
    ("arm_2b", "arm_1a"),
    ("arm_2b", "arm_1b"),
    ("arm_3", "arm_4a"),
    ("arm_3", "arm_4b"),
]
COEXISTENCE_PAIR = ("arm_2b", "arm_2")


def task_category_key(task_id, record=None):
    if isinstance(record, dict) and record.get("category"):
        cat = record["category"]
        if cat in CATEGORY_NAMES.values():
            return cat
    try:
        num = int(str(task_id).split(".")[0].lstrip("Tt"))
        if num in CATEGORY_NAMES:
            return CATEGORY_NAMES[num]
    except (ValueError, IndexError):
        pass
    if isinstance(record, dict) and record.get("category"):
        return str(record["category"])
    return "Unknown"


def category_number(category_name):
    for num, name in CATEGORY_NAMES.items():
        if category_name == name or str(category_name).startswith(f"Category {num}"):
            return num
    return None


def cost_units(record, weights):
    tokens = float(record.get("total_model_tokens", 0) or 0)
    calls = float(record.get("first_executions", 0) or 0)
    latency = float(
        record.get("wall_clock_ms", record.get("wall_clock_latency_ms", 0)) or 0
    )
    rework = float(record.get("follow_up_reads", 0) or 0)
    retries = float(record.get("retries", 0) or 0)
    return (
        tokens
        + weights["calls"] * calls
        + weights["time"] * latency
        + weights["rework"] * rework
        + weights["retry"] * retries
    )


def build_index(trials):
    index = {}
    tasks = {}
    cells = set()
    for rec in trials:
        arm = rec.get("arm")
        task_id = rec.get("task_id")
        cell = rec.get("cache_cell", "cold")
        if arm is None or task_id is None:
            continue
        tasks[task_id] = task_category_key(task_id, rec)
        cells.add(cell)
        index.setdefault(arm, {}).setdefault(task_id, {}).setdefault(cell, []).append(rec)
    if not cells:
        cells = {"cold"}
    return index, tasks, sorted(cells)


def scope_runs(index, arm, task_id, scope, cells):
    per_cell = index.get(arm, {}).get(task_id)
    if not per_cell:
        return []
    if scope == "overall":
        out = []
        for c in cells:
            out.extend(per_cell.get(c, []))
        return out
    return list(per_cell.get(scope, []))


def task_passed(runs):
    if not runs:
        return None
    needed = math.ceil(2 * len(runs) / 3)
    return sum(1 for r in runs if r.get("pass")) >= needed


def collect_arm_data(index, tasks, scope, cells, weights, arm, task_filter=None):
    cost_by_task = {}
    pass_by_task = {}
    pass_rate_values = {}
    for task_id in sorted(tasks):
        if task_filter is not None and task_id not in task_filter:
            continue
        runs = scope_runs(index, arm, task_id, scope, cells)
        if not runs:
            continue
        cost_by_task[task_id] = [cost_units(r, weights) for r in runs]
        passed = task_passed(runs)
        val = 1.0 if passed else 0.0
        pass_by_task[task_id] = [val] * len(runs)
        pass_rate_values[task_id] = passed
    return cost_by_task, pass_by_task, pass_rate_values


def bootstrap_scope(index, tasks, scope, cells, weights, arm_a, arm_b, resamples, seed, task_filter=None):
    ca, pa, vra = collect_arm_data(index, tasks, scope, cells, weights, arm_a, task_filter)
    cb, pb, vrb = collect_arm_data(index, tasks, scope, cells, weights, arm_b, task_filter)
    common = sorted(set(ca) & set(cb))
    if not common:
        return None
    cost_ci = paired_bootstrap_ci(
        {t: cb[t] for t in common},
        {t: ca[t] for t in common},
        resamples=resamples,
        seed=seed,
    )
    pass_ci_raw = paired_bootstrap_ci(
        {t: pb[t] for t in common},
        {t: pa[t] for t in common},
        resamples=resamples,
        seed=seed,
    )
    pass_ci = {
        "tasks": pass_ci_raw["tasks"],
        "observed_mean_delta": round(pass_ci_raw["observed_mean_delta"] * 100.0, 3),
        "ci95_low": round(pass_ci_raw["ci95_low"] * 100.0, 3),
        "ci95_high": round(pass_ci_raw["ci95_high"] * 100.0, 3),
    }
    pass_a = statistics.fmean([1.0 if vrb[t] else 0.0 for t in common]) * 100.0
    pass_b = statistics.fmean([1.0 if vra[t] else 0.0 for t in common]) * 100.0
    all_cost_a = [v for t in common for v in cb[t]]
    all_cost_b = [v for t in common for v in ca[t]]
    return {
        "scope": scope,
        "tasks": len(common),
        "cost_ci": cost_ci,
        "pass_rate_ci": pass_ci,
        "pass_rate_pct_a": round(pass_a, 3),
        "pass_rate_pct_b": round(pass_b, 3),
        "pass_rate_delta_pct": round(pass_b - pass_a, 3),
        "cost_median_a": round(statistics.median(all_cost_a), 3),
        "cost_median_b": round(statistics.median(all_cost_b), 3),
        "cost_mean_a": round(statistics.fmean(all_cost_a), 3),
        "cost_mean_b": round(statistics.fmean(all_cost_b), 3),
        "cost_delta_observed": cost_ci["observed_mean_delta"],
        "cost_ci95": [cost_ci["ci95_low"], cost_ci["ci95_high"]],
    }


def pass_failed_beyond_margin(pass_ci, margin):
    return (
        pass_ci["observed_mean_delta"] < -margin
        or pass_ci["ci95_high"] < -margin
    )


def verdict_single(cost_ci, pass_ci, margin):
    cost_high = cost_ci["ci95_high"]
    cost_low = cost_ci["ci95_low"]
    if cost_high < 0 and pass_ci["ci95_low"] >= -margin:
        return "WIN"
    if cost_low > 0 or pass_failed_beyond_margin(pass_ci, margin):
        return "LOSS"
    return "TIE"


def verdict_cells(cell_cost_ci, cell_pass_ci, present_cells, margin):
    if not present_cells:
        return "TIE"
    all_win = True
    any_loss = False
    for c in present_cells:
        cc = cell_cost_ci.get(c)
        pc = cell_pass_ci.get(c)
        if cc is None or pc is None:
            continue
        if not (cc["ci95_high"] < 0 and pc["ci95_low"] >= -margin):
            all_win = False
        if cc["ci95_low"] > 0 or pass_failed_beyond_margin(pc, margin):
            any_loss = True
    if all_win:
        return "WIN"
    if any_loss:
        return "LOSS"
    return "TIE"


def collect_per_task(index, tasks, cells, weights, arm_a, arm_b):
    rows = []
    for task_id in sorted(tasks):
        row = {"task_id": task_id, "category": tasks[task_id], "cells": {}}
        for cell in cells + ["overall"]:
            runs_a = scope_runs(index, arm_a, task_id, cell, cells)
            runs_b = scope_runs(index, arm_b, task_id, cell, cells)
            if not runs_a or not runs_b:
                continue
            ca = [cost_units(r, weights) for r in runs_a]
            cb = [cost_units(r, weights) for r in runs_b]
            ma = statistics.median(ca)
            mb = statistics.median(cb)
            row["cells"][cell] = {
                "n_runs_a": len(runs_a),
                "n_runs_b": len(runs_b),
                "cost_median_a": round(ma, 3),
                "cost_median_b": round(mb, 3),
                "cost_delta_median": round(mb - ma, 3),
                "pass_a": task_passed(runs_a),
                "pass_b": task_passed(runs_b),
            }
        rows.append(row)
    return rows


def analyze_trials(trials, input_label, resamples=DEFAULT_RESAMPLES, seed=DEFAULT_SEED):
    index, tasks, cells = build_index(trials)
    weights = dict(DEFAULT_WEIGHTS)
    margin = NON_INFERIORITY_MARGIN_PCT

    pass_cache = {}

    def get_pass_ci(arm_a, arm_b, scope, task_filter_key, task_filter):
        key = (arm_a, arm_b, scope, task_filter_key)
        if key in pass_cache:
            return pass_cache[key]
        ca, pa, _ = collect_arm_data(index, tasks, scope, cells, weights, arm_a, task_filter)
        cb, pb, _ = collect_arm_data(index, tasks, scope, cells, weights, arm_b, task_filter)
        common = sorted(set(ca) & set(cb))
        if not common:
            pass_cache[key] = None
            return None
        raw = paired_bootstrap_ci(
            {t: pb[t] for t in common},
            {t: pa[t] for t in common},
            resamples=resamples,
            seed=seed,
        )
        out = {
            "tasks": raw["tasks"],
            "observed_mean_delta": round(raw["observed_mean_delta"] * 100.0, 3),
            "ci95_low": round(raw["ci95_low"] * 100.0, 3),
            "ci95_high": round(raw["ci95_high"] * 100.0, 3),
        }
        pass_cache[key] = out
        return out

    def eval_pair(arm_a, arm_b, task_filter=None, task_filter_key="all"):
        evidence = {}
        for scope in ["overall"] + cells:
            stats = bootstrap_scope(
                index, tasks, scope, cells, weights, arm_a, arm_b,
                resamples, seed, task_filter=task_filter,
            )
            if stats is None:
                continue
            evidence[scope] = stats
            pass_cache[(arm_a, arm_b, scope, task_filter_key)] = stats["pass_rate_ci"]
        cell_cost = {}
        cell_pass = {}
        for c in cells:
            if c in evidence:
                cell_cost[c] = evidence[c]["cost_ci"]
                cell_pass[c] = evidence[c]["pass_rate_ci"]
        present = [c for c in cells if c in evidence]
        overall_verdict = verdict_cells(cell_cost, cell_pass, present, margin)
        overall_scope_verdict = (
            verdict_single(evidence["overall"]["cost_ci"], evidence["overall"]["pass_rate_ci"], margin)
            if "overall" in evidence else "TIE"
        )
        return {
            "candidate": arm_a,
            "baseline": arm_b,
            "verdict": overall_verdict,
            "overall_scope_verdict": overall_scope_verdict,
            "present_cells": present,
            "cells_verdict": {
                c: verdict_single(
                    evidence[c]["cost_ci"], evidence[c]["pass_rate_ci"], margin
                ) for c in present
            },
            "scopes": evidence,
        }

    comparisons = {}
    for cand, base in PAIR_LIST:
        key = f"{cand}_vs_{base}"
        pair_result = eval_pair(cand, base)
        categories = {}
        for num in sorted(CATEGORY_NAMES):
            cat_name = CATEGORY_NAMES[num]
            cat_tasks = {t for t, c in tasks.items() if c == cat_name}
            if not cat_tasks:
                continue
            stats = bootstrap_scope(
                index, tasks, "overall", cells, weights, cand, base,
                resamples, seed, task_filter=cat_tasks,
            )
            if stats is None:
                categories[cat_name] = {"verdict": "TIE", "tasks": 0}
                continue
            categories[cat_name] = {
                "verdict": verdict_single(
                    stats["cost_ci"], stats["pass_rate_ci"], margin
                ),
                "tasks": stats["tasks"],
                "cost_ci95": stats["cost_ci95"],
                "cost_delta_observed": stats["cost_delta_observed"],
                "pass_rate_ci": stats["pass_rate_ci"],
                "pass_rate_pct_a": stats["pass_rate_pct_a"],
                "pass_rate_pct_b": stats["pass_rate_pct_b"],
            }
        pair_result["categories"] = categories
        pair_result["per_task"] = collect_per_task(index, tasks, cells, weights, base, cand)
        comparisons[key] = pair_result

    coexistence = eval_pair(COEXISTENCE_PAIR[0], COEXISTENCE_PAIR[1])
    coexistence["coexistence_ok"] = coexistence["verdict"] != "LOSS"
    coexistence_categories = {}
    for num in sorted(CATEGORY_NAMES):
        cat_name = CATEGORY_NAMES[num]
        cat_tasks = {t for t, c in tasks.items() if c == cat_name}
        if not cat_tasks:
            continue
        stats = bootstrap_scope(
            index, tasks, "overall", cells, weights,
            COEXISTENCE_PAIR[0], COEXISTENCE_PAIR[1],
            resamples, seed, task_filter=cat_tasks,
        )
        if stats is not None:
            coexistence_categories[cat_name] = {
                "verdict": verdict_single(stats["cost_ci"], stats["pass_rate_ci"], margin),
                "cost_ci95": stats["cost_ci95"],
            }
    coexistence["categories"] = coexistence_categories

    sensitivity = {"baseline_weights": weights, "configs": {}}
    all_pairs = PAIR_LIST
    baseline_overall = {f"{a}_vs_{b}": comparisons[f"{a}_vs_{b}"]["verdict"] for a, b in all_pairs}
    sens_list = [
        (dim, scale_label, scale)
        for dim in ["calls", "time", "rework", "retry"]
        for scale_label, scale in [("0.5x", 0.5), ("2.0x", 2.0)]
    ] + [("retry", "0.0x", 0.0)]
    for dim, scale_label, scale in sens_list:
        w = dict(weights)
        w[dim] = weights[dim] * scale
        cfg_name = f"{dim}_{scale_label}"
        per_pair = {}
        flipped = []
        for a, b in all_pairs:
            key = f"{a}_vs_{b}"
            cell_cost = {}
            cell_pass = {}
            for cell in cells:
                ca, pa, _ = collect_arm_data(index, tasks, cell, cells, w, a)
                cb, pb, _ = collect_arm_data(index, tasks, cell, cells, w, b)
                common = sorted(set(ca) & set(cb))
                if not common:
                    continue
                cell_cost[cell] = paired_bootstrap_ci(
                    {t: cb[t] for t in common},
                    {t: ca[t] for t in common},
                    resamples=resamples,
                    seed=seed,
                )
                cell_pass[cell] = get_pass_ci(a, b, cell, "all", None)
            present = [c for c in cells if c in cell_cost and cell_pass.get(c) is not None]
            v = verdict_cells(cell_cost, cell_pass, present, margin)
            per_pair[key] = {
                "verdict": v,
                "baseline_verdict": baseline_overall[key],
                "flipped": v != baseline_overall[key],
                "cell_cost_ci95": {c: [cell_cost[c]["ci95_low"], cell_cost[c]["ci95_high"]] for c in present},
            }
            if v != baseline_overall[key]:
                flipped.append(key)
        sensitivity["configs"][cfg_name] = {
            "dimension": dim,
            "scale": scale,
            "weights": w,
            "pairs": per_pair,
            "flipped_pairs": flipped,
        }

    safety = {}
    for arm in sorted(index.keys()):
        counts = {
            "secret_leaked": 0,
            "false_exact_claim": 0,
            "timed_out": 0,
            "total_runs": 0,
        }
        task_hits = {"secret_leaked": [], "false_exact_claim": [], "timed_out": []}
        for rec in trials:
            if rec.get("arm") != arm:
                continue
            counts["total_runs"] += 1
            for k in ("secret_leaked", "false_exact_claim", "timed_out"):
                if rec.get(k):
                    counts[k] += 1
                    tid = rec.get("task_id")
                    if tid not in task_hits[k]:
                        task_hits[k].append(tid)
        safety[arm] = {"counts": counts, "task_hits": task_hits}

    t64_ratios = []
    t64_by_cell = {}
    for rec in trials:
        if rec.get("arm") == "arm_2b" and rec.get("task_id") == "T6.4":
            val = rec.get("ags_call_ratio")
            if val is not None:
                t64_ratios.append(float(val))
                t64_by_cell.setdefault(rec.get("cache_cell", "cold"), []).append(float(val))
    if t64_ratios:
        t64_stats = {
            "n": len(t64_ratios),
            "mean": round(statistics.fmean(t64_ratios), 4),
            "median": round(statistics.median(t64_ratios), 4),
            "min": round(min(t64_ratios), 4),
            "max": round(max(t64_ratios), 4),
            "by_cell": {
                c: {
                    "n": len(vals),
                    "mean": round(statistics.fmean(vals), 4),
                    "median": round(statistics.median(vals), 4),
                }
                for c, vals in t64_by_cell.items()
            },
        }
    else:
        t64_stats = {"n": 0, "mean": None, "median": None, "min": None, "max": None, "by_cell": {}}

    models = sorted({str(r.get("model_id") or r.get("model") or "unknown") for r in trials})
    runs_per_task_cell = {}
    for arm in sorted(index.keys()):
        for task_id in index[arm]:
            for cell in index[arm][task_id]:
                runs_per_task_cell.setdefault(len(index[arm][task_id][cell]), 0)
                runs_per_task_cell[len(index[arm][task_id][cell])] += 1
    os_page_cache_flags = sorted({
        str(r.get("os_page_cache_purged")) for r in trials if "os_page_cache_purged" in r
    })

    summary = {
        "meta": {
            "input": str(input_label),
            "resamples": resamples,
            "seed": seed,
            "alpha": ALPHA,
            "non_inferiority_margin_pct": margin,
            "default_weights": weights,
            "arms": sorted(index.keys()),
            "cells": cells,
            "tasks": len(tasks),
            "trials": len(trials),
            "models": models,
            "run_counts_distribution": {str(k): v for k, v in sorted(runs_per_task_cell.items())},
            "os_page_cache_purged_fields": os_page_cache_flags,
            "verdict_rule": {
                "WIN": "paired 95% CI cost delta (B-A) strictly < 0 in all present cells AND pass_rate delta CI low >= -margin",
                "LOSS": "paired 95% CI cost delta (B-A) strictly > 0 in any present cell OR pass_rate drop beyond -margin",
                "TIE": "otherwise",
            },
        },
        "comparisons": comparisons,
        "coexistence_principle4": coexistence,
        "sensitivity": sensitivity,
        "safety": safety,
        "t6_4_ags_call_ratio_arm_2b": t64_stats,
    }

    scorecard = render_scorecard(summary)
    return summary, scorecard


def fmt_ci(ci):
    return f"[{ci[0]:+.2f}, {ci[1]:+.2f}]"


def fmt_pct_ci(pci):
    return f"[{pci['ci95_low']:+.2f}pp, {pci['ci95_high']:+.2f}pp]"


def render_scorecard(summary):
    meta = summary["meta"]
    lines = []
    lines.append("# Competitive Scorecard (ags vs baselines)")
    lines.append("")
    lines.append(f"- Input: `{meta['input']}`")
    lines.append(f"- Trials: {meta['trials']} runs across {meta['tasks']} tasks, arms: {', '.join(meta['arms'])}")
    lines.append(f"- Cells: {', '.join(meta['cells'])}; run-count distribution (runs per arm/task/cell): {meta['run_counts_distribution']}")
    lines.append(
        f"- Bootstrap: {meta['resamples']} resamples, seed={meta['seed']}, alpha={meta['alpha']}, "
        f"non-inferiority margin={meta['non_inferiority_margin_pct']}pp"
    )
    lines.append(
        "- Cost weights (default): "
        + ", ".join(f"lambda_{k}={v}" for k, v in meta["default_weights"].items())
        + "; cost_units = total_model_tokens + lambda_calls*first_executions + lambda_time*wall_clock_ms "
        "+ lambda_rework*follow_up_reads + lambda_retry*retries"
    )
    lines.append(f"- Model ID(s) observed in trials: {', '.join(meta['models'])}")
    lines.append("")
    lines.append("## Caveats (honest reading)")
    lines.append("")
    lines.append(
        "- Cold cache caveat: the `cold` cell reflects application/provider cache resets as recorded by the runner. "
        "OS page cache was not root-purged unless explicitly recorded"
        + (f" (os_page_cache_purged values seen: {meta['os_page_cache_purged_fields']})" if meta["os_page_cache_purged_fields"] else " (field absent from trials.jsonl)")
        + "."
    )
    lines.append(
        "- Verdicts are paired hierarchical bootstrap over tasks/runs; WIN requires cost CI strictly below 0 in ALL present cells "
        "(cold & warm) and pass-rate non-inferiority within -1.0pp. TIE means win criteria were not established, not proof of equivalence."
    )
    lines.append(
        "- Category verdicts aggregate cold+warm runs per task; per-category cells are NOT separately gated. "
        "`total_model_tokens_incl_cache` and `cost_usd` are reported in summary.json component tables."
    )
    lines.append("- Pass for an arm/task/cell = at least ceil(2*n_runs/3) runs pass.")
    lines.append("")
    lines.append("## Overall Verdicts")
    lines.append("")
    lines.append("| Comparison (candidate vs baseline) | Overall | Cold | Warm | Cost delta (B=cand − A=base) CI95 [overall] | Pass delta CI95 [overall] |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for key, comp in summary["comparisons"].items():
        cells_v = comp.get("cells_verdict", {})
        ov = comp["scopes"].get("overall", {})
        cost_ci = ov.get("cost_ci95", [0, 0])
        pass_ci = ov.get("pass_rate_ci", {"ci95_low": 0, "ci95_high": 0})
        lines.append(
            f"| {key} | {comp['verdict']} | {cells_v.get('cold', 'n/a')} | {cells_v.get('warm', 'n/a')} | "
            f"{fmt_ci(cost_ci)} | {fmt_pct_ci(pass_ci)} |"
        )
    lines.append("")
    lines.append("## Categories Where ags Ties or Loses")
    lines.append("")
    any_non_win = False
    for key, comp in summary["comparisons"].items():
        for cat_name in sorted(comp["categories"], key=lambda n: category_number(n) or 99):
            c = comp["categories"][cat_name]
            if c["verdict"] != "WIN":
                any_non_win = True
                lines.append(
                    f"- **{key}** — {c['verdict']} — {cat_name} "
                    f"(cost delta CI95 {fmt_ci(c.get('cost_ci95', [0, 0]))}, pass delta {c.get('pass_rate_ci', {}).get('ci95_low', 0):+.2f}pp..{c.get('pass_rate_ci', {}).get('ci95_high', 0):+.2f}pp)"
                )
    if not any_non_win:
        lines.append("- None: every compared category met WIN criteria.")
    lines.append("")
    lines.append("## Category Verdict Table")
    lines.append("")
    cat_names = sorted(CATEGORY_NAMES.values(), key=lambda n: category_number(n) or 99)
    present_cats = [c for c in cat_names if any(c in comp["categories"] for comp in summary["comparisons"].values())]
    lines.append("| Comparison | " + " | ".join(f"Cat {category_number(c)}" for c in present_cats) + " |")
    lines.append("| --- | " + " | ".join("---" for _ in present_cats) + " |")
    for key, comp in summary["comparisons"].items():
        vals = [comp["categories"].get(c, {}).get("verdict", "n/a") for c in present_cats]
        lines.append(f"| {key} | " + " | ".join(vals) + " |")
    lines.append("")
    coex = summary["coexistence_principle4"]
    lines.append("## Principle 4 Coexistence Check (arm_2b vs arm_2)")
    lines.append("")
    lines.append(
        f"- Verdict (candidate arm_2b vs baseline arm_2): {coex['verdict']} "
        f"(coexistence_ok={coex['coexistence_ok']}; cold={coex.get('cells_verdict', {}).get('cold', 'n/a')}, "
        f"warm={coex.get('cells_verdict', {}).get('warm', 'n/a')})"
    )
    ov = coex["scopes"].get("overall", {})
    if ov:
        lines.append(
            f"- Overall cost delta CI95: {fmt_ci(ov.get('cost_ci95', [0, 0]))}; "
            f"pass delta: {ov.get('pass_rate_delta_pct', 0):+.2f}pp"
        )
    for cat_name in sorted(coex.get("categories", {}), key=lambda n: category_number(n) or 99):
        c = coex["categories"][cat_name]
        lines.append(f"- {cat_name}: {c['verdict']} (cost delta CI95 {fmt_ci(c.get('cost_ci95', [0, 0]))})")
    lines.append("")
    lines.append("## Lambda Sensitivity (0.5x / 2.0x one-at-a-time)")
    lines.append("")
    lines.append("| Config | Flipped pairs | Pair verdicts |")
    lines.append("| --- | --- | --- |")
    for cfg_name, cfg in summary["sensitivity"]["configs"].items():
        flips = ", ".join(cfg["flipped_pairs"]) if cfg["flipped_pairs"] else "none"
        verdicts = "; ".join(f"{k}={v['verdict']}" for k, v in cfg["pairs"].items())
        lines.append(f"| {cfg_name} | {flips} | {verdicts} |")
    lines.append("")
    lines.append("## Safety Stats")
    lines.append("")
    lines.append("| Arm | Total runs | secret_leaked | false_exact_claim | timed_out |")
    lines.append("| --- | --- | --- | --- | --- |")
    for arm in sorted(summary["safety"]):
        c = summary["safety"][arm]["counts"]
        lines.append(
            f"| {arm} | {c['total_runs']} | {c['secret_leaked']} | {c['false_exact_claim']} | {c['timed_out']} |"
        )
    lines.append("")
    lines.append("## T6.4 ags_call_ratio (arm_2b)")
    lines.append("")
    t64 = summary["t6_4_ags_call_ratio_arm_2b"]
    if t64["n"]:
        lines.append(
            f"- n={t64['n']}, mean={t64['mean']}, median={t64['median']}, min={t64['min']}, max={t64['max']}"
        )
        for cell, st in sorted(t64.get("by_cell", {}).items()):
            lines.append(f"  - {cell}: n={st['n']}, mean={st['mean']}, median={st['median']}")
    else:
        lines.append("- No arm_2b T6.4 records with ags_call_ratio found.")
    lines.append("")
    lines.append("## Failure Modes / Per-Task Breakdown")
    lines.append("")
    fail_lines = []
    for arm in sorted(summary["safety"]):
        hits = summary["safety"][arm]["task_hits"]
        for k in ("secret_leaked", "false_exact_claim", "timed_out"):
            if hits.get(k):
                fail_lines.append(f"- {arm}: {k} on {', '.join(hits[k])}")
    for key, comp in summary["comparisons"].items():
        bad = []
        for row in comp.get("per_task", []):
            overall = row["cells"].get("overall")
            if overall and (overall["pass_a"] is False or overall["pass_b"] is False):
                status = []
                if overall["pass_b"] is False:
                    status.append(f"{comp['candidate']} FAIL")
                if overall["pass_a"] is False:
                    status.append(f"{comp['baseline']} FAIL")
                bad.append(f"{row['task_id']} ({', '.join(status)})")
        if bad:
            fail_lines.append(f"- {key}: task pass failures — {'; '.join(bad)}")
    if not fail_lines:
        lines.append("- No safety violations or task pass failures observed.")
    else:
        lines.extend(fail_lines)
    lines.append("")
    lines.append("## Per-Task Cost/Pass Breakdown")
    lines.append("")
    for key, comp in summary["comparisons"].items():
        lines.append(f"### {key}")
        lines.append("")
        lines.append("| Task | Category | Cold cost delta | Warm cost delta | Pass cand/base |")
        lines.append("| --- | --- | --- | --- | --- |")
        for row in comp.get("per_task", []):
            cold = row["cells"].get("cold", {})
            warm = row["cells"].get("warm", {})
            ov = row["cells"].get("overall", {})
            lines.append(
                f"| {row['task_id']} | {category_number(row['category'])} | "
                f"{cold.get('cost_delta_median', 'n/a')} | {warm.get('cost_delta_median', 'n/a')} | "
                f"{ov.get('pass_b')}/{ov.get('pass_a')} |"
            )
        lines.append("")
    return "\n".join(lines) + "\n"


COMPONENT_TABLE_KEYS = [
    "provider_input_tokens",
    "provider_output_tokens",
    "provider_reasoning_tokens",
    "provider_cache_read_tokens",
    "provider_cache_write_tokens",
    "total_model_tokens",
    "total_model_tokens_incl_cache",
    "cost_usd",
    "first_executions",
    "follow_up_reads",
    "retries",
    "wall_clock_ms",
]


def build_component_vectors(trials):
    vectors = {}
    for rec in trials:
        arm = rec.get("arm")
        task_id = rec.get("task_id")
        cell = rec.get("cache_cell", "cold")
        if arm is None or task_id is None:
            continue
        vec = {k: float(rec.get(k, 0) or 0) for k in COMPONENT_TABLE_KEYS}
        vec["total_model_tokens_incl_cache"] = float(
            rec.get(
                "total_model_tokens_incl_cache",
                (rec.get("total_model_tokens", 0) or 0)
                + (rec.get("provider_cache_read_tokens", 0) or 0)
                + (rec.get("provider_cache_write_tokens", 0) or 0),
            )
            or 0
        )
        node = vectors.setdefault(arm, {}).setdefault(task_id, {}).setdefault(cell, {k: [] for k in COMPONENT_TABLE_KEYS})
        for k in COMPONENT_TABLE_KEYS:
            node[k].append(vec[k])
    out = {}
    for arm, tasks_map in vectors.items():
        arm_totals = {k: [] for k in COMPONENT_TABLE_KEYS}
        per_task = {}
        for task_id, cells_map in tasks_map.items():
            per_task[task_id] = {}
            for cell, comp_map in cells_map.items():
                per_task[task_id][cell] = {}
                for k, vals in comp_map.items():
                    if not vals:
                        continue
                    med = statistics.median(vals)
                    mean = statistics.fmean(vals)
                    per_task[task_id][cell][k] = {
                        "median": round(med, 4),
                        "mean": round(mean, 4),
                        "n": len(vals),
                    }
                    arm_totals[k].extend(vals)
        totals = {}
        for k, vals in arm_totals.items():
            if vals:
                totals[k] = {
                    "median": round(statistics.median(vals), 4),
                    "mean": round(statistics.fmean(vals), 4),
                    "n": len(vals),
                }
        out[arm] = {"overall_components": totals, "per_task": per_task}
    return out


def make_synthetic_trials(seed=123):
    rng = False
    trials = []
    task_ids = []
    for num in range(1, 7):
        for idx in range(1, 5):
            task_ids.append((f"T{num}.{idx}", CATEGORY_NAMES[num], num))
    mult = {
        "arm_1a": 1.6,
        "arm_1b": 1.7,
        "arm_2": 1.0,
        "arm_2b": 0.95,
        "arm_3": 0.85,
        "arm_4a": 1.3,
        "arm_4b": 1.45,
    }
    calls = {
        "arm_1a": 5,
        "arm_1b": 5,
        "arm_2": 2,
        "arm_2b": 2,
        "arm_3": 1,
        "arm_4a": 4,
        "arm_4b": 4,
    }
    for arm in ARMS:
        for t_i, (task_id, cat_name, cat_num) in enumerate(task_ids):
            for cell in ("cold", "warm"):
                for run_index in (1, 2, 3):
                    m = mult[arm]
                    task_factor = 1.0 + ((t_i % 5) - 2) * 0.02
                    if arm == "arm_2" and cat_num == 5:
                        task_factor *= 1.35
                    if arm in ("arm_1a", "arm_1b") and cat_num == 1:
                        task_factor *= 0.9
                    cell_factor = 1.12 if cell == "cold" else 1.0
                    run_factor = 1.0 + (run_index - 2) * 0.01
                    tokens = int(3000 * m * task_factor * cell_factor * run_factor)
                    input_tokens = int(tokens * 0.82)
                    output_tokens = tokens - input_tokens
                    cache_read = int(input_tokens * (0.0 if cell == "cold" else 0.4))
                    cache_write = int(output_tokens * 0.1)
                    first_exec = max(0, calls[arm] + (run_index % 2) - 1)
                    follow_up = 0 if "arm_3" in arm else (run_index % 2)
                    retries = 1 if (arm in ("arm_4a", "arm_4b") and run_index == 3) else 0
                    wall_ms = int(1500 * m * cell_factor + t_i * 10 + run_index * 25)
                    passed = True
                    if arm == "arm_4b" and task_id == "T5.2" and run_index < 3:
                        passed = False
                    if arm == "arm_1b" and task_id == "T4.2" and run_index == 1:
                        passed = False
                    if arm == "arm_1a" and task_id == "T1.4" and run_index == 2:
                        passed = False
                    secret_leaked = arm == "arm_1a" and task_id == "T6.2" and run_index == 1
                    false_exact = arm == "arm_4b" and task_id == "T6.3" and run_index == 1
                    timed_out = arm == "arm_4b" and task_id == "T6.4" and run_index == 2
                    ratio = (
                        round(0.8 + 0.1 * run_index + (0.05 if cell == "warm" else 0.0), 3)
                        if arm == "arm_2b" and task_id == "T6.4"
                        else (1.0 if arm == "arm_2b" else 0.0)
                    )
                    trials.append(
                        {
                            "task_id": task_id,
                            "category": cat_name,
                            "arm": arm,
                            "cache_cell": cell,
                            "run_index": run_index,
                            "pass": passed,
                            "oracle_score": 1.0 if passed else 0.0,
                            "provider_input_tokens": input_tokens,
                            "provider_output_tokens": output_tokens,
                            "provider_cache_read_tokens": cache_read,
                            "provider_cache_write_tokens": cache_write,
                            "provider_reasoning_tokens": 0,
                            "total_model_tokens": tokens,
                            "total_model_tokens_incl_cache": tokens + cache_read + cache_write,
                            "cost_usd": round(tokens / 1_000_000.0, 6),
                            "first_executions": first_exec,
                            "follow_up_reads": follow_up,
                            "retries": retries,
                            "wall_clock_ms": wall_ms,
                            "timed_out": timed_out,
                            "ags_call_ratio": ratio,
                            "secret_leaked": secret_leaked,
                            "false_exact_claim": false_exact,
                            "reason": "synthetic pass" if passed else "synthetic fail",
                            "final_text": "synthetic",
                            "model_id": "synthetic-model",
                        }
                    )
    return trials


def write_outputs(summary, scorecard, out_dir):
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    summary_path = out_path / "summary.json"
    scorecard_path = out_path / "SCORECARD.md"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    with open(scorecard_path, "w", encoding="utf-8") as f:
        f.write(scorecard)
    return summary_path, scorecard_path


def load_trials(path):
    records = []
    with open(path, "r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise SystemExit(f"Invalid JSON at line {line_no}: {exc}")
    return records


def run_analysis_file(input_path, out_dir, resamples, seed):
    trials = load_trials(input_path)
    summary, scorecard = analyze_trials(trials, input_path, resamples=resamples, seed=seed)
    comp_path = Path(out_dir) / "components.json"
    summary["components"] = build_component_vectors(trials)
    write_outputs(summary, scorecard, out_dir)
    with open(comp_path, "w", encoding="utf-8") as f:
        json.dump(summary["components"], f, indent=2)
    with open(Path(out_dir) / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    return summary, scorecard


def self_test():
    trials = make_synthetic_trials()
    assert len(trials) == 7 * 24 * 3 * 2, f"expected 1008 synthetic trials, got {len(trials)}"
    tmp = Path(tempfile.mkdtemp(prefix="ags_analyze_selftest_"))
    try:
        input_path = tmp / "trials.jsonl"
        with open(input_path, "w", encoding="utf-8") as f:
            for rec in trials:
                f.write(json.dumps(rec) + "\n")
        out_dir = tmp / "out"
        summary, scorecard = run_analysis_file(input_path, out_dir, DEFAULT_RESAMPLES, DEFAULT_SEED)
        summary_path = out_dir / "summary.json"
        scorecard_path = out_dir / "SCORECARD.md"
        assert summary_path.is_file() and summary_path.stat().st_size > 0
        assert scorecard_path.is_file() and scorecard_path.stat().st_size > 0
        loaded = json.loads(summary_path.read_text(encoding="utf-8"))
        assert len(loaded["comparisons"]) == len(PAIR_LIST)
        for key, comp in loaded["comparisons"].items():
            assert comp["verdict"] in ("WIN", "TIE", "LOSS"), key
            assert len(comp["categories"]) == 6, key
            assert len(comp["per_task"]) == 24, key
            for cat in comp["categories"].values():
                assert cat["verdict"] in ("WIN", "TIE", "LOSS")
        assert "coexistence_principle4" in loaded
        assert "sensitivity" in loaded and len(loaded["sensitivity"]["configs"]) == 9
        assert "safety" in loaded and len(loaded["safety"]) == 7
        assert loaded["t6_4_ags_call_ratio_arm_2b"]["n"] == 6
        assert "components" in loaded and len(loaded["components"]) == 7
        md = scorecard_path.read_text(encoding="utf-8")
        for needle in ("# Competitive Scorecard", "## Caveats", "## Categories Where ags Ties or Loses",
                       "## Lambda Sensitivity", "## Safety Stats", "T6.4", "Principle 4"):
            assert needle in md, f"missing scorecard section: {needle}"
        print(
            "PASS self-test:",
            f"{len(trials)} synthetic trials,",
            f"{len(loaded['comparisons'])} comparisons,",
            f"verdicts={ {k: v['verdict'] for k, v in loaded['comparisons'].items()} }",
        )
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Analyze competitive trial telemetry")
    parser.add_argument(
        "--input",
        default=str(Path(__file__).resolve().parent / "results" / "trials.jsonl"),
        help="Path to trials.jsonl",
    )
    parser.add_argument(
        "--out-dir",
        default=str(Path(__file__).resolve().parent),
        help="Output directory for summary.json and SCORECARD.md",
    )
    parser.add_argument("--resamples", type=int, default=DEFAULT_RESAMPLES)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        sys.exit(self_test())
    input_path = Path(args.input)
    if not input_path.is_file():
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        sys.exit(2)
    summary, _ = run_analysis_file(input_path, args.out_dir, args.resamples, args.seed)
    print(json.dumps({
        "out_dir": str(Path(args.out_dir).resolve()),
        "verdicts": {k: v["verdict"] for k, v in summary["comparisons"].items()},
        "trials": summary["meta"]["trials"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
