#!/bin/sh
set -eu

ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
RAW_BIN="${AGS_BIN:-$ROOT/agent-search}"
case "$RAW_BIN" in
    /*) BIN="$RAW_BIN" ;;
    *)  BIN="$(pwd -P)/$RAW_BIN" ;;
esac
FAIL=0
CASES=0
SKIP=0

if [ ! -x "$BIN" ]; then
    echo "SKIP: binary not executable at $BIN"
    exit 0
fi

if ! command -v rg >/dev/null 2>&1; then
    echo "SKIP: rg not available"
    exit 0
fi
if ! command -v fd >/dev/null 2>&1 && ! command -v fdfind >/dev/null 2>&1; then
    echo "SKIP: fd not available"
    exit 0
fi
FD_BIN="$(command -v fd 2>/dev/null || command -v fdfind)"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/src"
printf 'alpha needle here\nbeta NEEDLE there\ngamma foo bar\nliteral [x]\n' > "$TMP/src/a.txt"
printf 'needle only\nfoo (x)\n' > "$TMP/src/b.txt"
printf 'other\n' > "$TMP/top.md"

run_diff() {
    label="$1"
    ags_args="$2"
    ref_args="$3"
    tool="$4"
    CASES=$((CASES + 1))
    set +e
    (cd "$TMP" && eval "\"\$BIN\" $ags_args" >"$TMP/ags.out" 2>"$TMP/ags.err")
    ags_rc=$?
    if [ "$tool" = "rg" ]; then
        (cd "$TMP" && eval "rg $ref_args" >"$TMP/ref.out" 2>"$TMP/ref.err")
        ref_rc=$?
    else
        (cd "$TMP" && eval "\"\$FD_BIN\" $ref_args" >"$TMP/ref.out" 2>"$TMP/ref.err")
        ref_rc=$?
    fi
    set -e
    if [ "$ags_rc" -ne "$ref_rc" ]; then
        echo "FAIL: $label exit ags=$ags_rc ref=$ref_rc"
        FAIL=1
        return
    fi
    if ! cmp -s "$TMP/ags.out" "$TMP/ref.out"; then
        echo "FAIL: $label stdout differs"
        diff -u "$TMP/ref.out" "$TMP/ags.out" | head -n 12 || true
        FAIL=1
        return
    fi
    echo "OK: $label (exit $ags_rc)"
}

# Exit 0 hit, exit 1 miss, exit 2 error; flags -l -c -n -i -F -e.
run_diff "rg hit"          "--compat-rg needle src"            "needle src"            rg
run_diff "rg miss"         "--compat-rg zzz_absent src"        "zzz_absent src"        rg
run_diff "rg -l"           "--compat-rg -l needle src"         "-l needle src"         rg
run_diff "rg -c"           "--compat-rg -c needle src"         "-c needle src"         rg
run_diff "rg -n"           "--compat-rg -n needle src"         "-n needle src"         rg
run_diff "rg -i"           "--compat-rg -i needle src"         "-i needle src"         rg
run_diff "rg -F"           "--compat-rg -F 'literal [x]' src"  "-F 'literal [x]' src"  rg
run_diff "rg -e repeat"    "--compat-rg -e foo -e gamma src"   "-e foo -e gamma src"   rg
run_diff "rg error exit2"  "--compat-rg '(' src"               "'(' src"               rg

run_diff "fd hit"          "--compat-fd -g '*.txt'"            "-g '*.txt'"            fd
run_diff "fd miss"         "--compat-fd -g '*.none'"           "-g '*.none'"           fd
run_diff "fd -i"           "--compat-fd -i -g '*.TXT'"         "-i -g '*.TXT'"         fd
run_diff "fd -F"           "--compat-fd -F 'a.txt'"            "-F 'a.txt'"            fd
run_diff "fd -e txt"       "--compat-fd -e txt"                "-e txt"                fd
run_diff "fd error exit2"  "--compat-fd --invalid-flag"        "--invalid-flag"        fd

echo "compat_diff_test cases=$CASES fail=$FAIL"
if [ "$FAIL" -ne 0 ]; then
    exit 1
fi
exit 0
