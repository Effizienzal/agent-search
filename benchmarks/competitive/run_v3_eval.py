#!/usr/bin/env python3
"""Phase 5 v3 eval runner: AB/BA paired trials, feature flags, providers,
spend cap, repo-clustered bootstrap analysis and GO/PIVOT/NO-GO verdict.

Pure stdlib. Reuses run_suite / telemetry / grade from benchmarks/competitive.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import grade  # noqa: E402
import run_suite  # noqa: E402
import telemetry as telemetry_mod  # noqa: E402

REPO_ROOT = HERE.parent.parent
DEFAULT_MODEL = "vercel/deepseek/deepseek-v4.1-flash#low"
DROPIN_SAFE_SHELL_TOOLS = ("ls", "head", "tail", "nl", "wc", "du")
DROPIN_SHIM_NAMES = ("rg", "fd", "sed", "cat")


def _card_path_for_arm(arm: str, args: argparse.Namespace) -> Path:
    if bool(getattr(args, "shared_card", False)):
        return HERE / "cards" / "arm_shared.md"
    return HERE / "cards" / f"{arm}.md"


def plugin_overhead_tokens_for(arm: str, args: argparse.Namespace) -> int:
    """Billing correction: card bytes beyond arm_1a baseline, ceil(bytes/4)."""
    if bool(getattr(args, "shared_card", False)):
        return 0
    base = HERE / "cards" / "arm_1a.md"
    card = HERE / "cards" / f"{arm}.md"
    try:
        base_bytes = len(base.read_bytes())
    except OSError:
        base_bytes = 0
    try:
        arm_bytes = len(card.read_bytes())
    except OSError:
        arm_bytes = 0
    return max(0, (arm_bytes - base_bytes + 3) // 4)


def exec_log_wrap(shim_dir: Path, name: str, target: str | Path,
                  log_path: str | Path, *,
                  git_sha: str | None = None,
                  binary_sha256: str | None = None,
                  blood_lock_sha256: str | None = None,
                  env_flags: dict[str, Any] | None = None,
                  python_bin: str | None = None) -> Path:
    """Wrap a CLI binary so every invocation appends a provenance JSONL line."""
    shim_dir = Path(shim_dir)
    shim_dir.mkdir(parents=True, exist_ok=True)
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    target_path = Path(target)
    try:
        resolved = str(target_path.resolve())
    except OSError:
        resolved = str(target_path)
    if binary_sha256 is None:
        binary_sha256 = run_suite._sha256_file(Path(resolved))
    dest = shim_dir / name
    if dest.exists() or dest.is_symlink():
        dest.unlink()
    py = python_bin or sys.executable
    base = {
        "cmd": name, "git_sha": git_sha, "binary_sha256": binary_sha256,
        "blood_lock_sha256": blood_lock_sha256,
        "env_flags": dict(env_flags or {}),
    }
    strip_self_path = name in DROPIN_SHIM_NAMES
    shim_dir_str = str(shim_dir.resolve()) if shim_dir.exists() else str(shim_dir)
    script = (
        f"#!{py}\n"
        "import json, os, subprocess, sys, time\n"
        f"TARGET = {resolved!r}\n"
        f"LOG = {str(log_path)!r}\n"
        f"BASE = {base!r}\n"
        f"STRIP_DIR = {shim_dir_str!r} if {strip_self_path!r} else None\n"
        "args = sys.argv[1:]\n"
        "child_env = dict(os.environ)\n"
        "if STRIP_DIR:\n"
        "    parts = [p for p in child_env.get('PATH', '').split(os.pathsep) if p and os.path.realpath(p) != os.path.realpath(STRIP_DIR)]\n"
        "    child_env['PATH'] = os.pathsep.join(parts)\n"
        "t0 = time.monotonic()\n"
        "try:\n"
        "    proc = subprocess.run([TARGET, *args], env=child_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)\n"
        "    rc = proc.returncode\n"
        "    out, err = proc.stdout or b'', proc.stderr or b''\n"
        "except Exception as exc:\n"
        "    rc = 127\n"
        "    out, err = b'', (type(exc).__name__ + ': ' + str(exc)).encode()\n"
        "elapsed_ms = int((time.monotonic() - t0) * 1000)\n"
        "env_flags = dict(BASE.get('env_flags') or {})\n"
        "for k, v in os.environ.items():\n"
        "    if k.startswith('AGS_'):\n"
        "        env_flags[k] = v\n"
        "rec = {'cmd': BASE.get('cmd'), 'args': args, 'rc': rc,\n"
        "       'elapsed_ms': elapsed_ms,\n"
        "       'stdout_bytes': len(out), 'stderr_bytes': len(err),\n"
        "       'git_sha': BASE.get('git_sha'),\n"
        "       'binary_sha256': BASE.get('binary_sha256'),\n"
        "       'blood_lock_sha256': BASE.get('blood_lock_sha256'),\n"
        "       'env_flags': env_flags}\n"
        "try:\n"
        "    with open(LOG, 'a', encoding='utf-8') as fh:\n"
        "        fh.write(json.dumps(rec, ensure_ascii=False) + '\\n')\n"
        "except OSError:\n"
        "    pass\n"
        "if out:\n"
        "    sys.stdout.buffer.write(out)\n"
        "if err:\n"
        "    sys.stderr.buffer.write(err)\n"
        "sys.stdout.buffer.flush()\n"
        "sys.stderr.buffer.flush()\n"
        "sys.exit(rc if isinstance(rc, int) else 1)\n"
    )
    dest.write_text(script, encoding="utf-8")
    dest.chmod(0o755)
    return dest


def wrap_shim_dir_logging(shim_dir: Path, log_path: str | Path, *,
                          git_sha: str | None = None,
                          ags_sha256: str | None = None,
                          blood_lock_sha256: str | None = None,
                          env_flags: dict[str, Any] | None = None,
                          python_bin: str | None = None) -> list[Path]:
    """Move existing shim entries aside and wrap every CLI entry with exec_log_wrap."""
    shim_dir = Path(shim_dir)
    wrapped_dir = shim_dir / ".wrapped"
    wrapped_dir.mkdir(parents=True, exist_ok=True)
    wrapped: list[Path] = []
    for entry in sorted(shim_dir.iterdir()):
        if entry.name == ".wrapped":
            continue
        if not (entry.is_file() or entry.is_symlink()):
            continue
        target = wrapped_dir / entry.name
        if target.exists() or target.is_symlink():
            target.unlink()
        try:
            shutil.move(str(entry), str(target))
        except OSError:
            continue
        bsha = ags_sha256 if entry.name == "ags" and ags_sha256 else None
        wrapped.append(exec_log_wrap(
            shim_dir, entry.name, target, log_path,
            git_sha=git_sha, binary_sha256=bsha,
            blood_lock_sha256=blood_lock_sha256, env_flags=env_flags,
            python_bin=python_bin,
        ))
    return wrapped


def _read_exec_log(path: Path) -> list[dict]:
    out: list[dict] = []
    if not path.exists():
        return out
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            out.append(obj)
    return out


def _find_real_binary(name: str, exclude_dir: Path) -> str | None:
    try:
        exclude_real = str(exclude_dir.resolve())
    except OSError:
        exclude_real = str(exclude_dir)
    parts: list[str] = []
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not entry:
            continue
        try:
            resolved = str(Path(entry).resolve())
        except OSError:
            resolved = entry
        if resolved == exclude_real:
            continue
        parts.append(entry)
    return shutil.which(name, path=os.pathsep.join(parts))


def _configure_dropin_shims(arm: str, shim_dir: Path, real_bin: Path,
                            ags_path: Path | None,
                            env: dict[str, str]) -> dict[str, str]:
    """Configure drop-in rg/fd shims and safe shell tools for arm_2/arm_3."""
    if arm not in ("arm_2", "arm_3"):
        return env
    real_bin.mkdir(parents=True, exist_ok=True)
    shims_src_dir = REPO_ROOT / "tools" / "shims"
    for tool in DROPIN_SAFE_SHELL_TOOLS:
        run_suite._write_shim_binary(shim_dir, tool, run_suite._which(tool))
    for name in DROPIN_SHIM_NAMES:
        run_suite._write_shim_binary(real_bin, name, _find_real_binary(name, shims_src_dir))
        dest = shim_dir / name
        if dest.exists() or dest.is_symlink():
            dest.unlink()
        dest.symlink_to((shims_src_dir / name).resolve())
    env["AGS_AGENT_CALL"] = "1"
    if ags_path is not None:
        env["AGS_BIN"] = str(Path(ags_path).resolve())
    if arm == "arm_2":
        env["AGS_SHIM_EXTRA_ARGS"] = "--no-graph"
    else:
        env.pop("AGS_SHIM_EXTRA_ARGS", None)
    env["PATH"] = f"{shim_dir}{os.pathsep}{real_bin}"
    return env


def parse_csv(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        out: list[str] = []
        for v in value:
            out.extend(parse_csv(v))
        return out
    out = []
    for part in str(value).replace(" ", ",").split(","):
        p = part.strip()
        if p:
            out.append(p)
    return out


def parse_env_args(values: list[str] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in values or []:
        if "=" not in raw:
            raise ValueError(f"--env expects KEY=VAL, got: {raw!r}")
        k, v = raw.split("=", 1)
        k = k.strip()
        if not k:
            raise ValueError(f"--env empty key: {raw!r}")
        out[k] = v
    return out


def build_schedule(tasks: list[dict], arms: list[str] | None = None,
                   arm3_on_graph: bool = False,
                   max_arm3: int | None = None) -> list[tuple[dict, str]]:
    """AB/BA interleaving: even task index 1a->2, odd index 2->1a; optional arm_3."""
    arms = list(arms or ["arm_1a", "arm_2"])
    # Remove arm_3 from base arms; it is only added via --arm3-on-graph.
    base = [a for a in arms if a != "arm_3"]
    if "arm3" in base:
        base.remove("arm3")
    schedule: list[tuple[dict, str]] = []
    arm3_count = 0
    for idx, task in enumerate(tasks):
        if "arm_1a" in base and "arm_2" in base:
            if idx % 2 == 0:
                order = ["arm_1a", "arm_2"]
            else:
                order = ["arm_2", "arm_1a"]
            order += [a for a in base if a not in ("arm_1a", "arm_2")]
        else:
            order = list(base)
            if len(order) > 1 and idx % 2 == 1:
                order = order[1:] + order[:1]
        for arm in order:
            schedule.append((task, arm))
        if arm3_on_graph and task.get("graph_eligible"):
            allowed = max_arm3 is None or arm3_count < max_arm3
            if allowed and "arm_3" not in arms:
                schedule.append((task, "arm_3"))
                arm3_count += 1
            elif allowed:
                schedule.append((task, "arm_3"))
                arm3_count += 1
    return schedule


def _is_history_task(task: dict) -> bool:
    return bool(task.get("history") or task.get("is_history")
                or task.get("task_id") in run_suite.HISTORY_TASKS)


def _codex_final_text(events: list[dict]) -> str:
    texts: list[str] = []
    for ev in events:
        item = ev.get("item") if isinstance(ev.get("item"), dict) else None
        if item and str(item.get("type")) in ("agent_message", "assistant_message"):
            t = item.get("text")
            if isinstance(t, str) and t.strip():
                texts.append(t)
        t2 = ev.get("text") or ev.get("content")
        if isinstance(t2, str) and t2.strip() and str(ev.get("type", "")).endswith("message"):
            texts.append(t2)
    return "\n".join(texts).strip()


def _trial_record(task: dict, arm: str, args: argparse.Namespace,
                  telemetry: dict, graded: dict, wall_ms: int, *,
                  timed_out: bool = False, reason: str | None = None,
                  graph_index_ms: int | None = None,
                  ags_sha256: str | None = None,
                  git_sha: str | None = None,
                  blood_lock_sha256: str | None = None,
                  index_timed_out: bool = False,
                  index_rc: int | None = None,
                  index_error: str | None = None,
                  plugin_overhead_tokens: int | None = None) -> dict:
    if plugin_overhead_tokens is None:
        plugin_overhead_tokens = plugin_overhead_tokens_for(arm, args)
    base_input_tokens = int(telemetry.get("provider_input_tokens", 0) or 0)
    base_total_tokens = int(telemetry.get("total_model_tokens", 0) or 0)
    billed_input = base_input_tokens + int(plugin_overhead_tokens)
    billed_total = base_total_tokens + int(plugin_overhead_tokens)
    return {
        "task_id": task.get("task_id"), "stratum": task.get("stratum"),
        "repo_id": task.get("repo_id"), "arm": arm,
        "graph_eligible": bool(task.get("graph_eligible")),
        "pass": bool(graded.get("pass", False)),
        "oracle_score": float(graded.get("oracle_score", 0.0)),
        "secret_leaked": bool(graded.get("secret_leaked", False)),
        "false_exact_claim": bool(graded.get("false_exact_claim", False)),
        "cost_usd": float(telemetry.get("cost_usd", 0.0)),
        "provider_input_tokens": billed_input,
        "provider_output_tokens": telemetry.get("provider_output_tokens", 0),
        "provider_reasoning_tokens": telemetry.get("provider_reasoning_tokens", 0),
        "total_model_tokens": billed_total,
        "plugin_overhead_tokens": int(plugin_overhead_tokens),
        "first_executions": telemetry.get("first_executions", 0),
        "retries": telemetry.get("retries", 0),
        "ags_call_ratio": telemetry.get("ags_call_ratio", 0.0),
        "wall_clock_ms": wall_ms, "timed_out": bool(timed_out),
        "reason": reason if reason is not None else str(graded.get("reason", "")),
        "final_text": telemetry.get("final_text", ""),
        "model": args.model, "provider": args.provider,
        "feature_flags": dict(getattr(args, "env_dict", {}) or {}),
        "dropin_shims": bool(getattr(args, "dropin_shims", True)),
        "ags_sha256": ags_sha256,
        "git_sha": git_sha,
        "blood_lock_sha256": blood_lock_sha256,
        "graph_index_ms": graph_index_ms,
        "index_timed_out": bool(index_timed_out),
        "index_rc": index_rc,
        "index_error": index_error,
    }


def _failure(task: dict, arm: str, args: argparse.Namespace, reason: str,
             wall_ms: int = 0, timed_out: bool = False,
             ags_sha256: str | None = None,
             git_sha: str | None = None,
             blood_lock_sha256: str | None = None,
             graph_index_ms: int | None = None,
             index_timed_out: bool = False,
             index_rc: int | None = None,
             index_error: str | None = None) -> dict:
    empty = {
        "cost_usd": 0.0, "provider_input_tokens": 0, "provider_output_tokens": 0,
        "provider_reasoning_tokens": 0, "total_model_tokens": 0,
        "first_executions": 0, "retries": 0, "ags_call_ratio": 0.0,
        "final_text": "",
    }
    graded = {"pass": False, "oracle_score": 0.0, "secret_leaked": False,
              "false_exact_claim": False, "reason": reason}
    return _trial_record(task, arm, args, empty, graded, wall_ms,
                         timed_out=timed_out, reason=reason, ags_sha256=ags_sha256,
                         git_sha=git_sha, blood_lock_sha256=blood_lock_sha256,
                         graph_index_ms=graph_index_ms,
                         index_timed_out=index_timed_out, index_rc=index_rc,
                         index_error=index_error)


def _run_trial_v3(task: dict, arm: str, args: argparse.Namespace, oracle: dict,
                  oracle_map: dict, runtime: dict) -> dict:
    src_repo = Path(args.repos_root) / task["repo_id"]
    if not src_repo.is_absolute():
        src_repo = (Path.cwd() / src_repo).resolve()
    if not src_repo.is_dir():
        return _failure(task, arm, args, f"missing repo: {src_repo}",
                        ags_sha256=runtime.get("ags_sha256"),
                        git_sha=runtime.get("git_sha"),
                        blood_lock_sha256=runtime.get("blood_lock_sha256"))
    tmp_root = Path(tempfile.mkdtemp(prefix=f"ags_v3_{task['task_id']}_{arm}_"))
    try:
        worktree = tmp_root / "repo"
        shutil.copytree(src_repo, worktree, symlinks=True)
        expected = task.get("repo_commit")
        if expected:
            actual = run_suite._run_text(["git", "rev-parse", "HEAD"], cwd=worktree)
            if actual and actual.strip() != expected:
                return _failure(task, arm, args,
                                f"repo_commit mismatch: {actual.strip()} != {expected}",
                                ags_sha256=runtime.get("ags_sha256"),
                        git_sha=runtime.get("git_sha"),
                        blood_lock_sha256=runtime.get("blood_lock_sha256"))
        if not _is_history_task(task):
            git_dir = worktree / ".git"
            if git_dir.exists():
                shutil.rmtree(git_dir, ignore_errors=True)
        xdg_config = tmp_root / "xdg_config"
        xdg_cache = tmp_root / "xdg_cache"
        shim_dir = tmp_root / "shim"
        for d in (xdg_config, xdg_cache, shim_dir):
            d.mkdir(parents=True, exist_ok=True)
        ags_path = runtime.get("ags_path")
        config = run_suite._build_config(
            arm, task, shim_dir, ags_path, runtime.get("bin") or "",
            runtime.get("python3_bin") or sys.executable,
            HERE / "lsp_tool.py",
        )
        run_suite._write_trial_config(
            xdg_config, task, arm, config,
            card_path=_card_path_for_arm(arm, args) if bool(getattr(args, "shared_card", False)) else None,
        )
        env = run_suite._base_env(xdg_config, xdg_cache, shim_dir)
        if bool(getattr(args, "dropin_shims", True)) and arm in ("arm_2", "arm_3"):
            _configure_dropin_shims(arm, shim_dir, tmp_root / "real_bin", ags_path, env)
        env.update(getattr(args, "env_dict", {}) or {})
        cmd = runtime["command"](task["prompt"])
        provenance = {
            "git_sha": runtime.get("git_sha"),
            "ags_sha256": runtime.get("ags_sha256"),
            "blood_lock_sha256": runtime.get("blood_lock_sha256"),
            "env_flags": dict(getattr(args, "env_dict", {}) or {}),
        }
        exec_log_path = tmp_root / "exec_log.jsonl"
        wrap_shim_dir_logging(
            shim_dir, exec_log_path,
            git_sha=provenance["git_sha"],
            ags_sha256=provenance["ags_sha256"],
            blood_lock_sha256=provenance["blood_lock_sha256"],
            env_flags=provenance["env_flags"],
            python_bin=runtime.get("python3_bin") or sys.executable,
        )
        graph_index_ms = None
        index_timed_out = False
        index_rc: int | None = None
        index_error: str | None = None
        if arm == "arm_3" and ags_path and task.get("graph_index_langs"):
            g0 = time.monotonic()
            try:
                cache_env = dict(env)
                cache_env["XDG_CACHE_HOME"] = str(xdg_cache)
                cache_env["XDG_CONFIG_HOME"] = str(xdg_config)
                idx_bin = shim_dir / "ags"
                if not idx_bin.exists():
                    idx_bin = Path(ags_path)
                idx_proc = subprocess.run([str(idx_bin), "graph", "index"],
                                          cwd=str(worktree), env=cache_env,
                                          capture_output=True, timeout=120)
                index_rc = idx_proc.returncode
                if index_rc != 0:
                    idx_err = idx_proc.stderr or b""
                    if isinstance(idx_err, bytes):
                        idx_err = idx_err.decode("utf-8", "replace")
                    index_error = f"rc={index_rc}" + (f": {idx_err.strip()[:200]}" if idx_err.strip() else "")
            except subprocess.TimeoutExpired:
                index_timed_out = True
                index_error = "timeout after 120s"
            except Exception as exc:
                index_error = f"{type(exc).__name__}: {exc}"
            graph_index_ms = int((time.monotonic() - g0) * 1000)
        graph_extra_ms = int(graph_index_ms or 0)
        rc, out, err, timed_out, wall_ms = run_suite._run_opencode(
            cmd, worktree, env, args.timeout)
        if timed_out:
            rec = _failure(task, arm, args, f"timeout after {args.timeout}s",
                            wall_ms=args.timeout * 1000 + graph_extra_ms,
                            timed_out=True,
                            ags_sha256=runtime.get("ags_sha256"),
                            git_sha=runtime.get("git_sha"),
                            blood_lock_sha256=runtime.get("blood_lock_sha256"),
                            graph_index_ms=graph_index_ms,
                            index_timed_out=index_timed_out, index_rc=index_rc,
                            index_error=index_error)
            rec["_exec_log"] = _read_exec_log(exec_log_path)
            return rec
        events: list[dict] = []
        for line in out.splitlines():
            s = line.strip()
            if not s.startswith("{"):
                continue
            try:
                obj = json.loads(s)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                events.append(obj)
        if rc not in (0, None) and not events:
            detail = (err or out or "").strip().splitlines()
            msg = detail[-1][:200] if detail else f"rc={rc}"
            rec = _failure(task, arm, args, f"crash rc={rc}: {msg}",
                            wall_ms=wall_ms + graph_extra_ms,
                            ags_sha256=runtime.get("ags_sha256"),
                            git_sha=runtime.get("git_sha"),
                            blood_lock_sha256=runtime.get("blood_lock_sha256"),
                            graph_index_ms=graph_index_ms,
                            index_timed_out=index_timed_out, index_rc=index_rc,
                            index_error=index_error)
            rec["_exec_log"] = _read_exec_log(exec_log_path)
            return rec
        trial_id = f"{task['task_id']}__{arm}__v3__r1"
        telemetry = run_suite.parse_telemetry(events, trial_id=trial_id)
        if args.provider == "codex" and not telemetry.get("final_text"):
            telemetry["final_text"] = _codex_final_text(events)
        final_text = telemetry.get("final_text", "")
        grader = getattr(grade, "grade_trial", None) or grade.grade_task
        try:
            graded = grader(task, oracle, final_text, worktree, telemetry)
        except Exception as exc:
            graded = {"pass": False, "oracle_score": 0.0, "secret_leaked": False,
                      "false_exact_claim": False, "reason": f"grade_error: {exc}"}
        rec = _trial_record(task, arm, args, telemetry, graded,
                             wall_ms + graph_extra_ms,
                             graph_index_ms=graph_index_ms,
                             ags_sha256=runtime.get("ags_sha256"),
                             git_sha=runtime.get("git_sha"),
                             blood_lock_sha256=runtime.get("blood_lock_sha256"),
                             index_timed_out=index_timed_out, index_rc=index_rc,
                             index_error=index_error)
        rec["_exec_log"] = _read_exec_log(exec_log_path)
        return rec
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


def run_jobs(schedule: list[tuple[dict, str]],
             runner: Callable[[tuple[dict, str]], dict],
             concurrency: int = 4,
             max_spend_usd: float | None = None) -> list[dict]:
    """Run jobs with a hard spend cap. Stops scheduling new trials once cap hit."""
    if not schedule:
        return []
    if max_spend_usd is not None and max_spend_usd <= 0:
        return []
    results: list[dict] = []
    total_spend = 0.0
    lockless_results: list[tuple[int, dict]] = []

    def can_submit() -> bool:
        return max_spend_usd is None or total_spend < max_spend_usd

    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        job_iter = iter(list(enumerate(schedule)))
        in_flight: dict[Any, int] = {}

        def submit_next() -> bool:
            if not can_submit():
                return False
            try:
                idx, job = next(job_iter)
            except StopIteration:
                return False
            in_flight[pool.submit(runner, job)] = idx
            return True

        for _ in range(max(1, concurrency)):
            if not submit_next():
                break
        while in_flight:
            fut = next(as_completed(list(in_flight.keys())))
            idx = in_flight.pop(fut)
            rec = fut.result()
            if isinstance(rec, dict):
                rec.setdefault("schedule_index", idx)
            lockless_results.append((idx, rec))
            total_spend += float(rec.get("cost_usd") or 0.0)
            submit_next()
    lockless_results.sort(key=lambda p: p[0])
    results = [r for _, r in lockless_results]
    return results


# ------------------------------- Analysis -------------------------------

def _g(r: dict, key: str, default: Any = 0.0) -> Any:
    if key in r:
        return r[key]
    if key in ("pass", "oracle_score", "secret_leaked", "false_exact_claim"):
        return (r.get("oracle") or {}).get(key, default)
    return default


def _is_pass(r: dict) -> bool:
    return bool(_g(r, "pass", False))


def _cost(r: dict) -> float:
    try:
        return float(_g(r, "cost_usd", 0.0) or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _tokens(r: dict) -> float:
    if "total_model_tokens" in r:
        return float(r.get("total_model_tokens") or 0)
    t = r.get("tokens")
    if isinstance(t, dict):
        return float(sum(float(t.get(k) or 0) for k in ("in", "out", "reasoning")))
    return 0.0


def _calls(r: dict) -> float:
    return float(_g(r, "first_executions", 0.0) or 0.0)


def _median(vals: list[float]) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    n = len(s)
    if n % 2:
        return s[n // 2]
    return (s[n // 2 - 1] + s[n // 2]) / 2.0


def _arm_metrics(trials: list[dict]) -> dict:
    n = len(trials)
    solved = sum(1 for r in trials if _is_pass(r))
    total_cost = sum(_cost(r) for r in trials)
    total_tokens = sum(_tokens(r) for r in trials)
    solved_tokens = [_tokens(r) for r in trials if _is_pass(r)]
    cps = (total_cost / solved) if solved else None
    cps_all = (total_cost / n) if n else None
    retry_trials = sum(1 for r in trials if float(_g(r, "retries", 0.0) or 0.0) > 0)
    cat5 = [r for r in trials if str(r.get("stratum", "")) == "S5"
            or str(r.get("category", "")).startswith("Category 5")]
    cat5_solved = sum(1 for r in cat5 if _is_pass(r))
    return {
        "trials": n, "solved": solved,
        "pass_at_1": (solved / n) if n else None,
        "cost_usd_total": round(total_cost, 8),
        "cps": round(cps, 8) if cps is not None else None,
        "cost_per_trial": round(cps_all, 8) if cps_all is not None else None,
        "tokens_total": total_tokens,
        "tokens_per_solved": round(total_tokens / solved, 3) if solved else None,
        "mean_tokens_per_solved_trial": (
            round(sum(solved_tokens) / len(solved_tokens), 3) if solved_tokens else None),
        "median_tokens_per_solved_trial": _median(solved_tokens),
        "mean_calls_per_trial": (
            round(sum(_calls(r) for r in trials) / n, 4) if n else None),
        "retry_rate": (retry_trials / n) if n else None,
        "cat5_trials": len(cat5),
        "cat5_pass_rate": (cat5_solved / len(cat5)) if cat5 else None,
        "false_completion_count": sum(
            1 for r in trials if bool(_g(r, "false_exact_claim", False))),
        "secret_leaked_count": sum(
            1 for r in trials if bool(_g(r, "secret_leaked", False))),
    }


def _choose_arms(trials: list[dict]) -> tuple[str, str]:
    arms = {str(r.get("arm")) for r in trials}
    baseline = "arm_1a" if "arm_1a" in arms else sorted(arms - {"arm_2", "arm_3"})[0] if arms - {"arm_2", "arm_3"} else ""
    if "arm_2" in arms:
        ags = "arm_2"
    elif "arm_3" in arms:
        ags = "arm_3"
    else:
        cand = sorted(arms - {baseline})
        ags = cand[0] if cand else ""
    return ags, baseline


def _relative_cps_from_trials(trials: list[dict], ags_arm: str,
                              baseline_arm: str) -> float | None:
    by_arm: dict[str, list[dict]] = {}
    for r in trials:
        by_arm.setdefault(str(r.get("arm")), []).append(r)
    ags = by_arm.get(ags_arm, [])
    base = by_arm.get(baseline_arm, [])
    if not ags or not base:
        return None
    am = _arm_metrics(ags)
    bm = _arm_metrics(base)
    a_cps, b_cps = am.get("cps"), bm.get("cps")
    if a_cps is None or b_cps is None:
        return None
    if b_cps == 0:
        return 1.0 if a_cps == 0 else None
    return float(a_cps) / float(b_cps)


def _percentile(sorted_vals: list[float], pct: float) -> float | None:
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = int(k)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = k - lo
    return sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac


def cluster_bootstrap_relative_cps(trials: list[dict], ags_arm: str = "arm_2",
                                   baseline_arm: str = "arm_1a",
                                   n_resamples: int = 10000, seed: int = 42,
                                   stratum: str | None = None) -> dict:
    filtered = [r for r in trials
                if stratum is None or str(r.get("stratum")) == stratum]
    point = _relative_cps_from_trials(filtered, ags_arm, baseline_arm)
    by_repo: dict[str, list[dict]] = {}
    for r in filtered:
        rid = str(r.get("repo_id") or r.get("task_id") or "unknown")
        by_repo.setdefault(rid, []).append(r)
    clusters = sorted(by_repo.keys())
    if not clusters or point is None or n_resamples <= 0:
        return {"point": point, "ci_low": None, "ci_high": None,
                "n_resamples": 0, "n_clusters": len(clusters),
                "seed": seed, "stratum": stratum}
    rng = random.Random(seed)
    vals: list[float] = []
    for _ in range(n_resamples):
        sample: list[dict] = []
        for _ in range(len(clusters)):
            sample.extend(by_repo[rng.choice(clusters)])
        rel = _relative_cps_from_trials(sample, ags_arm, baseline_arm)
        if rel is not None:
            vals.append(rel)
    vals.sort()
    return {
        "point": point,
        "ci_low": _percentile(vals, 2.5),
        "ci_high": _percentile(vals, 97.5),
        "n_resamples": len(vals), "n_clusters": len(clusters),
        "seed": seed, "stratum": stratum,
    }


def _verdict(summary: dict) -> tuple[str, str]:
    gates = summary.get("gates") or {}
    if int(gates.get("false_completion_count") or 0) > 0:
        return "NO-GO", "false-completion hard gate violated (must be 0)"
    if int(gates.get("secret_leaked_count") or 0) > 0:
        return "NO-GO", "secret leak hard gate violated (must be 0)"
    rel = summary.get("relative_cps")
    boot = (summary.get("bootstrap") or {}).get("overall") or {}
    low, high = boot.get("ci_low"), boot.get("ci_high")
    if rel is None or low is None or high is None:
        return "PIVOT", "insufficient paired data for clustered CI"
    if high < 1.0:
        return "GO", "95% clustered CI for relative_CPS lies below 1.0"
    if low >= 1.0:
        return "NO-GO", "95% clustered CI for relative_CPS lies at/above 1.0"
    return "PIVOT", "95% clustered CI for relative_CPS crosses 1.0"


def analyze_trials(trials: list[dict], n_resamples: int = 10000,
                   seed: int = 42) -> dict:
    ags_arm, baseline_arm = _choose_arms(trials)
    arms = sorted({str(r.get("arm")) for r in trials})
    per_arm = {arm: _arm_metrics([r for r in trials if str(r.get("arm")) == arm])
               for arm in arms}
    rel = _relative_cps_from_trials(trials, ags_arm, baseline_arm)
    overall_boot = cluster_bootstrap_relative_cps(
        trials, ags_arm, baseline_arm, n_resamples=n_resamples, seed=seed)
    strata = sorted({str(r.get("stratum")) for r in trials if r.get("stratum")})
    stratum_boot = {
        s: cluster_bootstrap_relative_cps(
            trials, ags_arm, baseline_arm, n_resamples=n_resamples,
            seed=seed, stratum=s)
        for s in strata
    }
    false_count = sum(1 for r in trials if bool(_g(r, "false_exact_claim", False)))
    leak_count = sum(1 for r in trials if bool(_g(r, "secret_leaked", False)))
    summary = {
        "schema": "v3-eval-summary-1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "trials": len(trials), "ags_arm": ags_arm, "baseline_arm": baseline_arm,
        "relative_cps": rel,
        "arms": per_arm,
        "bootstrap": {"overall": overall_boot, "strata": stratum_boot,
                      "resamples": n_resamples, "seed": seed},
        "gates": {"false_completion_count": false_count,
                  "secret_leaked_count": leak_count},
    }
    verdict, basis = _verdict(summary)
    summary["verdict"] = verdict
    summary["verdict_basis"] = basis
    return summary


def print_markdown(summary: dict) -> None:
    print("| arm | trials | pass@1 | CPS | tok/solved | calls/trial | retry rate | Cat5 pass |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    for arm, m in sorted((summary.get("arms") or {}).items()):
        def fmt(v, p=3):
            return "n/a" if v is None else f"{v:.{p}f}"
        print(
            f"| {arm} | {m['trials']} | {fmt(m['pass_at_1'])} | {fmt(m['cps'], 5)} | "
            f"{fmt(m['tokens_per_solved'], 1)} | {fmt(m['mean_calls_per_trial'], 2)} | "
            f"{fmt(m['retry_rate'])} | {fmt(m['cat5_pass_rate'])} |"
        )
    rel = summary.get("relative_cps")
    boot = (summary.get("bootstrap") or {}).get("overall") or {}
    ci = ("n/a" if boot.get("ci_low") is None
          else f"[{boot['ci_low']:.3f}, {boot['ci_high']:.3f}]")
    print(f"\nrelative_CPS={rel if rel is None else round(rel, 4)} 95% CI={ci} "
          f"clusters={boot.get('n_clusters')} resamples={boot.get('n_resamples')}")
    print(f"gates: false_completion={summary['gates']['false_completion_count']} "
          f"secret_leaked={summary['gates']['secret_leaked_count']}")
    print(f"VERDICT: {summary['verdict']} ({summary.get('verdict_basis','')})")


def _stratum_stats(summary: dict) -> dict[str, dict]:
    """Extract per-stratum relative_cps and solved/pass@1 from a summary."""
    out: dict[str, dict] = {}
    strata = summary.get("strata") if isinstance(summary.get("strata"), dict) else {}
    boot_strata = ((summary.get("bootstrap") or {}).get("strata")
                   if isinstance(summary.get("bootstrap"), dict) else {})
    boot_strata = boot_strata if isinstance(boot_strata, dict) else {}
    keys = set(strata.keys()) | set(boot_strata.keys())
    for s in keys:
        entry: dict[str, Any] = {}
        st = strata.get(s) if isinstance(strata.get(s), dict) else {}
        bs = boot_strata.get(s) if isinstance(boot_strata.get(s), dict) else {}
        rel = st.get("relative_cps", bs.get("point", bs.get("relative_cps")))
        if rel is None and st.get("point") is not None:
            rel = st.get("point")
        if rel is not None:
            entry["relative_cps"] = float(rel)
        for source in (st, bs):
            if source.get("solved") is not None:
                entry["solved"] = float(source["solved"])
                break
        if "solved" not in entry:
            for k in ("pass_at_1", "pass_rate"):
                if st.get(k) is not None and st.get("trials") is not None:
                    entry["solved"] = float(st[k]) * float(st["trials"])
                    break
        if "solved" not in entry and st.get("pass_at_1") is not None:
            entry["pass_at_1"] = float(st["pass_at_1"])
        if "solved" not in entry and bs.get("solved") is not None:
            entry["solved"] = float(bs["solved"])
        out[str(s)] = entry
    return out


def record_regression_revert(baseline_summary: dict, cand_summary: dict,
                             sha: str, spend_usd: float,
                             ledger_path: str | Path = "benchmarks/history/reverts.jsonl") -> list[dict]:
    """Log a revert ledger entry when any stratum regresses >10% rel_CPS or loses >1 solved task."""
    base_stats = _stratum_stats(baseline_summary or {})
    cand_stats = _stratum_stats(cand_summary or {})
    entries: list[dict] = []
    for stratum in sorted(set(base_stats) & set(cand_stats)):
        b = base_stats[stratum]
        c = cand_stats[stratum]
        gates: list[str] = []
        delta: dict[str, Any] = {"stratum": stratum}
        if b.get("relative_cps") is not None and c.get("relative_cps") is not None:
            br, cr = float(b["relative_cps"]), float(c["relative_cps"])
            if br > 0 and cr > br * 1.10:
                gates.append("relative_cps")
                delta["baseline_relative_cps"] = br
                delta["candidate_relative_cps"] = cr
                delta["relative_pct_increase"] = (cr / br - 1.0) * 100.0
            elif br == 0 and cr > 0:
                gates.append("relative_cps")
                delta["baseline_relative_cps"] = br
                delta["candidate_relative_cps"] = cr
        b_solved, c_solved = b.get("solved"), c.get("solved")
        if b_solved is not None and c_solved is not None:
            drop = float(b_solved) - float(c_solved)
            if drop > 1.0:
                gates.append("pass_at_1")
                delta["baseline_solved"] = float(b_solved)
                delta["candidate_solved"] = float(c_solved)
                delta["solved_drop"] = drop
        if gates:
            rec = {
                "ts": datetime.now(timezone.utc).isoformat(),
                "sha": sha, "failing_gate": "+".join(gates),
                "metric_delta": delta, "spend_usd": float(spend_usd),
            }
            entries.append(rec)
    if entries:
        lp = Path(ledger_path)
        lp.parent.mkdir(parents=True, exist_ok=True)
        with lp.open("a", encoding="utf-8") as fh:
            for rec in entries:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return entries


def _load_jsonl(path: Path) -> list[dict]:
    out: list[dict] = []
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            out.append(obj)
    return out


def _prepare_runtime(args: argparse.Namespace) -> dict | None:
    ags_path = run_suite._find_ags()
    ags_sha = run_suite._sha256_file(ags_path) if ags_path else None
    python3_bin = shutil.which("python3") or sys.executable
    if args.provider == "codex":
        bin_path = shutil.which("codex")
        if not bin_path:
            print("ERROR: codex CLI not found on PATH", file=sys.stderr)
            return None
        def cmd(prompt: str) -> list[str]:
            return [bin_path, "exec", "--json", "--skip-git-repo-check", "--model", args.model, prompt]
    else:
        bin_path = shutil.which("opencode")
        if not bin_path:
            print("ERROR: opencode CLI not found on PATH", file=sys.stderr)
            return None
        bin_abs = str(Path(bin_path).resolve())
        def cmd(prompt: str) -> list[str]:
            return run_suite._opencode_command(bin_abs, args.model, prompt)
    git_sha = run_suite._run_text(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, timeout=10).strip() or None
    blood_lock_sha = run_suite._sha256_file(REPO_ROOT / "blood.lock")
    return {"ags_path": ags_path, "ags_sha256": ags_sha,
            "git_sha": git_sha, "blood_lock_sha256": blood_lock_sha,
            "python3_bin": python3_bin, "bin": bin_path, "command": cmd}


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Run v3 paired AB/BA benchmark eval.")
    p.add_argument("--tasks", default=None)
    p.add_argument("--oracles", default=None)
    p.add_argument("--repos-root", default=str(REPO_ROOT / ".bench_repos_v3"))
    p.add_argument("--out-dir", default=str(HERE / "results" / "v3_eval"))
    p.add_argument("--arms", default="arm_1a,arm_2")
    p.add_argument("--arm3-on-graph", action="store_true")
    p.add_argument("--max-arm3", type=int, default=None)
    p.add_argument("--task-ids", default=None)
    p.add_argument("--strata", default=None)
    p.add_argument("--limit-tasks", type=int, default=None)
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--provider", choices=["opencode", "codex"], default="opencode")
    p.add_argument("--concurrency", type=int, default=4)
    p.add_argument("--timeout", type=int, default=120)
    p.add_argument("--max-spend-usd", type=float, default=None)
    p.add_argument("--dropin-shims", dest="dropin_shims", action="store_true",
                   default=True,
                   help="Route rg/fd through drop-in tools/shims for arm_2/arm_3 (default)")
    p.add_argument("--no-dropin-shims", dest="dropin_shims", action="store_false",
                   help="Disable drop-in shims for arm_2/arm_3")
    p.add_argument("--shared-card", action="store_true", default=False,
                   help="All arms use cards/arm_shared.md (zero card overhead)")
    p.add_argument("--env", action="append", default=[],
                   help="KEY=VAL passed to trials; repeatable")
    p.add_argument("--analyze-only", default=None,
                   help="Analyze existing trials.jsonl in DIR and exit")
    return p


def _analyze_dir(directory: Path) -> int:
    trials = _load_jsonl(directory / "trials.jsonl")
    summary = analyze_trials(trials)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print_markdown(summary)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.analyze_only:
        return _analyze_dir(Path(args.analyze_only))
    try:
        args.env_dict = parse_env_args(args.env)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    default_dir = HERE / "results" / "v3_holdout"
    tasks_path = Path(args.tasks) if args.tasks else default_dir / "v3_tasks.json"
    oracles_path = Path(args.oracles) if args.oracles else default_dir / "v3_oracles.json"
    if not tasks_path.exists():
        print(f"ERROR: tasks file not found: {tasks_path}", file=sys.stderr)
        return 2
    raw_tasks = json.loads(tasks_path.read_text(encoding="utf-8"))
    tasks = raw_tasks.get("tasks", []) if isinstance(raw_tasks, dict) else raw_tasks
    if not oracles_path.exists():
        print(f"ERROR: oracles file not found: {oracles_path}", file=sys.stderr)
        return 2
    oracles = json.loads(oracles_path.read_text(encoding="utf-8"))
    if isinstance(oracles, dict) and "oracles" in oracles and isinstance(oracles["oracles"], dict):
        oracles = oracles["oracles"]

    task_ids = set(parse_csv(args.task_ids))
    if task_ids:
        tasks = [t for t in tasks if t.get("task_id") in task_ids]
    strata = set(parse_csv(args.strata))
    if strata:
        tasks = [t for t in tasks if t.get("stratum") in strata]
    if args.limit_tasks is not None:
        tasks = tasks[:max(0, args.limit_tasks)]

    arms = parse_csv(args.arms) or ["arm_1a", "arm_2"]
    for arm in arms:
        if arm not in run_suite.ALL_ARMS:
            print(f"ERROR: unknown arm: {arm}", file=sys.stderr)
            return 2
    if not tasks:
        print("No tasks selected.", file=sys.stderr)
        return 2
    if args.arm3_on_graph and args.max_arm3 is not None and args.max_arm3 < 0:
        args.max_arm3 = 0

    runtime = _prepare_runtime(args)
    if runtime is None:
        return 2
    # Validate cards exist before launching anything.
    arms_needed = set(arms)
    if args.arm3_on_graph:
        arms_needed.add("arm_3")
    for arm in sorted(arms_needed):
        cp = _card_path_for_arm(arm, args)
        if not cp.exists():
            print(f"ERROR: missing card {cp}", file=sys.stderr)
            return 2
    if args.shared_card and not (HERE / "cards" / "arm_shared.md").exists():
        print("ERROR: missing shared card", file=sys.stderr)
        return 2

    schedule = build_schedule(tasks, arms=arms, arm3_on_graph=args.arm3_on_graph,
                              max_arm3=args.max_arm3)
    print(f"Running {len(schedule)} v3 trials across {len(tasks)} tasks "
          f"(provider={args.provider}, concurrency={args.concurrency})", flush=True)
    records = run_jobs(
        schedule,
        lambda job: _run_trial_v3(job[0], job[1], args,
                                  oracles.get(job[0]["task_id"], {}), oracles, runtime),
        concurrency=args.concurrency, max_spend_usd=args.max_spend_usd,
    )
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.max_spend_usd is None:
        assert len(records) == len(schedule), (
            f"incomplete run without spend cap: {len(records)} != {len(schedule)}")
        stopped_early = False
    else:
        stopped_early = len(records) < len(schedule)
    trials_path = out_dir / "trials.jsonl"
    calls_path = out_dir / "tool_calls.jsonl"
    total_spend = 0.0
    all_exec_logs: list[dict] = []
    with trials_path.open("w", encoding="utf-8") as fh:
        for rec in records:
            total_spend += float(rec.get("cost_usd") or 0.0)
            exec_logs = rec.pop("_exec_log", []) or []
            for line in exec_logs:
                entry = dict(line)
                entry.setdefault("task_id", rec.get("task_id"))
                entry.setdefault("arm", rec.get("arm"))
                all_exec_logs.append(entry)
            rec["stopped_early"] = stopped_early
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    with calls_path.open("w", encoding="utf-8") as cfh:
        for entry in all_exec_logs:
            cfh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"Wrote {len(records)} records to {trials_path} total_spend=${total_spend:.6f}")
    summary = analyze_trials(records)
    summary["stopped_early"] = stopped_early
    summary["plugin_overhead_tokens"] = sum(
        int(r.get("plugin_overhead_tokens") or 0) for r in records)
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print_markdown(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
