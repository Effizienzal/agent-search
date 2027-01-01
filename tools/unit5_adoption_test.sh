#!/bin/sh
# End-to-end verification for unit 5: shims, agent card/harness templates,
# Claude PreToolUse hook, and idempotent install/uninstall.
set -u

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)
TMP=$(mktemp -d "${TMPDIR:-/tmp}/ags-u5.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM
FAIL=0

pass() { echo "OK: $*"; }
fail() { echo "FAIL: $*" >&2; FAIL=1; }

# Resolve/build the ags binary.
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
    echo "FAIL: no ags binary (set AGS_BIN or build ./agent-search)" >&2
    exit 2
fi
export AGS_BIN="$AGS"
pass "using ags binary at $AGS"

SHIM_DIR="$ROOT/tools/shims"
REAL_RG=$(PATH=$(echo "$PATH" | tr ':' '\n' | grep -vxF "$SHIM_DIR" | paste -sd: -) command -v rg 2>/dev/null || true)
REAL_FD=$(PATH=$(echo "$PATH" | tr ':' '\n' | grep -vxF "$SHIM_DIR" | paste -sd: -) command -v fd 2>/dev/null || true)
if [ -z "$REAL_RG" ] || [ -z "$REAL_FD" ]; then
    echo "FAIL: real rg and fd must be installed for passthrough tests" >&2
    exit 2
fi
pass "found real rg and fd for differential tests"

# Test fixtures.
FIX="$TMP/fix"
mkdir -p "$FIX/sub"
printf 'alpha needle\nbeta\n' > "$FIX/a.txt"
printf 'needle gamma\nneedle delta\n' > "$FIX/b.txt"
printf 'sub needle\n' > "$FIX/sub/c.txt"

# Run a command capturing stdout/stderr/rc into prefix files.
run_capture() {
    _prefix=$1; shift
    "$@" </dev/null > "$_prefix.out" 2> "$_prefix.err"
    echo $? > "$_prefix.rc"
}

# Differential: shim passthrough must match real binary byte-for-byte.
check_passthrough() {
    _bin=$1; _shim=$2; _name=$3; shift 3
    # Prepend shim dir to PATH so shim can strip it and find real binary.
    run_capture "$TMP/${_name}.real" env PATH="$PATH" "$_bin" "$@"
    run_capture "$TMP/${_name}.shim" env PATH="$SHIM_DIR:$PATH" AGS_PASSTHROUGH="${PASS_ENV:-}" "$_shim" "$@"
    if cmp -s "$TMP/${_name}.real.out" "$TMP/${_name}.shim.out" &&
       cmp -s "$TMP/${_name}.real.err" "$TMP/${_name}.shim.err" &&
       [ "$(cat "$TMP/${_name}.real.rc")" = "$(cat "$TMP/${_name}.shim.rc")" ]; then
        pass "$_name passthrough byte-for-byte (rc=$(cat "$TMP/${_name}.shim.rc"))"
    else
        fail "$_name passthrough mismatch: real rc=$(cat "$TMP/${_name}.real.rc") shim rc=$(cat "$TMP/${_name}.shim.rc")"
    fi
}

# 1. Passthrough cases (stdin is not a tty in tests, and explicit env/flags).
cd "$FIX"
PASS_ENV=1 check_passthrough "$REAL_RG" "$SHIM_DIR/rg" rg_env needle a.txt
PASS_ENV= check_passthrough "$REAL_RG" "$SHIM_DIR/rg" rg_list -l needle a.txt
PASS_ENV= check_passthrough "$REAL_RG" "$SHIM_DIR/rg" rg_count -c needle a.txt
# --json includes a nondeterministic elapsed_time stat; compare everything else.
run_capture "$TMP/rg_json.real" env PATH="$PATH" "$REAL_RG" --json needle a.txt
run_capture "$TMP/rg_json.shim" env PATH="$SHIM_DIR:$PATH" AGS_PASSTHROUGH= "$SHIM_DIR/rg" --json needle a.txt
for _side in real shim; do
    sed -e 's/"nanos":[0-9]*/"nanos":0/g' \
        -e 's/"secs":[0-9]*/"secs":0/g' \
        -e 's/"human":"[0-9.]*s"/"human":"0s"/g' \
        "$TMP/rg_json.$_side.out" > "$TMP/rg_json.$_side.norm"
done
if cmp -s "$TMP/rg_json.real.norm" "$TMP/rg_json.shim.norm" &&
   cmp -s "$TMP/rg_json.real.err" "$TMP/rg_json.shim.err" &&
   [ "$(cat "$TMP/rg_json.real.rc")" = "$(cat "$TMP/rg_json.shim.rc")" ]; then
    pass "rg_json --json passthrough (rc=$(cat "$TMP/rg_json.shim.rc"))"
else
    fail "rg_json --json passthrough mismatch"
fi
PASS_ENV= check_passthrough "$REAL_RG" "$SHIM_DIR/rg" rg_replace -r X needle a.txt
PASS_ENV= check_passthrough "$REAL_RG" "$SHIM_DIR/rg" rg_only -o 'ne[a-z]+' a.txt
PASS_ENV= check_passthrough "$REAL_RG" "$SHIM_DIR/rg" rg_replace_long --replace X needle a.txt
PASS_ENV= check_passthrough "$REAL_RG" "$SHIM_DIR/rg" rg_encoding --encoding utf-8 needle a.txt
PASS_ENV= check_passthrough "$REAL_RG" "$SHIM_DIR/rg" rg_regex -E 'ne+dle' a.txt
PASS_ENV= check_passthrough "$REAL_RG" "$SHIM_DIR/rg" rg_nomatch zzzz a.txt
PASS_ENV= check_passthrough "$REAL_RG" "$SHIM_DIR/rg" rg_badflag --definitely-unknown a.txt
PASS_ENV= check_passthrough "$REAL_FD" "$SHIM_DIR/fd" fd_zero -0 a.txt
PASS_ENV= check_passthrough "$REAL_FD" "$SHIM_DIR/fd" fd_json --json a.txt
PASS_ENV= check_passthrough "$REAL_FD" "$SHIM_DIR/fd" fd_badflag --definitely-unknown
PASS_ENV= check_passthrough "$REAL_FD" "$SHIM_DIR/fd" fd_nomatch zzzz

# Stdin-not-a-tty forces passthrough: feed stdin and compare.
printf 'needle stdin\n' > "$TMP/stdin.txt"
sh "$SHIM_DIR/rg" needle "$TMP/stdin.txt" < "$TMP/stdin.txt" > "$TMP/stdin.shim.out" 2> "$TMP/stdin.shim.err" || true
"$REAL_RG" needle "$TMP/stdin.txt" < "$TMP/stdin.txt" > "$TMP/stdin.real.out" 2> "$TMP/stdin.real.err" || true
if cmp -s "$TMP/stdin.shim.out" "$TMP/stdin.real.out" && cmp -s "$TMP/stdin.shim.err" "$TMP/stdin.real.err"; then
    pass "stdin not a tty -> passthrough byte-for-byte"
else
    fail "stdin passthrough mismatch"
fi

# 2. Routed mode under a tty: AGS_SHIM_LOG records ags calls.
LOG="$TMP/shim.log"
: > "$LOG"
export AGS_SHIM_LOG="$LOG"
pty_run() {
    python3 - "$@" <<'PY'
import os, pty, sys
argv = sys.argv[1:]
pid, fd = pty.fork()
if pid == 0:
    os.execv(argv[0], argv)
try:
    while True:
        try:
            data = os.read(fd, 4096)
        except OSError:
            break
        if not data:
            break
finally:
    os.close(fd)
_, status = os.waitpid(pid, 0)
sys.exit(os.waitstatus_to_exitcode(status))
PY
}
if pty_run "$SHIM_DIR/rg" -n needle a.txt > "$TMP/route_rg.out" 2>&1; then
    if grep -q 'shim=rg mode=ags' "$LOG"; then
        pass "rg shim routed simple call to ags grep under tty"
    else
        fail "AGS_SHIM_LOG missing routed rg entry: $(cat "$LOG")"
    fi
else
    fail "routed rg shim exited non-zero: $(cat "$TMP/route_rg.out")"
fi
if pty_run "$SHIM_DIR/fd" a.txt > "$TMP/route_fd.out" 2>&1; then
    if grep -q 'shim=fd mode=ags' "$LOG"; then
        pass "fd shim routed simple call to ags glob under tty"
    else
        fail "AGS_SHIM_LOG missing routed fd entry: $(cat "$LOG")"
    fi
else
    fail "routed fd shim exited non-zero: $(cat "$TMP/route_fd.out")"
fi

# 3. Claude PreToolUse hook.
HOOK="$ROOT/tools/harnesses/claude/pretool_bash_ags.sh"
check_hook() {
    _name=$1; _cmd=$2; _expect=$3
    _json=$(python3 -c 'import json,sys; print(json.dumps({"tool_name":"Bash","tool_input":{"command":sys.argv[1]}}))' "$_cmd")
    _out=$(printf '%s' "$_json" | "$HOOK")
    _rc=$?
    if [ "$_rc" -ne 0 ]; then
        fail "$_name hook exited $_rc"
        return
    fi
    if [ "$_expect" = "untouched" ]; then
        if [ -z "$_out" ]; then pass "$_name hook leaves complex command untouched"; else fail "$_name hook unexpectedly rewrote: $_out"; fi
        return
    fi
    if printf '%s' "$_out" | python3 -c '
import json,sys
d=json.load(sys.stdin)
h=d["hookSpecificOutput"]
assert h["hookEventName"]=="PreToolUse"
assert h["permissionDecision"]=="ask"
assert h["updatedInput"]["command"].startswith(sys.argv[1])
' "$_expect"; then
        pass "$_name hook rewrites to $_expect with permissionDecision=ask"
    else
        fail "$_name hook bad output: $_out"
    fi
}
check_hook simple_rg 'rg needle a.txt' 'ags grep '
check_hook simple_find 'find . -name "*.txt"' 'ags find '
check_hook simple_fd 'fd txt' 'ags glob '
check_hook piped 'rg needle . | head -1' untouched
check_hook redirected 'rg needle . > out.txt' untouched
check_hook chained 'rg needle . && echo yes' untouched
check_hook semicolon 'grep needle a.txt; echo done' untouched

# Regression: find/fd flag rewrites.
hook_cmd() {
    _cmd=$1
    _json=$(python3 -c 'import json,sys; print(json.dumps({"tool_name":"Bash","tool_input":{"command":sys.argv[1]}}))' "$_cmd")
    printf '%s' "$_json" | "$HOOK" | python3 -c 'import json,sys
s=sys.stdin.read()
print("" if not s.strip() else json.loads(s)["hookSpecificOutput"]["updatedInput"]["command"])'
}
_re=$(hook_cmd 'find . -type f -name "*.txt"')
case "$_re" in
    "ags find "*) _ok=1 ;;
    *) _ok=0 ;;
esac
case "$_re" in *--type*) _ok=0 ;; esac
if [ "$_ok" = 1 ]; then
    pass "find -type f rewrites to ags find without --type file"
    _args=${_re#ags }
    _out=$(cd "$FIX" && eval "\"\$AGS\" $_args" 2>&1)
    _rc=$?
    if [ "$_rc" -eq 0 ] && printf '%s' "$_out" | grep -q 'a\.txt' &&
       printf '%s' "$_out" | grep -q 'b\.txt' &&
       printf '%s' "$_out" | grep -q 'c\.txt'; then
        pass "rewritten find -type f command matches .txt files in fixture"
    else
        fail "rewritten find -type f command failed (rc=$_rc): $_out"
    fi
else
    fail "find -type f bad rewrite: $_re"
fi
check_hook find_type_d 'find . -type d' untouched
check_hook find_maxdepth 'find . -maxdepth 2 -name "*.txt"' 'ags find '
_re=$(hook_cmd 'find . -maxdepth 2 -name "*.txt"')
case "$_re" in *"--depth ..2"*) pass "find -maxdepth 2 rewrites to --depth ..2" ;; *) fail "find -maxdepth 2 bad rewrite: $_re" ;; esac
_re=$(hook_cmd 'find . -mindepth 1 -maxdepth 2 -name "*.txt"')
case "$_re" in *"--depth 1..2"*) pass "find -mindepth 1 -maxdepth 2 rewrites to --depth 1..2" ;; *) fail "find depth range bad rewrite: $_re" ;; esac
_re=$(hook_cmd 'fd -e txt')
case "$_re" in
    *"--ext txt"*) case "$_re" in *" -e "*|-e) fail "fd -e not mapped away: $_re" ;; *) pass "fd -e txt rewrites to --ext txt" ;; esac ;;
    *) fail "fd -e txt bad rewrite: $_re" ;;
esac
check_hook fd_type_d 'fd -t d' untouched
# Non-Bash tool must be ignored.
_nonbash=$(printf '%s' '{"tool_name":"Read","tool_input":{"command":"rg x ."}}' | "$HOOK")
if [ -z "$_nonbash" ]; then pass "hook ignores non-Bash tools"; else fail "hook acted on non-Bash tool: $_nonbash"; fi

# 4. install/uninstall restores exact original directory state.
python3 - "$ROOT" "$TMP" <<'PY'
import hashlib, json, os, stat, subprocess, sys

root, tmp = sys.argv[1], sys.argv[2]
installer = os.path.join(root, "tools", "install_harnesses.sh")

def snap(d):
    r = {}
    if not os.path.exists(d):
        return None
    for base, dirs, files in os.walk(d):
        dirs.sort(); files.sort()
        rel = os.path.relpath(base, d)
        for name in dirs:
            p = os.path.join(rel, name) if rel != "." else name
            r["D:" + p] = ""
        for name in files:
            p = os.path.join(rel, name) if rel != "." else name
            fp = os.path.join(base, name)
            st = os.lstat(fp)
            with open(fp, "rb") as fh:
                h = hashlib.sha256(fh.read()).hexdigest()
            r["F:" + p] = "%o:%s" % (stat.S_IMODE(st.st_mode), h)
    return r

# 4a. Fresh target directory: install creates, uninstall removes entirely.
fresh = os.path.join(tmp, "fresh-target")
subprocess.run([installer, "--install", "--target-dir", fresh], check=True, stdout=subprocess.DEVNULL)
for rel in ["bin/rg", "bin/fd", "harnesses/AGENT_CARD.md",
            "harnesses/opencode/ags-override.ts", "harnesses/pi/ags-override.ts",
            "harnesses/claude/pretool_bash_ags.sh"]:
    p = os.path.join(fresh, rel)
    assert os.path.isfile(p), "missing installed file " + rel
for rel in ["bin/rg", "bin/fd", "harnesses/claude/pretool_bash_ags.sh"]:
    assert os.access(os.path.join(fresh, rel), os.X_OK), "not executable " + rel
# Idempotent re-install.
subprocess.run([installer, "--install", "--target-dir", fresh], check=True, stdout=subprocess.DEVNULL)
subprocess.run([installer, "--uninstall", "--target-dir", fresh], check=True, stdout=subprocess.DEVNULL)
assert not os.path.exists(fresh), "fresh target not removed after uninstall"
print("PASS fresh-install-uninstall")

# 4b. Pre-existing target with original files: exact state restored.
pre = os.path.join(tmp, "pre-target")
os.makedirs(os.path.join(pre, "bin"))
os.makedirs(os.path.join(pre, "keepdir"))
with open(os.path.join(pre, "bin", "rg"), "w") as fh:
    fh.write("ORIGINAL-RG\n")
os.chmod(os.path.join(pre, "bin", "rg"), 0o755)
with open(os.path.join(pre, "keep.txt"), "w") as fh:
    fh.write("keep me\n")
with open(os.path.join(pre, "keepdir", "nested.txt"), "w") as fh:
    fh.write("nested\n")
before = snap(pre)
subprocess.run([installer, "--install", "--target-dir", pre], check=True, stdout=subprocess.DEVNULL)
with open(os.path.join(pre, "bin", "rg"), "r") as fh:
    assert "ORIGINAL-RG" not in fh.read(), "install did not replace bin/rg"
assert os.path.isfile(os.path.join(pre, "keep.txt")), "install disturbed unrelated file"
subprocess.run([installer, "--uninstall", "--target-dir", pre], check=True, stdout=subprocess.DEVNULL)
after = snap(pre)
assert before == after, "directory state mismatch:\nbefore=%r\nafter=%r" % (before, after)
print("PASS preexisting-install-uninstall")
PY
if [ $? -eq 0 ]; then
    pass "install/uninstall restored exact original directory state"
else
    fail "install/uninstall state restoration failed"
fi

# 5. Agent card sanity: present, compact (~380 tokens), covers required topics.
CARD="$ROOT/tools/harnesses/AGENT_CARD.md"
if [ -f "$CARD" ]; then
    WORDS=$(wc -w < "$CARD" | tr -d ' ')
    if [ "$WORDS" -ge 120 ] && [ "$WORDS" -le 650 ] &&
       grep -q 'ags grep' "$CARD" && grep -q 'ags read' "$CARD" &&
       grep -q 'ags glob' "$CARD" && grep -q 'ags find' "$CARD" &&
       grep -q 'ags graph' "$CARD" && grep -q 'ags mcp' "$CARD" &&
       grep -q 'tr:true' "$CARD" && grep -q '# cliffs:' "$CARD" &&
       grep -q 'L0' "$CARD" && grep -q 'L3' "$CARD"; then
        pass "agent card covers required topics (${WORDS} words)"
    else
        fail "agent card missing required content (${WORDS} words)"
    fi
else
    fail "missing agent card"
fi

if [ "$FAIL" -eq 0 ]; then
    echo "ALL UNIT5 ADOPTION CHECKS PASSED"
    exit 0
fi
echo "UNIT5 ADOPTION TESTS FAILED" >&2
exit 1
