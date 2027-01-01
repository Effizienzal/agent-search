#!/bin/sh
# Negative test: benchmark gate must fail closed and report ags_find_concept.
set -eu

ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
cd "$ROOT"

set +e
OUT="$(FIND_MAX_MS=1.0 AGS_BENCH_WARMUP=1 AGS_BENCH_RUNS=3 AGS_BENCH_RSS_RUNS=1 AGS_BIN="$ROOT/agent-search" "$ROOT/benchmarks/run.sh" 2>&1)"
RC=$?
set -e

if [ "$RC" -eq 0 ]; then
    echo "FAIL: expected non-zero exit, got 0"
    printf '%s\n' "$OUT"
    exit 1
fi
if ! printf '%s\n' "$OUT" | grep -qx 'GATE=FAIL'; then
    echo "FAIL: stdout missing GATE=FAIL"
    printf '%s\n' "$OUT"
    exit 1
fi
if ! printf '%s\n' "$OUT" | grep '^FAILURES=' | grep -q 'ags_find_concept'; then
    echo "FAIL: FAILURES= does not mention ags_find_concept"
    printf '%s\n' "$OUT"
    exit 1
fi

echo "PASS: fail-closed gate (exit=$RC)"
