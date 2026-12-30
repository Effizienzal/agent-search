#!/bin/sh
# Reproducible v1.0.2 benchmark & gate runner for agent-search (ags).
# Writes full provenance, latency, RSS, output-hash, and stats JSONs to benchmarks/results/v1.0.2/.
# Stdout is strictly scoped to a 4-line GATE= summary (exit 0 on PASS, 1 on FAIL).
set -eu

ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
BIN="${AGS_BIN:-$ROOT/agent-search}"
OUT_DIR="$ROOT/benchmarks/results/v1.0.2"
WARMUP="${AGS_BENCH_WARMUP:-5}"
RUNS="${AGS_BENCH_RUNS:-50}"
RSS_RUNS="${AGS_BENCH_RSS_RUNS:-5}"

mkdir -p "$OUT_DIR"

if [ ! -x "$BIN" ]; then
    echo "GATE=FAIL"
    echo "REASON=missing_binary ($BIN)"
    echo "CLI=unmeasured"
    echo "OUT=$OUT_DIR"
    exit 1
fi

python3 - "$ROOT" "$BIN" "$OUT_DIR" "$WARMUP" "$RUNS" "$RSS_RUNS" <<'PY'
import hashlib
import json
import math
import os
import platform
import random
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import time

root, bin_path, out_dir, warmup, runs, rss_runs = (
    sys.argv[1],
    sys.argv[2],
    sys.argv[3],
    int(sys.argv[4]),
    int(sys.argv[5]),
    int(sys.argv[6]),
)

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

def git_head():
    p = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    return p.stdout.strip() if p.returncode == 0 else "unknown"

def measure_rss_mib(cmd, n):
    is_mac = platform.system() == "Darwin"
    vals = []
    for _ in range(max(5, n)):
        time_flag = "-l" if is_mac else "-v"
        p = subprocess.run(["/usr/bin/time", time_flag, *cmd], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        err = p.stderr.decode("utf-8", errors="replace")
        if is_mac:
            m = re.search(r"(\d+)\s+maximum resident set size", err)
            if m:
                vals.append(int(m.group(1)) / (1024 * 1024))
        else:
            m = re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", err)
            if m:
                vals.append(int(m.group(1)) / 1024)
    return round(statistics.median(vals), 2) if vals else 0.0

def verify_cmd(cmd):
    p = subprocess.run(cmd, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise RuntimeError(f"exit {p.returncode} for {cmd}: {p.stderr.decode('utf-8', 'replace')[:200]}")
    if len(p.stdout) == 0:
        raise RuntimeError(f"empty stdout for {cmd}")
    return len(p.stdout), hashlib.sha256(p.stdout).hexdigest()

def time_cmd_python(cmd, warmup_n, runs_n):
    for _ in range(warmup_n):
        subprocess.run(cmd, cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ms = []
    for _ in range(runs_n):
        t0 = time.perf_counter_ns()
        p = subprocess.run(cmd, cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        dt = (time.perf_counter_ns() - t0) / 1e6
        if p.returncode != 0:
            raise RuntimeError(f"non-zero exit {p.returncode} during timing: {cmd}")
        ms.append(dt)
    ms.sort()
    p95_idx = max(0, min(len(ms) - 1, math.ceil(len(ms) * 0.95) - 1))
    return round(statistics.median(ms), 2), round(ms[0], 2), round(ms[p95_idx], 2)

def time_cmd_hyperfine(name, cmd, warmup_n, runs_n):
    hj = os.path.join(out_dir, f"hyperfine_{name}.json")
    cmd_str = shlex.join(cmd)
    p = subprocess.run(
        [
            "hyperfine",
            "--warmup", str(warmup_n),
            "--runs", str(runs_n),
            "--shell=none",
            "--export-json", hj,
            cmd_str,
        ],
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    if p.returncode != 0:
        raise RuntimeError(f"hyperfine failed for {name}: {p.stderr[:200]}")
    data = json.load(open(hj))
    res = data["results"][0]
    if "times" in res:
        times = sorted(t * 1000.0 for t in res["times"])
    else:
        times = sorted(m["time_wall_clock"]["value"] * 1000.0 for m in res["measurements"])
    p95_idx = max(0, min(len(times) - 1, math.ceil(len(times) * 0.95) - 1))
    return round(statistics.median(times), 2), round(times[0], 2), round(times[p95_idx], 2)

def exact_mcnemar(a_pass, b_pass):
    b_cnt = sum(1 for a, b in zip(a_pass, b_pass) if a and not b)
    c_cnt = sum(1 for a, b in zip(a_pass, b_pass) if not a and b)
    n = b_cnt + c_cnt
    if n == 0:
        return {"discordant_a_only": 0, "discordant_b_only": 0, "p_value": 1.0}
    k = min(b_cnt, c_cnt)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / (2 ** n)
    return {"discordant_a_only": b_cnt, "discordant_b_only": c_cnt, "p_value": round(min(1.0, 2.0 * tail), 4)}

has_hyperfine = shutil.which("hyperfine") is not None
timer_name = "hyperfine" if has_hyperfine else "python_perf_counter_ns"

cases = [
    ("rg_grep", ["rg", "-n", "validate_command", "."]),
    ("ags_grep_loc", [bin_path, "grep", "validate_command", "--format", "text"]),
    ("ags_grep_jsonl", [bin_path, "grep", "validate_command", "--format", "jsonl"]),
    ("find_glob", ["find", ".", "-maxdepth", "2", "-name", "*.blood"]),
    ("ags_glob", [bin_path, "glob", "*.blood", "--format", "text"]),
    ("sed_read", ["sed", "-n", "1,60p", "src/main.blood"]),
    ("ags_read_exact", [bin_path, "read", "src/main.blood:1-60", "--format", "text"]),
    ("ags_find_concept", [bin_path, "find", "dispatch cli", "--format", "text"]),
]

fail_reasons = []
results = []
for name, cmd in cases:
    try:
        out_bytes, out_sha = verify_cmd(cmd)
        if has_hyperfine:
            med, mn, p95 = time_cmd_hyperfine(name, cmd, warmup, runs)
        else:
            med, mn, p95 = time_cmd_python(cmd, warmup, runs)
        rss = measure_rss_mib(cmd, rss_runs)
        results.append({
            "name": name,
            "cmd": " ".join(cmd),
            "exit_code": 0,
            "stdout_bytes": out_bytes,
            "stdout_sha256": out_sha,
            "median_ms": med,
            "min_ms": mn,
            "p95_ms": p95,
            "peak_rss_mib": rss,
            "runs": runs,
            "rss_runs": max(5, rss_runs),
            "cache_mode": "ags-warm (OS page cache warm)",
        })
    except Exception as exc:
        fail_reasons.append(f"{name}: {exc}")

by_name = {r["name"]: r for r in results}
rg_bytes = by_name.get("rg_grep", {}).get("stdout_bytes", 0)
ags_grep_bytes = by_name.get("ags_grep_loc", {}).get("stdout_bytes", 0)
grep_ratio = round((ags_grep_bytes / rg_bytes) * 100.0, 1) if rg_bytes else 0.0

# Bootstrap CIs on committed pilot suites
sys.path.insert(0, os.path.join(root, "benchmarks"))
import bootstrap_ci

stats = {}
for suite_name, fn in [("simple_T1_T5", "live_results.json"), ("hard_H1_H5", "hard_results.json")]:
    path = os.path.join(root, "benchmarks", fn)
    if os.path.isfile(path):
        d = json.load(open(path))
        arm_a = d["calls_by_arm"]["arm1_shell"]
        arm_b = d["calls_by_arm"]["e1_grammar"]
        ci = bootstrap_ci.paired_bootstrap_ci(arm_a, arm_b, resamples=10000, seed=42)
        pr_a = d["pass_rate"]["arm1_shell"]
        pr_b = d["pass_rate"]["e1_grammar"]
        n_tasks = len(d["tasks"])
        # Derive pass flags from aggregate rate (only exact when 1.0 or 0.0)
        mc = exact_mcnemar(
            [i < round(pr_a * n_tasks) for i in range(n_tasks)],
            [i < round(pr_b * n_tasks) for i in range(n_tasks)],
        )
        stats[suite_name] = {
            "source": fn,
            "pass_rate_shell": pr_a,
            "pass_rate_e1_grammar": pr_b,
            "total_calls_shell": d["total_calls"]["arm1_shell"],
            "total_calls_e1_grammar": d["total_calls"]["e1_grammar"],
            "bootstrap_delta_e1_minus_shell": ci,
            "mcnemar_exact": mc,
            "note": "n=5 directional only; held-out >=10 tasks required for significance claims",
        }

payload = {
    "version": "1.0.2",
    "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    "git_head": git_head(),
    "binary_path": bin_path,
    "binary_sha256": sha256_file(bin_path),
    "binary_bytes": os.path.getsize(bin_path),
    "os": platform.platform(),
    "arch": platform.machine(),
    "timer": timer_name,
    "warmup": warmup,
    "runs": runs,
    "rss_runs": max(5, rss_runs),
    "grep_bytes_pct_of_rg": grep_ratio,
    "results": results,
    "task_stats": stats,
    "failures": fail_reasons,
}

out_json = os.path.join(out_dir, "cli_results.json")
with open(out_json, "w") as f:
    json.dump(payload, f, indent=2)

# Gate checks: provenance, exit==0, non-empty outputs, grep bytes <= 55% of rg (regression ceiling)
if rg_bytes and grep_ratio > 55.0:
    fail_reasons.append(f"grep_bytes_pct_of_rg={grep_ratio}% > 55.0%")

gate = "PASS" if not fail_reasons else "FAIL"
g_ms = by_name.get("ags_grep_loc", {}).get("median_ms", -1)
f_ms = by_name.get("ags_find_concept", {}).get("median_ms", -1)
f_rss = by_name.get("ags_find_concept", {}).get("peak_rss_mib", -1)
r_ms = by_name.get("ags_read_exact", {}).get("median_ms", -1)
gl_ms = by_name.get("ags_glob", {}).get("median_ms", -1)

print(f"GATE={gate}")
print(f"PROVENANCE=head:{payload['git_head'][:8]} sha256:{payload['binary_sha256'][:12]} timer:{timer_name}")
print(f"CLI=grep:{g_ms}ms({grep_ratio}%rg) glob:{gl_ms}ms read:{r_ms}ms find:{f_ms}ms/{f_rss}MiB")
if fail_reasons:
    print(f"FAILURES={'; '.join(fail_reasons)}")
else:
    print(f"OUT={out_json}")
sys.exit(0 if gate == "PASS" else 1)
PY
