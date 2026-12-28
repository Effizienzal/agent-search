#!/usr/bin/env python3
"""Spec §10 reference hierarchical bootstrap CI calculator for paired arms."""
import json
import math
import random
import statistics
import sys


def percentile(sorted_vals, p):
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * p
    lo = math.floor(k)
    hi = math.ceil(k)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


def paired_bootstrap_ci(arm_a_by_task, arm_b_by_task, resamples=10000, seed=42):
    """Jointly resample tasks (and runs within tasks) for mean paired delta (B - A)."""
    tasks = sorted(set(arm_a_by_task.keys()) & set(arm_b_by_task.keys()))
    rng = random.Random(seed)
    deltas = []
    for _ in range(resamples):
        task_deltas = []
        for _ in range(len(tasks)):
            t = tasks[rng.randrange(len(tasks))]
            ra = arm_a_by_task[t]
            rb = arm_b_by_task[t]
            n = min(len(ra), len(rb))
            idxs = [rng.randrange(n) for _ in range(n)]
            med_a = statistics.median([ra[i] for i in idxs])
            med_b = statistics.median([rb[i] for i in idxs])
            task_deltas.append(med_b - med_a)
        deltas.append(statistics.fmean(task_deltas))
    deltas.sort()
    obs = statistics.fmean(
        [statistics.median(arm_b_by_task[t]) - statistics.median(arm_a_by_task[t]) for t in tasks]
    )
    return {
        "tasks": len(tasks),
        "observed_mean_delta": round(obs, 3),
        "ci95_low": round(percentile(deltas, 0.025), 3),
        "ci95_high": round(percentile(deltas, 0.975), 3),
    }


def main():
    if len(sys.argv) < 2:
        print("Usage: bootstrap_ci.py <results.json>", file=sys.stderr)
        sys.exit(2)
    with open(sys.argv[1]) as f:
        data = json.load(f)
    res = paired_bootstrap_ci(
        data["arm_a"],
        data["arm_b"],
        resamples=data.get("resamples", 10000),
        seed=data.get("seed", 42),
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
