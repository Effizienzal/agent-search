#!/usr/bin/env python3
"""Spec §7 / §10.2 Experiment E1: compare --render textual vs grammar vs terminal."""
import json
import math
import subprocess


def run_style(base_args, style):
    cmd = ["./agent-search", *base_args, "--format", "text", "--render", style]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out = p.stdout
    return {
        "exit_code": p.returncode,
        "bytes": len(out),
        "est_tokens": math.ceil(len(out) / 4),
        "lines": out.count(b"\n"),
    }


def main():
    queries = [
        ("grep_loc", ["grep", "validate_command", "--loc"]),
        ("grep_snippet", ["grep", "validate_command", "--snippet", "--limit", "10"]),
        ("grep_scope_kind", ["grep", "dispatch", "--scope", "--kind", "--limit", "10"]),
        ("glob_blood", ["glob", "*.blood"]),
        ("read_exact", ["read", "src/main.blood:1-40"]),
        ("find_concept", ["find", "session config root", "--limit", "8"]),
    ]
    styles = ["textual", "grammar", "terminal"]
    rows = []
    totals = {s: {"bytes": 0, "est_tokens": 0} for s in styles}
    for name, q in queries:
        entry = {"query": name, "args": " ".join(q), "styles": {}}
        for s in styles:
            r = run_style(q, s)
            entry["styles"][s] = r
            totals[s]["bytes"] += r["bytes"]
            totals[s]["est_tokens"] += r["est_tokens"]
        rows.append(entry)
    out = {"experiment": "E1", "queries": rows, "totals": totals}
    with open("benchmarks/e1_render_results.json", "w") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
