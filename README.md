<img src="assets/icon.svg" width="64" height="64" alt="">

# agent-search (`ags`)

A fast, native, offline-by-default, agent-oriented retrieval CLI built in Blood.

> **Pre-alpha toolchain notice:** `agent-search` is compiled with Blood `0.0.25`, a pre-alpha compiler. Verify builds against the pinned hashes in `blood.lock`. The `find` command is **provisional** (ranking heuristics and flags may evolve).

## Install on `PATH`

Build the binary from source and link both names into `~/.local/bin`:

```sh
blood build agent_search.main -o ./agent-search
ln -sf agent-search ags
mkdir -p ~/.local/bin
ln -sf "$(pwd)/agent-search" ~/.local/bin/agent-search
ln -sf "$(pwd)/ags" ~/.local/bin/ags
```

Make sure `~/.local/bin` is on your `PATH`:

```sh
export PATH="$HOME/.local/bin:$PATH"
```

## Quick start

```sh
# Exact or regex search (respects .gitignore/.ignore/.agent-searchignore/.gitattributes,
# VCS internals, vendor/build/lockfiles, generated, and sensitive-file skips by default)
ags grep "validateSession"
ags grep -E "fn\s+parse" --type rust --snippet
ags grep -E "function\s+validate" --type ts --snippet

# Fast file discovery
ags glob "**/*.ts" --depth ..3
ags glob --tree-summary

# Context-aware source reading (with line ranges, symbols, or batching)
# Note: --complete-unit and --around require a path:LINE anchor and are mutually exclusive.
ags read src/main.ts:10-40
ags read src/main.ts:15 --complete-unit
ags read src/main.ts:15 --around 2
ags read --stdin < paths.txt

# Adaptive discovery [provisional] (natural-language words + predicates)
ags find session expiry --type ts
ags find --content "TODO" --changed

# Local content-hash cache
ags cache status
ags cache prune --max-age-days 30
ags cache clear

# [optional] Structural CodeGraph navigation (Part II)
ags graph index
ags graph symbol parse_args
ags graph callers validateSession
ags graph impact src/auth.ts

# [optional] Stdio MCP server wrapper over core commands (Part II.8)
# Prefer the native CLI when shell or Code Mode is available.
ags mcp
```

### Language support

Tier-1 support covers **TypeScript/JavaScript** (incl. TSX/JSX), **Python**, **Go**, and **Rust**. Other file extensions (including `.blood`) are searched lexically only.

## Output formats

- `--format text` (default on TTY): compact `grammar` rendering (`@path:line`, `=snippet`, `#done ...`). When `--metadata` is passed, `;meta=...` is appended to records. `--render` is locked to `grammar` (see [DECISIONS.md](DECISIONS.md) E1).
- `--format tsv` (default when piped): tab-separated rows with `# meta: {...}` on `stderr`, followed by `# cliffs: ...` on `stderr` when non-null (never suppressed by `--quiet`).
- `--format jsonl`: deterministic JSON lines (`v:1`); `schema:"1.0.2"` appears on the trailing `{"v":1,"type":"meta",...}` record.

Run `ags --help` for the full flag list.

## Exit codes

- `0`: results returned or command succeeded.
- `1`: exhaustive zero-result search, missing exact symbol, or zero-verified graph stop.
- `2`: error (invalid args, path escape, missing file) or resource-cap zero-result stop (timeout, byte/AST budget).

## Security & honesty

- **Offline by default:** no network calls and no telemetry.
- **Sensitive-file skipping:** secret-like paths (e.g., `.env`, private keys) are skipped by default; `skip` counts are reported explicitly.
- **Untrusted content framing:** repository text emitted by `grep`, `read`, and `find` is fenced with `UNTRUSTED REPOSITORY CONTENT BEGIN/END <nonce>` markers so agents can treat file contents as data rather than instructions.

## Layout & verification

- `src/` — Blood source files (`namespace agent_search`: core at `src/`, commands in `src/cmd/`, CodeGraph in `src/graph/`, MCP wrapper in `src/mcp/`)
- `tests/` — Blood test suites (`*_tests.blood`)
- `probes/` — compiler conformance probe (`core_probe.sh` / `core_probe.out`)
- `tools/` — verification and local utilities (`tools/verify.sh`, `tools/ags-report`, `tools/ags_logger_shim.c`)
- `benchmarks/` — reproducible benchmark scripts and recorded results

```sh
blood check
blood test
blood lint
sh tools/verify.sh
```

`blood.lock` pins the exact Blood `0.0.25` compiler commit hash (`427981f4d5a53da52eaa1f70b75170bd23c2de46`), dependency commits/blake3 hashes (matching `package.lock`), probe harness SHA-256 (`probes/core_probe.sh`), and passing probe output SHA-256 (`probes/core_probe.out`). Locked intentional overrides live in [DECISIONS.md](DECISIONS.md).
