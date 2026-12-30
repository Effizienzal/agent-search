#!/usr/bin/env python3
"""Spec §10.1 Tier 2 CLI latency & peak RSS benchmark (macOS /usr/bin/time -l)."""
import json
import re
import statistics
import subprocess
import sys
import time


def run_timed(cmd):
    t0 = time.perf_counter_ns()
    p = subprocess.run(
        ["/usr/bin/time", "-l", *cmd],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    dt_ms = (time.perf_counter_ns() - t0) / 1e6
    err = p.stderr.decode("utf-8", errors="replace")
    m = re.search(r"(\d+)\s+maximum resident set size", err)
    rss_bytes = int(m.group(1)) if m else 0
    return dt_ms, rss_bytes, len(p.stdout), p.returncode


def bench(name, cmd, warmup=3, runs=30):
    for _ in range(warmup):
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    times = []
    rss_vals = []
    out_bytes = 0
    rc = 0
    for _ in range(runs):
        dt, rss, ob, rc = run_timed(cmd)
        times.append(dt)
        rss_vals.append(rss)
        out_bytes = ob
    return {
        "name": name,
        "cmd": " ".join(cmd),
        "runs": runs,
        "exit_code": rc,
        "median_ms": round(statistics.median(times), 2),
        "min_ms": round(min(times), 2),
        "p95_ms": round(sorted(times)[int(len(times) * 0.95) - 1], 2),
        "peak_rss_mib": round(max(rss_vals) / (1024 * 1024), 2),
        "stdout_bytes": out_bytes,
    }


def main():
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    cases = [
        ("rg_grep", ["rg", "-n", "validate_command", "."]),
        ("ags_grep_loc", ["./agent-search", "grep", "validate_command", "--format", "text"]),
        ("ags_grep_jsonl", ["./agent-search", "grep", "validate_command", "--format", "jsonl"]),
        ("find_glob", ["find", ".", "-maxdepth", "2", "-name", "*.blood"]),
        ("ags_glob", ["./agent-search", "glob", "*.blood", "--format", "text"]),
        ("sed_read", ["sed", "-n", "1,60p", "src/main.blood"]),
        ("ags_read_exact", ["./agent-search", "read", "src/main.blood:1-60", "--format", "text"]),
        ("ags_find_concept", ["./agent-search", "find", "dispatch cli", "--format", "text"]),
    ]
    results = [bench(name, cmd, warmup=3, runs=runs) for name, cmd in cases]
    out = {"tier": 2, "mode": "warm", "runs": runs, "results": results}
    with open("benchmarks/tier2_results.json", "w") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
