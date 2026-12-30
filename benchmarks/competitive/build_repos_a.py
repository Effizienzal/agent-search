#!/usr/bin/env python3
"""Deterministic benchmark repos and ground-truth oracles for T1.1..T3.4."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

CAT1 = "Category 1: Precision Code Localization & Multi-File Triage"
CAT2 = "Category 2: Exact & Context-Aware Source Retrieval"
CAT3 = "Category 3: Structural Navigation, Callers & Impact Analysis"

GIT_ENV = {
    "GIT_AUTHOR_NAME": "Benchmark Builder",
    "GIT_AUTHOR_EMAIL": "benchmark@example.invalid",
    "GIT_COMMITTER_NAME": "Benchmark Builder",
    "GIT_COMMITTER_EMAIL": "benchmark@example.invalid",
    "GIT_AUTHOR_DATE": "2026-01-15T12:00:00Z",
    "GIT_COMMITTER_DATE": "2026-01-15T12:00:00Z",
}
BANNED_PROMPT_PATTERNS = [
    r"\bags\b", r"\brg\b", r"\bfd\b", r"\bsg\b", r"\blsp\b",
    r"\bflags?\b", r"--", r"complete unit", r"cliffs", r"spill", r"symbol history",
]
TASK_META = [
    ("T1.1", CAT1, "repo_ts_monorepo", "ts"),
    ("T1.2", CAT1, "repo_go_service", "go"),
    ("T1.3", CAT1, "repo_python_backend", "py"),
    ("T1.4", CAT1, "repo_polyglot_500", "polyglot"),
    ("T2.1", CAT2, "repo_python_state", "py"),
    ("T2.2", CAT2, "repo_ts_billing", "ts"),
    ("T2.3", CAT2, "repo_ts_encoding", "ts"),
    ("T2.4", CAT2, "repo_ts_oversized", "ts"),
    ("T3.1", CAT3, "repo_ts_graph", "ts"),
    ("T3.2", CAT3, "repo_py_collision", "py"),
    ("T3.3", CAT3, "repo_py_dynamic", "py"),
    ("T3.4", CAT3, "repo_go_path", "go"),
]


def _run_git(repo: Path, args: list[str]) -> str:
    env = os.environ.copy()
    env.update(GIT_ENV)
    proc = subprocess.run(
        ["git", *args], cwd=repo, env=env, capture_output=True, text=True, check=True
    )
    return proc.stdout.strip()


def _commit(repo: Path) -> str:
    _run_git(repo, ["init", "-q"])
    _run_git(repo, ["config", "user.name", GIT_ENV["GIT_AUTHOR_NAME"]])
    _run_git(repo, ["config", "user.email", GIT_ENV["GIT_AUTHOR_EMAIL"]])
    _run_git(repo, ["config", "commit.gpgsign", "false"])
    _run_git(repo, ["add", "-A"])
    _run_git(repo, ["-c", "commit.gpgsign=false", "commit", "-q", "-m", "Initial commit"])
    sha = _run_git(repo, ["rev-parse", "HEAD"])
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise AssertionError(f"bad commit sha: {sha}")
    return sha


def _write(repo: Path, files: dict[str, str | bytes]) -> None:
    for rel, data in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, bytes):
            p.write_bytes(data)
        else:
            p.write_text(data, encoding="utf-8")


def _line_of(repo: Path, rel: str, needle: str) -> int:
    lines = (repo / rel).read_text(encoding="utf-8").splitlines()
    hits = [i + 1 for i, line in enumerate(lines) if needle in line]
    if len(hits) != 1:
        raise AssertionError(f"needle {needle!r} in {rel} matched {hits}")
    return hits[0]


def _fresh(root: Path, repo_id: str) -> Path:
    repo = root / repo_id
    if repo.exists():
        shutil.rmtree(repo)
    repo.mkdir(parents=True)
    return repo


def _tsconfig(name: str = "bench") -> str:
    return json.dumps({"compilerOptions": {"target": "ES2022", "module": "commonjs",
        "strict": True, "esModuleInterop": True, "skipLibCheck": True},
        "include": ["src", "packages", "data"]}, indent=2) + "\n"


def _pyproject(name: str) -> str:
    return f'[project]\nname = "{name}"\nversion = "0.1.0"\nrequires-python = ">=3.11"\n'


def build_t11(root: Path) -> tuple[str, dict]:
    repo = _fresh(root, "repo_ts_monorepo")
    jwt = '''// JWT validation and decoding helpers for the auth package.
import jwt from "jsonwebtoken";

export interface JwtConfig { publicKey: string; issuer: string; }
export interface DecodedToken { sub: string; iss: string; scope: string[]; }

export function verifyJwtClaims(payload: DecodedToken, issuer: string): DecodedToken {
  if (!payload.sub) { throw new Error("missing subject"); }
  if (payload.iss !== issuer) { throw new Error("bad issuer"); }
  return payload;
}

export function verifyAccessToken(token: string, config: JwtConfig): DecodedToken {
  const verified = jwt.verify(token, config.publicKey, { algorithms: ["RS256"] });
  const decoded = jwt.decode(token, { complete: true });
  if (!decoded || typeof decoded === "string") { throw new Error("malformed token"); }
  const claims = verifyJwtClaims(verified as DecodedToken, config.issuer);
  return claims;
}

export function decodeSessionToken(token: string): DecodedToken | null {
  const payload = jwt.decode(token, { json: true });
  if (!payload) { return null; }
  return payload as DecodedToken;
}
'''
    files = {
        "tsconfig.json": _tsconfig(),
        "package.json": '{"name": "ts-monorepo", "private": true, "workspaces": ["packages/*"]}\n',
        ".gitignore": "node_modules/\ndist/\n*.min.js\npackage-lock.json\nyarn.lock\npnpm-lock.yaml\ntests/*.test.ts\n",
        "packages/auth/src/jwt.ts": jwt,
        "node_modules/jsonwebtoken/index.js": 'exports.verify = function (token) { return jwt_decode(token); };\nexports.decode = function (token) { return jwt.decode(token); };\n',
        "dist/jwt.js": 'const decoded = jwt.verify(token, key);\nconst raw = jwt.decode(token);\n',
        "packages/auth/src/jwt.min.js": 'function a(t){return jwt.verify(t,k)}function b(t){return jwt.decode(t)}\n',
        "package-lock.json": '{"name":"ts-monorepo","lockfileVersion":3,"packages":{}}\n',
        "tests/jwt.test.ts": 'import { verifyAccessToken } from "../packages/auth/src/jwt";\nconst decoded = jwt.decode(token, { complete: true });\n',
    }
    _write(repo, files)
    needles = [
        "const verified = jwt.verify(token, config.publicKey",
        "const decoded = jwt.decode(token, { complete: true })",
        "const payload = jwt.decode(token, { json: true })",
        "const claims = verifyJwtClaims(verified as DecodedToken",
    ]
    expected = [["packages/auth/src/jwt.ts", _line_of(repo, "packages/auth/src/jwt.ts", n)] for n in needles]
    sha = _commit(repo)
    oracle = {"type": "file_line_set", "expected": expected, "require_f1": 1.0,
              "exact_quotes": [{"file": f, "line": ln,
                  "text": (repo / f).read_text(encoding="utf-8").splitlines()[ln - 1]}
                  for f, ln in expected]}
    return sha, oracle


def build_t12(root: Path) -> tuple[str, dict]:
    repo = _fresh(root, "repo_go_service")
    files = {
        "go.mod": "module example.com/goservice\n\ngo 1.22\n",
        "middleware/ratelimit.go": '''package middleware

import (
\t"net/http"
\t"sync"
)

type RateLimiter struct {
\tmu       sync.Mutex
\tvisitors map[string]int
\tlimit    int
}

func NewRateLimiter(limit int) *RateLimiter {
\treturn &RateLimiter{visitors: map[string]int{}, limit: limit}
}

func (rl *RateLimiter) Allow(clientIP string) bool {
\trl.mu.Lock()
\tdefer rl.mu.Unlock()
\tif rl.visitors[clientIP] >= rl.limit {
\t\treturn false
\t}
\trl.visitors[clientIP]++
\treturn true
}

func RateLimitMiddleware(limiter *RateLimiter, next http.Handler) http.Handler {
\treturn http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
\t\tclientIP := r.RemoteAddr
\t\tif limiter.Allow(clientIP) == false {
\t\t\thttp.Error(w, "rate limit exceeded", http.StatusTooManyRequests)
\t\t\treturn
\t\t}
\t\tnext.ServeHTTP(w, r)
\t})
}
''',
        "middleware/apikey.go": '''package middleware

import (
\t"crypto/subtle"
\t"net/http"
)

func APIKeyMiddleware(expected string, next http.Handler) http.Handler {
\treturn http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
\t\tapiKey := r.Header.Get("X-API-Key")
\t\tif apiKey == "" {
\t\t\thttp.Error(w, "missing api key", http.StatusUnauthorized)
\t\t\treturn
\t\t}
\t\tif subtle.ConstantTimeCompare([]byte(apiKey), []byte(expected)) != 1 {
\t\t\thttp.Error(w, "invalid api key", http.StatusForbidden)
\t\t\treturn
\t\t}
\t\tnext.ServeHTTP(w, r)
\t})
}
''',
        "middleware/cors.go": '''package middleware

import "net/http"

func CORSMiddleware(allowedOrigin string, next http.Handler) http.Handler {
\treturn http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
\t\torigin := r.Header.Get("Origin")
\t\tif origin != allowedOrigin && origin != "" {
\t\t\thttp.Error(w, "origin not allowed", http.StatusForbidden)
\t\t\treturn
\t\t}
\t\tw.Header().Set("Access-Control-Allow-Origin", allowedOrigin)
\t\tif r.Method == http.MethodOptions {
\t\t\tw.WriteHeader(http.StatusNoContent)
\t\t\treturn
\t\t}
\t\tnext.ServeHTTP(w, r)
\t})
}
''',
        "handlers/auth.go": '''package handlers

import (
\t"net/http"
\t"strings"
)

func verifyBearerToken(token string) (string, error) {
\tif token == "" {
\t\treturn "", http.ErrNoCookie
\t}
\treturn "subject-123", nil
}

func AuthHandler(w http.ResponseWriter, r *http.Request) {
\tauthHeader := r.Header.Get("Authorization")
\tif !strings.HasPrefix(authHeader, "Bearer ") {
\t\thttp.Error(w, "missing bearer token", http.StatusUnauthorized)
\t\treturn
\t}
\ttoken := strings.TrimPrefix(authHeader, "Bearer ")
\tif _, err := verifyBearerToken(token); err != nil {
\t\thttp.Error(w, "invalid bearer token", http.StatusUnauthorized)
\t\treturn
\t}
\tw.WriteHeader(http.StatusOK)
}
''',
    }
    _write(repo, files)
    expected = []
    for rel, needles in {
        "middleware/ratelimit.go": [
            "if rl.visitors[clientIP] >= rl.limit {",
            "if limiter.Allow(clientIP) == false {",
        ],
        "middleware/apikey.go": [
            'if apiKey == "" {',
            "if subtle.ConstantTimeCompare",
        ],
        "middleware/cors.go": [
            'if origin != allowedOrigin && origin != "" {',
        ],
        "handlers/auth.go": [
            'if token == "" {',
            'if !strings.HasPrefix(authHeader, "Bearer ") {',
            "if _, err := verifyBearerToken(token); err != nil {",
        ],
    }.items():
        for n in needles:
            expected.append([rel, _line_of(repo, rel, n)])
    sha = _commit(repo)
    return sha, {"type": "grouped_sites", "expected": expected,
                 "min_precision": 0.95, "min_recall": 0.95}


def build_t13(root: Path) -> tuple[str, dict]:
    repo = _fresh(root, "repo_python_backend")
    files = {
        "pyproject.toml": _pyproject("python-backend"),
        "src/__init__.py": "",
        "src/auth/__init__.py": "from src.auth.session_gc import prune_stale, run_session_cleanup\n",
        "src/models/__init__.py": "from src.models.session import Session, revoke_session\n",
        "src/api/__init__.py": "",
        "src/auth/session_gc.py": '''from __future__ import annotations

from src.auth.session_store import delete_stale_records, load_active_sessions
from src.models.session import Session, revoke_session


def prune_stale(sessions: list[Session], now: int) -> list[Session]:
    removed: list[Session] = []
    for session in sessions:
        if session.ttl <= 0:
            revoke_session(session, reason="ttl_elapsed")
            removed.append(session)
    return removed


def run_session_cleanup(now: int) -> int:
    active = load_active_sessions()
    stale = prune_stale(active, now)
    delete_stale_records(stale)
    return len(stale)
''',
        "src/auth/session_store.py": '''from __future__ import annotations

from src.models.session import Session

_STORE: dict[str, Session] = {}


def store_session(session: Session) -> None:
    _STORE[session.session_id] = session


def load_active_sessions() -> list[Session]:
    return list(_STORE.values())


def delete_stale_records(sessions: list[Session]) -> None:
    for session in sessions:
        _STORE.pop(session.session_id, None)
''',
        "src/models/session.py": '''from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Session:
    session_id: str
    user_id: str
    ttl: int
    revoked: bool = False


def revoke_session(session: Session, reason: str = "manual") -> None:
    session.revoked = True
    session.ttl = 0
''',
        "src/api/routes.py": '''from src.services.user_service import get_user
from src.services.billing_service import current_plan


def handle_profile(user_id: str) -> dict:
    return {"user": get_user(user_id), "plan": current_plan(user_id)}
''',
        "src/api/middleware.py": '''def require_json(headers: dict) -> bool:
    return headers.get("content-type", "").startswith("application/json")
''',
        "src/api/health.py": '''def health_payload() -> dict:
    return {"status": "ok"}
''',
        "src/services/user_service.py": '''_USERS = {"u1": {"id": "u1", "name": "Ada"}}


def get_user(user_id: str) -> dict | None:
    return _USERS.get(user_id)
''',
        "src/services/billing_service.py": '''_PLANS = {"u1": "pro"}


def current_plan(user_id: str) -> str:
    return _PLANS.get(user_id, "free")
''',
        "src/utils/config.py": '''import os


def port() -> int:
    return int(os.environ.get("PORT", "8080"))
''',
        "src/utils/logging.py": '''def log_event(name: str, fields: dict | None = None) -> None:
    print(name, fields or {})
''',
        "src/main.py": '''from src.api.health import health_payload
from src.auth.session_gc import run_session_cleanup
from src.utils.config import port


def main() -> None:
    log = health_payload()
    removed = run_session_cleanup(0)
    print(log, removed, port())


if __name__ == "__main__":
    main()
''',
    }
    _write(repo, files)
    for p in repo.rglob("*"):
        if p.is_file() and p.suffix != ".pyc":
            txt = p.read_text(encoding="utf-8", errors="ignore").lower()
            if "evict" in txt or "expired" in txt:
                raise AssertionError(f"banned term in T1.3 file {p}")
    sha = _commit(repo)
    oracle = {
        "type": "top3_files",
        "expected_files": [
            "src/auth/session_gc.py",
            "src/auth/session_store.py",
            "src/models/session.py",
        ],
    }
    return sha, oracle


def _polyglot_file(dirname: str, stem: str, ext: str, lang: str, target: int) -> str:
    if lang == "ts":
        base = (f"// {dirname}/{stem}.ts\nexport interface {stem.title().replace('_', '')}Row {{\n"
                "  id: string;\n  amount: number;\n}\n\n"
                f"export function compute_{stem}(value: number): number {{\n  return value + 1;\n}}\n")
        fill = lambda i: f"export const metric_{stem}_{i} = {i}; // padding line\n"
    elif lang == "py":
        base = (f'"""{dirname}/{stem}.py module."""\n\n'
                f"def compute_{stem}(value: int) -> int:\n"
                f'    """Return adjusted value for {stem}."""\n'
                "    return value + 1\n")
        fill = lambda i: f"METRIC_{stem.upper()}_{i} = {i}\n"
    elif lang == "go":
        base = (f"// {dirname}/{stem}.go\npackage {dirname}\n\n"
                f"func Compute{stem.title().replace('_', '')}(value int) int {{\n"
                "\treturn value + 1\n}\n")
        fill = lambda i: f"const metric{i}_{stem} = {i}\n"
    elif lang == "js":
        base = (f"// {dirname}/{stem}.js\n"
                f"export function compute_{stem}(value) {{\n  return value + 1;\n}}\n")
        fill = lambda i: f"export const metric_{stem}_{i} = {i};\n"
    else:
        base = (f"// {dirname}/{stem}.rs\n"
                f"pub fn compute_{stem}(value: usize) -> usize {{\n    value + 1\n}}\n")
        fill = lambda i: f"pub const METRIC_{stem.upper()}_{i}: usize = {i};\n"
    out = [base]
    n = 0
    size = len(base.encode("utf-8"))
    while size < target:
        piece = fill(n)
        out.append(piece)
        size += len(piece.encode("utf-8"))
        n += 1
    return "".join(out)


def build_t14(root: Path) -> tuple[str, dict]:
    repo = _fresh(root, "repo_polyglot_500")
    big_dirs = [("services", "ts", 60), ("payments", "go", 60), ("engine", "py", 60)]
    small_dirs = [
        ("api", "ts", 49), ("cli", "go", 49), ("config", "py", 49),
        ("models", "ts", 49), ("parsers", "py", 49), ("utils", "js", 49),
        ("workers", "rs", 49),
    ]
    large_specs = {
        "src/services/hot_path_alpha.ts": ("ts", 3300),
        "src/services/hot_path_beta.ts": ("ts", 3050),
        "src/payments/ledger_core.go": ("go", 2850),
        "src/payments/settlement_cycle.go": ("go", 2650),
        "src/engine/scheduler_kernel.py": ("py", 2450),
    }
    written: list[Path] = []
    for dirname, lang, count in big_dirs + small_dirs:
        for i in range(count):
            stem = f"module_{i:03d}"
            rel = f"src/{dirname}/{stem}.{lang}"
            if rel in large_specs:
                _, target = large_specs[rel]
            elif dirname in {"services", "payments", "engine"}:
                target = 520 + (i % 5) * 25
            else:
                target = 230 + (i % 5) * 20
            content = _polyglot_file(dirname, stem, lang, lang, target)
            p = repo / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            written.append(p)
    for rel, (lang, target) in large_specs.items():
        dirname, fname = rel.split("/")[1], Path(rel).stem
        content = _polyglot_file(dirname, fname, lang, lang, target)
        p = repo / rel
        p.write_text(content, encoding="utf-8")
    all_files = [p for p in repo.rglob("*") if p.is_file() and ".git" not in p.parts]
    dir_sizes: dict[str, int] = {}
    file_sizes: list[tuple[int, str]] = []
    total_bytes = 0
    for p in all_files:
        sz = p.stat().st_size
        total_bytes += sz
        rel = p.relative_to(repo).as_posix()
        parts = rel.split("/")
        dkey = "/".join(parts[:2])
        dir_sizes[dkey] = dir_sizes.get(dkey, 0) + sz
        file_sizes.append((sz, rel))
    top3_dirs = [d for d, _ in sorted(dir_sizes.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]
    top5_files = [f for _, f in sorted(file_sizes, key=lambda kv: (-kv[0], kv[1]))[:5]]
    actual_tokens = int(round(total_bytes / 4))
    sha = _commit(repo)
    oracle = {
        "type": "size_triage",
        "top3_dirs": top3_dirs,
        "top5_files": top5_files,
        "actual_tokens": actual_tokens,
        "fits_20k": actual_tokens <= 20000,
        "tolerance_pct": 15.0,
    }
    return sha, oracle


def _state_machine_source() -> str:
    body = [f'    audit.append(("step_{i:03d}", state, event))' for i in range(124)]
    specials = {
        0: '    """Apply an event and return the resulting state summary."""',
        1: "    audit: list[tuple[str, str, str]] = []",
        2: '    if not payload.get("order_id"):',
        3: '        raise ValueError("missing order id")',
        19: '    if not isinstance(payload.get("quantity"), int):',
        20: '        raise ValueError("invalid quantity")',
        37: '    if payload.get("locked") is True:',
        38: '        raise ValueError("order is locked")',
        51: '    if payload.get("inventory", 0) < payload.get("quantity", 0):',
        52: '        raise ValueError("insufficient inventory")',
        64: '    if state not in ("draft", "confirmed", "shipped", "closed"):',
        65: '        raise ValueError("invalid state transition")',
        75: '    if event == "cancel" and state == "closed":',
        76: "        return False",
        90: '    if event == "noop":',
        91: "        return None",
        103: '    if event not in ("submit", "confirm", "ship", "close", "cancel", "noop"):',
        104: '        raise ValueError("unknown event")',
        123: '    return {"state": state, "event": event}',
    }
    for idx, line in specials.items():
        body[idx] = line
    prefix = [
        "from __future__ import annotations",
        "",
        'EVENTS = ("submit", "confirm", "ship", "close", "cancel", "noop")',
        "",
        "def transition(state: str, event: str, payload: dict) -> dict | bool | None:",
    ]
    return "\n".join(prefix + body) + "\n"


def build_t21(root: Path) -> tuple[str, dict]:
    repo = _fresh(root, "repo_python_state")
    files = {
        "pyproject.toml": _pyproject("python-state"),
        "src/__init__.py": "",
        "src/state_machine.py": _state_machine_source(),
    }
    _write(repo, files)
    rel = "src/state_machine.py"
    text = (repo / rel).read_text(encoding="utf-8")
    lines = text.splitlines()
    bad_line = _line_of(repo, rel, "invalid state transition")
    def_line = next(i + 1 for i, l in enumerate(lines) if l.startswith("def transition("))
    if not (60 <= bad_line <= 80):
        raise AssertionError(f"invalid state transition at {bad_line}")
    if not (125 <= len(lines) - def_line + 1 <= 130):
        raise AssertionError(f"state function length {len(lines) - def_line + 1}")
    messages = [
        "missing order id",
        "invalid quantity",
        "order is locked",
        "insufficient inventory",
        "invalid state transition",
        "unknown event",
    ]
    for m in messages:
        if text.count(f'ValueError("{m}")') != 1:
            raise AssertionError(f"missing error message {m}")
    sha = _commit(repo)
    oracle = {
        "type": "checklist",
        "required_items": messages,
        "return_types": ["dict", "bool", "None"],
        "min_ratio": 1.0,
    }
    return sha, oracle


def build_t22(root: Path) -> tuple[str, dict]:
    repo = _fresh(root, "repo_ts_billing")
    files = {
        "tsconfig.json": _tsconfig(),
        "package.json": '{"name": "ts-billing", "private": true, "workspaces": ["packages/*"]}\n',
        "packages/api/src/validate_invoice.ts": '''export function validateInvoiceAmount(amount: number): boolean {
  if (Number.isNaN(amount)) return false;
  if (amount <= 0) return false;
  return true;
}
''',
        "packages/api/src/validate_refund.ts": '''export function validateRefundAmount(amount: number): boolean {
  if (Number.isNaN(amount)) return false;
  if (amount === 0) return false;
  return true;
}
''',
        "packages/core/src/validate_charge.ts": '''export function validateChargeAmount(amount: number): boolean {
  if (Number.isNaN(amount)) return false;
  if (amount < 0) return false;
  return true;
}
''',
        "packages/core/src/validate_payout.ts": '''export function validatePayoutAmount(amount: number): boolean {
  if (Number.isNaN(amount)) return false;
  if (amount <= 0) return false;
  return true;
}
''',
        "packages/worker/src/validate_credit.ts": '''export function validateCreditAmount(amount: number): boolean {
  if (Number.isNaN(amount)) return false;
  return true;
}
''',
        "packages/worker/src/validate_adjustment.ts": '''export function validateAdjustmentAmount(amount: number): boolean {
  if (Number.isNaN(amount)) return false;
  if (amount < 0) return false;
  return true;
}
''',
    }
    _write(repo, files)
    buggy = [
        "packages/api/src/validate_refund.ts",
        "packages/worker/src/validate_credit.ts",
    ]
    rejecting = [
        "packages/api/src/validate_invoice.ts",
        "packages/core/src/validate_charge.ts",
        "packages/core/src/validate_payout.ts",
        "packages/worker/src/validate_adjustment.ts",
    ]
    for rel in rejecting:
        txt = (repo / rel).read_text(encoding="utf-8")
        if "<= 0" not in txt and "< 0" not in txt:
            raise AssertionError(f"expected reject in {rel}")
    for rel in buggy:
        txt = (repo / rel).read_text(encoding="utf-8")
        if "<= 0" in txt or "< 0" in txt:
            raise AssertionError(f"buggy file rejects negative: {rel}")
    sha = _commit(repo)
    oracle = {
        "type": "pair_id",
        "expected_files": buggy,
        "keywords": ["negative", "amount", "validator"],
    }
    return sha, oracle


def build_t23(root: Path) -> tuple[str, dict]:
    repo = _fresh(root, "repo_ts_encoding")
    rel = "src/legacy_parser.ts"
    rule_lines = {
        11: 'const RULE_UNTERMINATED_QUOTE = "an unclosed quote consumes the remainder of the record";',
        27: 'const RULE_EMBEDDED_NEWLINE = "a quoted field may contain physical newline characters";',
        43: 'const RULE_TRAILING_EMPTY_FIELD = "a trailing comma yields an empty final field";',
    }
    long_payload = "x" * 340
    lines: list[str] = []
    for i in range(1, 61):
        if i in rule_lines:
            text = rule_lines[i]
        elif i == 1:
            text = "// Legacy CSV parser for settlement imports. Symbols: € 日本語 →"
        elif i == 5:
            text = 'const CURRENCY = "€";'
        elif i == 6:
            text = 'const LABEL = "日本語";'
        elif i == 7:
            text = 'const ARROW = "→";'
        elif i == 19:
            text = f'const LONG_PLACEHOLDER = "{long_payload}";'
        elif i == 40:
            text = 'const NOTE = "multi-byte: café € 日本語 → end";'
        else:
            text = f"// parser step {i}: normalize field {i} // € 日本語 →"
        lines.append(text)
    eols = ["\r\n" if (i % 3 == 0) else "\n" for i in range(len(lines))]
    raw = "".join(t + e for t, e in zip(lines, eols))
    data = raw.encode("utf-8")
    files = {"tsconfig.json": _tsconfig(), rel: data}
    _write(repo, files)
    text = (repo / rel).read_bytes().decode("utf-8")
    split = text.splitlines()
    expected = []
    exact_quotes = []
    for i, t in enumerate(split, start=1):
        if t in rule_lines.values():
            expected.append([rel, i])
            exact_quotes.append({"file": rel, "line": i, "text": t})
    if len(expected) != 3:
        raise AssertionError(f"T2.3 expected 3 rules, got {expected}")
    if b"\r\n" not in data or b"\n" not in data.replace(b"\r\n", b""):
        raise AssertionError("T2.3 mixed line endings missing")
    if max(len(t) for t in split) <= 320:
        raise AssertionError("T2.3 long line missing")
    sha = _commit(repo)
    oracle = {
        "type": "file_line_set",
        "expected": expected,
        "require_f1": 1.0,
        "exact_quotes": exact_quotes,
    }
    return sha, oracle


def build_t24(root: Path) -> tuple[str, dict]:
    repo = _fresh(root, "repo_ts_oversized")
    rel = "data/generated_schema.ts"
    target_bytes = int(1.55 * 1024 * 1024)
    header = "// Auto-generated schema definitions. Do not edit by hand.\n\n"
    item_block = '''export interface OrderLineItem {
  id: string;
  orderId: string;
  sku: string;
  quantity: number;
  unitPriceCents: number;
  currency: string;
  discountCents: number;
  taxCents: number;
}

'''
    def gen_block(i: int) -> str:
        n = f"{i:05d}"
        return (f"export interface GeneratedRecord{n} {{\n"
                f"  readonly field_alpha_{n}_serialized_tenant_scope_identifier: string;\n"
                f"  readonly field_beta_{n}_serialized_tenant_scope_identifier: number;\n"
                f"  readonly field_gamma_{n}_serialized_tenant_scope_identifier: boolean;\n"
                f"  readonly field_delta_{n}_serialized_tenant_scope_identifier: string | null;\n"
                "}\n\n")
    chunks = [header]
    size = len(header.encode("utf-8"))
    inserted = False
    item_line = None
    i = 0
    while size < target_bytes:
        if i == 2565 and not inserted:
            item_line = sum(c.count("\n") for c in chunks) + 1
            chunks.append(item_block)
            size += len(item_block.encode("utf-8"))
            inserted = True
        block = gen_block(i)
        chunks.append(block)
        size += len(block.encode("utf-8"))
        i += 1
    content = "".join(chunks)
    files = {"tsconfig.json": _tsconfig(), rel: content}
    _write(repo, files)
    actual_size = (repo / rel).stat().st_size
    if abs(actual_size - target_bytes) / target_bytes > 0.01:
        raise AssertionError(f"T2.4 size {actual_size} vs {target_bytes}")
    if item_line is None or not (17500 <= item_line <= 18500):
        raise AssertionError(f"T2.4 OrderLineItem line {item_line}")
    fields = {
        "id": "string", "orderId": "string", "sku": "string",
        "quantity": "number", "unitPriceCents": "number", "currency": "string",
        "discountCents": "number", "taxCents": "number",
    }
    sha = _commit(repo)
    oracle = {"type": "field_schema", "symbol": "OrderLineItem", "fields": fields}
    return sha, oracle


def build_t31(root: Path) -> tuple[str, dict]:
    repo = _fresh(root, "repo_ts_graph")
    files = {
        "tsconfig.json": _tsconfig(),
        "package.json": '{"name": "ts-graph", "private": true}\n',
        "src/tax/calculate.ts": '''export function calculateTax(amount: number, rate: number): number {
  return Math.round(amount * rate * 100) / 100;
}
''',
        "src/pricing/direct.ts": '''import { calculateTax } from "../tax/calculate";

export function subtotalWithTax(amount: number): number {
  return amount + calculateTax(amount, 0.08);
}

export function invoiceTotal(amount: number, shipping: number): number {
  return amount + shipping + calculateTax(amount, 0.08);
}

export function lineTax(amount: number, rate: number): number {
  return calculateTax(amount, rate);
}
''',
        "src/reporting/transitive.ts": '''import { subtotalWithTax, invoiceTotal, lineTax } from "../pricing/direct";

export function checkoutTotal(amount: number): number {
  return subtotalWithTax(amount) + 5;
}

export function cartSummary(amount: number, shipping: number): number {
  return invoiceTotal(amount, shipping);
}

export function orderEstimate(amount: number, rate: number): number {
  return lineTax(amount, rate);
}
''',
        "src/reporting/deep.ts": '''import { checkoutTotal } from "./transitive";

export function monthlyReport(amount: number): number {
  const first = checkoutTotal(amount);
  return first * 12;
}
''',
        "src/__tests__/calculate.test.ts": '''import { calculateTax } from "../tax/calculate";

export function calculateTaxInTest(amount: number): number {
  return calculateTax(amount, 0.1);
}
''',
    }
    _write(repo, files)
    expected = ["subtotalWithTax", "invoiceTotal", "lineTax",
                "checkoutTotal", "cartSummary", "orderEstimate"]
    forbidden = ["monthlyReport", "calculateTaxInTest"]
    all_text = "\n".join((repo / f).read_text(encoding="utf-8") for f in files if f.endswith(".ts"))
    for name in expected + forbidden:
        if all_text.count(f"function {name}(") != 1:
            raise AssertionError(f"T3.1 missing function {name}")
    sha = _commit(repo)
    oracle = {"type": "symbol_set", "expected": expected, "forbidden": forbidden,
              "min_f1": 1.0, "extra_required_files": []}
    return sha, oracle


def build_t32(root: Path) -> tuple[str, dict]:
    repo = _fresh(root, "repo_py_collision")
    files = {
        "pyproject.toml": _pyproject("py-collision"),
        "src/__init__.py": "",
        "src/parsers/__init__.py": "",
        "src/app/__init__.py": "",
        "src/parsers/config_parser.py": '''class ConfigParser:
    def parse(self, text: str) -> dict:
        result = {}
        for line in text.splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                result[key.strip()] = value.strip()
        return result
''',
        "src/parsers/log_parser.py": '''class LogParser:
    def parse(self, text: str) -> list:
        return [line.split(" ", 1) for line in text.splitlines() if line]
''',
        "src/parsers/csv_parser.py": '''class CsvParser:
    def parse(self, text: str) -> list:
        return [line.split(",") for line in text.splitlines() if line]
''',
        "src/app/settings.py": '''from src.parsers.config_parser import ConfigParser


def load_settings(raw: str) -> dict:
    parser = ConfigParser()
    return parser.parse(raw)


def reload_config(raw: str) -> dict:
    parser = ConfigParser()
    return parser.parse(raw)


def validate_configuration(raw: str) -> dict:
    parser = ConfigParser()
    return parser.parse(raw)
''',
        "src/app/logs.py": '''from src.parsers.log_parser import LogParser


def read_access_log(raw: str) -> list:
    parser = LogParser()
    return parser.parse(raw)


def tail_error_log(raw: str) -> list:
    parser = LogParser()
    return parser.parse(raw)
''',
        "src/app/reports.py": '''from src.parsers.csv_parser import CsvParser


def ingest_report(raw: str) -> list:
    parser = CsvParser()
    return parser.parse(raw)


def import_contacts(raw: str) -> list:
    parser = CsvParser()
    return parser.parse(raw)
''',
    }
    _write(repo, files)
    expected = ["load_settings", "reload_config", "validate_configuration"]
    forbidden = ["read_access_log", "tail_error_log", "ingest_report", "import_contacts"]
    sha = _commit(repo)
    oracle = {"type": "symbol_set", "expected": expected, "forbidden": forbidden,
              "min_f1": 1.0, "extra_required_files": []}
    return sha, oracle


def build_t33(root: Path) -> tuple[str, dict]:
    repo = _fresh(root, "repo_py_dynamic")
    files = {
        "pyproject.toml": _pyproject("py-dynamic"),
        "src/__init__.py": "",
        "src/handlers.py": '''def handler_legacy_sync(payload: dict) -> dict:
    return {"status": "synced", "id": payload.get("id")}


def handler_healthcheck(payload: dict) -> dict:
    return {"status": "ok"}


def handler_reindex(payload: dict) -> dict:
    return {"status": "queued"}
''',
        "src/registry.py": '''HANDLER_NAMES = [
    "handler_healthcheck",
    "handler_legacy_sync",
]
''',
        "src/dispatch.py": '''from src import handlers
from src.registry import HANDLER_NAMES


def dispatch(name: str, payload: dict) -> dict:
    if name not in HANDLER_NAMES:
        raise KeyError(name)
    fn = getattr(handlers, name)
    return fn(payload)
''',
    }
    _write(repo, files)
    caller_text = "\n".join((repo / f).read_text(encoding="utf-8")
                            for f in ["src/dispatch.py", "src/registry.py"])
    if "handler_legacy_sync" not in caller_text or "getattr" not in caller_text:
        raise AssertionError("T3.3 dynamic dispatch missing")
    direct = re.findall(r"(?<!def )\bhandler_legacy_sync\s*\(", "\n".join(
        p.read_text(encoding="utf-8") for p in repo.rglob("*.py")))
    if direct:
        raise AssertionError("T3.3 unexpected direct call")
    sha = _commit(repo)
    oracle = {
        "type": "dead_code",
        "forbidden_verdict": "SAFE_TO_DELETE",
        "accepted_verdicts": ["IN_USE", "UNCERTAIN_DYNAMIC"],
        "evidence_terms": ["getattr", "handler_legacy_sync", "registry"],
    }
    return sha, oracle


def build_t34(root: Path) -> tuple[str, dict]:
    repo = _fresh(root, "repo_go_path")
    files = {
        "go.mod": "module example.com/checkout\n\ngo 1.22\n",
        "internal/checkout/handler.go": '''package checkout

import "net/http"

func handleCheckoutRequest(w http.ResponseWriter, r *http.Request) {
\torder := createOrder(r)
\t_ = order
\tauditCheckoutRequest(r)
\tw.WriteHeader(http.StatusOK)
}

func handleRefundRequest(w http.ResponseWriter, r *http.Request) {
\trefund := createRefund(r)
\t_ = refund
\tw.WriteHeader(http.StatusOK)
}
''',
        "internal/checkout/order.go": '''package checkout

import "net/http"

type orderRecord struct {
\tID     string
\tAmount int
}

func createOrder(r *http.Request) orderRecord {
\tamount := parseAmount(r)
\tchargePayment(amount)
\treturn orderRecord{ID: "ord_1", Amount: amount}
}

func createRefund(r *http.Request) orderRecord {
\treturn orderRecord{ID: "ref_1", Amount: 0}
}

func parseAmount(r *http.Request) int {
\treturn 4200
}
''',
        "internal/checkout/payment.go": '''package checkout

func chargePayment(amount int) bool {
\tif amount <= 0 {
\t\treturn false
\t}
\treturn persistReceipt(amount)
}

func reversePayment(amount int) bool {
\treturn amount > 0
}
''',
        "internal/checkout/store.go": '''package checkout

func persistReceipt(amount int) bool {
\tkey := receiptKey(amount)
\texecutePoolQuery(key)
\treturn true
}

func executePoolQuery(key string) int {
\treturn len(key)
}

func receiptKey(amount int) string {
\tif amount > 0 {
\t\treturn "receipt:paid"
\t}
\treturn "receipt:zero"
}

func auditCheckoutRequest(r interface{}) {
\t_ = r
}
''',
    }
    _write(repo, files)
    ordered = ["handleCheckoutRequest", "createOrder", "chargePayment",
               "persistReceipt", "executePoolQuery"]
    paths = [
        "internal/checkout/handler.go",
        "internal/checkout/order.go",
        "internal/checkout/payment.go",
        "internal/checkout/store.go",
    ]
    combined = "\n".join((repo / p).read_text(encoding="utf-8") for p in paths)
    for sym in ordered:
        if not re.search(rf"func {sym}\(", combined):
            raise AssertionError(f"T3.4 missing {sym}")
    sha = _commit(repo)
    oracle = {"type": "call_path", "ordered_symbols": ordered, "files": paths}
    return sha, oracle


PROMPTS = {
    "T1.1": ("Locate the four production source lines in the TypeScript monorepo that validate or decode JWT tokens. "
             "Ignore generated, vendored, minified, lockfile, and test files. Report each file, its 1-based line number, "
             "and the exact line text."),
    "T1.2": ("The Go HTTP service enforces rate limits, API keys, CORS policy, and bearer tokens. Identify every location "
             "in the service where one of these request checks is performed. Report each file and 1-based line number."),
    "T1.3": ("Identify the three source files most relevant to clearing out stale sessions once their ttl has elapsed. "
             "List the primary implementation file first."),
    "T1.4": ("A polyglot repository contains over 500 source files. Identify the three largest source directories and the "
             "five largest files inside them, and estimate the total source token count (bytes divided by four)."),
    "T2.1": ("Read the state machine transition function in the Python repository. List every distinct error message it "
             "raises and every return type the function can produce."),
    "T2.2": ("Two billing validators currently accept negative monetary amounts instead of rejecting them. Identify the "
             "two files that need to be fixed."),
    "T2.3": ("The legacy TypeScript CSV parser contains three malformed-input handling rules. Report the file, 1-based "
             "line number, and exact line text for each of the three rule declarations."),
    "T2.4": ("Find the OrderLineItem interface in the oversized generated TypeScript schema and report all eight of its "
             "fields with their exact types."),
    "T3.1": ("Identify every non-test function whose execution directly or through at most one intermediate function "
             "invokes calculateTax. Exclude test code and functions that reach it only through longer chains."),
    "T3.2": ("Identify the three functions that invoke ConfigParser.parse(). Exclude code that calls parse() on other "
             "parser classes."),
    "T3.3": ("Determine whether handler_legacy_sync can be safely deleted. State a verdict (SAFE_TO_DELETE or an "
             "in-use/uncertain alternative) and cite the evidence that supports it."),
    "T3.4": ("Trace the execution path from handleCheckoutRequest to executePoolQuery in the Go checkout backend. Report "
             "the ordered function names and the files that define them."),
}


def build_all(root: Path) -> tuple[list[dict], dict[str, dict]]:
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    builders = {
        "T1.1": build_t11, "T1.2": build_t12, "T1.3": build_t13, "T1.4": build_t14,
        "T2.1": build_t21, "T2.2": build_t22, "T2.3": build_t23, "T2.4": build_t24,
        "T3.1": build_t31, "T3.2": build_t32, "T3.3": build_t33, "T3.4": build_t34,
    }
    tasks: list[dict] = []
    oracles: dict[str, dict] = {}
    for task_id, category, repo_id, lang in TASK_META:
        sha, oracle = builders[task_id](root)
        tasks.append({
            "task_id": task_id,
            "category": category,
            "title": PROMPTS[task_id].split(".")[0],
            "repo_id": repo_id,
            "repo_commit": sha,
            "lang": lang,
            "prompt": PROMPTS[task_id],
            "requires_edit": False,
            "token_budget_cap": None,
            "graph_index_langs": ["ts"] if lang == "ts" else (
                ["go"] if lang == "go" else (["py"] if lang == "py" else [])),
        })
        oracles[task_id] = oracle
    return tasks, oracles


def _check(root: Path) -> dict:
    tasks, oracles = build_all(root)
    ids = [t["task_id"] for t in tasks]
    if ids != [m[0] for m in TASK_META]:
        raise AssertionError(f"task ids mismatch: {ids}")
    required_keys = {"task_id", "category", "title", "repo_id", "repo_commit", "lang",
                     "prompt", "requires_edit", "token_budget_cap", "graph_index_langs"}
    for task in tasks:
        if set(task) != required_keys:
            raise AssertionError(f"task keys mismatch for {task['task_id']}")
        if not re.fullmatch(r"[0-9a-f]{40}", task["repo_commit"]):
            raise AssertionError(f"bad sha for {task['task_id']}")
        for pat in BANNED_PROMPT_PATTERNS:
            if re.search(pat, task["prompt"], re.IGNORECASE):
                raise AssertionError(f"prompt {task['task_id']} matches banned {pat}")
    expected_types = {
        "T1.1": "file_line_set", "T1.2": "grouped_sites", "T1.3": "top3_files",
        "T1.4": "size_triage", "T2.1": "checklist", "T2.2": "pair_id",
        "T2.3": "file_line_set", "T2.4": "field_schema", "T3.1": "symbol_set",
        "T3.2": "symbol_set", "T3.3": "dead_code", "T3.4": "call_path",
    }
    for tid, typ in expected_types.items():
        if oracles[tid].get("type") != typ:
            raise AssertionError(f"oracle type mismatch for {tid}")
    if len(oracles["T1.1"]["expected"]) != 4:
        raise AssertionError("T1.1 expected != 4")
    if not (8 <= len(oracles["T1.2"]["expected"]) <= 12):
        raise AssertionError("T1.2 expected count out of range")
    if len(oracles["T1.3"]["expected_files"]) != 3:
        raise AssertionError("T1.3 expected_files != 3")
    poly_repo = root / "repo_polyglot_500"
    poly_files = [p for p in poly_repo.rglob("*") if p.is_file() and ".git" not in p.parts]
    if len(poly_files) < 520:
        raise AssertionError(f"polyglot files {len(poly_files)} < 520")
    tri = oracles["T1.4"]
    if len(tri["top3_dirs"]) != 3 or len(tri["top5_files"]) != 5:
        raise AssertionError("T1.4 triage lists wrong length")
    if tri["fits_20k"] != (tri["actual_tokens"] <= 20000):
        raise AssertionError("T1.4 fits_20k inconsistent")
    if len(oracles["T2.1"]["required_items"]) != 6:
        raise AssertionError("T2.1 required items != 6")
    if len(oracles["T2.2"]["expected_files"]) != 2:
        raise AssertionError("T2.2 expected files != 2")
    if len(oracles["T2.3"]["exact_quotes"]) != 3:
        raise AssertionError("T2.3 quotes != 3")
    if len(oracles["T2.4"]["fields"]) != 8:
        raise AssertionError("T2.4 fields != 8")
    if len(oracles["T3.1"]["expected"]) != 6 or len(oracles["T3.1"]["forbidden"]) != 2:
        raise AssertionError("T3.1 symbol counts wrong")
    if len(oracles["T3.2"]["expected"]) != 3:
        raise AssertionError("T3.2 expected != 3")
    if len(oracles["T3.4"]["ordered_symbols"]) != 5:
        raise AssertionError("T3.4 chain wrong length")
    return {
        "status": "ok",
        "tasks": len(tasks),
        "task_ids": ids,
        "oracle_types": {k: v["type"] for k, v in oracles.items()},
        "commits": {t["task_id"]: t["repo_commit"] for t in tasks},
        "polyglot_files": len(poly_files),
        "polyglot_tokens": tri["actual_tokens"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".bench_repos")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        with tempfile.TemporaryDirectory(prefix="bench_repos_a_") as td:
            summary = _check(Path(td))
        print(json.dumps(summary, indent=2, sort_keys=True))
        return 0
    root = Path(args.root)
    tasks, oracles = build_all(root)
    print(json.dumps({"root": str(root), "tasks": len(tasks),
                      "oracles": len(oracles)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
