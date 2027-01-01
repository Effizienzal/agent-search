#!/usr/bin/env python3
"""Dual-JSONL telemetry extraction and symmetric retry detector (§4.2).

Pure stdlib. Produces:
- Per-trial telemetry dicts conforming to Ags_V2_Reborn_Blueprint.md §4.2
  (while preserving legacy keys for analyze.py).
- Per-call tool_calls.jsonl records with uniform, arm-agnostic retry detection
  (non-zero exit codes, truncation markers, malformed/empty output, and
  repeated near-identical calls linked via `retry_of`).
"""
from __future__ import annotations

import json
import re
import shlex
from pathlib import Path
from typing import Any

# Generic, arm-agnostic error and truncation markers.
_EXIT_CODE_RE = re.compile(
    r"(?:exit(?:ed)?\s*(?:with\s*)?(?:code|status)\s*[:=]?\s*(-?\d+)|returned\s+(-?\d+))",
    re.IGNORECASE,
)

_TRUNCATION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("tr:true", re.compile(r"\btr:true\b")),
    ("json_truncated_true", re.compile(r'"truncated"\s*:\s*true\b', re.IGNORECASE)),
    ("hint_truncated", re.compile(r"hint:\s*truncated\b", re.IGNORECASE)),
    ("truncated_marker", re.compile(r"(?:\[output truncated\]|output\s+(?:was\s+)?truncated|\.\.\.\s*\(truncated)", re.IGNORECASE)),
    ("omitted_marker", re.compile(r"\b(?:bytes|lines|chars|matches|results)\s+omitted\b", re.IGNORECASE)),
    ("too_large", re.compile(r"(?:output too large|exceeded\s+(?:max|budget|limit))", re.IGNORECASE)),
)

_TAXONOMY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("INVALID_ARGS", re.compile(
        r"(?:\bINVALID_ARGS\b|unrecognized option|unknown (?:flag|option|argument)|"
        r"unexpected argument|invalid option|illegal option|missing required argument|"
        r"usage:\s)",
        re.IGNORECASE,
    )),
    ("PATTERN_COMPLEXITY", re.compile(
        r"(?:\bPATTERN_COMPLEXITY\b|regex parse error|invalid regex|unclosed group|"
        r"unmatched\s+[\(\[\{]|bad escape)",
        re.IGNORECASE,
    )),
    ("PATH_NOT_FOUND", re.compile(
        r"(?:\bPATH_NOT_FOUND\b|No such file or directory|cannot access\b|"
        r"file not found|does not exist)",
        re.IGNORECASE,
    )),
    ("PARSE_TIMEOUT", re.compile(
        r"(?:\bPARSE_TIMEOUT\b|timed out|timeout expired)",
        re.IGNORECASE,
    )),
    ("COMMAND_NOT_FOUND", re.compile(
        r"(?:command not found|not found in PATH|permission denied)",
        re.IGNORECASE,
    )),
    ("EMPTY_RESULT", re.compile(
        r"(?:#done\b[^\n]*\bt:0\b|\b0 matches\b|\bno matches found\b)",
        re.IGNORECASE,
    )),
    ("TOOL_ERROR", re.compile(
        r"(?:^error\[|^error:|fatal:|Traceback \(most recent call last\)|SyntaxError:|"
        r"^(?:rg|fd|sed|grep|head|tail|sg|ags|git|lsp_tool):\s)",
        re.IGNORECASE | re.MULTILINE,
    )),
)

_NAV_BINARIES = {
    "ags", "rg", "fd", "sed", "head", "tail", "cat", "nl", "wc", "du",
    "git", "grep", "find", "ls", "lsp_tool", "sg",
}
_RUNNER_BINARIES = {
    "go", "node", "tsc", "python3", "python", "cargo", "npm", "npx", "pytest",
}
_READ_SEARCH_TOOLS = {
    "read", "read_file", "view", "grep", "glob", "list", "search",
    "ags", "rg", "fd", "sed", "head", "tail", "cat", "sg", "lsp_tool",
}


def _part_of(ev: dict[str, Any]) -> dict[str, Any]:
    part = ev.get("part")
    if isinstance(part, dict):
        return part
    props = ev.get("properties")
    if isinstance(props, dict) and isinstance(props.get("part"), dict):
        return props["part"]
    return ev


def _event_type(ev: dict[str, Any]) -> str:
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


def _opt_int(v: Any) -> int | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        return int(v)
    except Exception:
        return None


def _opt_float(v: Any) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        return float(v)
    except Exception:
        return None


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


def _extract_tool_and_args(raw_tool: str, inp: dict[str, Any]) -> tuple[str, list[str]]:
    """Return (normalized_tool_name, args_flags_list) across shell and native tools."""
    t = raw_tool.lower().strip()
    if t in ("shell", "bash", "sh"):
        cmd = inp.get("command") or inp.get("cmd") or ""
        if isinstance(cmd, str) and cmd.strip():
            segs = _command_segments(cmd)
            if segs:
                seg = segs[0]
                i = 0
                while i < len(seg) and "=" in seg[i] and not seg[i].startswith("-"):
                    i += 1
                seg = seg[i:]
                if seg:
                    bin_name = Path(seg[0]).name
                    return bin_name, list(seg[1:])
        return t, []
    args: list[str] = []
    for k in sorted(inp.keys()):
        v = inp[k]
        if v is None:
            continue
        if isinstance(v, bool):
            if v:
                args.append(f"--{k}")
        elif isinstance(v, (int, float, str)):
            s = str(v)
            if len(s) > 120:
                s = s[:117] + "..."
            args.append(f"{k}={s}")
        else:
            args.append(f"{k}=...")
    return t or "unknown", args


def _detect_exit_code(state: dict[str, Any], part: dict[str, Any], ev: dict[str, Any],
                      status: str, output: str, stderr: str) -> int | None:
    meta = state.get("metadata") if isinstance(state.get("metadata"), dict) else {}
    for container in (meta, state, part, ev):
        for key in ("exitCode", "exit_code", "exitStatus", "exit_status", "code", "returncode"):
            val = _opt_int(container.get(key))
            if val is not None:
                return val
    combined = f"{stderr}\n{output}" if stderr else output
    m = _EXIT_CODE_RE.search(combined)
    if m:
        val = _opt_int(m.group(1) or m.group(2))
        if val is not None:
            return val
    if status.lower() == "error":
        return 1
    if status.lower() in ("completed", "ok", "success"):
        return 0
    return None


def _detect_truncation(output: str, stderr: str, state: dict[str, Any]) -> tuple[bool, str | None]:
    meta = state.get("metadata") if isinstance(state.get("metadata"), dict) else {}
    if meta.get("truncated") is True or state.get("truncated") is True:
        return True, str(meta.get("trunc_trigger") or "metadata_truncated")
    combined = f"{output}\n{stderr}" if stderr else output
    for name, pat in _TRUNCATION_PATTERNS:
        if pat.search(combined):
            return True, name
    return False, None


def _classify_error(tool: str, args_flags: list[str], status: str, exit_code: int | None,
                    output: str, stderr: str, truncated: bool) -> str | None:
    combined = f"{stderr}\n{output}" if stderr else output
    is_help_call = any(a in ("--help", "-h", "help") for a in args_flags)
    for tax, pat in _TAXONOMY_PATTERNS:
        if pat.search(combined):
            if tax == "INVALID_ARGS" and is_help_call and (exit_code is None or exit_code == 0):
                continue
            if tax == "EMPTY_RESULT" and exit_code == 0:
                return "EMPTY_RESULT"
            return tax
    if status.lower() == "error":
        return "TOOL_ERROR"
    if exit_code is not None and exit_code != 0:
        return "NONZERO_EXIT"
    if tool in _READ_SEARCH_TOOLS and not output.strip() and not stderr.strip():
        return "EMPTY_RESULT"
    if truncated:
        return "TRUNCATED"
    return None


def _tokenize_call_signature(tool: str, args_flags: list[str], inp: dict[str, Any]) -> set[str]:
    """Build normalized token set for arm-agnostic near-duplicate call detection."""
    toks: set[str] = set()
    if tool:
        toks.add(f"tool:{tool.lower()}")
    raw_parts: list[str] = list(args_flags)
    cmd = inp.get("command") or inp.get("cmd")
    if isinstance(cmd, str) and cmd.strip():
        raw_parts.append(cmd)
    for part in raw_parts:
        for piece in re.findall(r"[A-Za-z0-9_./:-]+", str(part).lower()):
            if len(piece) >= 2:
                toks.add(piece)
    return toks


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def _extract_latency_ms(state: dict[str, Any], part: dict[str, Any], ev: dict[str, Any]) -> int | None:
    for container in (state, part, ev):
        t = container.get("time")
        if isinstance(t, dict):
            start = _opt_float(t.get("start"))
            end = _opt_float(t.get("end"))
            if start is not None and end is not None and end >= start:
                return int(round(end - start))
        lat = _opt_int(container.get("latency_ms") or container.get("duration_ms"))
        if lat is not None:
            return lat
    return None


def _extract_rss_mb(state: dict[str, Any], part: dict[str, Any], ev: dict[str, Any]) -> float | None:
    meta = state.get("metadata") if isinstance(state.get("metadata"), dict) else {}
    for container in (meta, state, part, ev):
        val = _opt_float(container.get("rss_mb") or container.get("rss_peak_mb"))
        if val is not None:
            return round(val, 3)
    return None


def extract_tool_calls(events: list[dict[str, Any]], trial_id: str) -> list[dict[str, Any]]:
    """Extract normalized tool_calls.jsonl records with symmetric retry detection."""
    raw_calls: list[dict[str, Any]] = []
    by_id: dict[str, int] = {}
    pending_call_indices: list[int] = []

    for ev in events:
        etype = _event_type(ev)
        part = _part_of(ev)

        # Associate step_finish token deltas with tool calls executed in that step.
        tokens = part.get("tokens") if isinstance(part.get("tokens"), dict) else None
        if tokens is None and etype == "step_finish" and isinstance(ev.get("tokens"), dict):
            tokens = ev["tokens"]
        if tokens is not None and pending_call_indices:
            in_t = _int(tokens.get("input"))
            out_t = _int(tokens.get("output"))
            reas_t = _int(tokens.get("reasoning"))
            step_tot = in_t + out_t + reas_t
            n = len(pending_call_indices)
            for idx_pos, cidx in enumerate(pending_call_indices):
                share_in = in_t // n + (1 if idx_pos < in_t % n else 0)
                share_out = out_t // n + (1 if idx_pos < out_t % n else 0)
                share_tot = step_tot // n + (1 if idx_pos < step_tot % n else 0)
                raw_calls[cidx]["step_input_tokens"] += share_in
                raw_calls[cidx]["step_output_tokens"] += share_out
                raw_calls[cidx]["step_total_tokens"] += share_tot
            pending_call_indices.clear()

        if etype not in ("tool_use", "tool", "tool_call"):
            continue

        raw_tool = str(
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

        status = str(state.get("status") or part.get("status") or ev.get("status") or "")
        output = state.get("output")
        stderr = state.get("error") or ""
        if output is None:
            output = state.get("error")
        if output is None:
            output = part.get("output") or ev.get("output") or ""
        if not isinstance(output, str):
            try:
                output = json.dumps(output)
            except Exception:
                output = str(output)
        if not isinstance(stderr, str):
            stderr = str(stderr)

        meta = state.get("metadata") if isinstance(state.get("metadata"), dict) else {}
        if not stderr and isinstance(meta.get("stderr"), str):
            stderr = meta["stderr"]

        call_id = (
            part.get("callID") or part.get("callId") or part.get("id")
            or ev.get("callID") or ev.get("callId") or state.get("id")
        )

        norm_tool, args_flags = _extract_tool_and_args(raw_tool, inp)
        exit_code = _detect_exit_code(state, part, ev, status, output, stderr)
        truncated, trunc_trigger = _detect_truncation(output, stderr, state)
        error_tax = _classify_error(norm_tool, args_flags, status, exit_code, output, stderr, truncated)
        combined_out = f"{stderr}\n{output}" if stderr else output
        timed_out = bool(
            status.lower() in ("timeout", "timed_out")
            or error_tax in ("TIMEOUT", "PARSE_TIMEOUT")
            or re.search(r"\b(?:timed out|timeout expired|timeout after)\b", combined_out, re.IGNORECASE)
        )
        latency_ms = _extract_latency_ms(state, part, ev)
        rss_mb = _extract_rss_mb(state, part, ev)

        rec = {
            "trial_id": trial_id,
            "call_idx": 0,
            "tool": norm_tool,
            "raw_tool": raw_tool,
            "args_flags": args_flags,
            "exit_code": exit_code,
            "timed_out": timed_out,
            "latency_ms": latency_ms,
            "stdout_bytes": len(output.encode("utf-8", errors="replace")),
            "stderr_bytes": len(stderr.encode("utf-8", errors="replace")),
            "truncated": truncated,
            "trunc_trigger": trunc_trigger,
            "error_taxonomy": error_tax,
            "retry_of": None,
            "rss_mb": rss_mb,
            "step_input_tokens": 0,
            "step_output_tokens": 0,
            "step_total_tokens": 0,
            # Internal fields used for retry detection & legacy metrics, stripped before JSONL write.
            "_status": status,
            "_output": output,
            "_input": inp,
        }

        if call_id is not None and str(call_id) in by_id:
            existing_idx = by_id[str(call_id)]
            rec["step_input_tokens"] = raw_calls[existing_idx]["step_input_tokens"]
            rec["step_output_tokens"] = raw_calls[existing_idx]["step_output_tokens"]
            rec["step_total_tokens"] = raw_calls[existing_idx]["step_total_tokens"]
            raw_calls[existing_idx] = rec
        else:
            cidx = len(raw_calls)
            if call_id is not None:
                by_id[str(call_id)] = cidx
            raw_calls.append(rec)
            pending_call_indices.append(cidx)

    # Assign 0-based call_idx and run symmetric retry detection.
    sigs: list[set[str]] = []
    for idx, rec in enumerate(raw_calls):
        rec["call_idx"] = idx
        sigs.append(_tokenize_call_signature(rec["tool"], rec["args_flags"], rec["_input"]))

    def _is_defective(r: dict[str, Any]) -> bool:
        if r["exit_code"] is not None and r["exit_code"] != 0:
            return True
        if r.get("timed_out"):
            return True
        if r["truncated"]:
            return True
        if r["error_taxonomy"] is not None:
            return True
        if r["_status"].lower() == "error":
            return True
        return False

    for j in range(1, len(raw_calls)):
        cur = raw_calls[j]
        cur_sig = sigs[j]
        retry_of: int | None = None

        # 1. Check recent defective calls (window of up to 3 preceding calls).
        for i in range(j - 1, max(-1, j - 4), -1):
            prev = raw_calls[i]
            if not _is_defective(prev):
                continue
            sim = _jaccard(sigs[i], cur_sig)
            same_tool = prev["tool"].lower() == cur["tool"].lower()
            # Immediate follow-up after a defective call of the same tool, or overlapping args.
            if (j - i == 1 and same_tool) or sim >= 0.30:
                retry_of = i
                break

        # 2. If not linked to a defective call, check for repeated near-identical calls.
        if retry_of is None:
            for i in range(j - 1, -1, -1):
                sim = _jaccard(sigs[i], cur_sig)
                if sim >= 0.70:
                    retry_of = i
                    if cur["error_taxonomy"] is None:
                        cur["error_taxonomy"] = "REPEATED_CALL"
                    break

        cur["retry_of"] = retry_of

    return raw_calls


def public_call_record(rec: dict[str, Any]) -> dict[str, Any]:
    """Strip internal helper keys for clean tool_calls.jsonl serialization."""
    return {
        "trial_id": rec["trial_id"],
        "call_idx": rec["call_idx"],
        "tool": rec["tool"],
        "args_flags": rec["args_flags"],
        "exit_code": rec["exit_code"],
        "timed_out": bool(rec.get("timed_out", False)),
        "latency_ms": rec["latency_ms"],
        "stdout_bytes": rec["stdout_bytes"],
        "stderr_bytes": rec["stderr_bytes"],
        "truncated": rec["truncated"],
        "trunc_trigger": rec["trunc_trigger"],
        "error_taxonomy": rec["error_taxonomy"],
        "retry_of": rec["retry_of"],
        "rss_mb": rec["rss_mb"],
        "step_input_tokens": rec["step_input_tokens"],
        "step_output_tokens": rec["step_output_tokens"],
        "step_total_tokens": rec["step_total_tokens"],
    }


def task_stratum(task_id: str | None) -> str:
    if not task_id:
        return "unknown"
    head = str(task_id).split(".")[0].lstrip("Tt")
    return f"cat{head}" if head.isdigit() else "unknown"


def build_trial_v2_fields(
    *,
    trial_id: str,
    task: dict[str, Any],
    arm: str,
    cell: str,
    commit_sha: str | None,
    wall_ms: int,
    graph_index_ms: int | None,
    rss_peak_mb: float | None,
    telemetry: dict[str, Any],
    graded: dict[str, Any],
    call_records: list[dict[str, Any]],
    cached_baseline_ref: str | None = None,
    early_stop: bool = False,
    weight: float = 1.0,
) -> dict[str, Any]:
    """Return §4.2 schema fields to merge into each trials.jsonl record."""
    tax_counts: dict[str, int] = {}
    for c in call_records:
        et = c.get("error_taxonomy")
        if et:
            tax_counts[et] = tax_counts.get(et, 0) + 1

    return {
        "trial_id": trial_id,
        "stratum": task_stratum(task.get("task_id")),
        "weight": weight,
        "run_type": cell,
        "cached_baseline_ref": cached_baseline_ref,
        "commit_sha": commit_sha,
        "wall_ms": wall_ms,
        "rss_peak_mb": rss_peak_mb,
        "tokens": {
            "in": telemetry["provider_input_tokens"],
            "out": telemetry["provider_output_tokens"],
            "cache_read": telemetry["provider_cache_read_tokens"],
            "cache_write": telemetry["provider_cache_write_tokens"],
            "reasoning": telemetry["provider_reasoning_tokens"],
        },
        "tool_choice_ratio": telemetry["ags_call_ratio"],
        "oracle": {
            "pass": bool(graded.get("pass", False)),
            "sub_scores": {
                "oracle_score": float(graded.get("oracle_score", 0.0)),
                "secret_leaked": bool(graded.get("secret_leaked", False)),
                "false_exact_claim": bool(graded.get("false_exact_claim", False)),
            },
        },
        "error_taxonomy": tax_counts,
        "early_stop": early_stop,
    }
