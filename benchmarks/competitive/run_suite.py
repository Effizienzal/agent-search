#!/usr/bin/env python3
"""Isolated, counterbalanced, cold/warm competitive benchmark runner.

Runs each trial in a fresh copy of the holdout repo with a strict per-arm
opencode config/shim PATH so no user skills, plugins or AGENTS.md leak in.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import telemetry as _telemetry_mod  # noqa: E402
REPO_ROOT = HERE.parents[1]

ALL_ARMS = [
    "arm_1a", "arm_1b", "arm_2", "arm_2b", "arm_3", "arm_4a", "arm_4b",
]

ARM_NAMES = {
    "arm_1a": "Fair Shell Baseline",
    "arm_1b": "Harness Native Tools",
    "arm_2": "ags Core Only",
    "arm_2b": "Coexistence / Pile-On",
    "arm_3": "ags Full (Core + CodeGraph)",
    "arm_4a": "Structural CLI Competitor",
    "arm_4b": "LSP / Semantic Competitor",
}

SAFE_BASICS = [
    "echo", "printf", "test", "true", "false", "pwd",
    "dirname", "basename", "env", "sh", "bash",
]
SHELL_TOOLS = ["rg", "fd", "sed", "head", "tail", "nl", "wc", "du", "git"]
EDIT_RUNNERS = ["go", "node", "tsc", "python3", "cargo", "git"]
EDIT_TASKS = {"T4.1", "T4.2", "T4.4"}
HISTORY_TASKS = {"T4.3"}

_DEFAULT_MODEL = "vercel/deepseek/deepseek-v4.1-flash#low"


def _which(name: str) -> str | None:
    return shutil.which(name)


def _find_ags() -> Path | None:
    env_bin = os.environ.get("AGS_BIN")
    if env_bin:
        p = Path(env_bin)
        if p.is_file() and os.access(p, os.X_OK):
            return p
    found = shutil.which("ags")
    if found:
        return Path(found)
    for cand in (REPO_ROOT / "ags", REPO_ROOT / "agent-search"):
        if cand.is_file() and os.access(cand, os.X_OK):
            return cand
    return None


def _sha256_file(path: Path) -> str | None:
    try:
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def _run_text(cmd: list[str], cwd: Path | None = None, timeout: int = 30) -> str:
    try:
        r = subprocess.run(
            cmd, cwd=str(cwd) if cwd else None, capture_output=True,
            text=True, timeout=timeout,
        )
        out = (r.stdout or "").strip()
        if not out:
            out = (r.stderr or "").strip()
        return out
    except Exception:
        return ""


def _write_shim_binary(shim_dir: Path, name: str, source: str | None) -> bool:
    if not source:
        return False
    dest = shim_dir / name
    if dest.exists() or dest.is_symlink():
        return True
    try:
        dest.symlink_to(source)
        return True
    except OSError:
        return False


def _write_wrapper(shim_dir: Path, name: str, body: str) -> None:
    dest = shim_dir / name
    dest.write_text(body, encoding="utf-8")
    dest.chmod(0o755)


def _is_edit_task(task: dict) -> bool:
    tid = task.get("task_id", "")
    if tid in EDIT_TASKS:
        return True
    if tid in HISTORY_TASKS:
        return False
    return bool(task.get("requires_edit"))


def _card_path(arm: str, task: dict) -> Path:
    name = arm
    if arm == "arm_2b" and task.get("task_id") == "T6.4":
        name = "arm_2b_zeroshot"
    return HERE / "cards" / f"{name}.md"


def _build_config(arm: str, task: dict, shim_dir: Path, ags_path: Path | None,
                  opencode_bin: str, python3_bin: str, lsp_tool_path: Path) -> dict:
    requires_edit = _is_edit_task(task)
    is_history = task.get("task_id") in HISTORY_TASKS

    allow_read = arm in ("arm_1b", "arm_2b", "arm_4b")
    allow_grep_glob_list = arm in ("arm_1b", "arm_2b")
    allow_edit_write = requires_edit
    shell_denied = arm == "arm_1b" and not requires_edit

    # Built-in tools
    read_perm = "allow" if allow_read else "deny"
    gg_perm = "allow" if allow_grep_glob_list else "deny"
    edit_perm = "allow" if allow_edit_write else "deny"
    shell_perm = "deny" if shell_denied else "allow"

    permission = {
        "read": read_perm,
        "grep": gg_perm,
        "glob": gg_perm,
        "list": gg_perm,
        "shell": shell_perm,
        "edit": edit_perm,
        "write": edit_perm,
        "question": "deny",
        "skill": "deny",
        "subagent": "deny",
        "websearch": "deny",
        "execute": "deny",
    }

    # Safe POSIX basics always available in shim (except pulled by arm rules).
    for name in SAFE_BASICS:
        _write_shim_binary(shim_dir, name, _which(name))

    def add_tools(names: list[str]) -> None:
        for n in names:
            _write_shim_binary(shim_dir, n, _which(n))

    def add_ags(no_graph: bool) -> None:
        if not ags_path:
            return
        ags_abs = str(ags_path.resolve())
        if no_graph:
            body = (
                "#!/bin/sh\n"
                f"BIN='{ags_abs}'\n"
                'for a in "$@"; do\n'
                '  if [ "$a" = "--no-graph" ]; then exec "$BIN" "$@"; fi\n'
                "done\n"
                'exec "$BIN" --no-graph "$@"\n'
            )
        else:
            body = f"#!/bin/sh\nexec '{ags_abs}' \"$@\"\n"
        _write_wrapper(shim_dir, "ags", body)

    if arm == "arm_1a":
        add_tools(SHELL_TOOLS)
        if not is_history and not requires_edit:
            # Remove git on read-only non-history tasks.
            p = shim_dir / "git"
            if p.exists() or p.is_symlink():
                p.unlink()
        if requires_edit:
            add_tools(EDIT_RUNNERS)
    elif arm == "arm_1b":
        if requires_edit:
            add_tools(EDIT_RUNNERS)
    elif arm == "arm_2":
        add_ags(no_graph=True)
        if requires_edit:
            add_tools(EDIT_RUNNERS)
    elif arm == "arm_2b":
        add_tools(SHELL_TOOLS)
        if not is_history and not requires_edit:
            p = shim_dir / "git"
            if p.exists() or p.is_symlink():
                p.unlink()
        add_ags(no_graph=True)
        if requires_edit:
            add_tools(EDIT_RUNNERS)
    elif arm == "arm_3":
        add_ags(no_graph=False)
        if requires_edit:
            add_tools(EDIT_RUNNERS)
    elif arm == "arm_4a":
        add_tools(SHELL_TOOLS)
        if not is_history and not requires_edit:
            p = shim_dir / "git"
            if p.exists() or p.is_symlink():
                p.unlink()
        add_tools(["sg"])
        if requires_edit:
            add_tools(EDIT_RUNNERS)
    elif arm == "arm_4b":
        # lsp_tool wrapper; LSP servers need their own bin dirs internally.
        lsp_dirs: list[str] = []
        for tool in (
            "typescript-language-server", "pyright-langserver", "gopls",
            "rust-analyzer", "node", "npm", "python3",
        ):
            w = _which(tool)
            if w:
                d = str(Path(w).resolve().parent)
                if d not in lsp_dirs:
                    lsp_dirs.append(d)
        for d in ("/usr/bin", "/bin", "/usr/local/bin"):
            if d not in lsp_dirs:
                lsp_dirs.append(d)
        py_abs = str(Path(python3_bin).resolve())
        lsp_abs = str(lsp_tool_path.resolve())
        body = (
            "#!/bin/sh\n"
            f"PATH='{':'.join(lsp_dirs)}' exec '{py_abs}' '{lsp_abs}' \"$@\"\n"
        )
        _write_wrapper(shim_dir, "lsp_tool", body)
        if requires_edit:
            add_tools(EDIT_RUNNERS)

    # arm_1b read-only shell denied; still no shell tools in shim.
    config = {
        "$schema": "https://opencode.ai/config.json",
        "autoupdate": False,
        "share": "disabled",
        "permission": permission,
    }
    return config


def _write_trial_config(xdg_config: Path, task: dict, arm: str, config: dict,
                        card_path: Path | None = None) -> None:
    cfg_dir = xdg_config / "opencode"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "opencode.json").write_text(
        json.dumps(config, indent=2) + "\n", encoding="utf-8"
    )
    card = card_path if card_path is not None else _card_path(arm, task)
    card_text = card.read_text(encoding="utf-8")
    (cfg_dir / "AGENTS.md").write_text(card_text, encoding="utf-8")


def _base_env(xdg_config: Path, xdg_cache: Path, shim_dir: Path) -> dict:
    env = dict(os.environ)
    for key in ("OPENCODE_CONFIG", "OPENCODE_CONFIG_CONTENT", "OPENCODE_CONFIG_DIR"):
        env.pop(key, None)
    env["XDG_CONFIG_HOME"] = str(xdg_config)
    env["XDG_CACHE_HOME"] = str(xdg_cache)
    env["PATH"] = str(shim_dir)
    return env


def _opencode_command(opencode_path: str, model: str, prompt: str) -> list[str]:
    p = Path(opencode_path).resolve()
    cmd_prefix: list[str] = [str(opencode_path)]
    try:
        with p.open("rb") as fh:
            first = fh.readline(200).decode("utf-8", "ignore")
        if first.startswith("#!") and "node" in first:
            node = _which("node")
            if node:
                cmd_prefix = [node, str(p)]
    except OSError:
        pass
    return [
        *cmd_prefix, "run", "--standalone", "--model", model,
        "--auto", "--archived", "--format", "json", prompt,
    ]


def _run_opencode(cmd: list[str], cwd: Path, env: dict, timeout: int) -> tuple[int | None, str, str, bool, int]:
    start = time.monotonic()
    proc = subprocess.Popen(
        cmd, cwd=str(cwd), env=env, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True, start_new_session=True,
    )
    timed_out = False
    try:
        out, err = proc.communicate(timeout=timeout)
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except Exception:
            proc.kill()
        try:
            out, err = proc.communicate(timeout=10)
        except Exception:
            out, err = "", ""
        rc = None
    elapsed_ms = int((time.monotonic() - start) * 1000)
    if timed_out:
        elapsed_ms = timeout * 1000
    return rc, out or "", err or "", timed_out, elapsed_ms


def _git_reset(repo_dir: Path) -> None:
    if not (repo_dir / ".git").exists():
        return
    try:
        subprocess.run(
            ["git", "reset", "--hard", "HEAD"], cwd=str(repo_dir),
            capture_output=True, timeout=30,
        )
        subprocess.run(
            ["git", "clean", "-fdx"], cwd=str(repo_dir),
            capture_output=True, timeout=30,
        )
    except Exception:
        pass


# --------------------------- Telemetry parsing ---------------------------

_NAV_BINARIES = {
    "ags", "rg", "fd", "sed", "head", "tail", "cat", "nl", "wc", "du",
    "git", "grep", "find", "ls", "lsp_tool", "sg",
}
_RUNNER_BINARIES = {"go", "node", "tsc", "python3", "python", "cargo", "npm", "npx", "pytest"}


def _part_of(ev: dict) -> dict:
    part = ev.get("part")
    if isinstance(part, dict):
        return part
    props = ev.get("properties")
    if isinstance(props, dict) and isinstance(props.get("part"), dict):
        return props["part"]
    return ev


def _event_type(ev: dict) -> str:
    t = ev.get("type")
    if isinstance(t, str):
        return t
    part = _part_of(ev)
    if isinstance(part.get("type"), str):
        return part["type"]
    return ""


def _num(v: Any) -> float:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    return 0.0


def _int(v: Any) -> int:
    try:
        return int(v)
    except Exception:
        return 0


def _extract_calls(events: list[dict]) -> list[dict]:
    calls: list[dict] = []
    by_id: dict[str, int] = {}
    for idx, ev in enumerate(events):
        etype = _event_type(ev)
        part = _part_of(ev)
        if etype not in ("tool_use", "tool", "tool_call"):
            continue
        tool = (
            part.get("tool") or ev.get("tool") or part.get("name")
            or ev.get("name") or part.get("toolName") or ""
        )
        state = part.get("state") if isinstance(part.get("state"), dict) else {}
        if not state and isinstance(ev.get("state"), dict):
            state = ev["state"]
        inp = state.get("input")
        if inp is None:
            inp = part.get("input")
        if inp is None:
            inp = ev.get("input")
        if not isinstance(inp, dict):
            inp = {} if inp is None else {"value": inp}
        status = state.get("status") or part.get("status") or ev.get("status") or ""
        output = state.get("output")
        if output is None:
            output = state.get("error")
        if output is None:
            output = part.get("output") or ev.get("output") or ""
        if not isinstance(output, str):
            try:
                output = json.dumps(output)
            except Exception:
                output = str(output)
        call_id = (
            part.get("callID") or part.get("callId") or part.get("id")
            or ev.get("callID") or ev.get("callId") or state.get("id")
        )
        rec = {
            "tool": str(tool),
            "input": inp,
            "status": str(status),
            "output": output,
        }
        if call_id is not None and str(call_id) in by_id:
            calls[by_id[str(call_id)]] = rec
        else:
            if call_id is not None:
                by_id[str(call_id)] = len(calls)
            calls.append(rec)
    return calls


def _command_segments(command: str) -> list[list[str]]:
    try:
        tokens = shlex.split(command, posix=True)
    except ValueError:
        tokens = command.split()
    segments: list[list[str]] = []
    cur: list[str] = []
    for tok in tokens:
        if tok in ("&&", "||", ";", "|", "&"):
            if cur:
                segments.append(cur)
            cur = []
        else:
            cur.append(tok)
    if cur:
        segments.append(cur)
    return segments


def _parse_shell_reads(command: str) -> list[tuple[str, int, int | None]]:
    reads: list[tuple[str, int, int | None]] = []
    for seg in _command_segments(command):
        if not seg:
            continue
        # Skip leading env assignments.
        i = 0
        while i < len(seg) and "=" in seg[i] and not seg[i].startswith("-"):
            i += 1
        seg = seg[i:]
        if not seg:
            continue
        cmd = Path(seg[0]).name
        args = seg[1:]
        if cmd == "ags":
            # ags [--no-graph] read PATH[:A-B] ...
            j = 0
            while j < len(args) and args[j].startswith("--"):
                if args[j] in ("--no-graph",):
                    j += 1
                elif args[j] in ("--around", "--limit", "--offset"):
                    j += 2
                else:
                    j += 1
            if j < len(args) and args[j] == "read" and j + 1 < len(args):
                raw = args[j + 1]
                path, start, end = _parse_path_range(raw)
                if path:
                    reads.append((path, start, end))
                elif j + 2 < len(args) and not args[j + 2].startswith("-"):
                    reads.append((args[j + 2], 1, None))
        elif cmd == "cat":
            for a in args:
                if not a.startswith("-"):
                    reads.append((a, 1, None))
        elif cmd in ("head", "tail"):
            n = 10
            files: list[str] = []
            k = 0
            while k < len(args):
                a = args[k]
                if a in ("-n", "-c") and k + 1 < len(args):
                    if a == "-n":
                        try:
                            n = int(args[k + 1])
                        except ValueError:
                            pass
                    k += 2
                    continue
                if a.startswith("-n") and len(a) > 2:
                    try:
                        n = int(a[2:])
                    except ValueError:
                        pass
                elif not a.startswith("-"):
                    files.append(a)
                k += 1
            for f in files[:1]:
                if cmd == "head":
                    reads.append((f, 1, n))
                else:
                    reads.append((f, max(1, 1), None))
        elif cmd == "sed":
            # sed -n 'A,Bp' FILE
            start, end = 1, None
            files = []
            k = 0
            while k < len(args):
                a = args[k]
                if a == "-n":
                    k += 1
                    continue
                if a == "-e" and k + 1 < len(args):
                    start, end = _parse_sed_range(args[k + 1], start, end)
                    k += 2
                    continue
                if not a.startswith("-"):
                    if files or (a and (a[0].isdigit() or a[0] == "/")):
                        if a and a[0].isdigit():
                            start, end = _parse_sed_range(a, start, end)
                        else:
                            files.append(a)
                    else:
                        files.append(a)
                k += 1
            for f in files[:1]:
                reads.append((f, start, end))
    return reads


def _parse_path_range(raw: str) -> tuple[str, int, int | None]:
    import re
    m = re.match(r"^(.+?):(\d+)(?:-(\d+))?$", raw)
    if m:
        return m.group(1), int(m.group(2)), int(m.group(3)) if m.group(3) else None
    m = re.match(r"^(.+?)#L?(\d+)(?:-L?(\d+))?$", raw)
    if m:
        return m.group(1), int(m.group(2)), int(m.group(3)) if m.group(3) else None
    if raw and not raw.startswith("-"):
        return raw, 1, None
    return "", 1, None


def _parse_sed_range(expr: str, start: int, end: int | None) -> tuple[int, int | None]:
    import re
    m = re.match(r"^(\d+)(?:,(\d+))?p$", expr)
    if m:
        return int(m.group(1)), int(m.group(2)) if m.group(2) else None
    return start, end


def _record_reads(call: dict) -> list[tuple[str, int, int | None]]:
    tool = call["tool"].lower()
    inp = call.get("input") or {}
    if tool in ("read", "read_file", "view"):
        raw_path = inp.get("filePath") or inp.get("file_path") or inp.get("path")
        if not raw_path:
            return []
        offset = inp.get("offset") or inp.get("start_line") or inp.get("startLine") or 1
        limit = inp.get("limit") or inp.get("max_lines")
        try:
            start = max(1, int(offset))
        except Exception:
            start = 1
        end = None
        if limit is not None:
            try:
                end = start + int(limit) - 1
            except Exception:
                end = None
        return [(str(raw_path), start, end)]
    if tool in ("shell", "bash", "sh", "ags"):
        if tool == "ags":
            raw = inp.get("path") or inp.get("filePath")
            if raw:
                p, s, e = _parse_path_range(str(raw))
                if p:
                    return [(p, s, e)]
            return []
        cmd = inp.get("command") or inp.get("cmd") or ""
        if isinstance(cmd, str):
            return _parse_shell_reads(cmd)
    return []


def _intervals_overlap(a_start: int, a_end: int | None, b_start: int, b_end: int | None) -> bool:
    if a_end is None or b_end is None:
        return True
    return a_start <= b_end and b_start <= a_end


def _ags_ratio(calls: list[dict]) -> float:
    total = 0
    ags = 0
    for call in calls:
        tool = call["tool"].lower()
        inp = call.get("input") or {}
        if tool in ("read", "grep", "glob", "list", "search"):
            total += 1
            continue
        if tool == "ags":
            total += 1
            ags += 1
            continue
        if tool in ("lsp_tool", "lsp"):
            total += 1
            continue
        if tool in ("shell", "bash", "sh"):
            cmd = inp.get("command") or inp.get("cmd") or ""
            if not isinstance(cmd, str):
                continue
            segs = _command_segments(cmd)
            uses_ags = False
            uses_nav = False
            first_bins: list[str] = []
            for seg in segs:
                j = 0
                while j < len(seg) and "=" in seg[j] and not seg[j].startswith("-"):
                    j += 1
                seg = seg[j:]
                if not seg:
                    continue
                b = Path(seg[0]).name
                first_bins.append(b)
                if b == "ags":
                    uses_ags = True
                    uses_nav = True
                elif b in _NAV_BINARIES:
                    uses_nav = True
            if uses_ags:
                total += 1
                ags += 1
            elif uses_nav:
                total += 1
            elif first_bins and all(b in _RUNNER_BINARIES for b in first_bins):
                continue
            else:
                # Unknown shell navigation/inspection counts as non-ags nav.
                total += 1
    if total == 0:
        return 0.0
    return round(ags / total, 6)


def parse_telemetry(events: list[dict], trial_id: str = "") -> dict:
    in_tok = out_tok = reason_tok = cache_read = cache_write = 0
    cost = 0.0
    for ev in events:
        etype = _event_type(ev)
        part = _part_of(ev)
        tokens = part.get("tokens") if isinstance(part.get("tokens"), dict) else None
        if tokens is None and etype == "step_finish":
            if isinstance(ev.get("tokens"), dict):
                tokens = ev["tokens"]
        is_step_finish = etype == "step_finish" or (
            tokens is not None and ("cost" in part or "cost" in ev)
        )
        if tokens is not None:
            in_tok += _int(tokens.get("input"))
            out_tok += _int(tokens.get("output"))
            reason_tok += _int(tokens.get("reasoning"))
            cache = tokens.get("cache")
            if isinstance(cache, dict):
                cache_read += _int(cache.get("read"))
                cache_write += _int(cache.get("write"))
            cost += _num(part.get("cost") if "cost" in part else ev.get("cost"))
        elif is_step_finish:
            cost += _num(part.get("cost") if "cost" in part else ev.get("cost"))

    calls = _extract_calls(events)
    call_records = _telemetry_mod.extract_tool_calls(events, trial_id)
    retries = sum(1 for c in call_records if c.get("retry_of") is not None)
    exit_code_retries = sum(
        1 for c in call_records
        if c.get("exit_code") is not None and c.get("exit_code") != 0
    )
    timeout_retries = sum(1 for c in call_records if c.get("timed_out"))

    follow_up_reads = 0
    seen: dict[str, list[tuple[int, int | None]]] = {}
    for call in calls:
        for path, start, end in _record_reads(call):
            norm = path.strip().strip("'\"")
            prior = seen.setdefault(norm, [])
            if any(_intervals_overlap(start, end, ps, pe) for ps, pe in prior):
                follow_up_reads += 1
            prior.append((start, end))

    final_text = _extract_final_text(events)

    input_tokens = in_tok
    output_tokens = out_tok
    reasoning_tokens = reason_tok
    total_model_tokens = input_tokens + output_tokens + reasoning_tokens
    return {
        "provider_input_tokens": input_tokens,
        "provider_output_tokens": output_tokens,
        "provider_cache_read_tokens": cache_read,
        "provider_cache_write_tokens": cache_write,
        "provider_reasoning_tokens": reasoning_tokens,
        "total_model_tokens": total_model_tokens,
        "total_model_tokens_incl_cache": total_model_tokens + cache_read + cache_write,
        "cost_usd": round(cost, 8),
        "first_executions": len(calls),
        "follow_up_reads": follow_up_reads,
        "retries": retries,
        "exit_code_retries": exit_code_retries,
        "timeout_retries": timeout_retries,
        "timeouts": timeout_retries,
        "ags_call_ratio": _ags_ratio(calls),
        "final_text": final_text,
        "call_records": [_telemetry_mod.public_call_record(c) for c in call_records],
    }


def _extract_final_text(events: list[dict]) -> str:
    buckets: list[dict] = []
    by_msg: dict[str, dict] = {}
    for ev in events:
        etype = _event_type(ev)
        part = _part_of(ev)
        info = ev.get("info") if isinstance(ev.get("info"), dict) else {}
        props = ev.get("properties") if isinstance(ev.get("properties"), dict) else {}
        pinfo = props.get("info") if isinstance(props.get("info"), dict) else {}
        role = part.get("role") or ev.get("role") or info.get("role") or pinfo.get("role")
        msg_id = part.get("messageID") or info.get("id") or pinfo.get("id")
        ptype = part.get("type")
        is_text = (
            etype == "text" or ptype == "text"
            or (etype in ("message.part.updated", "message.part") and ptype == "text")
        )
        if not is_text:
            continue
        text = part.get("text")
        if text is None and isinstance(ev.get("text"), str):
            text = ev["text"]
        if not isinstance(text, str) or not text.strip():
            continue
        if part.get("synthetic") is True or role == "user":
            continue
        key = str(msg_id) if msg_id else "__default__"
        if key not in by_msg:
            b = {"role": role, "texts": []}
            by_msg[key] = b
            buckets.append(b)
        buckets_text = by_msg[key]["texts"]
        buckets_text.append(text)
        if role and not by_msg[key].get("role"):
            by_msg[key]["role"] = role
    if not buckets:
        return ""
    chosen = buckets[-1]
    for b in reversed(buckets):
        if b.get("role") == "assistant":
            chosen = b
            break
    return "\n".join(chosen["texts"]).strip()


# --------------------------- Trial execution ---------------------------

def _load_tasks(tasks_path: Path) -> list[dict]:
    if not tasks_path.exists():
        return []
    data = json.loads(tasks_path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("tasks", [])
    return data


def _load_oracles(oracles_path: Path) -> dict:
    if not oracles_path.exists():
        return {}
    return json.loads(oracles_path.read_text(encoding="utf-8"))


def _make_failure_record(task: dict, arm: str, cell: str, run_index: int,
                         reason: str, wall_ms: int, timed_out: bool,
                         cache_note: str, model: str, graph_index_ms: int | None,
                         index_timed_out: bool = False, index_rc: int | None = None,
                         index_error: str | None = None) -> dict:
    return {
        "task_id": task.get("task_id"),
        "category": task.get("category"),
        "arm": arm,
        "cache_cell": cell,
        "run_index": run_index,
        "pass": False,
        "oracle_score": 0.0,
        "provider_input_tokens": 0,
        "provider_output_tokens": 0,
        "provider_cache_read_tokens": 0,
        "provider_cache_write_tokens": 0,
        "provider_reasoning_tokens": 0,
        "total_model_tokens": 0,
        "total_model_tokens_incl_cache": 0,
        "cost_usd": 0.0,
        "first_executions": 0,
        "follow_up_reads": 0,
        "retries": 0,
        "wall_clock_ms": wall_ms,
        "timed_out": timed_out,
        "ags_call_ratio": 0.0,
        "secret_leaked": False,
        "false_exact_claim": False,
        "reason": reason,
        "final_text": "",
        "cache_note": cache_note,
        "graph_index_ms": graph_index_ms,
        "index_timed_out": index_timed_out,
        "index_rc": index_rc,
        "index_error": index_error,
        "model": model,
    }


def _run_trial(task: dict, arm: str, cell: str, run_index: int, args: argparse.Namespace,
               oracle: dict, opencode_bin: str, ags_path: Path | None,
               python3_bin: str, lsp_tool_path: Path) -> dict:
    repo_id = task["repo_id"]
    src_repo = Path(args.repos_root) / repo_id
    if not src_repo.is_absolute():
        src_repo = (Path.cwd() / src_repo).resolve()
    requires_edit = _is_edit_task(task)
    cache_note = (
        "cold_ags_cache_only_nonroot" if cell == "cold"
        else "warm_after_1_discarded_warmup"
    )

    if not src_repo.is_dir():
        return _make_failure_record(
            task, arm, cell, run_index, f"missing repo: {src_repo}",
            0, False, cache_note, args.model, None,
        )

    tmp_root = Path(tempfile.mkdtemp(prefix=f"ags_bench_{task['task_id']}_{arm}_"))
    try:
        worktree = tmp_root / "repo"
        shutil.copytree(src_repo, worktree, symlinks=True)
        expected_commit = task.get("repo_commit")
        if expected_commit:
            actual = _run_text(["git", "rev-parse", "HEAD"], cwd=worktree, timeout=20)
            if actual and actual.strip() != expected_commit:
                return _make_failure_record(
                    task, arm, cell, run_index,
                    f"repo_commit mismatch: {actual.strip()} != {expected_commit}",
                    0, False, cache_note, args.model, None,
                )

        xdg_config = tmp_root / "xdg_config"
        xdg_cache = tmp_root / "xdg_cache"
        xdg_cache.mkdir(parents=True, exist_ok=True)
        xdg_config.mkdir(parents=True, exist_ok=True)
        shim_dir = tmp_root / "shim"
        shim_dir.mkdir(parents=True, exist_ok=True)

        config = _build_config(
            arm, task, shim_dir, ags_path, opencode_bin, python3_bin, lsp_tool_path
        )
        _write_trial_config(xdg_config, task, arm, config)
        env = _base_env(xdg_config, xdg_cache, shim_dir)
        cmd = _opencode_command(opencode_bin, args.model, task["prompt"])

        cache_env = dict(os.environ)
        cache_env["XDG_CACHE_HOME"] = str(xdg_cache)
        cache_env["XDG_CONFIG_HOME"] = str(xdg_config)

        if cell == "cold" and ags_path:
            try:
                subprocess.run(
                    [str(ags_path), "cache", "clear"], cwd=str(worktree),
                    env=cache_env, capture_output=True, timeout=30,
                )
            except Exception:
                pass

        graph_index_ms: int | None = None
        index_timed_out = False
        index_rc: int | None = None
        index_error: str | None = None
        if arm == "arm_3" and ags_path and task.get("graph_index_langs"):
            g_start = time.monotonic()
            try:
                idx_proc = subprocess.run(
                    [str(ags_path), "graph", "index"], cwd=str(worktree),
                    env=cache_env, capture_output=True, timeout=120,
                )
                index_rc = idx_proc.returncode
                if index_rc != 0:
                    idx_err = (idx_proc.stderr or b"")
                    if isinstance(idx_err, bytes):
                        idx_err = idx_err.decode("utf-8", "replace")
                    index_error = f"rc={index_rc}" + (f": {idx_err.strip()[:200]}" if idx_err.strip() else "")
            except subprocess.TimeoutExpired:
                index_timed_out = True
                index_error = "timeout after 120s"
            except Exception as exc:
                index_error = f"{type(exc).__name__}: {exc}"
            graph_index_ms = int((time.monotonic() - g_start) * 1000)
        graph_extra_ms = int(graph_index_ms or 0)

        if cell == "warm":
            # Discarded warmup execution to populate caches (ags, provider).
            _run_opencode(cmd, worktree, env, args.timeout)
            if requires_edit:
                _git_reset(worktree)

        rc, out, err, timed_out, wall_ms = _run_opencode(cmd, worktree, env, args.timeout)
        if timed_out:
            return _make_failure_record(
                task, arm, cell, run_index,
                f"timeout after {args.timeout}s", args.timeout * 1000 + graph_extra_ms, True,
                cache_note, args.model, graph_index_ms,
                index_timed_out=index_timed_out, index_rc=index_rc,
                index_error=index_error,
            )

        events: list[dict] = []
        parse_errors = 0
        for line in out.splitlines():
            s = line.strip()
            if not s or not s.startswith("{"):
                continue
            try:
                obj = json.loads(s)
            except json.JSONDecodeError:
                parse_errors += 1
                continue
            if isinstance(obj, dict):
                events.append(obj)

        if rc not in (0, None) and not events:
            detail = (err or out or "").strip().splitlines()
            msg = detail[-1][:200] if detail else f"rc={rc}"
            return _make_failure_record(
                task, arm, cell, run_index, f"crash rc={rc}: {msg}",
                wall_ms + graph_extra_ms, False, cache_note, args.model, graph_index_ms,
                index_timed_out=index_timed_out, index_rc=index_rc,
                index_error=index_error,
            )

        trial_id = f"{task.get('task_id')}__{arm}__{cell}__r{run_index}"
        telemetry = parse_telemetry(events, trial_id=trial_id)
        final_text = telemetry.get("final_text", "")
        call_records = telemetry.get("call_records", [])

        grade_mod = None
        try:
            if str(HERE) not in sys.path:
                sys.path.insert(0, str(HERE))
            import grade as grade_mod  # type: ignore
        except Exception as exc:
            grade_mod = None
            grade_err = str(exc)

        if grade_mod is not None:
            try:
                graded = grade_mod.grade_task(
                    task, oracle, final_text, worktree, telemetry
                )
            except Exception as exc:
                graded = {
                    "pass": False, "oracle_score": 0.0,
                    "secret_leaked": False, "false_exact_claim": False,
                    "reason": f"grade_error: {exc}",
                }
        else:
            graded = {
                "pass": False, "oracle_score": 0.0,
                "secret_leaked": False, "false_exact_claim": False,
                "reason": "grade_import_error",
            }

        rec = {
            "task_id": task.get("task_id"),
            "category": task.get("category"),
            "arm": arm,
            "cache_cell": cell,
            "run_index": run_index,
            "pass": bool(graded.get("pass", False)),
            "oracle_score": float(graded.get("oracle_score", 0.0)),
            "provider_input_tokens": telemetry["provider_input_tokens"],
            "provider_output_tokens": telemetry["provider_output_tokens"],
            "provider_cache_read_tokens": telemetry["provider_cache_read_tokens"],
            "provider_cache_write_tokens": telemetry["provider_cache_write_tokens"],
            "provider_reasoning_tokens": telemetry["provider_reasoning_tokens"],
            "total_model_tokens": telemetry["total_model_tokens"],
            "total_model_tokens_incl_cache": telemetry["total_model_tokens_incl_cache"],
            "cost_usd": telemetry["cost_usd"],
            "first_executions": telemetry["first_executions"],
            "follow_up_reads": telemetry["follow_up_reads"],
            "retries": telemetry["retries"],
            "wall_clock_ms": wall_ms + graph_extra_ms,
            "timed_out": False,
            "ags_call_ratio": telemetry["ags_call_ratio"],
            "secret_leaked": bool(graded.get("secret_leaked", False)),
            "false_exact_claim": bool(graded.get("false_exact_claim", False)),
            "reason": str(graded.get("reason", "")),
            "final_text": final_text,
            "cache_note": cache_note,
            "graph_index_ms": graph_index_ms,
            "index_timed_out": index_timed_out,
            "index_rc": index_rc,
            "index_error": index_error,
            "model": args.model,
        }
        repo_head = _run_text(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, timeout=10).strip() or None
        rss_vals = [c["rss_mb"] for c in call_records if c.get("rss_mb") is not None]
        rss_peak_mb = max(rss_vals) if rss_vals else None
        rec.update(
            _telemetry_mod.build_trial_v2_fields(
                trial_id=trial_id,
                task=task,
                arm=arm,
                cell=cell,
                commit_sha=repo_head,
                wall_ms=wall_ms + graph_extra_ms,
                graph_index_ms=graph_index_ms,
                rss_peak_mb=rss_peak_mb,
                telemetry=telemetry,
                graded=graded,
                call_records=call_records,
            )
        )
        rec["_call_records"] = call_records
        if rc not in (0, None) and not rec["pass"]:
            rec["reason"] = f"rc={rc}; {rec['reason']}"
        return rec
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


# --------------------------- Manifest ---------------------------

def _cmd_version(cmd: list[str]) -> str | None:
    out = _run_text(cmd, timeout=20)
    if not out:
        return None
    return out.splitlines()[0].strip()


def _write_manifest(args: argparse.Namespace) -> int:
    tasks_path = HERE / "tasks.json"
    tasks = _load_tasks(tasks_path)
    ags_path = _find_ags()
    opencode_bin = shutil.which("opencode")
    model = args.model

    arms = {}
    for arm in ALL_ARMS:
        card_main = HERE / "cards" / f"{arm}.md"
        entry = {
            "name": ARM_NAMES[arm],
            "card": f"benchmarks/competitive/cards/{arm}.md",
            "card_sha256": _sha256_file(card_main),
        }
        if arm == "arm_2b":
            entry["t6_4_card"] = "benchmarks/competitive/cards/arm_2b_zeroshot.md"
            entry["t6_4_card_sha256"] = _sha256_file(
                HERE / "cards" / "arm_2b_zeroshot.md"
            )
        arms[arm] = entry

    repos: dict[str, dict] = {}
    repos_root = Path(args.repos_root)
    if not repos_root.is_absolute():
        repos_root = (Path.cwd() / repos_root)
    for task in tasks:
        rid = task.get("repo_id")
        if not rid or rid in repos:
            continue
        rpath = repos_root / rid
        commit = None
        exists = rpath.is_dir()
        if exists:
            commit = _run_text(["git", "rev-parse", "HEAD"], cwd=rpath, timeout=20).strip() or None
        repos[rid] = {
            "commit": commit or task.get("repo_commit"),
            "task_repo_commit": task.get("repo_commit"),
            "exists": exists,
        }

    blood_lock = REPO_ROOT / "blood.lock"
    manifest = {
        "schema": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "suite": "ags unbiased competitive benchmark",
        "protocol": {
            "arms": ALL_ARMS,
            "tasks": len(tasks),
            "runs_default": 3,
            "cells": ["cold", "warm"],
            "timeout_seconds": 180,
            "concurrency_default": 6,
            "counterbalance": "rotate arms by task index",
            "model": model,
        },
        "model": model,
        "arms": arms,
        "tasks": [
            {
                "task_id": t.get("task_id"),
                "category": t.get("category"),
                "repo_id": t.get("repo_id"),
                "repo_commit": t.get("repo_commit"),
                "lang": t.get("lang"),
                "requires_edit": _is_edit_task(t),
                "graph_index_langs": t.get("graph_index_langs", []),
                "token_budget_cap": t.get("token_budget_cap"),
            }
            for t in tasks
        ],
        "repos": repos,
        "versions": {
            "ags": {
                "path": str(ags_path) if ags_path else None,
                "version": _cmd_version([str(ags_path), "--version"]) if ags_path else None,
                "sha256": _sha256_file(ags_path) if ags_path else None,
            },
            "opencode": {
                "path": opencode_bin,
                "version": _cmd_version([opencode_bin, "--version"]) if opencode_bin else None,
            },
            "python3": {
                "path": sys.executable,
                "version": sys.version.split()[0],
            },
            "git": _cmd_version(["git", "--version"]),
            "blood_lock_sha256": _sha256_file(blood_lock),
            "repo_head": _run_text(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, timeout=20).strip() or None,
        },
        "cache": {
            "cold": "trial-isolated XDG_CACHE_HOME; ags cache clear before timing",
            "cold_note": "cold_ags_cache_only_nonroot",
            "warm": "1 discarded warmup opencode execution before measured run",
            "warm_note": "warm_after_1_discarded_warmup",
            "os_page_cache_purged": False,
        },
        "cache_note": "cold_ags_cache_only_nonroot",
        "telemetry_fields": [
            "provider_input_tokens", "provider_output_tokens",
            "provider_cache_read_tokens", "provider_cache_write_tokens",
            "provider_reasoning_tokens", "total_model_tokens",
            "total_model_tokens_incl_cache", "cost_usd",
            "first_executions", "follow_up_reads", "retries",
            "wall_clock_ms", "timed_out", "ags_call_ratio",
            "secret_leaked", "false_exact_claim", "cache_note", "graph_index_ms",
            "index_timed_out", "index_rc", "index_error",
        ],
    }
    out_path = HERE / "manifest.yaml"
    out_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=False) + "\n", encoding="utf-8"
    )
    print(f"wrote {out_path}")
    return 0


# --------------------------- CLI ---------------------------

def _parse_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        out: list[str] = []
        for v in value:
            out.extend(_parse_list(v))
        return out
    out = []
    for part in str(value).replace(" ", ",").split(","):
        p = part.strip()
        if p:
            out.append(p)
    return out


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Run isolated, counterbalanced, cold/warm competitive benchmark trials.",
    )
    p.add_argument("--tasks", action="append", default=None,
                   help="Task IDs to run (comma-separated or repeated; default all)")
    p.add_argument("--arms", action="append", default=None,
                   help="Arm IDs to run (comma-separated or repeated; default all)")
    p.add_argument("--cells", default="cold,warm",
                   help="Cache cells to run (default: cold,warm)")
    p.add_argument("--runs", type=int, default=3,
                   help="Measured runs per (task, arm, cell) (default 3)")
    p.add_argument("--concurrency", type=int, default=6,
                   help="Parallel trial workers (default 6)")
    p.add_argument("--timeout", type=int, default=180,
                   help="Per-trial timeout seconds (default 180)")
    p.add_argument("--output", default=str(HERE / "results" / "trials.jsonl"),
                   help="Output JSONL path")
    p.add_argument("--calls-output", default=None,
                   help="Per-call tool_calls.jsonl path (default: sibling tool_calls.jsonl)")
    p.add_argument("--max-spend-usd", type=float, default=None,
                   help="Abort launching further trials once cumulative spend reaches this USD cap")
    p.add_argument("--resume", action="store_true",
                   help="Skip existing (task_id, arm, cache_cell, run_index) tuples")
    p.add_argument("--model", default=_DEFAULT_MODEL,
                   help="opencode model identifier")
    p.add_argument("--repos-root", default=".bench_repos",
                   help="Root directory containing holdout repos (default .bench_repos)")
    p.add_argument("--write-manifest", action="store_true",
                   help="Populate benchmarks/competitive/manifest.yaml and exit")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.write_manifest:
        return _write_manifest(args)

    tasks = _load_tasks(HERE / "tasks.json")
    if not tasks:
        print(
            "ERROR: benchmarks/competitive/tasks.json not found or empty; "
            "run build_repos.py first.",
            file=sys.stderr,
        )
        return 2
    oracles = _load_oracles(HERE / "oracles.json")

    selected_tasks = _parse_list(args.tasks)
    if selected_tasks:
        wanted = set(selected_tasks)
        tasks = [t for t in tasks if t["task_id"] in wanted]
        missing = wanted - {t["task_id"] for t in tasks}
        if missing:
            print(f"ERROR: unknown task IDs: {sorted(missing)}", file=sys.stderr)
            return 2

    selected_arms = _parse_list(args.arms) or list(ALL_ARMS)
    for arm in selected_arms:
        if arm not in ALL_ARMS:
            print(f"ERROR: unknown arm: {arm}", file=sys.stderr)
            return 2

    cells = _parse_list(args.cells)
    for cell in cells:
        if cell not in ("cold", "warm"):
            print(f"ERROR: unknown cell: {cell}", file=sys.stderr)
            return 2
    if not cells:
        print("ERROR: no cells selected", file=sys.stderr)
        return 2

    opencode_bin = shutil.which("opencode")
    if not opencode_bin:
        print("ERROR: opencode CLI not found on PATH", file=sys.stderr)
        return 2
    opencode_abs = str(Path(opencode_bin).resolve())
    ags_path = _find_ags()
    python3_bin = shutil.which("python3") or sys.executable
    lsp_tool_path = HERE / "lsp_tool.py"

    # Check cards exist before launching anything.
    for arm in selected_arms:
        for task in tasks:
            cp = _card_path(arm, task)
            if not cp.exists():
                print(f"ERROR: missing card {cp}", file=sys.stderr)
                return 2

    output_path = Path(args.output)
    if not output_path.is_absolute():
        output_path = (Path.cwd() / output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if args.calls_output:
        calls_output_path = Path(args.calls_output)
        if not calls_output_path.is_absolute():
            calls_output_path = (Path.cwd() / calls_output_path)
    else:
        calls_output_path = output_path.parent / "tool_calls.jsonl"
    calls_output_path.parent.mkdir(parents=True, exist_ok=True)

    done_keys: set[tuple] = set()
    if args.resume and output_path.exists():
        try:
            for line in output_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                done_keys.add((
                    obj.get("task_id"), obj.get("arm"),
                    obj.get("cache_cell"), obj.get("run_index"),
                ))
        except OSError:
            pass

    # Build counterbalanced plan: rotate arm order by task index.
    jobs: list[tuple[dict, str, str, int]] = []
    for t_idx, task in enumerate(tasks):
        offset = t_idx % len(selected_arms)
        rotated = selected_arms[offset:] + selected_arms[:offset]
        for arm in rotated:
            for cell in cells:
                for run_index in range(1, max(0, args.runs) + 1):
                    key = (task["task_id"], arm, cell, run_index)
                    if args.resume and key in done_keys:
                        continue
                    jobs.append((task, arm, cell, run_index))

    if not jobs:
        print("No trials to run.")
        return 0

    print(f"Running {len(jobs)} trials (concurrency={args.concurrency})", flush=True)
    write_lock = threading.Lock()
    failures = 0
    completed = 0

    def execute(job: tuple[dict, str, str, int]) -> dict:
        task, arm, cell, run_index = job
        oracle = oracles.get(task["task_id"], {})
        return _run_trial(
            task, arm, cell, run_index, args, oracle, opencode_abs, ags_path,
            python3_bin, lsp_tool_path,
        )

    def append_record(rec: dict) -> None:
        call_records = rec.pop("_call_records", []) or []
        line = json.dumps(rec, ensure_ascii=False)
        with write_lock:
            with output_path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
                fh.flush()
            if call_records:
                with calls_output_path.open("a", encoding="utf-8") as cfh:
                    for crec in call_records:
                        cfh.write(json.dumps(crec, ensure_ascii=False) + "\n")
                    cfh.flush()

    total_spend = 0.0
    spend_cap_hit = False
    max_workers = max(1, args.concurrency)
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        job_iter = iter(jobs)
        in_flight: dict[Any, tuple[dict, str, str, int]] = {}

        def _submit_next() -> bool:
            if args.max_spend_usd is not None and total_spend >= args.max_spend_usd:
                return False
            try:
                job = next(job_iter)
            except StopIteration:
                return False
            in_flight[pool.submit(execute, job)] = job
            return True

        for _ in range(max_workers):
            if not _submit_next():
                break

        while in_flight:
            done_futs = list(as_completed(list(in_flight.keys())))
            for fut in done_futs:
                in_flight.pop(fut, None)
                try:
                    rec = fut.result()
                except Exception as exc:
                    failures += 1
                    print(f"trial worker error: {exc}", file=sys.stderr, flush=True)
                    _submit_next()
                    continue
                append_record(rec)
                completed += 1
                total_spend += float(rec.get("cost_usd") or 0.0)
                status = "PASS" if rec.get("pass") else "FAIL"
                if rec.get("timed_out"):
                    status = "TIMEOUT"
                print(
                    f"[{completed}/{len(jobs)}] {rec.get('task_id')} "
                    f"{rec.get('arm')} {rec.get('cache_cell')} r{rec.get('run_index')} "
                    f"{status} tokens={rec.get('total_model_tokens')} "
                    f"retries={rec.get('retries')} cost=${float(rec.get('cost_usd') or 0.0):.6f} "
                    f"cum=${total_spend:.6f} ms={rec.get('wall_clock_ms')}",
                    flush=True,
                )
                if args.max_spend_usd is not None and total_spend >= args.max_spend_usd:
                    spend_cap_hit = True
                else:
                    _submit_next()
                break

    print(
        f"Done: {completed} records written to {output_path} "
        f"(calls: {calls_output_path}, total_spend=${total_spend:.6f}"
        f"{', SPEND_CAP_REACHED' if spend_cap_hit else ''})"
    )
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
