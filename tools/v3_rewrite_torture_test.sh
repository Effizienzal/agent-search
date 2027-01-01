#!/usr/bin/env bash
# v3 rewrite torture test: 30 adversarial shell cases for tools/shims/{rg,fd}.
set -u

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd -P)
SHIM_DIR="$ROOT/tools/shims"
TMP=$(mktemp -d "${TMPDIR:-/tmp}/ags-v3-torture.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM

PASS=0
FAIL=0
LOG="$TMP/shim.log"
: > "$LOG"

pass() { PASS=$((PASS + 1)); echo "OK: $*"; }
fail() { FAIL=$((FAIL + 1)); echo "FAIL: $*" >&2; }

# Resolve ags binary.
AGS=
if [ -n "${AGS_BIN:-}" ] && [ -x "${AGS_BIN:-}" ]; then
    AGS=$AGS_BIN
elif [ -x "$ROOT/agent-search" ]; then
    AGS="$ROOT/agent-search"
elif command -v ags >/dev/null 2>&1; then
    AGS=$(command -v ags)
elif command -v blood >/dev/null 2>&1; then
    if (cd "$ROOT" && blood build agent_search.main -o "$TMP/agent-search" >/dev/null 2>&1); then
        AGS="$TMP/agent-search"
    fi
fi
if [ -z "$AGS" ] || [ ! -x "$AGS" ]; then
    echo "FAIL: no ags binary available" >&2
    exit 2
fi
export AGS_BIN="$AGS"
export AGS_SHIM_LOG="$LOG"
unset AGS_PASSTHROUGH AGS_EXP_REWRITE AGS_AGENT_CALL 2>/dev/null || true

# Resolve real binaries (strip shim dir from PATH).
CLEAN_PATH=$(printf '%s' "$PATH" | tr ':' '\n' | grep -vxF "$SHIM_DIR" | paste -sd: -)
REAL_RG=$(PATH="$CLEAN_PATH" command -v rg 2>/dev/null || true)
REAL_FD=$(PATH="$CLEAN_PATH" command -v fd 2>/dev/null || true)
if [ -z "$REAL_RG" ] || [ -z "$REAL_FD" ]; then
    echo "FAIL: real rg and fd are required for torture tests" >&2
    exit 2
fi

FIX="$TMP/fix"
mkdir -p "$FIX/sub dir"
printf 'alpha needle\nbeta\n' > "$FIX/a.txt"
printf 'needle gamma\nneedle delta\n' > "$FIX/b.txt"
printf 'sub needle\n' > "$FIX/sub dir/c.txt"
printf 'space needle\n' > "$FIX/space name.txt"
printf 'quote needle\n' > "$FIX/quote'file.txt"
printf 'dbl needle\n' > "$FIX/dbl\"file.txt"
printf 'needle\0binary\n' > "$FIX/bin.dat"
for i in 1 2 3 4 5 6; do printf 'line%s\n' "$i"; done > "$FIX/lines.txt"
: > "$FIX/big.txt"
i=1
while [ "$i" -le 450 ]; do printf 'bigline%s\n' "$i" >> "$FIX/big.txt"; i=$((i + 1)); done
printf 'sed alpha\n' > "$FIX/sedcopy.txt"
cd "$FIX"

# Run a shell command under a pty; output to stdout, exit code preserved.
pty_run() {
    python3 - "$1" <<'PY'
import os, pty, sys
cmd = sys.argv[1]
pid, fd = pty.fork()
if pid == 0:
    os.execv("/bin/sh", ["/bin/sh", "-c", cmd])
rc = 0
try:
    while True:
        try:
            data = os.read(fd, 4096)
        except OSError:
            break
        if not data:
            break
        os.write(1, data)
finally:
    os.close(fd)
_, status = os.waitpid(pid, 0)
sys.exit(os.waitstatus_to_exitcode(status))
PY
}

expect_mode() {
    _name=$1; _want=$2; _cmd=$3
    : > "$LOG"
    _out=$(pty_run "$_cmd" 2>&1)
    _rc=$?
    if grep -q "mode=$_want" "$LOG"; then
        pass "$_name ($_want, rc=$_rc)"
    else
        fail "$_name expected mode=$_want, log=$(cat "$LOG" 2>/dev/null)"
    fi
}

expect_out() {
    _name=$1; _substr=$2; _cmd=$3
    : > "$LOG"
    _out=$(pty_run "$_cmd" 2>&1)
    _rc=$?
    if [ "$_rc" -eq 0 ] && printf '%s' "$_out" | grep -qF -- "$_substr"; then
        pass "$_name"
    else
        fail "$_name rc=$_rc missing '$_substr' out=$_out"
    fi
}

expect_rc() {
    _name=$1; _rcwant=$2; _cmd=$3
    : > "$LOG"
    _out=$(pty_run "$_cmd" 2>&1)
    _rc=$?
    if [ "$_rc" -eq "$_rcwant" ]; then
        pass "$_name (rc=$_rc)"
    else
        fail "$_name expected rc=$_rcwant got rc=$_rc out=$_out"
    fi
}

expect_mode_out() {
    _name=$1; _want=$2; _substr=$3; _cmd=$4
    : > "$LOG"
    _out=$(pty_run "$_cmd" 2>&1)
    _rc=$?
    if [ "$_rc" -eq 0 ] && grep -q "mode=$_want" "$LOG" && printf '%s' "$_out" | grep -qF -- "$_substr"; then
        pass "$_name"
    else
        fail "$_name expected mode=$_want + '$_substr', rc=$_rc log=$(cat "$LOG" 2>/dev/null) out=$_out"
    fi
}

EXP="env AGS_EXP_REWRITE=1 AGS_AGENT_CALL=1"
RG="$SHIM_DIR/rg"
FD="$SHIM_DIR/fd"
SED="$SHIM_DIR/sed"
CAT="$SHIM_DIR/cat"
if [ ! -x "$SED" ] || [ ! -x "$CAT" ]; then
    echo "FAIL: executable sed and cat shims are required" >&2
    exit 2
fi

# 1-6: rg pipeline / redirect / subshell / binary.
expect_mode "rg-pipe-wc" passthrough "$EXP '$RG' needle a.txt | wc -l"
expect_mode "rg-pipe-head" passthrough "$EXP '$RG' needle a.txt | head -1"
expect_mode "rg-redirect-out" passthrough "$EXP '$RG' needle a.txt > '$TMP/redir1.out'"
expect_mode "rg-stderr-merged" passthrough "$EXP '$RG' needle a.txt 2>&1 | cat"
expect_mode "rg-subshell" passthrough "x=\$($EXP '$RG' needle a.txt); echo \"\$x\""
expect_out "rg-binary-passthrough" "binary file matches" "env AGS_PASSTHROUGH=1 '$RG' needle bin.dat"

# 7-13: rg machine flags must passthrough under experimental rewrite.
expect_mode "rg-flag-l" passthrough "$EXP '$RG' -l needle a.txt"
expect_mode "rg-flag-c" passthrough "$EXP '$RG' -c needle a.txt"
expect_mode "rg-flag-json" passthrough "$EXP '$RG' --json needle a.txt"
expect_mode "rg-flag-0" passthrough "$EXP '$RG' -0 needle a.txt"
expect_mode "rg-flag-files" passthrough "$EXP '$RG' --files"
expect_mode "rg-flag-vimgrep" passthrough "$EXP '$RG' --vimgrep needle a.txt"
expect_mode "rg-flag-q" passthrough "$EXP '$RG' -q needle a.txt"

# 14-15: exit codes preserved.
expect_rc "rg-empty-match-rc1" 1 "$EXP '$RG' zzznomatch a.txt"
expect_rc "rg-bad-regex-rc2" 2 "env AGS_PASSTHROUGH=1 '$RG' '[' a.txt"

# 16-19: passthrough and experimental rewrite env gating.
expect_mode "rg-passthrough-env-priority" passthrough "env AGS_PASSTHROUGH=1 AGS_EXP_REWRITE=1 AGS_AGENT_CALL=1 '$RG' needle a.txt"
expect_mode "rg-exp1-no-agent-call" passthrough "env AGS_EXP_REWRITE=1 '$RG' needle a.txt"
expect_mode "rg-exp0-default-rewrite" ags "env AGS_EXP_REWRITE=0 '$RG' needle a.txt"
expect_mode "rg-exp1-agent-safe-rewrite" ags "$EXP '$RG' needle a.txt"

# 20: rg filenames with spaces and quotes under rewrite.
if pty_run "$EXP '$RG' needle 'space name.txt'" > "$TMP/f1.out" 2>&1 &&
   pty_run "$EXP '$RG' needle \"quote'file.txt\"" > "$TMP/f2.out" 2>&1 &&
   pty_run "$EXP '$RG' needle 'dbl\"file.txt'" > "$TMP/f3.out" 2>&1 &&
   grep -qF 'space name.txt' "$TMP/f1.out" && grep -qF "quote'file.txt" "$TMP/f2.out" && grep -qF 'dbl"file.txt' "$TMP/f3.out"; then
    pass "rg-filenames-spaces-quotes"
else
    fail "rg-filenames-spaces-quotes"
fi

# 21-24: fd pipeline / redirect / subshell.
expect_mode "fd-pipe-wc" passthrough "$EXP '$FD' a.txt | wc -l"
expect_mode "fd-redirect-out" passthrough "$EXP '$FD' a.txt > '$TMP/redir2.out'"
expect_mode "fd-stderr-merged" passthrough "$EXP '$FD' a.txt 2>&1 | cat"
expect_mode "fd-subshell" passthrough "x=\$($EXP '$FD' a.txt); echo \"\$x\""

# 25: fd machine flags passthrough.
: > "$LOG"
_fd_machine_ok=1
for _flag in -0 --json -q --files --vimgrep; do
    _out=$(pty_run "$EXP '$FD' $_flag a.txt" 2>&1)
    if ! grep -q "mode=passthrough" "$LOG"; then _fd_machine_ok=0; fi
    : > "$LOG"
done
if [ "$_fd_machine_ok" = 1 ]; then
    pass "fd-machine-flags-passthrough"
else
    fail "fd-machine-flags-passthrough"
fi

# 26-29: fd env gating.
expect_mode "fd-passthrough-env-priority" passthrough "env AGS_PASSTHROUGH=1 AGS_EXP_REWRITE=1 AGS_AGENT_CALL=1 '$FD' a.txt"
expect_mode "fd-exp1-no-agent-call" passthrough "env AGS_EXP_REWRITE=1 '$FD' a.txt"
expect_mode "fd-exp0-default-rewrite" ags "env AGS_EXP_REWRITE=0 '$FD' a.txt"
expect_mode "fd-exp1-agent-safe-rewrite" ags "$EXP '$FD' a.txt"

# 30: fd filenames with spaces and quotes under rewrite.
if pty_run "$EXP '$FD' 'space name'" > "$TMP/d1.out" 2>&1 &&
   pty_run "$EXP '$FD' \"quote'file\"" > "$TMP/d2.out" 2>&1 &&
   pty_run "$EXP '$FD' 'dbl\"file'" > "$TMP/d3.out" 2>&1 &&
   grep -qF 'space name.txt' "$TMP/d1.out" &&
   grep -qF "quote'file.txt" "$TMP/d2.out" &&
   grep -qF 'dbl"file.txt' "$TMP/d3.out"; then
    pass "fd-filenames-spaces-quotes"
else
    fail "fd-filenames-spaces-quotes"
fi

# 31-37: sed shim routing and passthrough.
expect_mode_out "sed-read-range" ags "line2" "$EXP '$SED' -n '2,4p' lines.txt"
expect_mode "sed-in-place-passthrough" passthrough "$EXP '$SED' -i.bak 's/alpha/omega/' sedcopy.txt"
expect_mode "sed-substitute-passthrough" passthrough "$EXP '$SED' 's/line/row/' lines.txt"
expect_mode "sed-pipe-passthrough" passthrough "$EXP '$SED' -n '2,4p' lines.txt | wc -l"
expect_mode "sed-passthrough-env-priority" passthrough "env AGS_PASSTHROUGH=1 AGS_EXP_REWRITE=1 AGS_AGENT_CALL=1 '$SED' -n '2,4p' lines.txt"
expect_mode "sed-reverse-range-passthrough" passthrough "$EXP '$SED' -n '4,2p' lines.txt"
expect_mode "sed-stdout-not-tty-passthrough" passthrough "$EXP '$SED' -n '2,4p' lines.txt > '$TMP/sed.out'"

# 38-45: cat shim routing and passthrough.
expect_mode "cat-small-passthrough" passthrough "$EXP '$CAT' lines.txt"
expect_mode "cat-large-routed-to-ags" ags "$EXP '$CAT' big.txt"
expect_mode "cat-flag-n-passthrough" passthrough "$EXP '$CAT' -n lines.txt"
expect_mode "cat-flag-v-passthrough" passthrough "$EXP '$CAT' -v lines.txt"
expect_mode "cat-multi-file-passthrough" passthrough "$EXP '$CAT' lines.txt big.txt"
expect_mode "cat-pipe-passthrough" passthrough "$EXP '$CAT' lines.txt | wc -l"
expect_mode "cat-passthrough-env-priority" passthrough "env AGS_PASSTHROUGH=1 AGS_EXP_REWRITE=1 AGS_AGENT_CALL=1 '$CAT' big.txt"
expect_mode "cat-stdout-not-tty-passthrough" passthrough "$EXP '$CAT' big.txt > '$TMP/cat.out'"

# 46-48: non-TTY agent harness simple calls still rewrite when EXP rewrite is off.
: > "$LOG"
env AGS_AGENT_CALL=1 AGS_EXP_REWRITE=0 "$RG" needle a.txt > "$TMP/nt-rg.out" 2>&1
if grep -q "mode=ags" "$LOG"; then pass "rg-agent-call-nontty-rewrite"; else fail "rg-agent-call-nontty-rewrite log=$(cat "$LOG" 2>/dev/null)"; fi
: > "$LOG"
env AGS_AGENT_CALL=1 AGS_EXP_REWRITE=0 "$SED" -n '2,4p' lines.txt > "$TMP/nt-sed.out" 2>&1
if grep -q "mode=ags" "$LOG"; then pass "sed-agent-call-nontty-rewrite"; else fail "sed-agent-call-nontty-rewrite log=$(cat "$LOG" 2>/dev/null)"; fi
: > "$LOG"
env AGS_AGENT_CALL=1 AGS_EXP_REWRITE=0 "$CAT" big.txt > "$TMP/nt-cat.out" 2>&1
if grep -q "mode=ags" "$LOG"; then pass "cat-agent-call-nontty-rewrite"; else fail "cat-agent-call-nontty-rewrite log=$(cat "$LOG" 2>/dev/null)"; fi

TOTAL=$((PASS + FAIL))
echo "v3 rewrite torture: $PASS/$TOTAL passed"
if [ "$FAIL" -eq 0 ] && [ "$TOTAL" -ge 40 ]; then
    exit 0
fi
exit 1
