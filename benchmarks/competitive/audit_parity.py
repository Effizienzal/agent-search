#!/usr/bin/env python3
"""Audit token parity across competence-matched tool reference cards."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

ARMS = ["arm_1a", "arm_1b", "arm_2", "arm_2b", "arm_3", "arm_4a", "arm_4b"]
ZEROSHOT = "arm_2b_zeroshot"
TARGET_TOKENS = 380.0
TOLERANCE = 0.05
CARD_DIR = Path(__file__).resolve().parent / "cards"
ZEROSHOT_TOOLS = {"ags", "rg", "fd", "sed", "head", "git", "Read", "Grep", "Glob"}

# cl100k-like split: contractions, word runs, digit runs, and single punctuation.
_TOKEN_RE = re.compile(r"'(?:s|t|re|ve|m|ll|d)|[A-Za-z]+|\d+|[^\sA-Za-z\d]")
_WORD_RE = re.compile(r"[A-Za-z0-9_'-]+")


def estimate_tokens(text: str) -> int:
    return len(_TOKEN_RE.findall(text))


def word_count(text: str) -> int:
    return len(_WORD_RE.findall(text))


def card_path(name: str) -> Path:
    return CARD_DIR / f"{name}.md"


def audit_dry() -> int:
    errors: list[str] = []
    stats: dict[str, dict[str, int]] = {}

    for arm in ARMS + [ZEROSHOT]:
        path = card_path(arm)
        if not path.is_file():
            errors.append(f"missing card: {path}")
            continue
        text = path.read_text(encoding="utf-8")
        tokens = estimate_tokens(text)
        words = word_count(text)
        stats[arm] = {"tokens": tokens, "words": words}
        if arm == ZEROSHOT:
            cleaned = re.sub(r"[,\s]+", " ", text.strip())
            names = [tok for tok in cleaned.split(" ") if tok]
            allowed = ZEROSHOT_TOOLS
            unknown = [tok for tok in names if tok not in allowed]
            if unknown:
                errors.append(f"{arm}: non-tool tokens present: {unknown}")
            else:
                extras = text.strip()
                if re.search(r"[`\-=\[\]()]|--", extras):
                    errors.append(f"{arm}: hints/flags present; must list tool names only")
            continue
        if tokens == 0:
            errors.append(f"{arm}: empty card")

    arm_tokens = [stats[a]["tokens"] for a in ARMS if a in stats]
    median = statistics.median(arm_tokens) if arm_tokens else 0.0
    low_target = TARGET_TOKENS * (1.0 - TOLERANCE)
    high_target = TARGET_TOKENS * (1.0 + TOLERANCE)
    low_median = median * (1.0 - TOLERANCE)
    high_median = median * (1.0 + TOLERANCE)

    print(f"{'card':<20}{'tokens':>8}{'words':>8}  status")
    for arm in ARMS + [ZEROSHOT]:
        if arm not in stats:
            print(f"{arm:<20}{'-':>8}{'-':>8}  MISSING")
            continue
        tokens = stats[arm]["tokens"]
        words = stats[arm]["words"]
        if arm == ZEROSHOT:
            status = "ok (zeroshot)"
        else:
            in_target = low_target <= tokens <= high_target
            in_median = low_median <= tokens <= high_median
            status = "ok" if in_target and in_median else "OUT_OF_RANGE"
            if not in_target:
                errors.append(
                    f"{arm}: {tokens} tokens outside target {TARGET_TOKENS:.0f} +/-5% "
                    f"[{low_target:.0f}, {high_target:.0f}]"
                )
            if not in_median:
                errors.append(
                    f"{arm}: {tokens} tokens outside median {median:.1f} +/-5% "
                    f"[{low_median:.0f}, {high_median:.0f}]"
                )
        print(f"{arm:<20}{tokens:>8}{words:>8}  {status}")

    if arm_tokens:
        spread = 100.0 * (max(arm_tokens) - min(arm_tokens)) / median if median else 0.0
        print(
            f"\ntarget={TARGET_TOKENS:.0f} median={median:.1f} "
            f"range=[{min(arm_tokens)}, {max(arm_tokens)}] spread={spread:.1f}%"
        )

    if errors:
        print("\nFAIL:")
        for err in errors:
            print(f"- {err}")
        return 1
    print("\nPASS: all 7 arm cards are within +/-5% of target and median.")
    return 0


def _parse_provider_usage(raw: str) -> dict | None:
    for line in reversed(raw.splitlines()):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        candidates = [obj, obj.get("usage"), obj.get("tokens"), obj.get("info")]
        for cand in candidates:
            if isinstance(cand, dict):
                for key in ("input_tokens", "prompt_tokens", "input", "total_tokens"):
                    val = cand.get(key)
                    if isinstance(val, int):
                        return {"input_tokens": val, "raw": obj}
    return None


def provider_input_tokens(prompt: str, model: str | None) -> dict | None:
    exe = shutil.which("opencode")
    if not exe:
        return None
    cmd = [exe, "run", "--standalone"]
    if model:
        cmd += ["--model", model]
    cmd.append(prompt)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    except (subprocess.TimeoutExpired, OSError) as exc:
        return {"error": str(exc)}
    parsed = _parse_provider_usage(proc.stdout + "\n" + proc.stderr)
    if parsed is None:
        return {"error": "could not parse provider token usage", "stdout": proc.stdout[-500:]}
    return parsed


def audit_provider(args: argparse.Namespace) -> int:
    if shutil.which("opencode") is None:
        print("opencode not found on PATH; --provider requires `opencode run --standalone`.")
        return 1
    baseline = provider_input_tokens("Reply with OK only.", args.model)
    if baseline is None or "error" in baseline:
        print(f"baseline provider run failed: {baseline}")
        return 1
    base_tokens = baseline["input_tokens"]
    print(f"baseline input_tokens={base_tokens}")
    failures = []
    for arm in ARMS:
        path = card_path(arm)
        if not path.is_file():
            print(f"{arm}: MISSING")
            failures.append(arm)
            continue
        text = path.read_text(encoding="utf-8")
        prompt = f"Reply with OK only. Context:\n{text}"
        result = provider_input_tokens(prompt, args.model)
        if result is None or "error" in result:
            print(f"{arm}: provider error: {result}")
            failures.append(arm)
            continue
        delta = result["input_tokens"] - base_tokens
        low = TARGET_TOKENS * (1.0 - TOLERANCE)
        high = TARGET_TOKENS * (1.0 + TOLERANCE)
        ok = low <= delta <= high
        print(f"{arm:<20} delta_tokens={delta} {'ok' if ok else 'OUT_OF_RANGE'}")
        if not ok:
            failures.append(arm)
    return 0 if not failures else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry", action="store_true", help="validate cards offline with estimator")
    mode.add_argument(
        "--provider",
        action="store_true",
        help="measure exact provider token delta via `opencode run --standalone`",
    )
    parser.add_argument("--model", default=None, help="optional model for --provider mode")
    args = parser.parse_args(argv)
    if args.dry:
        return audit_dry()
    return audit_provider(args)


if __name__ == "__main__":
    sys.exit(main())
