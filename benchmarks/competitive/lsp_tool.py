#!/usr/bin/env python3
"""Minimal stdio JSON-RPC LSP client for competitive benchmarking.

Supported languages/servers:
  ts/js -> typescript-language-server
  py    -> pyright-langserver
  go    -> gopls
  rs    -> rust-analyzer

Unsupported languages exit 2 with `unsupported_language:<ext>` on stderr.
Pure Python standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

DEFAULT_TIMEOUT = 25.0

EXT_LANG = {
    ".ts": "ts",
    ".tsx": "ts",
    ".mts": "ts",
    ".cts": "ts",
    ".js": "js",
    ".jsx": "js",
    ".mjs": "js",
    ".cjs": "js",
    ".py": "py",
    ".pyi": "py",
    ".go": "go",
    ".rs": "rs",
}

LANG_ID = {
    "ts": "typescript",
    "js": "javascript",
    "py": "python",
    "go": "go",
    "rs": "rust",
}

SERVER_BIN = {
    "ts": "typescript-language-server",
    "js": "typescript-language-server",
    "py": "pyright-langserver",
    "go": "gopls",
    "rs": "rust-analyzer",
}

SERVER_ARGS = {
    "ts": ["--stdio"],
    "js": ["--stdio"],
    "py": ["--stdio"],
    "go": [],
    "rs": [],
}

SYMBOL_KINDS = {
    1: "File", 2: "Module", 3: "Namespace", 4: "Package", 5: "Class",
    6: "Method", 7: "Property", 8: "Field", 9: "Constructor", 10: "Enum",
    11: "Interface", 12: "Function", 13: "Variable", 14: "Constant",
    15: "String", 16: "Number", 17: "Boolean", 18: "Array", 19: "Object",
    20: "Key", 21: "Null", 22: "EnumMember", 23: "Struct", 24: "Event",
    25: "Operator", 26: "TypeParameter",
}


def err(msg: str) -> None:
    print(msg, file=sys.stderr)


def lang_for_path(path: Path) -> str | None:
    return EXT_LANG.get(path.suffix.lower())


def unsupported(ext: str) -> int:
    ext = ext.lstrip(".").lower() or "unknown"
    err(f"unsupported_language:{ext}")
    return 2


def find_server(lang: str) -> list[str] | None:
    binary = SERVER_BIN[lang]
    found = shutil.which(binary)
    if not found:
        err(f"missing_server:{lang} ({binary} not on PATH)")
        return None
    return [found, *SERVER_ARGS[lang]]


def _quick_cmd(args: list[str], timeout: float = 2.0) -> str:
    try:
        res = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return ""


def find_tsserver(root: Path, server_path: str) -> str | None:
    """Dynamically locate typescript/lib/tsserver.js for typescript-language-server."""
    def check(p: Path) -> str | None:
        try:
            if p.is_file():
                return str(p)
        except OSError:
            pass
        return None

    # 1. Workspace root and ancestors.
    for base in [root, *root.parents]:
        hit = check(base / "node_modules" / "typescript" / "lib" / "tsserver.js")
        if hit:
            return hit

    # 2. The server's own install tree (bundled or sibling typescript).
    server_real = Path(os.path.realpath(server_path))
    for par in [server_real.parent, *server_real.parents]:
        for rel in (
            Path("node_modules/typescript/lib/tsserver.js"),
            Path("lib/node_modules/typescript/lib/tsserver.js"),
            Path("libexec/lib/node_modules/typescript/lib/tsserver.js"),
        ):
            hit = check(par / rel)
            if hit:
                return hit

    # 3. Global npm/pnpm roots.
    for tool in ("npm", "pnpm"):
        exe = shutil.which(tool)
        if not exe:
            continue
        out = _quick_cmd([exe, "root", "-g"])
        for line in out.splitlines():
            hit = check(Path(line.strip()) / "typescript" / "lib" / "tsserver.js")
            if hit:
                return hit

    # 4. pnpm content-addressable store (common when typescript is a transitive dep).
    pnpm = shutil.which("pnpm")
    if pnpm:
        store = _quick_cmd([pnpm, "store", "path"])
        if store and Path(store).is_dir():
            try:
                for hit_path in Path(store).glob("**/typescript/lib/tsserver.js"):
                    if hit_path.is_file():
                        return str(hit_path)
            except OSError:
                pass

    # 5. Local npx / opencode cache fallbacks.
    home = Path(os.path.expanduser("~"))
    import glob as _glob
    cache_patterns = [
        home / ".npm" / "_npx" / "*" / "node_modules" / "typescript" / "lib" / "tsserver.js",
        home / ".cache" / "opencode" / "npm" / "*" / "node_modules" / "typescript" / "lib" / "tsserver.js",
        home / ".cache" / "opencode" / "npm" / "*" / "*" / "node_modules" / "typescript" / "lib" / "tsserver.js",
    ]
    for pattern in cache_patterns:
        try:
            for match in _glob.glob(str(pattern)):
                hit = check(Path(match))
                if hit:
                    return hit
        except OSError:
            pass
    return None


def uri_to_path(uri: str) -> Path:
    parsed = urlparse(uri)
    if parsed.scheme == "file":
        return Path(unquote(parsed.path))
    return Path(uri)


def display_path(path: Path, root: Path) -> str:
    try:
        rel = os.path.relpath(str(path), str(root))
    except ValueError:
        return str(path)
    if rel.startswith(".." + os.sep) or rel == "..":
        return str(path)
    return rel.replace(os.sep, "/")


class LspClient:
    def __init__(
        self,
        cmd: list[str],
        root: Path,
        timeout: float = DEFAULT_TIMEOUT,
        initialization_options: dict | None = None,
    ):
        self.cmd = cmd
        self.root = root
        self.timeout = timeout
        self.initialization_options = initialization_options
        self.proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(root) if root.exists() else None,
            start_new_session=True,
        )
        self._write_lock = threading.Lock()
        self._cond = threading.Condition()
        self._next_id = 0
        self._responses: dict[int, dict] = {}
        self._diag_seen: set[str] = set()
        self._stderr_chunks: list[bytes] = []
        self._closed = False
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()
        self._err_thread = threading.Thread(target=self._drain_stderr, daemon=True)
        self._err_thread.start()

    # ---- transport ----
    def _drain_stderr(self) -> None:
        try:
            assert self.proc.stderr is not None
            while True:
                chunk = self.proc.stderr.read(4096)
                if not chunk:
                    break
                if sum(len(c) for c in self._stderr_chunks) < 65536:
                    self._stderr_chunks.append(chunk)
        except Exception:
            pass

    def _send_raw(self, payload: dict) -> None:
        data = json.dumps(payload).encode("utf-8")
        header = f"Content-Length: {len(data)}\r\n\r\n".encode("ascii")
        with self._write_lock:
            if self.proc.stdin is None:
                return
            try:
                self.proc.stdin.write(header + data)
                self.proc.stdin.flush()
            except (BrokenPipeError, OSError):
                pass

    def _read_message(self) -> dict | None:
        assert self.proc.stdout is not None
        stream = self.proc.stdout
        headers: dict[str, str] = {}
        while True:
            line = stream.readline()
            if not line:
                return None
            if line in (b"\r\n", b"\n"):
                break
            try:
                text = line.decode("ascii", "replace").strip()
            except Exception:
                continue
            if ":" in text:
                k, v = text.split(":", 1)
                headers[k.strip().lower()] = v.strip()
        length_str = headers.get("content-length")
        if not length_str:
            return None
        try:
            length = int(length_str)
        except ValueError:
            return None
        buf = bytearray()
        while len(buf) < length:
            chunk = stream.read(length - len(buf))
            if not chunk:
                return None
            buf.extend(chunk)
        try:
            return json.loads(buf.decode("utf-8", "replace"))
        except json.JSONDecodeError:
            return None

    def _read_loop(self) -> None:
        try:
            while not self._closed:
                msg = self._read_message()
                if msg is None:
                    break
                if "method" in msg and "id" in msg:
                    self._handle_server_request(msg)
                elif "id" in msg and ("result" in msg or "error" in msg):
                    with self._cond:
                        self._responses[msg["id"]] = msg
                        self._cond.notify_all()
                elif msg.get("method") == "textDocument/publishDiagnostics":
                    uri = (msg.get("params") or {}).get("uri")
                    if uri:
                        with self._cond:
                            self._diag_seen.add(uri)
                            self._cond.notify_all()
        except Exception:
            pass
        finally:
            with self._cond:
                self._cond.notify_all()

    def _handle_server_request(self, msg: dict) -> None:
        method = msg.get("method", "")
        params = msg.get("params") or {}
        req_id = msg.get("id")
        result = None
        if method == "workspace/configuration":
            items = params.get("items") or []
            result = [None] * len(items)
        elif method == "workspace/workspaceFolders":
            result = [{"uri": self.root.as_uri(), "name": self.root.name}]
        elif method == "workspace/applyEdit":
            result = {"applied": False}
        else:
            result = None
        self._send_raw({"jsonrpc": "2.0", "id": req_id, "result": result})

    def notify(self, method: str, params: dict | None = None) -> None:
        payload = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        self._send_raw(payload)

    def request(self, method: str, params: dict | None, timeout: float | None = None) -> dict:
        timeout = self.timeout if timeout is None else timeout
        with self._cond:
            self._next_id += 1
            req_id = self._next_id
        payload = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            payload["params"] = params
        self._send_raw(payload)
        deadline = time.monotonic() + timeout
        with self._cond:
            while req_id not in self._responses:
                if self.proc.poll() is not None and req_id not in self._responses:
                    # give reader a moment to flush any last frame
                    if not self._reader.is_alive():
                        break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"lsp_timeout:{method}")
                self._cond.wait(min(remaining, 0.2))
            return self._responses.pop(req_id, {"error": {"message": "server_closed"}})

    def wait_diagnostics(self, uri: str, timeout: float = 3.0) -> None:
        deadline = time.monotonic() + timeout
        with self._cond:
            while uri not in self._diag_seen:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return
                self._cond.wait(min(remaining, 0.2))

    # ---- lifecycle ----
    def initialize(self) -> dict:
        root_uri = self.root.as_uri()
        params = {
            "processId": os.getpid(),
            "clientInfo": {"name": "lsp_tool", "version": "1.0"},
            "rootUri": root_uri,
            "rootPath": str(self.root),
            "workspaceFolders": [{"uri": root_uri, "name": self.root.name or "root"}],
            "capabilities": {
                "workspace": {
                    "symbol": {"symbolKind": {"valueSet": list(SYMBOL_KINDS)}},
                    "workspaceFolders": True,
                    "configuration": True,
                },
                "textDocument": {
                    "definition": {"linkSupport": True},
                    "references": {},
                    "documentSymbol": {"hierarchicalDocumentSymbolSupport": True},
                    "callHierarchy": {},
                    "synchronization": {"didSave": True},
                },
            },
        }
        if self.initialization_options:
            params["initializationOptions"] = self.initialization_options
        resp = self.request("initialize", params)
        if "error" in resp:
            raise RuntimeError(f"initialize_failed:{resp['error']}")
        self.notify("initialized", {})
        return resp.get("result") or {}

    def did_open(self, path: Path, lang_id: str, wait: bool = True) -> str:
        uri = path.as_uri()
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        self.notify(
            "textDocument/didOpen",
            {
                "textDocument": {
                    "uri": uri,
                    "languageId": lang_id,
                    "version": 1,
                    "text": text,
                }
            },
        )
        if wait:
            self.wait_diagnostics(uri, timeout=3.0)
            time.sleep(0.25)
        return uri

    def close(self) -> None:
        if self._closed:
            return
        try:
            if self.proc.poll() is None:
                try:
                    self.request("shutdown", None, timeout=3.0)
                    self.notify("exit", None)
                except Exception:
                    pass
                try:
                    if self.proc.stdin:
                        self.proc.stdin.close()
                except Exception:
                    pass
                try:
                    self.proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    pass
        finally:
            self._closed = True
            try:
                # Kill the whole process group (tsserver etc. may be children).
                os.killpg(os.getpgid(self.proc.pid), signal.SIGTERM)
            except Exception:
                pass
            try:
                self.proc.wait(timeout=1.0)
            except Exception:
                try:
                    os.killpg(os.getpgid(self.proc.pid), signal.SIGKILL)
                except Exception:
                    try:
                        self.proc.kill()
                    except Exception:
                        pass


# ---- helpers ----
def read_line_text(path: Path, line0: int, cache: dict[Path, list[str]]) -> str:
    if path not in cache:
        try:
            cache[path] = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            cache[path] = []
    lines = cache[path]
    if 0 <= line0 < len(lines):
        text = lines[line0].strip()
        if len(text) > 160:
            text = text[:157] + "..."
        return text
    return ""


def format_location(uri: str, line0: int, col0: int, label: str, root: Path, cache: dict) -> str:
    path = uri_to_path(uri)
    line1 = line0 + 1
    col1 = col0 + 1
    label = " ".join(label.split())
    if label and len(label) > 160:
        label = label[:157] + "..."
    prefix = f"{display_path(path, root)}:{line1}:{col1}"
    return f"{prefix}  {label}" if label else prefix


def position_from_location(loc: dict) -> tuple[str, int, int] | None:
    uri = loc.get("uri") or loc.get("targetUri")
    if not uri:
        return None
    if "targetSelectionRange" in loc:
        pos = loc["targetSelectionRange"]["start"]
    elif "range" in loc:
        pos = loc["range"]["start"]
    elif "targetRange" in loc:
        pos = loc["targetRange"]["start"]
    else:
        return None
    return uri, int(pos.get("line", 0)), int(pos.get("character", 0))


def resolve_file_arg(arg: str, root: Path) -> Path:
    p = Path(arg)
    if p.is_absolute():
        return p
    cwd_candidate = Path.cwd() / p
    if cwd_candidate.exists():
        return cwd_candidate.resolve()
    return (root / p).resolve()


def infer_lang(root: Path) -> str | None:
    if not root.exists():
        return None
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in {".git", "node_modules", "__pycache__", "target", "dist", "build", ".venv", "venv"})
        for name in sorted(filenames):
            lang = EXT_LANG.get(Path(name).suffix.lower())
            if lang:
                return lang
    return None


def emit_locations(result, root: Path, cache: dict) -> int:
    if not result:
        return 0
    if isinstance(result, dict):
        result = [result]
    seen = set()
    lines = []
    for loc in result:
        if not isinstance(loc, dict):
            continue
        info = position_from_location(loc)
        if not info:
            continue
        uri, line0, col0 = info
        key = (uri, line0, col0)
        if key in seen:
            continue
        seen.add(key)
        path = uri_to_path(uri)
        label = read_line_text(path, line0, cache)
        lines.append(format_location(uri, line0, col0, label, root, cache))
    for line in lines:
        print(line)
    return len(lines)


def collect_symbols(symbols: list, out: list, container: str = "", default_uri: str | None = None) -> None:
    for sym in symbols or []:
        if not isinstance(sym, dict):
            continue
        name = sym.get("name") or ""
        kind = SYMBOL_KINDS.get(sym.get("kind"), "")
        uri = None
        line0 = col0 = 0
        loc = sym.get("location")
        if isinstance(loc, dict) and loc.get("uri"):
            uri = loc["uri"]
            rng = loc.get("range") or {}
            start = rng.get("start") or {}
            line0, col0 = int(start.get("line", 0)), int(start.get("character", 0))
        else:
            uri = sym.get("uri") or sym.get("targetUri") or default_uri
            rng = sym.get("selectionRange") or sym.get("range") or {}
            start = rng.get("start") or {}
            line0, col0 = int(start.get("line", 0)), int(start.get("character", 0))
        if uri:
            full = f"{container}.{name}" if container else name
            label = f"{full} [{kind}]" if kind else full
            out.append((uri, line0, col0, label))
        children = sym.get("children")
        if isinstance(children, list):
            collect_symbols(children, out, name, default_uri)


def emit_symbols(result, root: Path, default_uri: str | None = None) -> int:
    entries: list[tuple[str, int, int, str]] = []
    if isinstance(result, dict):
        result = [result]
    collect_symbols(result or [], entries, "", default_uri)
    seen = set()
    count = 0
    for uri, line0, col0, label in entries:
        path = uri_to_path(uri)
        key = (path, line0, col0, label)
        if key in seen:
            continue
        seen.add(key)
        print(format_location(uri, line0, col0, label, root, {}))
        count += 1
    return count


def request_nonempty(client: LspClient, method: str, params: dict, retries: int = 2, delay: float = 0.4):
    result = None
    for attempt in range(retries + 1):
        resp = client.request(method, params)
        if "error" in resp:
            if attempt == retries:
                raise RuntimeError(f"{method}_error:{resp['error']}")
            result = None
        else:
            result = resp.get("result")
            if result:
                return result
        if attempt < retries:
            time.sleep(delay)
    return result


def make_client(lang: str, root: Path, timeout: float) -> LspClient | None:
    cmd = find_server(lang)
    if not cmd:
        return None
    init_opts = None
    if lang in ("ts", "js"):
        tsserver = find_tsserver(root, cmd[0])
        if tsserver:
            init_opts = {"tsserver": {"path": tsserver}}
    return LspClient(cmd, root, timeout=timeout, initialization_options=init_opts)


# ---- command implementations ----
def run_query(args, root: Path, file_path: Path, lang: str) -> int:
    client = make_client(lang, root, args.timeout)
    if client is None:
        return 2
    try:
        client.initialize()
        uri = client.did_open(file_path, LANG_ID[lang])
        if lang in ("ts", "js"):
            # Without a tsconfig, tsserver only knows opened files; open siblings for cross-file refs.
            opened = {file_path.resolve()}
            for sibling in iter_lang_files(root, lang, limit=80):
                if sibling.resolve() not in opened:
                    client.did_open(sibling, LANG_ID[lang], wait=False)
                    opened.add(sibling.resolve())
            if len(opened) > 1:
                time.sleep(0.35)
        cache: dict[Path, list[str]] = {}
        line0 = args.line - 1
        col0 = args.col - 1
        if line0 < 0 or col0 < 0:
            err("invalid_position: LINE and COL are 1-indexed positive integers")
            return 1
        base_params = {
            "textDocument": {"uri": uri},
            "position": {"line": line0, "character": col0},
        }
        if args.command == "definition":
            result = request_nonempty(client, "textDocument/definition", base_params)
            emit_locations(result, root, cache)
        elif args.command == "references":
            params = dict(base_params)
            params["context"] = {"includeDeclaration": False}
            result = request_nonempty(client, "textDocument/references", params)
            emit_locations(result, root, cache)
        elif args.command == "call-hierarchy":
            prep = request_nonempty(client, "textDocument/prepareCallHierarchy", base_params)
            if not prep:
                return 0
            items = prep if isinstance(prep, list) else [prep]
            direction = args.direction or "both"
            rows: list[tuple[str, int, int, str]] = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                item_name = item.get("name") or ""
                if direction in ("in", "both"):
                    resp = client.request("callHierarchy/incomingCalls", {"item": item})
                    calls = resp.get("result") or []
                    for call in calls if isinstance(calls, list) else []:
                        frm = call.get("from") or {}
                        furi = frm.get("uri")
                        if not furi:
                            continue
                        rng = frm.get("selectionRange") or frm.get("range") or {}
                        start = rng.get("start") or {}
                        rows.append((
                            furi,
                            int(start.get("line", 0)),
                            int(start.get("character", 0)),
                            f"{frm.get('name', '')} -> {item_name}",
                        ))
                if direction in ("out", "both"):
                    resp = client.request("callHierarchy/outgoingCalls", {"item": item})
                    calls = resp.get("result") or []
                    for call in calls if isinstance(calls, list) else []:
                        to = call.get("to") or {}
                        turi = to.get("uri")
                        if not turi:
                            continue
                        rng = to.get("selectionRange") or to.get("range") or {}
                        start = rng.get("start") or {}
                        rows.append((
                            turi,
                            int(start.get("line", 0)),
                            int(start.get("character", 0)),
                            f"{item_name} -> {to.get('name', '')}",
                        ))
            seen = set()
            for turi, rline, rcol, label in rows:
                key = (turi, rline, rcol, label)
                if key in seen:
                    continue
                seen.add(key)
                print(format_location(turi, rline, rcol, label, root, cache))
        else:
            err(f"unknown_command:{args.command}")
            return 1
        return 0
    except TimeoutError as exc:
        err(str(exc))
        return 1
    except RuntimeError as exc:
        err(str(exc))
        return 1
    finally:
        client.close()


def run_document_symbols(args, root: Path, file_path: Path, lang: str) -> int:
    client = make_client(lang, root, args.timeout)
    if client is None:
        return 2
    try:
        client.initialize()
        uri = client.did_open(file_path, LANG_ID[lang])
        result = request_nonempty(client, "textDocument/documentSymbol", {"textDocument": {"uri": uri}})
        emit_symbols(result, root, default_uri=uri)
        return 0
    except TimeoutError as exc:
        err(str(exc))
        return 1
    except RuntimeError as exc:
        err(str(exc))
        return 1
    finally:
        client.close()


def iter_lang_files(root: Path, lang: str, limit: int = 80) -> list[Path]:
    if not root.exists():
        return []
    allowed_exts = {ext for ext, lg in EXT_LANG.items() if lg == lang}
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in {".git", "node_modules", "__pycache__", "target", "dist", "build", ".venv", "venv"}
        )
        for name in sorted(filenames):
            if Path(name).suffix.lower() in allowed_exts:
                found.append(Path(dirpath) / name)
                if len(found) >= limit:
                    return found
    return found


def first_file_for_lang(root: Path, lang: str) -> Path | None:
    files = iter_lang_files(root, lang, limit=1)
    return files[0] if files else None


def run_workspace_symbols(args, root: Path, lang: str) -> int:
    client = make_client(lang, root, args.timeout)
    if client is None:
        return 2
    try:
        client.initialize()
        # Open a representative file so project-based servers load the workspace.
        first = first_file_for_lang(root, lang)
        if first is not None:
            client.did_open(first, LANG_ID[lang])
        time.sleep(0.4)
        result = request_nonempty(
            client,
            "workspace/symbol",
            {"query": args.query},
            retries=2,
            delay=0.5,
        )
        emit_symbols(result, root)
        return 0
    except TimeoutError as exc:
        err(str(exc))
        return 1
    except RuntimeError as exc:
        err(str(exc))
        return 1
    finally:
        client.close()


def run_lsp_command(args, root: Path) -> int:
    if not root.exists():
        err(f"root_not_found:{root}")
        return 1

    if args.command == "workspace-symbol":
        lang = getattr(args, "lang", None)
        if lang:
            lang = lang.lower()
            aliases = {"typescript": "ts", "javascript": "js", "python": "py", "golang": "go", "rust": "rs"}
            lang = aliases.get(lang, lang)
            if lang not in SERVER_BIN:
                return unsupported(lang)
        else:
            lang = infer_lang(root)
            if not lang:
                return unsupported("unknown")
        return run_workspace_symbols(args, root, lang)

    raw_file = getattr(args, "file", None)
    if not raw_file:
        err("missing_file")
        return 1
    file_path = resolve_file_arg(raw_file, root)
    if not file_path.exists():
        err(f"file_not_found:{raw_file}")
        return 1
    file_path = file_path.resolve()
    lang = lang_for_path(file_path)
    if not lang:
        return unsupported(file_path.suffix or "unknown")

    if args.command == "document-symbols":
        return run_document_symbols(args, root, file_path, lang)
    return run_query(args, root, file_path, lang)


# ---- self-test ----
def run_cli(*cli_args: str, timeout: float = 90.0) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, os.path.abspath(__file__), *cli_args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def assert_true(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def self_test() -> int:
    failures: list[str] = []
    with tempfile.TemporaryDirectory(prefix="lsp_tool_selftest_") as tmp:
        root = Path(tmp)

        # --- TypeScript ---
        ts_src = root / "tsproj" / "src"
        ts_src.mkdir(parents=True)
        (ts_src / "math.ts").write_text(
            "export function addNumbers(a: number, b: number): number {\n"
            "  return a + b;\n"
            "}\n"
            "\n"
            "export class Calculator {\n"
            "  multiply(x: number, y: number): number {\n"
            "    return x * y;\n"
            "  }\n"
            "}\n",
            encoding="utf-8",
        )
        (ts_src / "main.ts").write_text(
            "import { addNumbers, Calculator } from './math';\n"
            "\n"
            "export function compute(): number {\n"
            "  const calc = new Calculator();\n"
            "  return addNumbers(calc.multiply(2, 3), 4);\n"
            "}\n",
            encoding="utf-8",
        )
        # --- Python ---
        py_dir = root / "pyproj"
        py_dir.mkdir()
        (py_dir / "helpers.py").write_text(
            "def add_numbers(a, b):\n"
            "    return a + b\n"
            "\n"
            "class Calculator:\n"
            "    def multiply(self, x, y):\n"
            "        return x * y\n",
            encoding="utf-8",
        )
        (py_dir / "app.py").write_text(
            "from helpers import add_numbers, Calculator\n"
            "\n"
            "def compute():\n"
            "    calc = Calculator()\n"
            "    return add_numbers(calc.multiply(2, 3), 4)\n",
            encoding="utf-8",
        )
        # --- Go ---
        go_dir = root / "goproj"
        go_dir.mkdir()
        (go_dir / "go.mod").write_text("module example.com/goproj\n\ngo 1.21\n", encoding="utf-8")
        (go_dir / "main.go").write_text(
            "package main\n"
            "\n"
            "func Helper(v int) int {\n"
            "\treturn v + 1\n"
            "}\n"
            "\n"
            "func Caller() int {\n"
            "\treturn Helper(41)\n"
            "}\n"
            "\n"
            "func main() {\n"
            "\t_ = Caller()\n"
            "}\n",
            encoding="utf-8",
        )
        # --- Java (unsupported) ---
        (root / "Pay.java").write_text("public class Pay {}\n", encoding="utf-8")

        def check(name: str, fn) -> None:
            try:
                fn()
                print(f"PASS {name}")
            except Exception as exc:  # noqa: BLE001
                failures.append(f"{name}: {exc}")
                print(f"FAIL {name}: {exc}")

        # TS definition: addNumbers usage at main.ts line 5, col 10 (1-indexed inside addNumbers)
        def ts_definition() -> None:
            res = run_cli(
                "definition", "tsproj/src/main.ts", "5", "10",
                "--root", str(root),
            )
            assert_true(res.returncode == 0, f"exit={res.returncode} stderr={res.stderr.strip()}")
            out = res.stdout
            assert_true("tsproj/src/math.ts:1:17" in out, f"missing definition location, out={out!r}")
            assert_true("addNumbers" in out, f"missing symbol text, out={out!r}")

        def ts_references() -> None:
            res = run_cli(
                "references", "tsproj/src/math.ts", "1", "17",
                "--root", str(root),
            )
            assert_true(res.returncode == 0, f"exit={res.returncode} stderr={res.stderr.strip()}")
            out = res.stdout
            assert_true("tsproj/src/main.ts:5:" in out, f"missing reference in main.ts, out={out!r}")
            refs_line = [ln for ln in out.splitlines() if "tsproj/src/main.ts:5:" in ln]
            assert_true(any("addNumbers" in ln for ln in refs_line), f"bad reference label, out={out!r}")

        def ts_document_symbols() -> None:
            res = run_cli("document-symbols", "tsproj/src/math.ts", "--root", str(root))
            assert_true(res.returncode == 0, f"exit={res.returncode} stderr={res.stderr.strip()}")
            out = res.stdout
            assert_true("addNumbers" in out, f"missing addNumbers in {out!r}")
            assert_true("Calculator" in out and "multiply" in out, f"missing class/method in {out!r}")

        def ts_workspace_symbol() -> None:
            res = run_cli(
                "workspace-symbol", "addNumbers", "--lang", "ts", "--root", str(root / "tsproj")
            )
            assert_true(res.returncode == 0, f"exit={res.returncode} stderr={res.stderr.strip()}")
            out = res.stdout
            assert_true("addNumbers" in out and "math.ts" in out, f"bad workspace symbols, out={out!r}")

        # Python
        def py_definition() -> None:
            res = run_cli("definition", "pyproj/app.py", "5", "12", "--root", str(root))
            assert_true(res.returncode == 0, f"exit={res.returncode} stderr={res.stderr.strip()}")
            out = res.stdout
            assert_true("pyproj/helpers.py:1:" in out and "add_numbers" in out, f"out={out!r}")

        def py_references() -> None:
            res = run_cli("references", "pyproj/helpers.py", "1", "5", "--root", str(root))
            assert_true(res.returncode == 0, f"exit={res.returncode} stderr={res.stderr.strip()}")
            out = res.stdout
            assert_true("pyproj/app.py:5:" in out, f"out={out!r}")

        def py_document_symbols() -> None:
            res = run_cli("document-symbols", "pyproj/helpers.py", "--root", str(root))
            assert_true(res.returncode == 0, f"exit={res.returncode} stderr={res.stderr.strip()}")
            out = res.stdout
            assert_true("add_numbers" in out and "Calculator" in out and "multiply" in out, f"out={out!r}")

        # Go
        def go_definition() -> None:
            res = run_cli("definition", "goproj/main.go", "8", "9", "--root", str(root))
            assert_true(res.returncode == 0, f"exit={res.returncode} stderr={res.stderr.strip()}")
            out = res.stdout
            assert_true("goproj/main.go:3:" in out and "Helper" in out, f"out={out!r}")

        def go_references() -> None:
            res = run_cli("references", "goproj/main.go", "3", "6", "--root", str(root))
            assert_true(res.returncode == 0, f"exit={res.returncode} stderr={res.stderr.strip()}")
            out = res.stdout
            assert_true("goproj/main.go:8:" in out, f"out={out!r}")

        def go_document_symbols() -> None:
            res = run_cli("document-symbols", "goproj/main.go", "--root", str(root))
            assert_true(res.returncode == 0, f"exit={res.returncode} stderr={res.stderr.strip()}")
            out = res.stdout
            assert_true("Helper" in out and "Caller" in out and "main" in out, f"out={out!r}")

        def go_workspace_symbol() -> None:
            res = run_cli(
                "workspace-symbol", "Helper", "--lang", "go", "--root", str(root / "goproj")
            )
            assert_true(res.returncode == 0, f"exit={res.returncode} stderr={res.stderr.strip()}")
            out = res.stdout
            assert_true("Helper" in out and "main.go" in out, f"out={out!r}")

        def go_call_hierarchy() -> None:
            res = run_cli(
                "call-hierarchy", "goproj/main.go", "3", "6",
                "--direction", "in", "--root", str(root),
            )
            assert_true(res.returncode == 0, f"exit={res.returncode} stderr={res.stderr.strip()}")
            out = res.stdout
            assert_true("Caller" in out and "Helper" in out, f"out={out!r}")
            res_out = run_cli(
                "call-hierarchy", "goproj/main.go", "7", "6",
                "--direction", "out", "--root", str(root),
            )
            assert_true(res_out.returncode == 0, f"exit={res_out.returncode} stderr={res_out.stderr.strip()}")
            out2 = res_out.stdout
            assert_true("Caller" in out2 and "Helper" in out2, f"out={out2!r}")

        # Unsupported language
        def java_unsupported() -> None:
            res = run_cli("definition", "Pay.java", "1", "1", "--root", str(root))
            assert_true(res.returncode == 2, f"expected exit 2, got {res.returncode} stderr={res.stderr.strip()}")
            assert_true(
                "unsupported_language:java" in res.stderr,
                f"missing unsupported_language:java, stderr={res.stderr!r}",
            )

        check("ts-definition", ts_definition)
        check("ts-references", ts_references)
        check("ts-document-symbols", ts_document_symbols)
        check("ts-workspace-symbol", ts_workspace_symbol)
        check("py-definition", py_definition)
        check("py-references", py_references)
        check("py-document-symbols", py_document_symbols)
        check("go-definition", go_definition)
        check("go-references", go_references)
        check("go-document-symbols", go_document_symbols)
        check("go-workspace-symbol", go_workspace_symbol)
        check("go-call-hierarchy", go_call_hierarchy)
        check("java-unsupported", java_unsupported)

    if failures:
        err(f"self_test_failed:{len(failures)}")
        for failure in failures:
            err(f" - {failure}")
        return 1
    print("self_test_passed:13")
    return 0


# ---- CLI ----
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lsp_tool.py",
        description="Stdio JSON-RPC LSP client for TS/JS, Python, Go, and Rust.",
    )
    parser.add_argument("--self-test", action="store_true", help="Run live LSP integration self-test")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="Per-request timeout seconds")
    sub = parser.add_subparsers(dest="command")

    for name in ("definition", "references"):
        p = sub.add_parser(name)
        p.add_argument("file")
        p.add_argument("line", type=int)
        p.add_argument("col", type=int)
        p.add_argument("--root", default=None)

    p_doc = sub.add_parser("document-symbols")
    p_doc.add_argument("file")
    p_doc.add_argument("--root", default=None)

    p_ws = sub.add_parser("workspace-symbol")
    p_ws.add_argument("query")
    p_ws.add_argument("--lang", default=None, choices=["ts", "js", "py", "go", "rs", "typescript", "javascript", "python", "golang", "rust"])
    p_ws.add_argument("--root", default=None)

    p_ch = sub.add_parser("call-hierarchy")
    p_ch.add_argument("file")
    p_ch.add_argument("line", type=int)
    p_ch.add_argument("col", type=int)
    p_ch.add_argument("--direction", choices=["in", "out", "both"], default="both")
    p_ch.add_argument("--root", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    if not args.command:
        parser.print_usage(sys.stderr)
        return 1
    root_arg = getattr(args, "root", None)
    root = Path(root_arg).expanduser().resolve() if root_arg else Path.cwd().resolve()
    return run_lsp_command(args, root)


if __name__ == "__main__":
    sys.exit(main())
