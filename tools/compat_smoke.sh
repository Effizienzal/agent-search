#!/bin/sh
set -eu

ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
BIN="${AGS_BIN:-$ROOT/agent-search}"
FAIL=0
WITH_E8=0

for arg in "$@"; do
    case "$arg" in
        --with-e8) WITH_E8=1 ;;
        *)
            echo "FAIL: unknown argument: $arg" >&2
            exit 2
            ;;
    esac
done

fail() {
    echo "FAIL: $*"
    FAIL=1
}

pass() {
    echo "OK: $*"
}

if [ ! -x "$BIN" ]; then
    echo "FAIL: binary not executable at $BIN (run: blood build agent_search.main -o ./agent-search)" >&2
    exit 2
fi

TMP="$(mktemp -d)"
CACHE_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP" "$CACHE_DIR"' EXIT

mkdir -p "$TMP/src"
cat > "$TMP/src/main.ts" <<'EOF'
import { validateSession } from "./auth";

export function parseConfig(raw: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const line of raw.split("\n")) {
    const idx = line.indexOf("=");
    if (idx > 0) {
      out[line.slice(0, idx).trim()] = line.slice(idx + 1).trim();
    }
  }
  return out;
}

export function caller(token: string): boolean {
  unknownHelper();
  return token.length > 0;
}
EOF

cat > "$TMP/src/auth.ts" <<'EOF'
export function validateSession(token: string): boolean {
  return token.startsWith("tok_");
}
EOF

git -C "$TMP" init -q 2>/dev/null || true

# 1. Pipe-mode TSV determinism, meta line, and graph --quiet cliffs honesty.
if (cd "$ROOT" && "$BIN" grep "validateSession" --format tsv --cache-dir "$CACHE_DIR" \
        >"$TMP/tsv1.out" 2>"$TMP/tsv1.err"); then
    if (cd "$ROOT" && "$BIN" grep "validateSession" --format tsv --cache-dir "$CACHE_DIR" \
            >"$TMP/tsv2.out" 2>"$TMP/tsv2.err"); then
        if cmp -s "$TMP/tsv1.out" "$TMP/tsv2.out"; then
            pass "tsv stdout byte-identical across runs"
        else
            fail "tsv stdout differs between runs"
        fi
    else
        fail "second tsv grep failed"
    fi
    if [ -s "$TMP/tsv1.err" ] && head -n 1 "$TMP/tsv1.err" | grep -q '^# meta: {'; then
        pass "tsv stderr starts with '# meta: {'"
    else
        fail "tsv stderr does not start with '# meta: {'"
    fi
else
    fail "first tsv grep failed"
fi

if (cd "$TMP" && "$BIN" graph index --cache-dir "$CACHE_DIR" >/dev/null 2>&1); then
    set +e
    (cd "$TMP" && "$BIN" graph callees caller --format tsv --quiet --cache-dir "$CACHE_DIR" \
        >"$TMP/callees.out" 2>"$TMP/callees.err")
    rc=$?
    set -e
    if [ "$rc" -ne 1 ]; then
        fail "graph callees unresolved expected exit 1, got $rc"
    elif grep -q '^# meta: {' "$TMP/callees.err" && \
         grep -q '^# cliffs: {' "$TMP/callees.err"; then
        pass "graph callees --quiet preserves '# meta:' and '# cliffs:' on stderr (exit 1)"
    else
        fail "graph callees --quiet missing '# meta:' or '# cliffs:' on stderr"
    fi
else
    fail "graph index failed"
fi

# 2. JSONL trailing meta record carries schema 1.0.3; result rows do not.
if (cd "$ROOT" && "$BIN" grep "validateSession" --format jsonl --cache-dir "$CACHE_DIR" \
        >"$TMP/out.jsonl" 2>"$TMP/jsonl.err"); then
    if python3 - "$TMP/out.jsonl" <<'PY'
import json, sys
rows = [json.loads(line) for line in open(sys.argv[1], encoding="utf-8") if line.strip()]
assert rows, "no JSONL rows"
last = rows[-1]
assert last.get("type") == "meta", f"last row type={last.get('type')!r}"
assert last.get("schema") == "1.0.3", f"last row schema={last.get('schema')!r}"
for row in rows[:-1]:
    assert "schema" not in row, f"non-meta row carries schema: {row}"
PY
    then
        pass "jsonl schema 1.0.3 only on trailing meta record"
    else
        fail "jsonl schema placement check failed"
    fi
else
    fail "jsonl grep failed"
fi

# 3. --metadata gates ;meta= in text format.
if (cd "$TMP" && "$BIN" grep "validateSession" --format text --cache-dir "$CACHE_DIR" \
        >"$TMP/text.out" 2>/dev/null) && \
   (cd "$TMP" && "$BIN" grep "validateSession" --format text --metadata --cache-dir "$CACHE_DIR" \
        >"$TMP/text_meta.out" 2>/dev/null); then
    if grep -q ';meta=' "$TMP/text.out"; then
        fail "text format without --metadata unexpectedly contains ;meta="
    elif grep -q ';meta=bytes=' "$TMP/text_meta.out"; then
        pass "--metadata gates ;meta=bytes= in text format"
    else
        fail "text format with --metadata missing ;meta=bytes="
    fi
else
    fail "text format grep failed"
fi

# 4. ags mcp works under env -i with clean stderr.
(cd "$TMP" && env -i PATH=/usr/bin:/bin "$BIN" mcp >"$TMP/mcp.out" 2>"$TMP/mcp.err") <<'EOF' || true
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"compat-smoke","version":"1.0"}}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}
EOF
if python3 - "$TMP/mcp.out" <<'PY'
import json, sys
lines = [line for line in open(sys.argv[1], encoding="utf-8").read().splitlines() if line.strip()]
assert len(lines) >= 2, f"expected 2 response lines, got {len(lines)}"
rows = [json.loads(line) for line in lines]
for row in rows:
    assert row.get("jsonrpc") == "2.0", f"not jsonrpc 2.0: {row}"
ids = [row.get("id") for row in rows]
assert ids == [1, 2], f"unexpected ids: {ids}"
assert "protocolVersion" in rows[0].get("result", {}), "initialize missing protocolVersion"
assert any(t.get("name") == "grep" for t in rows[1].get("result", {}).get("tools", [])), "tools/list missing grep"
PY
then
    if [ ! -s "$TMP/mcp.err" ]; then
        pass "mcp under env -i emits JSON-RPC 2.0 responses with empty stderr"
    else
        fail "mcp under env -i wrote to stderr: $(head -n 2 "$TMP/mcp.err")"
    fi
else
    fail "mcp under env -i response validation failed"
fi

# 5. Exit-code contract: 0 hit, 1 exhaustive zero, 2 errors.
check_rc() {
    expected="$1"
    label="$2"
    shift 2
    set +e
    (cd "$TMP" && "$@") >"$TMP/case.out" 2>"$TMP/case.err"
    rc=$?
    set -e
    if [ "$rc" -ne "$expected" ]; then
        fail "$label (expected exit $expected, got $rc): $(head -n 2 "$TMP/case.err")"
    else
        pass "$label (exit $rc)"
    fi
}

check_rc 0 "exit 0: grep hit" "$BIN" grep "validateSession" --cache-dir "$CACHE_DIR"
check_rc 1 "exit 1: grep exhaustive zero" "$BIN" grep "ZZZ_NO_MATCH_999" --cache-dir "$CACHE_DIR"
check_rc 2 "exit 2: read missing :LINE" "$BIN" read src/main.ts --complete-unit --cache-dir "$CACHE_DIR"
check_rc 2 "exit 2: read --complete-unit with --around" "$BIN" read src/main.ts:15 --complete-unit --around 2 --cache-dir "$CACHE_DIR"
check_rc 2 "exit 2: grep --root / PATH_ESCAPE" "$BIN" grep "x" --root / --cache-dir "$CACHE_DIR"
if grep -q 'PATH_ESCAPE' "$TMP/case.err"; then
    pass "PATH_ESCAPE diagnostic reported"
else
    fail "PATH_ESCAPE diagnostic missing"
fi

# 6. Optional E8 honesty suites.
if [ "$WITH_E8" -eq 1 ]; then
    if (cd "$ROOT" && blood test -k e8) >"$TMP/e8.out" 2>&1; then
        pass "blood test -k e8"
    else
        fail "blood test -k e8: $(tail -n 5 "$TMP/e8.out")"
    fi
else
    pass "blood test -k e8 skipped (pass --with-e8 to run)"
fi

if [ "$FAIL" -ne 0 ]; then
    echo "compat_smoke failed"
    exit 1
fi
echo "compat_smoke passed"
exit 0
