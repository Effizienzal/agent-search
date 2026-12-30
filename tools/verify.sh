#!/bin/sh
set -eu

ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
BIN="${AGS_BIN:-$ROOT/agent-search}"
SHA="$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo unknown)"
FAIL=0

fail() {
    echo "FAIL: $*" >&2
    FAIL=1
}

pass() {
    echo "OK: $*"
}

if [ ! -x "$BIN" ]; then
    echo "FAIL: binary not executable at $BIN (run: blood build agent_search.main -o ./agent-search)" >&2
    echo "exit=2 commit=$SHA"
    exit 2
fi

# 1. Compiled binaries must not be tracked in git.
if git -C "$ROOT" ls-files --error-unmatch agent-search >/dev/null 2>&1 || \
   git -C "$ROOT" ls-files --error-unmatch ags >/dev/null 2>&1; then
    fail "compiled binary tracked in git index"
else
    pass "no compiled binaries tracked in git"
fi

# 2. Verify blood.lock pins 40-hex compiler commit + probe harness/output hashes and live probe output.
if python3 - "$ROOT" <<'PY'
import hashlib, pathlib, re, subprocess, sys

root = pathlib.Path(sys.argv[1])
lock = (root / "blood.lock").read_text(encoding="utf-8")

m_commit = re.search(r'compiler\s*=\s*\{[^}]*commit\s*=\s*"([0-9a-f]{40})"', lock)
if not m_commit:
    sys.exit("blood.lock missing 40-hex compiler commit hash")

m_harness = re.search(r'harness\s*=\s*"([^"]+)"', lock)
m_hsha = re.search(r'harness_sha256\s*=\s*"([0-9a-f]{64})"', lock)
m_output = re.search(r'output\s*=\s*"([^"]+)"', lock)
m_osha = re.search(r'output_sha256\s*=\s*"([0-9a-f]{64})"', lock)
if not (m_harness and m_hsha and m_output and m_osha):
    sys.exit("blood.lock missing probe harness/output path or sha256")

def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()

h_path = root / m_harness.group(1)
o_path = root / m_output.group(1)
if not h_path.is_file() or not o_path.is_file():
    sys.exit("blood.lock probe file missing on disk")

actual_h = sha256_bytes(h_path.read_bytes())
if actual_h != m_hsha.group(1):
    sys.exit(f"harness_sha256 mismatch: lock={m_hsha.group(1)} actual={actual_h}")

actual_o = sha256_bytes(o_path.read_bytes())
if actual_o != m_osha.group(1):
    sys.exit(f"output_sha256 mismatch: lock={m_osha.group(1)} actual={actual_o}")

proc = subprocess.run(["sh", str(h_path)], cwd=str(h_path.parent), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
if proc.returncode != 0:
    sys.exit(f"probe exited {proc.returncode}: {proc.stderr.decode('utf-8', 'replace')}")
live_o = sha256_bytes(proc.stdout)
if live_o != m_osha.group(1):
    sys.exit(f"live probe output_sha256 mismatch: lock={m_osha.group(1)} live={live_o}")
PY
then
    pass "blood.lock compiler commit and probe hashes verified"
else
    fail "blood.lock verification failed"
fi

# 3. Cross-check README.md and --help.
if python3 - "$ROOT" "$BIN" <<'PY'
import pathlib, subprocess, sys

root = pathlib.Path(sys.argv[1])
bin_path = sys.argv[2]
readme = (root / "README.md").read_text(encoding="utf-8")
help_out = subprocess.run([bin_path, "--help"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True).stdout

checks = [
    ("README documents E1 grammar lock", "--render` is locked to `grammar`" in readme),
    ("--help advertises --render grammar", "--render grammar" in help_out),
    ("README uses 'respects' ignore wording", "respects .gitignore/.ignore/.agent-searchignore/.gitattributes" in readme),
    ("README avoids 'ignores .gitignore' inversion", "ignores .gitignore" not in readme),
    ("README avoids '--type blood' example", "--type blood" not in readme),
    ("README tags graph and mcp as [optional]", "# [optional] Structural CodeGraph" in readme and "# [optional] Stdio MCP" in readme),
    ("README notes native CLI preferred over mcp", "Prefer the native CLI when shell or Code Mode is available." in readme),
    ("README specifies --metadata for ;meta=", "`--metadata`" in readme and ";meta=..." in readme),
    ("README specifies trailing meta record for schema", 'schema:"1.0.3"' in readme and '"type":"meta"' in readme),
    ("README documents # cliffs: on stderr", "# cliffs:" in readme and "stderr" in readme),
    ("README documents exit codes 0/1/2", "## Exit codes" in readme and "`0`:" in readme and "`1`:" in readme and "`2`:" in readme),
    ("README documents pre-alpha and find provisional", "pre-alpha" in readme and "provisional" in readme),
    ("README documents UNTRUSTED framing", "UNTRUSTED REPOSITORY CONTENT" in readme),
    ("README does not combine --complete-unit and --around", "--complete-unit --around" not in readme),
    ("README has default-skip / non-goal box", "What `ags` skips by default & non-goals" in readme and "Explicit non-goals" in readme),
    ("README has 4-question License & Telemetry FAQ", "License & Telemetry FAQ" in readme and "Does `ags` collect telemetry" in readme and "MIT" in readme),
    ("LICENSE is MIT for Effizienzal", (root / "LICENSE").is_file() and "MIT License" in (root / "LICENSE").read_text(encoding="utf-8") and "Effizienzal" in (root / "LICENSE").read_text(encoding="utf-8")),
    ("install scripts present", (root / "install.sh").is_file() and (root / "install.ps1").is_file()),
    ("release workflow present", (root / ".github/workflows/release.yml").is_file()),
]
bad = [name for name, ok in checks if not ok]
if bad:
    for name in bad:
        print(f"  missing/invalid: {name}", file=sys.stderr)
    sys.exit(1)
PY
then
    pass "README.md / --help contracts verified"
else
    fail "README.md / --help contract check failed"
fi

# 4. Execute README Quick Start commands against a self-contained temp fixture.
TMP="$(mktemp -d)"
CACHE_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP" "$CACHE_DIR"' EXIT

mkdir -p "$TMP/src"
cat > "$TMP/src/main.ts" <<'EOF'
import { validateSession } from "./auth";

export function parseConfig(raw: string): Record<string, string> {
  // TODO: validate config schema
  const out: Record<string, string> = {};
  for (const line of raw.split("\n")) {
    const idx = line.indexOf("=");
    if (idx > 0) {
      out[line.slice(0, idx).trim()] = line.slice(idx + 1).trim();
    }
  }
  return out;
}

export function runSession(token: string): boolean {
  const cfg = parseConfig("mode=strict");
  if (!cfg.mode) {
    return false;
  }
  return validateSession(token);
}

export function function_helper(): string {
  return "ok";
}

export function sessionExpiry(): number {
  return 3600;
}

function validate(input: string): boolean {
  return input.length > 0;
}

export function main(token: string): boolean {
  if (!validate(token)) {
    return false;
  }
  return runSession(token);
}
EOF

cat > "$TMP/src/auth.ts" <<'EOF'
export function validateSession(token: string): boolean {
  return token.startsWith("tok_");
}
EOF

cat > "$TMP/src/lib.rs" <<'EOF'
pub fn parse_args(args: &[&str]) -> usize {
    args.len()
}
EOF

cat > "$TMP/paths.txt" <<'EOF'
src/main.ts:1-10
src/auth.ts:1-3
EOF

git -C "$TMP" init -q
git -C "$TMP" config user.email "verify@local"
git -C "$TMP" config user.name "Verify"
git -C "$TMP" add .
git -C "$TMP" commit -q -m "fixture"
printf '// TODO: session expiry check\n' >> "$TMP/src/auth.ts"

run_expect() {
    expected="$1"
    label="$2"
    shift 2
    set +e
    (cd "$TMP" && "$@") >"$TMP/.out" 2>"$TMP/.err"
    rc=$?
    set -e
    if [ "$rc" -ne "$expected" ]; then
        fail "$label (expected exit $expected, got $rc): $(head -n 2 "$TMP/.err")"
    else
        pass "$label (exit $rc)"
    fi
}

run_expect 0 "grep validateSession" "$BIN" grep "validateSession" --cache-dir "$CACHE_DIR"
run_expect 0 "grep -E fn\\s+parse --type rust --snippet" "$BIN" grep -E "fn\s+parse" --type rust --snippet --cache-dir "$CACHE_DIR"
run_expect 0 "grep -E function\\s+validate --type ts --snippet" "$BIN" grep -E "function\s+validate" --type ts --snippet --cache-dir "$CACHE_DIR"
run_expect 0 "grep -e validateSession -e parseConfig" "$BIN" grep -e "validateSession" -e "parseConfig" --cache-dir "$CACHE_DIR"
run_expect 0 "glob **/*.ts --depth ..3" "$BIN" glob "**/*.ts" --depth ..3 --cache-dir "$CACHE_DIR"
run_expect 0 "glob --tree-summary" "$BIN" glob --tree-summary --cache-dir "$CACHE_DIR"
run_expect 0 "glob --tree-summary --tokens" "$BIN" glob --tree-summary --tokens --cache-dir "$CACHE_DIR"
run_expect 0 "read src/main.ts:10-40" "$BIN" read src/main.ts:10-40 --cache-dir "$CACHE_DIR"
run_expect 0 "read src/main.ts:15 --complete-unit" "$BIN" read src/main.ts:15 --complete-unit --cache-dir "$CACHE_DIR"
run_expect 0 "read src/main.ts:15 --around 2" "$BIN" read src/main.ts:15 --around 2 --cache-dir "$CACHE_DIR"
run_expect 0 "read src/main.ts --outline" "$BIN" read src/main.ts --outline --cache-dir "$CACHE_DIR"
run_expect 2 "read without :LINE rejected" "$BIN" read src/main.ts --complete-unit --cache-dir "$CACHE_DIR"
run_expect 0 "read --stdin < paths.txt" sh -c "'$BIN' read --stdin --cache-dir '$CACHE_DIR' < paths.txt"
run_expect 0 "find session expiry --type ts" "$BIN" find session expiry --type ts --cache-dir "$CACHE_DIR"
run_expect 0 "find --content TODO --changed" "$BIN" find --content "TODO" --changed --cache-dir "$CACHE_DIR"
run_expect 0 "cache status" "$BIN" cache status --cache-dir "$CACHE_DIR"
# Fresh temp cache has no entries older than 30 days, so exhaustive zero removed exits 1.
run_expect 1 "cache prune --max-age-days 30 (nothing aged out)" "$BIN" cache prune --max-age-days 30 --cache-dir "$CACHE_DIR"
run_expect 0 "cache clear" "$BIN" cache clear --cache-dir "$CACHE_DIR"
run_expect 0 "graph index" "$BIN" graph index --cache-dir "$CACHE_DIR"
run_expect 0 "graph symbol parse_args" "$BIN" graph symbol parse_args --cache-dir "$CACHE_DIR"
run_expect 0 "graph callers validateSession" "$BIN" graph callers validateSession --cache-dir "$CACHE_DIR"
run_expect 0 "graph impact src/auth.ts" "$BIN" graph impact src/auth.ts --cache-dir "$CACHE_DIR"

# 5. Verify mcp initializes cleanly with valid JSON-RPC 2.0 under env -i.
if (cd "$TMP" && env -i PATH=/usr/bin:/bin "$BIN" mcp <<'EOF'
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"verify","version":"1.0"}}}
EOF
) >"$TMP/.mcp_out" 2>"$TMP/.mcp_err" && \
   python3 -c 'import json,sys; d=json.loads(open(sys.argv[1]).read().strip().splitlines()[0]); assert d["jsonrpc"]=="2.0" and d["id"]==1 and "protocolVersion" in d["result"]' "$TMP/.mcp_out" && \
   [ ! -s "$TMP/.mcp_err" ]; then
    pass "mcp initialize JSON-RPC 2.0 (env -i, clean stderr)"
else
    fail "mcp initialize check failed: err=$(cat "$TMP/.mcp_err")"
fi

# 6. Repo hygiene & /correct enforcers: no hardcoded user-home paths, Blood version sync,
#    blood pkg fetch before check, no raw path interpolation in tests, harness/installer drift.
if python3 - "$ROOT" <<'PY'
import pathlib, re, subprocess, sys

root = pathlib.Path(sys.argv[1])
errors = []

# 6a. No hardcoded machine-local home paths in tooling/scripts.
home_re = re.compile(r'/(?:Users|home)/[^/\s"\')]+')
scan_files = [
    p for d in ("tools", "probes") if (root / d).is_dir()
    for p in sorted((root / d).iterdir())
    if p.is_file() and p.name != "verify.sh"
]
if (root / "install.sh").is_file():
    scan_files.append(root / "install.sh")
if (root / "benchmarks").is_dir():
    scan_files.extend(sorted((root / "benchmarks").glob("*.py")))
    scan_files.extend(sorted((root / "benchmarks").glob("*.sh")))

for p in scan_files:
    try:
        text = p.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        continue
    for lineno, line in enumerate(text.splitlines(), 1):
        if home_re.search(line):
            rel = p.relative_to(root)
            errors.append(f"{rel}:{lineno}: hardcoded user-home path (resolve dynamically or pass via -DREAL_AGS_BIN/env)")

# 6b. Single source of truth for Blood toolchain version + blood pkg fetch before blood check.
lock_text = (root / "blood.lock").read_text(encoding="utf-8")
m_tc = re.search(r'^toolchain\s*=\s*"([^"]+)"', lock_text, re.M)
if not m_tc:
    errors.append("blood.lock: missing toolchain = \"X.Y.Z\" pin")
else:
    tc = m_tc.group(1)
    pkg_text = (root / "package.blood").read_text(encoding="utf-8")
    if f'toolchain: "{tc}"' not in pkg_text:
        errors.append(f"package.blood: toolchain does not match blood.lock ({tc})")
    for wf_rel in (".github/workflows/ci.yml", ".github/workflows/release.yml"):
        wf_path = root / wf_rel
        if not wf_path.is_file():
            errors.append(f"{wf_rel}: missing workflow file")
            continue
        wf = wf_path.read_text(encoding="utf-8")
        if f"BLOOD_VERSION={tc}" not in wf and f"--version {tc}" not in wf:
            errors.append(f"{wf_rel}: Unix Blood installer must pin {tc} (from blood.lock)")
        if f"-Version {tc}" not in wf:
            errors.append(f"{wf_rel}: Windows Blood installer must pin {tc} (from blood.lock)")
        if f'grep -q "{tc}"' not in wf:
            errors.append(f"{wf_rel}: version check must assert {tc} (from blood.lock)")
        idx_fetch = wf.find("blood pkg fetch")
        idx_check = wf.find("blood check")
        if idx_fetch == -1 or idx_check == -1 or idx_fetch > idx_check:
            errors.append(f"{wf_rel}: must run 'blood pkg fetch' before 'blood check'")

# 6c. No raw JSON/TOML interpolation of path-like variables in tests/.
raw_path_re = re.compile(r'\\"\$[A-Za-z_]*(?:root|path|file|dir|cwd)[A-Za-z0-9_]*\\"')
tests_dir = root / "tests"
if tests_dir.is_dir():
    for p in sorted(tests_dir.glob("*_tests.blood")):
        text = p.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), 1):
            if raw_path_re.search(line):
                rel = p.relative_to(root)
                errors.append(f"{rel}:{lineno}: raw path interpolation in JSON/TOML string (use json_str())")

# 6d. Installer CLI drift checks + canonical skill bundle.
if not (root / "skills" / "ags" / "SKILL.md").is_file():
    errors.append("skills/ags/SKILL.md: missing canonical tracked skill file for release archives")

for args, label in (
    (["--help"], "install.sh --help"),
    (["--dry-run"], "install.sh --dry-run"),
    (["--dry-run", "--no-install-skill", "--no-agents-md"], "install.sh --dry-run --no-install-skill --no-agents-md"),
    (["--dry-run", "--install-skill", "--update-agents-md"], "install.sh --dry-run --install-skill --update-agents-md"),
):
    proc = subprocess.run(["sh", str(root / "install.sh"), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        errors.append(f"{label}: exited {proc.returncode}: {proc.stderr.strip()}")
    if "--dry-run" in args:
        if "--no-install-skill" in args and "install_skill: 0" not in proc.stdout:
            errors.append(f"{label}: expected 'install_skill: 0'")
        elif "--no-install-skill" not in args and "install_skill: 1" not in proc.stdout:
            errors.append(f"{label}: expected default 'install_skill: 1'")
        if "--no-agents-md" in args and "agents_md: no" not in proc.stdout:
            errors.append(f"{label}: expected 'agents_md: no'")
        elif "--update-agents-md" in args and "agents_md: yes" not in proc.stdout:
            errors.append(f"{label}: expected 'agents_md: yes'")
        elif "--no-agents-md" not in args and "--update-agents-md" not in args and "agents_md: ask" not in proc.stdout:
            errors.append(f"{label}: expected default 'agents_md: ask'")

if errors:
    sys.exit("\n".join(errors))
PY
then
    pass "hygiene checks (no user-home paths, blood.lock sync, pkg fetch order, test escaping, installer)"
else
    fail "hygiene checks failed"
fi

echo "exit=$FAIL commit=$SHA"
exit "$FAIL"
