#!/usr/bin/env python3
"""Section 2 A5 3-arm layer ablation:
  - arm_1a:       raw rg/fd/sed/cat (zero-card arm_shared.md)
  - arm_thin:     thin Python wrapper over real rg/fd/sed/cat with sensitive-path
                  filter, stratified >25-hit summary, and SLICE+PREFETCH reads (NO Blood ags)
  - arm_2:        full Blood ags via drop-in tools/shims/{rg,fd,sed,cat}

Runs AB/BC/CA interleaved paired trials on a stratified 30-task subset (S1-S6)
with byte-identical arm_shared.md, uniform exit-code retries, and exec_log_wrap.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import grade  # noqa: E402
import run_suite  # noqa: E402
import run_v3_eval  # noqa: E402

THIN_RG_PY = r'''#!/usr/bin/env python3
import os, re, shutil, subprocess, sys
from collections import Counter, defaultdict
from pathlib import Path

SENSITIVE_RE = re.compile(r"(^|/)\.env(\.|$)|\.(pem|key|p12|pfx|jks)$|id_(rsa|ed25519)$", re.I)
NOISE_RE = re.compile(r"(test|mock|fixture|spec|fake|stub|sample)", re.I)
DEF_RE = re.compile(r"^\s*(export\s+|pub\s+|async\s+)*(def|fn|function|func|class|struct|interface|enum|type|const)\b")

real_rg = os.environ.get("THIN_REAL_RG") or shutil.which("rg")
args = sys.argv[1:]
# Passthrough on machine flags or non-simple invocations
machine = {"-l", "--files-with-matches", "-c", "--count", "--json", "-0", "--null",
           "--files", "--files-without-match", "--vimgrep", "-q", "--quiet",
           "-h", "--help", "-V", "--version"}
if any(a in machine for a in args) or not sys.stdin.isatty() and os.environ.get("AGS_AGENT_CALL") != "1":
    os.execv(real_rg, [real_rg, *args])

# Run real rg with line numbers and filter sensitive files
cmd = [real_rg, "--no-heading", "--with-filename", "-n", *args]
p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
if p.returncode != 0:
    if p.stdout: sys.stdout.write(p.stdout)
    if p.stderr: sys.stderr.write(p.stderr)
    sys.exit(p.returncode)

rows = []
seen_pl = set()
for line in p.stdout.splitlines():
    parts = line.split(":", 2)
    if len(parts) < 3 or not parts[1].isdigit():
        continue
    path, lno, text = parts[0], int(parts[1]), parts[2]
    if path.startswith("./"): path = path[2:]
    if SENSITIVE_RE.search(path):
        continue
    if (path, lno) in seen_pl:
        continue
    seen_pl.add((path, lno))
    rows.append((path, lno, text))

if not rows:
    sys.exit(1)

if len(rows) <= 25:
    out = []
    for path, lno, text in rows:
        t = text[:160] + ("…" if len(text) > 160 else "")
        out.append(f"{path}:{lno}: {t}")
    sys.stdout.write("\n".join(out) + "\n")
    sys.exit(0)

# Stratified >25-hit summary (prod/def prioritized, matching ags IR policy without Blood)
by_dir = defaultdict(lambda: [0, set()])
by_file = defaultdict(list)
k_def = k_imp = k_call = k_oth = 0
for path, lno, text in rows:
    dparts = Path(path).parent.parts
    bucket = "/".join(dparts[:2]) if dparts else "."
    by_dir[bucket][0] += 1
    by_dir[bucket][1].add(path)
    by_file[path].append((lno, text))
    st = text.strip()
    if DEF_RE.match(st): k_def += 1
    elif st.startswith(("import ", "from ", "require(", "use ")): k_imp += 1
    elif "(" in st: k_call += 1
    else: k_oth += 1

files_ranked = sorted(
    by_file.items(),
    key=lambda kv: (
        1 if NOISE_RE.search(kv[0]) else 0,
        -sum(1 for _, tx in kv[1] if DEF_RE.match(tx.strip())),
        -len(kv[1]),
        kv[0],
    ),
)
shown = files_ranked[:60]
shown_hits = sum(len(v) for _, v in shown)
dirs_ranked = sorted(by_dir.items(), key=lambda kv: (1 if NOISE_RE.search(kv[0]) else 0, -kv[1][0], kv[0]))
dist = " ".join(f"{d}({h}/{len(fs)}f)" for d, (h, fs) in dirs_ranked[:8])
lines_out = [
    f"# counts total_matches={len(rows)} matched_files={len(by_file)} shown_matches={shown_hits} shown_files={len(shown)} truncated={str(len(shown) < len(by_file)).lower()}",
    f"# dist dir: {dist} | kind: def={k_def} call={k_call} import={k_imp} other={k_oth}",
    f"heatmap files={len(by_file)} hits={len(rows)}",
]
for path, hits in shown:
    lines_out.append(f"file {path} hits={len(hits)} anchor={hits[0][0]}:1")
sys.stdout.write("\n".join(lines_out) + "\n")
'''

THIN_FD_PY = r'''#!/usr/bin/env python3
import os, re, shutil, subprocess, sys
from collections import defaultdict
from pathlib import Path

SENSITIVE_RE = re.compile(r"(^|/)\.env(\.|$)|\.(pem|key|p12|pfx|jks)$|id_(rsa|ed25519)$", re.I)
real_fd = os.environ.get("THIN_REAL_FD") or shutil.which("fd")
args = sys.argv[1:]
p = subprocess.run([real_fd, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
if p.returncode != 0:
    if p.stdout: sys.stdout.write(p.stdout)
    if p.stderr: sys.stderr.write(p.stderr)
    sys.exit(p.returncode)

paths = [l.strip() for l in p.stdout.splitlines() if l.strip() and not SENSITIVE_RE.search(l)]
out_lines = list(paths)
if len(paths) > 50:
    by_top = defaultdict(int)
    sized = []
    total_b = 0
    for rel in paths:
        try:
            st = os.stat(rel)
            if os.path.isfile(rel):
                sz = st.st_size
                total_b += sz
                parts = Path(rel).parts
                td = f"{parts[0]}/" if len(parts) > 1 else "./"
                by_top[td] += sz
                sized.append((sz, rel))
        except OSError:
            pass
    top_d = sorted(by_top.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    sized.sort(key=lambda x: (-x[0], x[1]))
    out_lines.append("# top_dirs_by_bytes: " + ", ".join(f"{d}({b}B)" for d, b in top_d))
    out_lines.append("# largest: " + ", ".join(f"{r}({s}B)" for s, r in sized[:5]) + f" | total_bytes={total_b} total_est_tokens={total_b // 4}")
sys.stdout.write("\n".join(out_lines) + ("\n" if out_lines else ""))
'''

THIN_SED_PY = r'''#!/usr/bin/env python3
import os, re, shutil, sys
real_sed = os.environ.get("THIN_REAL_SED") or shutil.which("sed")
args = sys.argv[1:]
if len(args) == 3 and args[0] == "-n":
    m = re.match(r"^(\d+),(\d+)p$", args[1])
    if m and os.path.isfile(args[2]):
        a, b = int(m.group(1)), int(m.group(2))
        if 1 <= a <= b:
            lines = open(args[2], encoding="utf-8", errors="replace").read().splitlines()
            s = max(1, a)
            e = min(len(lines), b)
            for i in range(s, e + 1):
                sys.stdout.write(f"{i}:{lines[i-1][:320]}\n")
            sys.exit(0)
os.execv(real_sed, [real_sed, *args])
'''


def _install_thin_shims(shim_dir: Path, real_bin: Path, env: dict[str, str]) -> None:
    real_bin.mkdir(parents=True, exist_ok=True)
    for tool in run_v3_eval.DROPIN_SAFE_SHELL_TOOLS + ("cat", "grep", "find"):
        run_suite._write_shim_binary(shim_dir, tool, run_suite._which(tool))
    py_shebang = f"#!{sys.executable}\n"
    for name, src in (("rg", THIN_RG_PY), ("fd", THIN_FD_PY), ("sed", THIN_SED_PY)):
        rb = run_v3_eval._find_real_binary(name, run_v3_eval.REPO_ROOT / "tools" / "shims")
        if rb:
            run_suite._write_shim_binary(real_bin, name, rb)
            env[f"THIN_REAL_{name.upper()}"] = str(real_bin / name)
        dest = shim_dir / name
        if dest.exists() or dest.is_symlink():
            dest.unlink()
        body = py_shebang + src.split("\n", 1)[1]
        dest.write_text(body, encoding="utf-8")
        dest.chmod(0o755)
    env["AGS_AGENT_CALL"] = "1"
    env["PATH"] = f"{shim_dir}{os.pathsep}{real_bin}{os.pathsep}/usr/bin{os.pathsep}/bin"


def _run_one(task: dict, arm: str, args: argparse.Namespace, oracle: dict,
             oracle_map: dict, runtime: dict) -> dict:
    if arm in ("arm_1a", "arm_2"):
        return run_v3_eval._run_trial_v3(task, arm, args, oracle, oracle_map, runtime)
    # arm_thin: identical harness to arm_1a/arm_2 with arm_shared.md and thin rg/fd/sed wrapper
    src_repo = Path(args.repos_root) / task["repo_id"]
    if not src_repo.is_absolute():
        src_repo = (Path.cwd() / src_repo).resolve()
    tmp_root = Path(tempfile.mkdtemp(prefix=f"ags_a5_{task['task_id']}_thin_"))
    try:
        worktree = tmp_root / "repo"
        shutil.copytree(src_repo, worktree, symlinks=True)
        if not run_v3_eval._is_history_task(task):
            gd = worktree / ".git"
            if gd.exists():
                shutil.rmtree(gd, ignore_errors=True)
        xdg_config = tmp_root / "xdg_config"
        xdg_cache = tmp_root / "xdg_cache"
        shim_dir = tmp_root / "shim"
        for d in (xdg_config, xdg_cache, shim_dir):
            d.mkdir(parents=True, exist_ok=True)
        config = run_suite._build_config(
            "arm_1a", task, shim_dir, None, runtime.get("bin") or "",
            runtime.get("python3_bin") or sys.executable, HERE / "lsp_tool.py",
        )
        run_suite._write_trial_config(
            xdg_config, task, "arm_1a", config,
            card_path=HERE / "cards" / "arm_shared.md",
        )
        env = run_suite._base_env(xdg_config, xdg_cache, shim_dir)
        _install_thin_shims(shim_dir, tmp_root / "real_bin", env)
        exec_log = tmp_root / "exec_log.jsonl"
        run_v3_eval.wrap_shim_dir_logging(
            shim_dir, exec_log,
            git_sha=runtime.get("git_sha"),
            ags_sha256=None,
            blood_lock_sha256=runtime.get("blood_lock_sha256"),
            env_flags={"LAYER": "thin_rg_fd_wrapper"},
            python_bin=runtime.get("python3_bin") or sys.executable,
        )
        cmd = runtime["command"](task["prompt"])
        rc, out, err, timed_out, wall_ms = run_suite._run_opencode(cmd, worktree, env, args.timeout)
        if timed_out:
            rec = run_v3_eval._failure(task, arm, args, f"timeout after {args.timeout}s", wall_ms=wall_ms, timed_out=True)
            rec["_exec_log"] = run_v3_eval._read_exec_log(exec_log)
            return rec
        events = []
        for line in out.splitlines():
            s = line.strip()
            if s.startswith("{"):
                try:
                    obj = json.loads(s)
                    if isinstance(obj, dict): events.append(obj)
                except json.JSONDecodeError:
                    pass
        if rc not in (0, None) and not events:
            detail = (err or out or "").strip().splitlines()
            msg = detail[-1][:200] if detail else f"rc={rc}"
            rec = run_v3_eval._failure(task, arm, args, f"crash rc={rc}: {msg}", wall_ms=wall_ms)
            rec["_exec_log"] = run_v3_eval._read_exec_log(exec_log)
            return rec
        trial_id = f"{task['task_id']}__{arm}__a5__r1"
        tel = run_suite.parse_telemetry(events, trial_id=trial_id)
        grader = getattr(grade, "grade_trial", None) or grade.grade_task
        graded = grader(task, oracle, tel.get("final_text", ""), worktree, tel)
        rec = run_v3_eval._trial_record(
            task, arm, args, tel, graded, wall_ms,
            ags_sha256="thin-rg-fd-wrapper",
            git_sha=runtime.get("git_sha"),
            blood_lock_sha256=runtime.get("blood_lock_sha256"),
            plugin_overhead_tokens=0,
        )
        rec["_exec_log"] = run_v3_eval._read_exec_log(exec_log)
        return rec
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


def main() -> int:
    p = argparse.ArgumentParser(description="Section 2 A5 3-arm layer ablation")
    p.add_argument("--out-dir", default=str(HERE / "results" / "v34_a5_layer_ablation"))
    p.add_argument("--repos-root", default=".bench_repos_v3")
    p.add_argument("--model", default=run_v3_eval.DEFAULT_MODEL)
    p.add_argument("--provider", default="opencode")
    p.add_argument("--timeout", type=int, default=180)
    p.add_argument("--concurrency", type=int, default=6)
    p.add_argument("--max-spend-usd", type=float, default=0.30)
    p.add_argument("--per-stratum", type=int, default=5)
    args = p.parse_args()
    args.shared_card = True
    args.dropin_shims = True
    args.env_dict = {"AGS_AGENT_CALL": "1", "AGS_EXP_SLICE": "1", "AGS_EXP_PREFETCH": "1", "AGS_EXP_DELTA": "0"}

    raw_tasks = json.loads((HERE / "results" / "v3_holdout" / "v3_tasks.json").read_text())
    all_tasks = raw_tasks.get("tasks", []) if isinstance(raw_tasks, dict) else raw_tasks
    oracles = json.loads((HERE / "results" / "v3_holdout" / "v3_oracles.json").read_text())
    if "oracles" in oracles:
        oracles = oracles["oracles"]

    # Pick deterministic stratified 30 tasks (5 per stratum across S1-S6)
    selected = []
    for st in ("S1", "S2", "S3", "S4", "S5", "S6"):
        sub = [t for t in all_tasks if t.get("stratum") == st][:args.per_stratum]
        selected.extend(sub)

    runtime = run_v3_eval._prepare_runtime(args)
    arms = ["arm_1a", "arm_thin", "arm_2"]
    schedule = []
    for idx, t in enumerate(selected):
        rot = arms[idx % 3:] + arms[:idx % 3]
        for a in rot:
            schedule.append((t, a))

    print(f"Running A5 3-arm ablation: {len(schedule)} trials across {len(selected)} tasks (concurrency={args.concurrency})", flush=True)
    records = run_v3_eval.run_jobs(
        schedule,
        lambda job: _run_one(job[0], job[1], args, oracles.get(job[0]["task_id"], {}), oracles, runtime),
        concurrency=args.concurrency, max_spend_usd=args.max_spend_usd,
    )
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    total_spend = 0.0
    all_calls: list[dict] = []
    with (out_dir / "trials.jsonl").open("w", encoding="utf-8") as fh:
        for r in records:
            calls = r.pop("_exec_log", None) or []
            for c in calls:
                c.setdefault("task_id", r.get("task_id"))
                c.setdefault("arm", r.get("arm"))
                all_calls.append(c)
            total_spend += float(r.get("cost_usd") or 0.0)
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    with (out_dir / "tool_calls.jsonl").open("w", encoding="utf-8") as cfh:
        for c in all_calls:
            cfh.write(json.dumps(c, ensure_ascii=False) + "\n")
    summary = {}
    for a in arms:
        sub = [r for r in records if r["arm"] == a]
        summary[a] = run_v3_eval._arm_metrics(sub)
    by_stratum = {}
    for st in ("S1", "S2", "S3", "S4", "S5", "S6"):
        by_stratum[st] = {
            a: run_v3_eval._arm_metrics([r for r in records if r["arm"] == a and r.get("stratum") == st])
            for a in arms
        }
    # Check A5 trigger: does arm_thin match arm_2 within ±5% CPS and ±2 pp Pass@1?
    c_1a = summary["arm_1a"].get("cps") or 0.0
    c_thin = summary["arm_thin"].get("cps") or 0.0
    c_ags = summary["arm_2"].get("cps") or 0.0
    p_thin = (summary["arm_thin"].get("pass_at_1") or 0.0) * 100.0
    p_ags = (summary["arm_2"].get("pass_at_1") or 0.0) * 100.0
    cps_diff_pct = ((c_thin - c_ags) / c_ags * 100.0) if c_ags else None
    pass_diff_pp = p_thin - p_ags
    a5_triggered = (
        cps_diff_pct is not None
        and abs(cps_diff_pct) <= 5.0
        and abs(pass_diff_pp) <= 2.0
    ) or (c_thin > 0 and c_ags > 0 and c_thin <= c_ags and p_thin >= p_ags - 2.0)
    report = {
        "schema": "a5-layer-ablation-1.0",
        "tasks": len(selected),
        "scheduled": len(schedule),
        "trials": len(records),
        "complete": len(records) == len(schedule),
        "tool_calls_logged": len(all_calls),
        "total_spend_usd": round(total_spend, 6),
        "arms": summary,
        "by_stratum": by_stratum,
        "rel_cps_thin_vs_1a": round(c_thin / c_1a, 4) if c_1a and c_thin else None,
        "rel_cps_ags_vs_1a": round(c_ags / c_1a, 4) if c_1a and c_ags else None,
        "thin_vs_ags_cps_delta_pct": round(cps_diff_pct, 2) if cps_diff_pct is not None else None,
        "thin_vs_ags_pass_delta_pp": round(pass_diff_pp, 2),
        "a5_pivot_triggered": a5_triggered,
    }
    (out_dir / "summary.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
