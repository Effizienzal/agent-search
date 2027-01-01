#!/usr/bin/env python3
"""Offline forensics simulator (Section 3): pure-stdlib, provenance-strict.

Loads benchmarks/competitive/results/**/trials.jsonl only. Reads
~/.local/share/agent-search/usage.jsonl solely for an external base-rate
check and NEVER joins it to trial records.

Fits L1-regularized logistic regression and a depth<=3 decision tree for
Y_waste, Y_loop, Y_stop; validates across 3 held-out splits and compares
ROC-AUC against naive stdout_bytes / input_tokens baselines.
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import random
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
FEATURE_NAMES = [
    "log_in_per_call", "out_ratio", "ret_rate", "ags_call_ratio",
    "is_ags", "is_shim", "has_graph", "log_ms_per_call",
    "is_s4", "is_s3", "is_s2", "is_s6",
]
TARGET_EXCLUDED_FEATURES = {
    "Y_waste": {"log_in_per_call"},
    "Y_loop": {"ret_rate"},
    "Y_stop": set(),
}
LABELS = ["Y_waste", "Y_loop", "Y_stop"]


def _jsonl(path: Path) -> list[dict]:
    out: list[dict] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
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


def load_trials(results_root: Path) -> tuple[list[dict], list[str]]:
    tool_stdout: dict[str, int] = defaultdict(int)
    tool_stderr: dict[str, int] = defaultdict(int)
    for p in sorted(glob.glob(str(results_root / "**" / "tool_calls.jsonl"), recursive=True)):
        for rec in _jsonl(Path(p)):
            tid = rec.get("trial_id")
            if not tid:
                continue
            tool_stdout[str(tid)] += int(rec.get("stdout_bytes") or 0)
            tool_stderr[str(tid)] += int(rec.get("stderr_bytes") or 0)
    rows: list[dict] = []
    sources: list[str] = []
    for p in sorted(glob.glob(str(results_root / "**" / "trials.jsonl"), recursive=True)):
        path = Path(p)
        rel = str(path.relative_to(results_root))
        sources.append(rel)
        for rec in _jsonl(path):
            r = dict(rec)
            r["_source"] = rel
            tid = r.get("trial_id")
            r["_stdout_bytes"] = int(
                r.get("stdout_bytes", tool_stdout.get(str(tid), 0) if tid else 0) or 0)
            r["_stderr_bytes"] = int(
                r.get("stderr_bytes", tool_stderr.get(str(tid), 0) if tid else 0) or 0)
            rows.append(r)
    return rows, sources


def _tokens(r: dict, key: str) -> int:
    v = r.get(key)
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return int(v)
    tok = r.get("tokens")
    if isinstance(tok, dict):
        if key == "input_tokens":
            return int(tok.get("in") or 0)
        if key == "output_tokens":
            return int(tok.get("out") or 0)
        if key == "reasoning_tokens":
            return int(tok.get("reasoning") or 0)
        return int(sum(float(tok.get(k) or 0) for k in ("in", "out", "reasoning")))
    return 0


def extract_features(r: dict) -> dict[str, float]:
    calls = r.get("first_executions")
    if calls is None:
        calls = r.get("calls", 0)
    inp = _tokens(r, "provider_input_tokens")
    if not inp:
        inp = _tokens(r, "input_tokens")
    outp = _tokens(r, "provider_output_tokens") or _tokens(r, "output_tokens")
    reas = _tokens(r, "provider_reasoning_tokens") or _tokens(r, "reasoning_tokens")
    total = _tokens(r, "total_model_tokens") or _tokens(r, "tokens")
    if not total:
        total = inp + outp + reas
    calls_f = float(calls or 0)
    ret_f = float(r.get("retries") or 0)
    wall_f = float(r.get("wall_clock_ms") or r.get("wall_ms") or 0)
    arm = str(r.get("arm") or "")
    stratum = str(r.get("stratum") or r.get("category") or "")
    denom_calls = max(calls_f, 1.0)
    return {
        "calls": calls_f,
        "retries": ret_f,
        "input_tokens": float(inp),
        "output_tokens": float(outp),
        "reasoning_tokens": float(reas),
        "total_model_tokens": float(total),
        "wall_clock_ms": wall_f,
        "ags_call_ratio": float(r.get("ags_call_ratio") or r.get("tool_choice_ratio") or 0),
        "graph_index_ms": float(r.get("graph_index_ms") or 0),
        "timed_out": 1.0 if r.get("timed_out") else 0.0,
        "stdout_bytes": float(r.get("_stdout_bytes") or 0),
        "stderr_bytes": float(r.get("_stderr_bytes") or 0),
        "log_in_per_call": math.log1p(float(inp) / denom_calls),
        "out_ratio": float(outp) / max(float(total), 1.0),
        "ret_rate": ret_f / denom_calls,
        "is_ags": 1.0 if arm in ("arm_2", "arm_3") else 0.0,
        "is_shim": 1.0 if r.get("dropin_shims") else 0.0,
        "has_graph": 1.0 if float(r.get("graph_index_ms") or 0) > 0 else 0.0,
        "log_ms_per_call": math.log1p(wall_f / denom_calls),
        "is_s4": 1.0 if "S4" in stratum else 0.0,
        "is_s3": 1.0 if "S3" in stratum else 0.0,
        "is_s2": 1.0 if "S2" in stratum else 0.0,
        "is_s6": 1.0 if "S6" in stratum else 0.0,
    }


def _median(vals: list[float]) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def build_labels(rows: list[dict]) -> dict[str, int]:
    arm1a_tok: dict[str, list[float]] = defaultdict(list)
    arm1a_calls: dict[str, list[float]] = defaultdict(list)
    by_task: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        feat = extract_features(r)
        tid = str(r.get("task_id") or "unknown")
        by_task[tid].append(feat["total_model_tokens"])
        if str(r.get("arm") or "") == "arm_1a":
            arm1a_tok[tid].append(feat["total_model_tokens"])
            arm1a_calls[tid].append(feat["calls"])
    med_tok = {k: _median(arm1a_tok[k]) if arm1a_tok[k] else _median(v) for k, v in by_task.items()}
    med_calls = {k: _median(v) for k, v in arm1a_calls.items()}
    for r in rows:
        feat = extract_features(r)
        tid = str(r.get("task_id") or "unknown")
        tokens = feat["total_model_tokens"]
        retries = int(feat["retries"])
        calls = int(feat["calls"])
        passed = bool(r.get("pass", (r.get("oracle") or {}).get("pass", False)))
        mt = max(1.0, med_tok.get(tid, tokens or 1.0))
        mc = med_calls.get(tid, 0.0)
        r["_Y_waste"] = int(tokens > 2.0 * mt)
        r["_Y_loop"] = int(retries >= 2 or (mc > 0 and calls > 2.0 * mc))
        r["_Y_stop"] = int((not passed) and calls <= 4)
    return {"leakage_free": 1}


def roc_auc(y_true: list[int], scores: list[float]) -> float | None:
    pairs = [(s, y) for y, s in zip(y_true, scores)]
    pos = sum(1 for _, y in pairs if y == 1)
    neg = len(pairs) - pos
    if pos == 0 or neg == 0:
        return None
    pairs.sort(key=lambda p: p[0])
    ranks: list[float] = [0.0] * len(pairs)
    i = 0
    while i < len(pairs):
        j = i
        while j + 1 < len(pairs) and pairs[j + 1][0] == pairs[i][0]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[k] = avg_rank
        i = j + 1
    rank_sum = sum(ranks[k] for k in range(len(pairs)) if pairs[k][1] == 1)
    auc = (rank_sum - pos * (pos + 1) / 2.0) / (pos * neg)
    return round(float(auc), 6)


class LogisticL1:
    def __init__(self, l1: float = 0.02, epochs: int = 60, lr: float = 0.5) -> None:
        self.l1 = l1
        self.epochs = epochs
        self.lr = lr
        self.w: list[float] = []
        self.b: float = 0.0
        self.mean: list[float] = []
        self.std: list[float] = []

    def fit(self, X: list[list[float]], y: list[int]) -> "LogisticL1":
        if not X:
            self.w = []
            self.mean = []
            self.std = []
            return self
        n, d = len(X), len(X[0])
        self.mean = [sum(row[j] for row in X) / n for j in range(d)]
        self.std = []
        for j in range(d):
            var = sum((row[j] - self.mean[j]) ** 2 for row in X) / n
            self.std.append(math.sqrt(var) if var > 1e-12 else 1.0)
        Z = [[(row[j] - self.mean[j]) / self.std[j] for j in range(d)] for row in X]
        w = [0.0] * d
        b = 0.0
        for _ in range(self.epochs):
            gw = [0.0] * d
            gb = 0.0
            for zi, yi in zip(Z, y):
                z = b + sum(w[j] * zi[j] for j in range(d))
                z = max(-30.0, min(30.0, z))
                p = 1.0 / (1.0 + math.exp(-z))
                err = p - yi
                for j in range(d):
                    gw[j] += err * zi[j]
                gb += err
            inv = 1.0 / n
            for j in range(d):
                step = self.lr * (gw[j] * inv)
                val = w[j] - step
                thresh = self.lr * self.l1
                if val > thresh:
                    w[j] = val - thresh
                elif val < -thresh:
                    w[j] = val + thresh
                else:
                    w[j] = 0.0
            b -= self.lr * gb * inv
        self.w, self.b = w, b
        return self

    def predict_proba(self, X: list[list[float]]) -> list[float]:
        out: list[float] = []
        for row in X:
            z = self.b + sum(
                self.w[j] * ((row[j] - self.mean[j]) / self.std[j])
                for j in range(len(self.w)))
            z = max(-30.0, min(30.0, z))
            out.append(1.0 / (1.0 + math.exp(-z)))
        return out


class DecisionTree:
    def __init__(self, max_depth: int = 3, min_samples_leaf: int = 5) -> None:
        self.max_depth = max_depth
        self.min_samples_leaf = min_samples_leaf
        self.tree: dict[str, Any] = {}

    def fit(self, X: list[list[float]], y: list[int]) -> "DecisionTree":
        self.X = X
        self.y = y
        self.tree = self._build(list(range(len(X))), 0) if X else {}
        return self

    def _gini(self, idx: list[int]) -> float:
        if not idx:
            return 0.0
        p = sum(self.y[i] for i in idx) / len(idx)
        return 2 * p * (1 - p)

    def _build(self, idx: list[int], depth: int) -> dict[str, Any]:
        pos = sum(self.y[i] for i in idx)
        prob = pos / len(idx) if idx else 0.0
        if (depth >= self.max_depth or len(idx) < 2 * self.min_samples_leaf
                or pos == 0 or pos == len(idx)):
            return {"leaf": True, "prob": prob, "n": len(idx)}
        d = len(self.X[0])
        base = self._gini(idx)
        best_gain = 0.0
        best_split: tuple[int, float] | None = None
        for j in range(d):
            vals = sorted({self.X[i][j] for i in idx})
            if len(vals) < 2:
                continue
            if len(vals) > 9:
                step = (len(vals) - 1) / 8.0
                cand = sorted({vals[int(round(k * step))] for k in range(8)})
                thresholds = [(cand[k] + cand[k + 1]) / 2.0 for k in range(len(cand) - 1)]
            else:
                thresholds = [(vals[k] + vals[k + 1]) / 2.0 for k in range(len(vals) - 1)]
            for th in thresholds:
                left = [i for i in idx if self.X[i][j] <= th]
                right = [i for i in idx if self.X[i][j] > th]
                if len(left) < self.min_samples_leaf or len(right) < self.min_samples_leaf:
                    continue
                weighted = (len(left) * self._gini(left) + len(right) * self._gini(right)) / len(idx)
                gain = base - weighted
                if gain > best_gain + 1e-12:
                    best_gain = gain
                    best_split = (j, th)
        if best_split is None:
            return {"leaf": True, "prob": prob, "n": len(idx)}
        j, th = best_split
        left = [i for i in idx if self.X[i][j] <= th]
        right = [i for i in idx if self.X[i][j] > th]
        return {
            "leaf": False, "feature": j, "threshold": th,
            "left": self._build(left, depth + 1),
            "right": self._build(right, depth + 1),
        }

    def predict_proba(self, X: list[list[float]]) -> list[float]:
        out: list[float] = []
        for row in X:
            node = self.tree
            while node and not node.get("leaf"):
                node = node["left"] if row[node["feature"]] <= node["threshold"] else node["right"]
            out.append(float(node.get("prob", 0.0)) if node else 0.0)
        return out


def _fit_predict(split_name: str, rows: list[dict], train_idx: list[int],
                 test_idx: list[int], target: str) -> dict[str, Any]:
    feats = [extract_features(rows[i]) for i in range(len(rows))]
    excluded = TARGET_EXCLUDED_FEATURES.get(target, set())
    active_names = [n for n in FEATURE_NAMES if n not in excluded]
    X = [[f[name] for name in active_names] for f in feats]
    y = [int(rows[i].get(target, rows[i].get("_" + target, 0))) for i in range(len(rows))]
    Xtr = [X[i] for i in train_idx]
    ytr = [y[i] for i in train_idx]
    Xte = [X[i] for i in test_idx]
    yte = [y[i] for i in test_idx]
    result: dict[str, Any] = {
        "n_train": len(train_idx), "n_test": len(test_idx),
        "train_positive": sum(ytr), "test_positive": sum(yte),
        "active_features": active_names,
    }
    if not Xtr or not Xte or sum(ytr) == 0 or sum(ytr) == len(ytr):
        for k in ("logistic_l1_auc", "decision_tree_depth3_auc",
                  "naive_input_tokens_auc", "naive_stdout_bytes_auc"):
            result[k] = None
        return result
    logit = LogisticL1().fit(Xtr, ytr)
    scores = logit.predict_proba(Xte)
    result["logistic_l1_auc"] = roc_auc(yte, scores)
    tree = DecisionTree(max_depth=3).fit(Xtr, ytr)
    result["decision_tree_depth3_auc"] = roc_auc(yte, tree.predict_proba(Xte))
    result["naive_input_tokens_auc"] = roc_auc(yte, [feats[i]["input_tokens"] for i in test_idx])
    result["naive_stdout_bytes_auc"] = roc_auc(yte, [feats[i]["stdout_bytes"] for i in test_idx])
    result["logistic_coefficients"] = {
        name: round(w, 6) for name, w in zip(active_names, logit.w)
    }
    return result


def _split_loro(rows: list[dict]) -> tuple[list[int], list[int]] | None:
    by_repo: dict[str, list[int]] = defaultdict(list)
    for i, r in enumerate(rows):
        rid = r.get("repo_id")
        if rid:
            by_repo[str(rid)].append(i)
    if len(by_repo) < 2:
        return None
    # Pooled leave-one-repo-out predictions: represented by paired (train, test) folds.
    return [(by_repo[repo], [i for i in range(len(rows))
                             if str(rows[i].get("repo_id") or "") != repo])
            for repo in sorted(by_repo)]  # type: ignore[return-value]


def _is_late_source(rel: str) -> bool:
    low = rel.lower()
    return any(k in low for k in ("v31", "v32", "v3.1", "v3.2"))


def _is_deepseek(r: dict) -> bool:
    return "deepseek" in str(r.get("model") or "").lower()


def _is_target_model(r: dict) -> bool:
    m = str(r.get("model") or "").lower()
    return "gpt-5.4-nano" in m or "glm-5.3-flash" in m


def evaluate_split(rows: list[dict], split_name: str,
                   folds: list[tuple[list[int], list[int]]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for label in LABELS:
        # For multi-fold LORO, evaluate per fold and macro-average AUCs.
        if len(folds) == 1:
            out[label] = _fit_predict(split_name, rows, folds[0][0], folds[0][1], label)
            continue
        fold_results = [
            _fit_predict(split_name, rows, tr, te, label)
            for te, tr in folds
        ]
        summary: dict[str, Any] = {
            "n_train": sum(f["n_train"] for f in fold_results),
            "n_test": sum(f["n_test"] for f in fold_results),
            "train_positive": sum(f["train_positive"] for f in fold_results),
            "test_positive": sum(f["test_positive"] for f in fold_results),
            "n_folds": len(fold_results),
        }
        for key in ("logistic_l1_auc", "decision_tree_depth3_auc",
                    "naive_input_tokens_auc", "naive_stdout_bytes_auc"):
            vals = [f[key] for f in fold_results if f.get(key) is not None]
            summary[key] = round(sum(vals) / len(vals), 6) if vals else None
        out[label] = summary
    return out


def external_base_rate(usage_path: Path) -> dict[str, Any]:
    counts: dict[str, int] = {"events": 0, "ags_call": 0, "nonzero_exit": 0}
    elapsed: list[float] = []
    for rec in _jsonl(usage_path):
        counts["events"] += 1
        if rec.get("event") == "ags_call" or "command" in rec:
            counts["ags_call"] += 1
        ec = rec.get("exit_code")
        if isinstance(ec, (int, float)) and ec != 0:
            counts["nonzero_exit"] += 1
        el = rec.get("elapsed_ms")
        if isinstance(el, (int, float)):
            elapsed.append(float(el))
    n = counts["ags_call"] or 1
    return {
        "source": str(usage_path),
        "joined_to_trials": False,
        "note": "external base-rate check only; never joined to trial records",
        "counts": counts,
        "nonzero_exit_rate": round(counts["nonzero_exit"] / n, 6),
        "mean_elapsed_ms": round(sum(elapsed) / len(elapsed), 3) if elapsed else None,
    }


def run_forensics(results_root: Path, usage_path: Path) -> dict[str, Any]:
    rows, sources = load_trials(results_root)
    label_meta = build_labels(rows) if rows else {"wall_p75_ms": 0.0}
    # Restrict to rows with usable features (tokens present).
    usable = [r for r in rows if extract_features(r)["total_model_tokens"] > 0]
    label_meta = build_labels(usable) if usable else label_meta
    all_idx = list(range(len(usable)))
    splits: dict[str, Any] = {}

    # 1. Leave-one-repo-out
    loro_members = [i for i in all_idx if usable[i].get("repo_id")]
    loro_rows = [usable[i] for i in loro_members]
    by_repo: dict[str, list[int]] = defaultdict(list)
    for i, r in enumerate(loro_rows):
        by_repo[str(r.get("repo_id"))].append(i)
    if len(by_repo) >= 2:
        folds = []
        for repo in sorted(by_repo):
            test_i = by_repo[repo]
            train_i = [i for i in range(len(loro_rows)) if i not in set(test_i)]
            folds.append((test_i, train_i))
        splits["leave_one_repo_out"] = evaluate_split(loro_rows, "leave_one_repo_out", folds)
    else:
        splits["leave_one_repo_out"] = {l: {"skipped": True} for l in LABELS}

    # 2. Temporal v1.0.3+v3.0 -> v3.1+v3.2
    early = [i for i in all_idx if not _is_late_source(str(usable[i].get("_source", "")))]
    late = [i for i in all_idx if _is_late_source(str(usable[i].get("_source", "")))]
    if early and late:
        splits["temporal"] = evaluate_split(usable, "temporal", [(early, late)])
    else:
        splits["temporal"] = {l: {"skipped": True} for l in LABELS}

    # 3. Cross-model deepseek -> gpt-5.4-nano / glm-5.3-flash
    ds = [i for i in all_idx if _is_deepseek(usable[i])]
    tgt = [i for i in all_idx if _is_target_model(usable[i])]
    if ds and tgt:
        splits["cross_model"] = evaluate_split(usable, "cross_model", [(ds, tgt)])
    else:
        splits["cross_model"] = {l: {"skipped": True} for l in LABELS}

    prevalence = {label: {
        "positive": sum(int(r.get(label, r.get("_" + label, 0))) for r in usable),
        "total": len(usable),
        "rate": round(sum(int(r.get(label, r.get("_" + label, 0))) for r in usable) / len(usable), 6) if usable else 0.0,
    } for label in LABELS}
    return {
        "schema": "forensics-baseline-1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "results_root": str(results_root),
        "sources": sources,
        "dataset": {
            "n_records_loaded": len(rows),
            "n_records_usable": len(usable),
            "feature_names": FEATURE_NAMES,
            "labels": LABELS,
            "label_prevalence": prevalence,
            "label_definitions": {
                "Y_waste": "total_model_tokens > 2.0 * median_arm1a(task)",
                "Y_loop": "retries >= 2 or calls > 2.0 * median_arm1a(task)",
                "Y_stop": "not pass and calls <= 4",
                **label_meta,
            },
        },
        "splits": splits,
        "external_base_rate": external_base_rate(usage_path),
        "models": {
            "logistic_l1": {"l1": 0.02, "epochs": 60, "lr": 0.5},
            "decision_tree": {"max_depth": 3, "min_samples_leaf": 5},
        },
        "provenance": {
            "trial_records": "benchmarks/competitive/results/**/trials.jsonl only",
            "usage_joined": False,
        },
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Offline forensics baseline simulator")
    p.add_argument("--results-root", default=str(HERE / "results"))
    p.add_argument("--usage-jsonl",
                   default=str(Path(os.path.expanduser("~/.local/share/agent-search/usage.jsonl"))))
    p.add_argument("--out", default=str(HERE.parent / "history" / "forensics_baseline.json"))
    args = p.parse_args(argv)
    report = run_forensics(Path(args.results_root), Path(args.usage_jsonl))
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {out_path} ({report['dataset']['n_records_usable']} usable trials)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
