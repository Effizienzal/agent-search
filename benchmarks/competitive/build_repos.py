#!/usr/bin/env python3
"""Build all 24 pinned holdout benchmark repositories and emit tasks.json / oracles.json."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))

import build_repos_a  # noqa: E402
import build_repos_b  # noqa: E402


def _task_sort_key(task: dict) -> tuple[int, int]:
    tid = task["task_id"]  # e.g. "T1.1"
    major, minor = tid.lstrip("T").split(".")
    return (int(major), int(minor))


def _verify_repo_head(root: Path, task: dict) -> None:
    repo_dir = root / task["repo_id"]
    if not repo_dir.is_dir():
        raise AssertionError(f"missing repo dir for {task['task_id']}: {repo_dir}")
    proc = subprocess.run(
        ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    )
    head = proc.stdout.strip()
    if head != task["repo_commit"]:
        raise AssertionError(
            f"HEAD mismatch for {task['task_id']} ({task['repo_id']}): {head} != {task['repo_commit']}"
        )


def _verify_baseline_failures(root: Path, tasks: list[dict], oracles: dict[str, dict]) -> None:
    for task in tasks:
        tid = task["task_id"]
        oracle = oracles[tid]
        if oracle.get("type") != "unit_test":
            continue
        repo_dir = root / task["repo_id"]
        cmd = oracle["test_cmd"]
        proc = subprocess.run(cmd, cwd=repo_dir, capture_output=True, text=True, timeout=60)
        if proc.returncode == 0:
            raise AssertionError(
                f"baseline unit_test unexpectedly PASSED before fix for {tid}: {cmd}\n{proc.stdout}"
            )
        print(f"baseline_fail_ok {tid}: rc={proc.returncode} cmd={' '.join(cmd)}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Build all 24 competitive benchmark holdout repos.")
    ap.add_argument("--root", type=Path, default=REPO_ROOT / ".bench_repos")
    ap.add_argument("--out-dir", type=Path, default=HERE)
    ap.add_argument("--verify-tests", action="store_true")
    args = ap.parse_args()

    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    tasks_a, oracles_a = build_repos_a.build_all(root)
    tasks_b, oracles_b = build_repos_b.build_all(root)

    tasks = sorted(tasks_a + tasks_b, key=_task_sort_key)
    oracles: dict[str, dict] = {}
    oracles.update(oracles_a)
    oracles.update(oracles_b)

    assert len(tasks) == 24, f"expected 24 tasks, got {len(tasks)}"
    assert len(oracles) == 24, f"expected 24 oracles, got {len(oracles)}"
    ids = [t["task_id"] for t in tasks]
    assert len(set(ids)) == 24, f"duplicate task ids: {ids}"
    assert set(ids) == set(oracles.keys()), "tasks and oracles keys mismatch"

    for task in tasks:
        _verify_repo_head(root, task)

    if args.verify_tests:
        _verify_baseline_failures(root, tasks, oracles)

    tasks_path = args.out_dir / "tasks.json"
    oracles_path = args.out_dir / "oracles.json"
    tasks_path.write_text(json.dumps(tasks, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    oracles_path.write_text(json.dumps(oracles, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    counts = Counter(t["category"] for t in tasks)
    print(f"BUILT 24 repos under {root}")
    for cat in sorted(counts):
        print(f"  {counts[cat]}  {cat}")
    print(f"WROTE {tasks_path}")
    print(f"WROTE {oracles_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
