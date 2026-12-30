# Agent-Search — Authoritative Specification (v1.0.3)

> **Document status:** v1.0.3 Consolidated Specification  
> **Scope:** Documentation & architecture specification only (no implementation claims)  
> **Revision:** 2026-12-30 — Back-port of locked project decisions from `DECISIONS.md` (E1 `--render` lock, MIT license selection, build/toolchain status, repo layout).  
> **Wire schema note:** The JSONL/TSV wire schema version stays `"1.0.2"` (`"schema":"1.0.2"`, `schema_version` in `blood.lock`); this is a documentation revision only and does not bump the wire schema, so existing parsers and tests remain compatible.  
> **Changes from v1.0.2:** This revision back-ports locked project decisions recorded in `DECISIONS.md` (the live decision log, authoritative over this document's provisional defaults). E1 is resolved: `--render` is **locked to `grammar`** (commit `e9db83c`; evidence: `benchmarks/e1_render_results.json` 8,405 B / 2,104 est. tokens vs textual 8,697 B / 2,176 and terminal 9,312 B / 2,330; `live_results.json` 1.00 pass rate; `hard_results.json` 1.00 pass rate vs textual 0.80), so `textual` and `terminal` are removed from the shipped CLI (§3.1, §5.2, §7, §10). It records the selected license as **MIT** (`Copyright (c) 2026 Effizienzal`, `https://github.com/Effizienzal/agent-search`) (§IV.1, §IV.6); adds a factual build-lock status note (Blood `0.0.25` commit `427981f4d5a53da52eaa1f70b75170bd23c2de46` pinned in `blood.lock` + `package.lock`, `probes/core_probe.sh` currently a portable toolchain check rather than the full II.1 8-case probe, current store using Blood's `bsqlite` pending the II.2 conformance matrix and vendored SQLite `>= 3.51.3` C-FFI, and supported Blood `0.0.25` release hosts) (§1, §II.1); and documents the repository layout (§1).  
> **Document structure:**
> - **Part I — Core Specification (v1.0 Baseline):** Binding rules, contracts, and behaviors required for v1.0.
> - **Part II — Optional Modules (Complete CodeGraph Spec & Optional MCP Wrapper):** Full specifications for the optional embedded CodeGraph engine—including Blind-Spot Manifests (II.9) and opt-in Seeded PPR (II.10)—and the optional MCP wrapper. Neither module is required for core CLI + Code Mode operation.
> - **Part III — Experimental Backlog (Unapproved Research Candidates):** Techniques worth benchmarking *before* committing to any baseline contract.
> - **Part IV — Exploratory Monetization & Launch Strategy:** Reconciled licensing, revenue reality, zero-budget bootstrap sequence, and launch guidance.

---

# Part I — Core Specification (v1.0 Baseline)

## 1. Product Identity & Core Philosophy

**Agent-Search** (CLI binary: `agent-search`, short alias: `ags`) is a **fast, native, agent-oriented retrieval CLI** that improves how AI coding agents discover, inspect, and retrieve source code.

It exists to **replace unnecessary shell wandering and noisy reads**—not to add another layer of tools on top of them, and not to become a mandatory code-intelligence platform.

### Core Design Principles

1. **CLI-first architecture (MCP optional):** Agent-Search is primarily a native CLI invoked directly via shell and Harness Code Mode. **MCP is never required**—an optional thin `agent-search mcp` wrapper is documented in **Part II.8** purely for users whose harnesses require MCP.
2. **CLI owns retrieval intelligence; harnesses stay thin:** Agent-Search handles discovery, filtering, boundary recovery, and exact retrieval; Code Mode handles multi-step orchestration.
3. **Zero user-installed runtime dependencies:** Ships as a single self-contained native binary. No Docker, no background daemon, no external database server, and no external indexer required to run. *(Any library embedded at compile time is a build-time dependency, not a runtime dependency.)*
4. **Replace, don't pile on:** Adding specialized tools *in addition to* shell searches may increase token cost or hurt accuracy (**hypothesis**, measured only under §10 Arms 2b/E7 — no frontier-model effect is asserted without that evidence). Agent-Search must outperform or enrich existing `rg` + targeted-read workflows on **total task cost**.
5. **Exactness over cleverness:** Never summarize, rewrite, or silently alter source code on exact `read`.
6. **Optional structural intelligence:** Core `grep`, `glob`, `read`, and `find` must work completely without a persistent CodeGraph.
7. **Benchmark-driven decisions:** Nothing enters the core baseline solely because an external blog or paper reported a win.

### Target Implementation Runtime

- **User-Selected Target Runtime:** **Blood** (`anomalyco/blood`, MIT) — native compilation, ownership checks without lifetimes, `@derive` codegen, structured concurrency scopes, typed services (`needs { fs, clock }`), property-based testing, and model checking (`verify`).
- **Maturity Caveat & Pin:** Blood is early pre-alpha with no backward compatibility before 1.0 and known ownership-checker gaps. The repository MUST contain a build lock (for example `blood.lock`) naming the exact Blood compiler commit and CI MUST build only with that commit; no floating release channel is permitted. A named commit is a build prerequisite, not a claim that this document can choose one. A build is **conforming** iff the in-repo lock names the exact commit plus its probe harness hash and passing probe output hash (II.1/II.2); without a lock entry no conforming build exists and the runtime dependency must be re-selected by project decision recorded in the lock — this specification deliberately does not invent a commit.
- **Optional Persistent-Store Backend:** Part II's embedded SQLite store uses a vendored SQLite `>= 3.51.3` library through C-FFI by default. Blood's built-in `sql.sqlite` (`bsqlite`) MAY replace it only after passing the storage test matrix in II.2; until then `bsqlite` is not a conforming backend.

### Build Lock & Toolchain Status (factual, as of v1.0.3)

- **Toolchain pin:** The repository pins Blood `0.0.25` commit `427981f4d5a53da52eaa1f70b75170bd23c2de46` in `blood.lock` and `package.lock`.
- **Probe status:** Current `probes/core_probe.sh` is a 2-line portable toolchain check only, **not** yet the full 8-case conformance probe required by II.1; the full conformance probe is tracked as a follow-up and has not yet been verified.
- **Persistent store status:** The current persistent store uses Blood's `bsqlite` (pinned in `package.blood` / `blood.lock`), not yet a vendored SQLite `>= 3.51.3` linked via C-FFI. The II.2 conformance matrix for `bsqlite` (version `>= 3.51.3`, foreign keys/cascade, concurrent reader+writer, WAL recovery, backup/immutable/DELETE sealing) is a requirement, not a claim that it has passed; it has not yet been verified.
- **Supported Blood `0.0.25` release hosts:** macOS arm64, Linux x86_64/arm64, Windows x86_64 (experimental). Intel macOS is cross-compile only, and Windows arm64 is not published yet.

### Repository Layout

- `src/` — core Blood sources (namespace `agent_search`)
- `src/cmd/` — CLI command implementations
- `src/graph/` — optional CodeGraph (Part II)
- `src/mcp/` — optional stdio MCP wrapper (Part II.8)
- `tests/` — Blood test suites (`*_tests.blood`)
- `probes/` — toolchain/conformance probe and expected output
- `tools/` — verification and local utility scripts (`tools/verify.sh`, `tools/ags-report`)
- `benchmarks/` — reproducible benchmark scripts and JSON results
- `docs/` — specification and supporting documentation

---

## 2. The Foundational Rules

Every command in Agent-Search obeys **two non-negotiable 3-rule frameworks**.

### 2.1 The Three Optimization Dimensions

These three dimensions are strictly distinct. Every feature must state which dimension it targets and be measured by that dimension's primary metric.

| Dimension | Core Question | Core Mechanisms | Primary Metric |
|---|---|---|---|
| **1. Output Compression** | How can the same necessary evidence use fewer model-facing tokens? | Progressive retrieval levels (`location` default), deduplicated headers, compact line prefixes, explicit budgets, independent A/B/C final render formats | Model-facing tokens for an equivalent, correctly understood result |
| **2. Context Optimization** | How can each returned token carry more useful, complete evidence? | Semantic boundary recovery for incomplete windows, noise/vendor/ignore pruning, scope coordinates, hit-kind hints, `find` relevance ranking | Task success within budget & complete relevant units per 1,000 tokens |
| **3. Context Management** | How can prior retrieval work be reused safely without assuming what remains in model context? | Content-hash-keyed caching (disk/CPU reuse), safe coordinate handoff, explicitly opt-in delta reads | Cold vs. warm latency, redundant disk/parse work avoided, safe reuse rate |

**Cross-cutting engineering factor — Execution Efficiency:** Startup speed, single-pass traversal, early exit, streaming, bounded parallelism, and lazy parsing accelerate all three dimensions, but they are **not** a fourth optimization dimension.

**Critical Context Management Boundary:** Agent-Search knows what it *previously searched or returned*, never what the model *still remembers* after context compaction, prompt edits, or parallel tool calls. Therefore:

- Cache state **never** proves that source text is still in model context.
- Normal `read`, `grep`, `glob`, and `find` calls **never** suppress requested source simply because it was returned earlier.
- Delta-only responses are **strictly explicit and opt-in**.

### 2.2 The Three Honesty Rules

1. **Explicit State Reporting (No Silent Changes):** Never silently omit source, truncate results, expand or clamp ranges, drop ignored/permission-denied directories, relax hard predicates, or substitute fuzzy matches for exact lookups. Always emit explicit fields/markers: `truncated`, `omitted`, `requested→returned`, `clamped`, `expanded`, `stale`, `complete_unit`, `skipped_counts`, and `warnings`.
2. **Truthful Totals:** `total` is emitted as an integer **only** when the scan/traversal completed exhaustively (`completed: true`), in the **per-mode unit** defined in §6.1's mode table (entries: matching result entries, read: attempted entries; counts: summed matches; tree_summary: matching directory entries pre-limit; graph/cache/admin: per II.5/§8.5). No universal unit is imposed across modes. Whenever an uncompleted scan/traversal (budget, timeout, cliff, or early exit) leaves the operation non-exhaustive, emit `total: null` (`total: unknown` in text mode) alongside `shown: N`, `completed: false`, and the relevant omission markers. `--limit` applied **after** an exhaustive scan (for example `glob --sort mtime|size`) does not affect exhaustiveness: `completed:true`, exact `total`, `omitted = total - shown` **in `entries` mode only** (counts/tree_summary/cache/admin omitted units are defined per-mode in §6.1 and never use this equation). Sole exception: batch `read --stdin` aggregate exit (§8.3); its per-entry `not_found` is not single-read `PATH_NOT_FOUND`. A separate observed integer `files_scanned` reports how many files were actually scanned. `total` never counts skipped files.
3. **One Authoritative Exit-Code Contract:** Identical across **every** command in Agent-Search:
   - `0` — Success (at least one result found, or requested read/operation succeeded).
   - `1` — Valid query, **zero results** matched on an exhaustive scan (including a missing exact symbol), or a zero-verified graph traversal whose reachable graph was fully examined and whose only stop causes are declared blind-spot cliffs (II.9).
   - `2` — **Error** (invalid flags, empty pattern, path traversal, resource limit exceeded, binary/encoding error, unreadable path, I/O error). A timeout, budget, or resource cap (including `--max-nodes`) that stops an operation with zero results is an error (`RESOURCE_LIMIT`), never exit `1`. Sole exceptions: a graph traversal that stopped **only** at II.9 cliffs within the requested bounds (exit `1`, `total:null`), and PPR-ranked mode with zero resolved seeds (no traversal performed; exit `1`, `completed:false`, `total:null`, warnings `seed_unresolved:*`).
   - *Fine-grained error causes belong exclusively in the structured error `code` field on `stderr`—never as extra exit codes.*

---

## 3. Core Architecture: Code Mode & Total Task Cost

### 3.1 The Two Output Layers

Agent-Search keeps machine/script output strictly separate from model-facing presentation:

| Layer | Audience | Flag | Allowed Values in v1.0 |
|---|---|---|---|
| **Output / Machine Layer** | Code Mode scripts, pipes, TTY humans | `--format` | `text` (default TTY), `tsv` (default non-TTY pipe), `jsonl` |
| **Model-Facing Presentation Layer** | Language model (final rendered view) | `--render` | `grammar` (locked default per `DECISIONS.md` E1, commit `e9db83c`); `textual` and `terminal` removed from shipped CLI |

*Do not mix `--render` experiments or experimental formats (such as `TOON`) into the `--format` contract.* With `--format jsonl|tsv`, a non-default `--render` is `INVALID_ARGS`; `--render` applies only to `--format text`. E1 is resolved and locked to `grammar` (see `DECISIONS.md`): `grammar` used 8,405 B / 2,104 est. tokens vs textual 8,697 B / 2,176 and terminal 9,312 B / 2,330 in `benchmarks/e1_render_results.json`, with 1.00 pass rate in `benchmarks/live_results.json` and `benchmarks/hard_results.json` (vs textual 0.80).

### 3.2 Total Task Cost Vector

Efficiency means lower **total task cost**, not shortest single-command output. A shorter format is not a win if it causes extra follow-up reads; the benchmark protocol (§10) quantifies that trade-off with pre-registered weights rather than an unweighted sum.

```text
total_task_cost_vector = {
  model_tokens: instructions + scripts + tool_outputs + final_outputs,
  tool_calls_and_round_trips,
  wall_clock_latency_ms_cold,
  wall_clock_latency_ms_warm,
  follow_up_reads_and_rework,
  retry_cost_from_failures
}

cost_units(cell) = model_tokens                     # counted once, incl. rework/retry tokens
  + lambda_calls  * first_executions                  # disjoint: first executions only
  + lambda_time   * wall_clock_latency_ms_cell        # _cold or _warm per cell
  + lambda_rework * follow_up_reads                   # disjoint penalty: reads beyond first
  + lambda_retry  * retries                           # disjoint penalty: executions after failure
```

The component vector is always reported. The scalar `cost_units(cell)` (§10 definitions: disjoint penalty-only components, tokens/latency counted once) is used only with `lambda_*` weights pre-registered in the benchmark manifest before runs; post-hoc weight changes invalidate the run (§10.1).

---

## 4. Universal Retrieval Levels vs. File Metadata

This specification restores a strict separation between **progressive retrieval depth** (how much *source evidence* is returned) and **file metadata** (properties *about* files).

### 4.1 The Three Progressive Retrieval Levels

| Level | Flag | What It Provides | Applies To |
|---|---|---|---|
| **1. Location** *(default for search)* | `--level location` (shorthand: `--loc`) | *Where* relevant information exists: `path:line` (plus optional `scope:a-b` coordinates and short reason/kind tag). **No source text.** | `grep`, `glob` (paths only), `find` |
| **2. Snippet** | `--level snippet` (shorthand: `--snippet` or `--hit`) | A **small, bounded evidence window** around the match: the matched line plus up to `--snippet-lines N` lines on each side (`N = 0..2` only; larger values are `INVALID_ARGS`; default window is 5 physical lines when `N=2`), bounded by the read ceilings. | `grep`, `find` |
| **3. Full Context** | `--level full` (shorthand: `--full`) | The **relevant complete semantic unit** (complete function, method, class, or config block) when safely within budget, or the requested exact range/file. | `read` (primary), optional on `grep`/`find` when explicitly requested |

Supplying more than one distinct level flag (`--loc`, `--snippet`/`--hit`, `--full`, or conflicting `--level` values) is `INVALID_ARGS`; repeating the same level flag is idempotent. **Allowed levels:** `grep`/`find`: location/snippet/full; `glob`: location only; `read`: `--level full` only (exact mode is the `path:range` selector, not a `--level` value). Any other level on a command is `INVALID_ARGS`. `--metadata` is orthogonal on all four.

### 4.2 Orthogonal Flag: `--metadata`

**`--metadata` is NOT a retrieval level.** It describes file properties—size in bytes, line count, detected language, encoding, line-ending style (`eol`), whole-file BLAKE3 content hash, absolute modification time (`mtime_ns`, Unix epoch nanoseconds), and a boolean `sensitive` flag—rather than source evidence. Ages are never emitted (§5.3 H10).

- Use `--metadata` alone for file triage before reading (`glob --metadata`, `find --metadata`, `grep --metadata`).
- Use `--metadata` *combined with* any retrieval level when a script needs both evidence and file properties.
- Machine formats carry these eight properties in a JSONL `"metadata": null | {bytes, lines, lang, encoding, eol, hash, mtime_ns, sensitive}` field and in the fixed trailing TSV metadata columns defined in §6.2; when `--metadata` is absent, JSONL emits `null` and TSV emits `-` for every metadata column.

---

## 5. Universal CLI Contract & Stdout Purity

### 5.1 Command Surface (v1.0 Core)

| Command | Purpose | Default Level | Status |
|---|---|---|---|
| `grep` | Fast exact/regex text search with ignore defaults, optional `--scope`, and hit-kind hints | `--loc` | v1.0 Core |
| `glob` | Linear-time file discovery by path/name pattern with identical ignore defaults | `--loc` (paths) | v1.0 Core |
| `read` | Exact, contextual, boundary-recovering, and batched source retrieval | `--full` / exact range | v1.0 Core |
| `find` | Adaptive discovery controller (soft concept intent + strict exact predicates) | `--loc` | v1.0 Core (concept mode **provisional pending E5**; predicate mode binding) |
| `cache` | Inspect, prune, or clear local content-hash cache | — | v1.0 Core |
| `graph` | Structural relationship navigation (symbols, callers, callees, imports, impact, path) | — | **Optional Module (Part II)** |
| `mcp` | Thin optional stdio MCP wrapper over core CLI commands (plus optional `graph` when Part II is active) | — | **Optional Wrapper (Part II.8)** |

### 5.2 Universal Flags

| Flag | Default | Meaning |
|---|---|---|
| `--root PATH` | Auto-resolved | Explicit repository/search root |
| `--level LVL` | Command-specific | Progressive retrieval level: `location`, `snippet`, `full` |
| `--loc` / `--snippet` (`--hit`) / `--full` | — | Shorthands for `--level` |
| `--metadata` | `false` | Include/emit file properties (orthogonal to `--level`) |
| `--format FMT` | `text` (TTY) / `tsv` (pipe) | Output format: `text`, `tsv`, `jsonl` |
| `--render STYLE` | `grammar` (locked, E1) | Model-facing style: `grammar` only in shipped CLI (Part I §7); `textual`/`terminal` removed per §10 disposition |
| `--limit N` | Command-specific | Max result entries (`0` = unlimited) |
| `--budget TOKENS` | Command-specific | Output-token cap |
| `--snippet-lines N` | `2` | Context lines on each side of a snippet match (`0..2`; total window `2N+1` lines) |
| `--sort path\|mtime\|size\|none` | `path` | `grep`: `path\|none`; `glob`: `path\|mtime\|size\|none` (`mtime` = `mtime_ns DESC, path ASC`; `size` = `bytes DESC, path ASC` (`bytes` is the wire/stat size; DB column `size_bytes` denotes the same quantity)); n/a elsewhere |
| `--no-graph` | `false` | Core flag: no-op in core-only builds; in Part II builds forces Tier-0 fallback |
| `--timeout-ms N` | `15000` | Wall-clock timeout for `grep`, `glob`, and `find`; timeout is a non-deterministic exception reported in `warnings` as `cap_reached:timeout` (zero-result timeouts use the §6.3 error form and emit no meta warnings) |
| `--ast-budget-nodes N` | `5000` | Deterministic AST work-unit budget (accepted by `grep`, `read`, `find`) |
| `--stats` | `false` | Emit volatile execution telemetry (`elapsed_ms`, `cache_hit`, `snapshot_id`) **on `stderr` only** |
| `--hidden` / `--no-ignore` | `false` | Include dotfiles / disable `.gitignore` & vendor skips |
| `--follow` | `false` | Follow symlinks (bounded to `--root` unless `--allow-escape`) |
| `--allow-escape` | `false` | Allow symlink/target escapes outside `--root`; requires `allow_escape = true` in user config (§9 H2) |
| `--cache MODE` | `auto` | `auto` (read and write normally), `read-only` (never write), `off` (neither read nor write) |
| `--cache-dir PATH` | XDG cache dir | Override cache directory |
| `--no-hints` | `false` | Suppress the text-footer hint line (`hint: ...`, emitted when results are truncated or zero and a concrete next step exists) |
| `--quiet` | `false` | Suppress hints and stderr diagnostics (never `# meta:`/`# cliffs:` per H11) |
| `--verbose` | `false` | Add stderr diagnostics; `--quiet` with `--verbose` is `INVALID_ARGS` |
| `--` | — | End-of-options separator (protects leading-dash queries/paths) |

**Token-budget estimator (normative, per format):** counts `ceil(utf8_bytes/4)` over — JSONL: stdout data rows + `meta` record; TSV: stdout rows **plus** the `# meta:` stderr line (counted despite being on stderr, the sole exception); text: stdout rows + footer. Sizing is two-pass and deterministic (emit rows until the running estimate plus the final meta/footer estimate — computed with final `shown`/`total`/`omitted` counts — would cross the budget; then withhold the crossing row whole (all modes: `warnings:["cap_reached:budget"]` in meta; a read row that would cross is instead emitted with empty `content`, `truncated:true`, `truncated_by:budget`, and `omitted_ranges` covering the full requested range — rows are never split mid-content); if that leaves `shown==0` the §6.3 zero-result form governs (batch read excepted). Meta/footer/cliffs/facets bytes are counted at their **final** values via bounded fixpoint iteration (recompute estimate with final counts, at most 3 passes, deterministic). Provider tokenizer counts may be reported in benchmarks but never change the estimator. The estimate always uses final meta/cliffs/facets bytes (both passes), so the **estimated** token count never exceeds `--budget` (this bounds only the estimator, never provider-tokenizer counts).

### 5.3 Stdout Purity Contract (Deterministic Output)

**`stdout` MUST be byte-deterministic for identical repository contents and flags**, except for the explicitly documented clock-/order-dependent exceptions below.

- **Allowed on `stdout`:** Results in each command's deterministic sort or rank order (default `grep`/`glob` order is `path`, `line`, `col`; `find` uses rank order; explicit `--sort mtime|size|none` overrides as documented **for `glob` only** (`grep` accepts `path|none`; `find` is rank-ordered and accepts no `--sort`)), deterministic JSON key order, and **stable result metadata** (`command`, `mode`, `schema`, `completed`, `total`, `shown`, `files_scanned`, `truncated`, `omitted`, `timed_out`, `stale`, `warnings`, `skipped_counts`, `did_you_mean`, `cliffs`).
- **Forbidden on `stdout` (always route to `stderr` via `--stats`):** Wall-clock timestamps, `elapsed_ms`, PIDs, random request/snapshot IDs, live cache-hit counters, and non-deterministic map iteration order.

This preserves reproducibility for scripts; any provider prompt-cache/KV-prefix benefit is a hypothesis measured as a Tier-3 diagnostic (prefix-cache hit rate recorded per run), never a release claim.

**Hardening H10 — determinism:** Emit modification times as absolute values (`mtime_ns`), never as ages. Results of relative filters (such as `--modified-since 7d`), timeouts, the clock-dependent `--timeout-ms`/`--budget` cut points, and explicit `--sort none` are outside the byte-determinism guarantee; label them in `warnings` (`time_sensitive` or `cap_reached:<kind>`). With `--limit` and `--sort path`, return the first N in sorted order regardless of thread timing. `--sort none` means stable discovery order as observed; it is not guaranteed byte-identical across filesystem/thread schedules and is documented as such rather than silently mixed with deterministic sorts.

### 5.4 Repo-Root Scoping, Normalization & Default Ignore Rules

- **Root resolution order:** `--root` → `AGENT_SEARCH_ROOT` → nearest VCS marker (`.git`, `.hg`, `.jj`) → nearest `.agent-search.toml` → `cwd`.
- **Path normalization:** Always POSIX forward slashes (`/`) relative to `--root`, with no leading `./`.
- **Symlink safety:** Out-of-root symlinks are skipped and counted once in `skipped_counts.ignored` unless `--follow --allow-escape` is passed.
- **Unified default *path-based* ignores (identical across `grep`, `glob`, and `find`; binary/minified content detection applies only to `grep`/`find --content`, never to `glob` without `--metadata`):** Respect `.gitignore`, `.ignore`, `.agent-searchignore`, and `.gitattributes` (`linguist-generated`/`linguist-vendored`). Always skip VCS internals (`.git/`, `.svn/`, `.hg/`, `.jj/`) even under `--hidden`. Skip common vendor/build/lockfiles (`node_modules/`, `vendor/`, `dist/`, `build/`, `target/`, `.venv/`, `__pycache__/`, `coverage/`, lockfiles, `*.min.js`, `*.min.css`, `*.map`, minified avg line length > 110 chars).
- **Explicit operand override:** Only a positional path passed to `grep` or `read` (e.g., `grep foo node_modules/pkg`, `read node_modules/pkg/file.js`) overrides skip defaults for that target. `glob` and `find` have no positional path operand and never override ignore defaults; `find --path` is a predicate, not an operand override. A `--root` resolving to a VCS-internal directory is rejected with `INVALID_ARGS`; the root path itself is otherwise not skipped, while contained VCS internals are.
- **Hardening — VCS internals:** The operand override does not apply to VCS internals; `grep`, `glob`, and `find` always skip them, because files such as `.git/config` can hold tokens.
- **Skip transparency:** Always emit `skipped_counts` with exactly these integer keys: `{ ignored, hidden, binary, generated, too_large, permission_denied, sensitive }`. Each skipped file increments exactly one counter, using precedence `permission_denied` > `ignored` > `hidden` > `sensitive` > `binary` > `generated` > `too_large`; VCS internals count as `ignored`. `sensitive` counts files excluded solely by §9 H3 and is otherwise `0`.
- **Hardening H4 — report skips on every result:** Include all seven `skipped_counts` keys in every `meta` record/summary, even when complete and non-empty. A nonzero skip count never invalidates an otherwise exhaustive `total`; `total` counts matching result entries from the files actually scanned (`files_scanned`), not skipped files.
- **Traversal/counting universe:** A pruned directory increments `ignored` by **1** (the directory entry, not its descendants). Vendor/lockfile hits count as `generated`; dotfiles as `hidden`; `.gitattributes`-generated paths as `generated`; §9 sensitive paths as `sensitive`; files over `max_file_bytes` opened for content as `too_large`; devices/FIFOs as `ignored`. `glob` without `--metadata` never opens file contents; `glob --metadata` opens each emitted file (bounded by `max_file_bytes`, classified in `too_large` precedence) solely to compute the eight metadata properties; `grep`/`find --content` apply content-based `binary`/`generated` (minified) detection. `files_scanned`: `grep`/`find` = files opened for content or metadata; `glob` = path entries enumerated (without `--metadata`) or files opened for metadata (with `--metadata` — one counter per mode, never both); `read` = entries attempted; `graph` traversals = files in the queried worktree index; `graph index|rebuild` = files indexed in that run (§6.1).

### 5.5 Supported Language Baseline (One Single Target)

- **v1.0 Tier-1 Launch Languages (4 languages):** **TypeScript/JavaScript** (incl. TSX), **Python**, **Go**, **Rust**.
- All other languages operate cleanly with lexical search, globbing, and exact reading in v1.0, and belong in the **Future Language Backlog** (Java, C, C++, C#, SQL, Ruby, PHP, Shell, etc.).

---

## 6. Intermediate Machine Schemas (`tsv`, `jsonl`) & Error Contract

### 6.1 `jsonl` Schema (`v: 1`)

Each line is one JSON object. Data rows contain only deterministic fields; the trailing `meta` record contains **only stable result metadata** (no `elapsed_ms`, no `snapshot_id`, no `cache_hit`). `v` is the wire-schema major (`1`); `schema` is the document/schema revision (`1.0.2`). JSON objects emit keys in the order shown and arrays follow the documented sort order.

```json
{"v":1,"type":"grep","path":"src/auth/session.ts","line":67,"col":18,"scope":"64-82","scope_method":"heuristic","kind":"def","kind_method":"heuristic","text":null,"untrusted_repo_content":false,"expanded":null,"complete_unit":null,"reason":null,"truncated":false,"metadata":null,"edge_annotations":[]}
{"v":1,"type":"glob","path":"src/auth/session.ts","untrusted_repo_content":false,"metadata":null}
{"v":1,"type":"find","rank":1,"path":"src/auth/session.ts","line":67,"scope":"64-82","scope_method":"heuristic","score":0.91,"role":"def","reasons":["3/3","def"],"snippet":null,"expanded":null,"complete_unit":null,"reason":null,"truncated":false,"untrusted_repo_content":false,"metadata":null}
{"v":1,"type":"read","entry_index":0,"status":"ok","path":"src/auth/session.ts","requested":"67-80","returned":"50-149","expanded":true,"complete_unit":true,"boundary_method":"ast","boundary_confidence":1.0,"unit_range":"50-149","reason":null,"clamped":false,"empty":false,"eol":"lf","eof_newline":true,"hash":"b3:9f1a...","truncated":false,"truncated_by":null,"reached_eof":true,"source_complete":true,"next_start_line":null,"line_truncations":[],"delta_applied":false,"delta_reason":null,"base_token":null,"delta_token":"b3:7c2d...","omitted_ranges":[],"did_you_mean":[],"error_code":null,"edge_annotations":[],"content":"...","untrusted_repo_content":true,"metadata":null}
{"v":1,"type":"meta","command":"grep","mode":"entries","schema":"1.0.2","completed":true,"total":12,"shown":12,"files_scanned":38,"truncated":false,"omitted":0,"timed_out":false,"stale":0,"skipped_counts":{"ignored":14,"hidden":0,"binary":2,"generated":0,"too_large":0,"permission_denied":0,"sensitive":0},"warnings":[],"did_you_mean":[],"cliffs":null}
```

- **Data-row fields:** `kind_method` is `heuristic|ast|none`; `reasons` are sorted strings; `reasons_csv` in TSV is their comma-joined form. `expanded`, `complete_unit`, and `reason` are non-null only for snippet/full/context-aware results; `truncated` is `true` whenever any context or read cut occurred. `score` is rounded to six decimal places. `scope_method` is `none|heuristic|ast` (never present heuristic scope as AST). `metadata` is `null` without `--metadata`, otherwise `{bytes, lines, lang, encoding, eol, hash, mtime_ns, sensitive}` (`sensitive:true` iff the file matches §9 sensitive patterns, incl. the resolved symlink target); `lang` is the detected lowercase slug (`typescript|javascript|tsx|python|go|rust` or the actual slug such as `ruby`, else `other`); `files.lang` in II.3 remains the closed tier classification, `encoding` is `utf-8|utf-8-bom|utf-16le|utf-16be|fallback`, `eol` is `lf|crlf|mixed|none`, and `hash` is `b3:` plus lowercase hex BLAKE3 of the whole file. `eof_newline` is `true` only when the file ends with `\n` (including CRLF). Top-level read `hash` is the **whole-file** BLAKE3 (identical to `metadata.hash` when present; empty file = BLAKE3 of zero bytes), never a range hash. Line count is the number of `\n` bytes plus one only if the file is non-empty and does not end in `\n`; a zero-byte file has 0 lines and `requested/returned:null`, `empty:true`, `eol:"none"`. `untrusted_repo_content` is `true` when any non-empty repository-derived text payload is present; metadata-only rows use `false`.
- **`read` fields:** `entry_index` is the 0-based input position (0 for a single read); batch `status` is `ok|not_found|binary|range_oob|skipped_budget|error`. `boundary_method` is `heuristic|ast|none`; `unit_range` is the enclosing unit range when identified. `line_truncations` is a sorted array of `{line, char_offset, original_chars, emitted_chars}` for per-line clamps. `delta_reason` is `null|applied|token_unknown|token_mismatch`; `base_token` is the supplied token when delta was requested; `delta_token` is `b3:` plus BLAKE3 of `path` + `\n` + `returned` + `\n` + canonical unprefixed source lines joined by `\n` (UTF-8, no trailing newline added) over the **full pre-delta returned range** (§8.3 sole definition). When `delta_applied` is `true`, `content` contains only added/changed lines and every omitted unchanged range appears in `omitted_ranges` (a sorted array of `{"old":"10-42","new":"10-42"}` objects in both previous-returned and new coordinates; TSV: `old10-42=new10-42,...`); otherwise `omitted_ranges` is `[]`. **Non-`ok` read entries:** `content:""`, `hash:null`, `requested` = normalized selector or `null` when the path is unknown, `returned:null`, `eol:"none"`, `eof_newline:false`, `boundary_confidence:null`, `unit_range:null`, `boundary_method:"none"`, `expanded:false`, `complete_unit:false`, `clamped:false`, `empty:false`, `truncated:false`, `truncated_by:null`, `reached_eof:false`, `source_complete:false`, `next_start_line:null`, `line_truncations:[]`, `delta_applied:false`, `delta_reason:null` (except a failed `not_found` delta lookup, which keeps §8.3 `token_unknown`), `base_token` as supplied or `null`, `delta_token:null`, `omitted_ranges:[]`, and per-entry `did_you_mean:[...]` (sorted, cap 5, only for `not_found`; else `[]`), `edge_annotations:[]`, and `error_code` per §8.3 status mapping (`null` only when `status:"ok"`). TSV renders `null` as `-` and `false/[]` per §6.2 (`-` for empty arrays; `eol` is `"none"`, never dash, for non-`ok` rows; `escaped_content` exempt per §6.2). A single (non-batch) read that fails emits the §6.3 error record/line on `stderr`, no data row, and no `meta` record — **except** a single `read --symbol`/`path#symbol` miss, which emits one `not_found` row plus `meta` (`completed:true`, `total:1`, `shown:1` — `total` counts attempted entries, `shown` counts emitted rows including this failed entry) and exits `1`.
- **Predicate-only `find` rows** (no content/concept hit) emit `line:1`, `scope:null`, `score:1.0`, `role:"unknown"`, `reasons:[sorted satisfied predicate flag names]`, `snippet:null`. Mixed mode uses concept defaults (`--limit 10`, `--budget 1200`).
- **Row variants:** `grep --counts` emits `{"v":1,"type":"grep_count","path":...,"count":N,"untrusted_repo_content":false,"metadata":null}`; `glob --tree-summary` emits `{"v":1,"type":"glob_tree","path":"dir","files":N,"bytes":N,"untrusted_repo_content":false,"metadata":null}`. Their `meta.mode` values are `counts` and `tree_summary`; normal rows use `mode:"entries"`. `--metadata` with `--tree-summary` is `INVALID_ARGS` (a directory has no file metadata).
- **`graph` rows** (`type:"graph"`, §II.5) carry `"metadata":null` (or the node file's metadata object with `--metadata`), plus `"score":null` and `"seed_provenance":null` unless PPR is active (§II.10 renames the object to avoid colliding with scalar edge `provenance`). **`cache` rows** (§8.5) are `type:"cache_status"|"cache_prune_entry"|"cache_clear"` with `meta.mode:"cache"`; cache has no content TSV row (status/prune/clear rows below). Cache row types: `cache_status:{path:string,bytes:int,entries:int,oldest_ns:int|null}` (`null` when empty), `cache_prune_entry:{path:string,removed:true,freed_bytes:int}`, `cache_clear:{removed:int(count),freed_bytes:int}`.
- **`graph` admin/symbol rows:** `graph_status:{"v":1,"type":"graph_status","nodes":int,"edges":int,"languages":{slug:int},"stale":int,"schema_version":int,"generation":int,"db_build_id":string}` (and analogously `graph_index`/`graph_symbol` objects carry `v:1`/`type` plus the fields listed); `graph_index:{op:"index"|"rebuild",mode:"incremental"|"full",files_indexed,edges,unresolved,generation}`; `graph_symbol:{node_id,path,line,col,scope,signature,exported,callers:int,callees:int}` — all with `meta.mode:"admin"` except `graph_symbol` (`entries`). Traversal rows use §II.5 fields + `"metadata":null`/`{"score":null,"seed_provenance":null}` when PPR is inactive.
- `edge_annotations` (II.6) is **always present** on `grep`/`read` JSONL rows (`[]` when inactive; otherwise `[{edge_type, direction:"in"|"out", target:<node_id>, depth:1, provenance, confidence}]` sorted by `(direction,target,edge_type)`; TSV carries the same array as compact JSON in `edge_annotations_json_or_dash`, `-` when empty).
- **`meta` fields:** `command` is the CLI command; `mode` is `entries|counts|tree_summary|cache|admin` (graph traversals and `graph symbol` use `entries`; `graph status|index|rebuild` use `admin`); `schema` is `"1.0.2"`; `completed` means **scan/traversal exhaustiveness only** (emission `--limit` after an exhaustive scan keeps `completed:true`); `completed:false` iff a timeout, budget, resource cap, **primary-traversal** cliff, pending reference, or stale index (with `--graph-sync off`) stopped or clouded the scan/traversal (ancillary II.6 cliffs never force `completed:false`). `total` is an exact integer only when `completed` is `true`, otherwise `null`; `shown` is emitted entries; `files_scanned` is always the observed integer count (cache: `0`; graph admin status: files in the queried worktree index; graph index/rebuild: files indexed in that run); `omitted` is defined **per mode** (§6.1 mode table: capped matches/groups/attempts), not by any universal `total - shown` equation (counts/tree_summary use different units for total vs shown); `stale` is the number of stale indexed files for graph commands and II.6 index-backed surfaces (`grep --exact-symbol`, `glob/find --has-symbol`, etc.), else `0`; those II.6 exact-symbol predicates are **primary** for completion (their stale/pending/clouded state forces `completed:false`), ancillary annotations only advisory; `timed_out` is a boolean; `warnings` is a lexicographically sorted, deduplicated string array using `code` or `code:detail` with closed codes `control_chars`, `time_sensitive`, `cache_mismatch`, `cap_reached:<kind>`, `unsupported_lang:<lang>`, `fallback:<reason>`, `config_ignored:<key>`, `seed_skipped:<seed>`, `seed_unresolved:<seed>`, `sidecar_mismatch`, `dyn_dispatch`; `did_you_mean` is a sorted string array capped at 5; `cliffs` is `null` or the object defined in II.9 (`verified_edges`, `frontier_total`, frontier `counts`, separate `unparsed_files_by_lang` and `stale_files` repo objects — never summed across scopes). **Total units by mode:** `entries` — matches (grep/find), returned files (glob), requested entries attempted (read; `total` counts entries, `shown` counts `ok`+failed emitted rows); `counts` — summed matches (`total`), `shown` = file groups emitted, `omitted` = matches in unemitted groups; `tree_summary` — `total` = matching directory entries pre-limit, `shown` = emitted directory rows, `omitted` = files under unemitted matching directories; `graph` — per-subcommand units defined in II.5 (`omitted` = capped rows of that unit); `cache`/`admin` — `status`/`clear`/`graph status|index|rebuild` emit exactly one aggregate/admin row (`total:1`, `shown:1` even when counts are zero); `prune` emits one row per removed entry (`total` = entries removed or `0` with `shown:0` exit `1`); `omitted` always `0`. `find` metas carry `facets:{by_ext:{...},by_role:{...}}` **immediately after `cliffs`** in JSONL/TSV meta only (integer counts over the full matching set, keys sorted) **only when `completed:true`**; text footer never carries facets; on incomplete scans `facets` is omitted entirely.
- **`cliffs` object (when present):** `{"verified_edges":N,"frontier_total":N,"capped":false,"counts":[{"reason":"dyn_dispatch|low_confidence|pending|unresolved|unsupported_construct","scope":"frontier","count":N,"omitted":N,"exemplars":["..."]}],"unparsed_files_by_lang":[{"lang_slug":"ruby","files":N}],"stale_files":N}`. `counts` sorted lexicographically by `reason`; exactly one primary reason per frontier site by precedence `unsupported_construct > dyn_dispatch > unresolved > pending > low_confidence`, deduplicated by stable site identity; `frontier_total` = distinct frontier sites; `omitted = count - len(exemplars)`; `verified_edges` counts verified edges visited. `unparsed_files_by_lang` is repo-scope (files grouped by detected `lang_slug`) and `stale_files` is the stale-index count — neither is added into `frontier_total`. `capped` is `true` only when a resource cap (timeout/budget/`--max-nodes`) prevented reaching the **requested** bounds; reaching requested `--depth` is neither a cliff nor `capped`.

### 6.2 `tsv` Schema

Tab-delimited columns; closed escape map for all control bytes: `\t`→`\t`, `\n`→`\n`, `\r`→`\r`, `\`→`\\`, ESC and other C0 (≠\t\n\r)/DEL/C1 bytes → `\xNN`, bidi controls U+200E/U+200F/U+202A–202E/U+2066–2069 → `\uXXXX` (no raw control byte ever reaches TSV/text metadata; §9 H6); empty optional fields emit `-`; booleans emit `true`/`false`; `line_truncations_or_dash` emits comma-separated `line:char_offset:original_chars:emitted_chars` items. `score`/`confidence` render with exactly six decimal places (`%.6f`) in TSV (JSONL numbers rounded to six places). `escaped_content` is exempt from dash-for-empty: empty content emits an empty field, never `-`, so empty content and literal dash stay distinguishable. `M` below is the eight-column metadata suffix emitted on every row in this table **except the three `cache` rows and the three `graph_status`/`graph_index`/`graph_symbol` rows** (admin/symbol rows carry no metadata/untrusted fields in either format; `--metadata` with `cache`, `graph status`, `graph index`, or `graph rebuild` is `INVALID_ARGS`; with `graph symbol`/traversals it populates row metadata): `bytes_or_dash` `\t` `lines_or_dash` `\t` `lang_or_dash` `\t` `encoding_or_dash` `\t` `eol_or_dash` `\t` `hash_or_dash` `\t` `mtime_ns_or_dash` `\t` `sensitive`; without `--metadata` every `M` column is `-`.

| Command | Fixed TSV Columns |
|---|---|
| `grep` | `path` `\t` `line` `\t` `col` `\t` `scope_or_dash` `\t` `scope_method` `\t` `kind_or_dash` `\t` `kind_method` `\t` `text_or_dash` `\t` `untrusted_repo_content` `\t` `expanded_or_dash` `\t` `complete_unit_or_dash` `\t` `reason_or_dash` `\t` `truncated` `\t` `edge_annotations_json_or_dash` `\t` **M** |
| `glob` | `path` `\t` `untrusted_repo_content` `\t` **M** |
| `find` | `rank` `\t` `path` `\t` `line` `\t` `scope_or_dash` `\t` `scope_method` `\t` `score` `\t` `role` `\t` `reasons_csv` `\t` `snippet_or_dash` `\t` `untrusted_repo_content` `\t` `expanded_or_dash` `\t` `complete_unit_or_dash` `\t` `reason_or_dash` `\t` `truncated` `\t` **M** |
| `read` | `entry_index` `\t` `status` `\t` `path` `\t` `requested_or_dash` `\t` `returned_or_dash` `\t` `expanded` `\t` `complete_unit` `\t` `boundary_method` `\t` `boundary_confidence_or_dash` `\t` `unit_range_or_dash` `\t` `reason_or_dash` `\t` `clamped` `\t` `empty` `\t` `eol` `\t` `eof_newline` `\t` `hash_or_dash` `\t` `truncated` `\t` `truncated_by_or_dash` `\t` `reached_eof` `\t` `source_complete` `\t` `next_start_line_or_dash` `\t` `line_truncations_or_dash` `\t` `delta_applied` `\t` `delta_reason_or_dash` `\t` `base_token_or_dash` `\t` `delta_token_or_dash` `\t` `omitted_ranges_csv_or_dash` `\t` `did_you_mean_csv_or_dash` `\t` `error_code_or_dash` `\t` `edge_annotations_json_or_dash` `\t` `escaped_content` `\t` `untrusted_repo_content` `\t` **M** |
| `grep --counts` | `path` `\t` `count` `\t` `untrusted_repo_content` `\t` **M** |
| `graph` | `op` `\t` `target` `\t` `node` `\t` `path` `\t` `line_or_dash` `\t` `col_or_dash` `\t` `depth` `\t` `edge_type_or_dash` `\t` `provenance_or_dash` `\t` `confidence_or_dash` `\t` `score_or_dash` `\t` `seed_provenance_json_or_dash` `\t` `untrusted_repo_content` `\t` **M** |
| `graph_status` | `nodes` `\t` `edges` `\t` `languages_csv` `\t` `stale` `\t` `schema_version` `\t` `generation` `\t` `db_build_id` |
| `graph_index` | `op` `\t` `mode` `\t` `files_indexed` `\t` `edges` `\t` `unresolved` `\t` `generation` |
| `graph_symbol` | `node_id` `\t` `path` `\t` `line` `\t` `col` `\t` `scope_or_dash` `\t` `signature_or_dash` `\t` `exported` `\t` `callers` `\t` `callees` |
| `cache status` | `path` `\t` `bytes` `\t` `entries` `\t` `oldest_ns_or_dash` |
| `cache prune` | `path` `\t` `removed` `\t` `freed_bytes` |
| `cache clear` | `removed` `\t` `freed_bytes` |
| `glob --tree-summary` | `path` `\t` `files` `\t` `bytes` `\t` `untrusted_repo_content` `\t` **M** |

Stable summaries write to `stderr` by design. For TSV, on every invocation **except §6.3-only errors** `# meta: <compact JSON>` is always written on `stderr` (never suppressed by `--quiet`; batch `read --stdin` aggregate exit `2` still emits rows + `# meta:`); `# cliffs: <compact JSON>` is written immediately after it when `cliffs` is non-null; error output follows §6.3 and emits no `# meta:`/`# cliffs:` record. JSONL emits its stable `meta` record on `stdout`; text mode emits the deterministic footer defined in §7. Metadata placement is format-specific and must remain fixed for a given format; `--stats` telemetry is additional `stderr` output and never replaces `# meta`.

**Hardening H11 — TSV warnings:** `--quiet` never suppresses `# meta:` or `# cliffs:`. Wrappers that consume TSV must capture `stderr` and pass `completed`, `total`, `truncated`, `warnings`, `cliffs`, and `skipped_counts` on to the model. `find --impact-of`/`--reachable-from` emit normal `find` rows ranked by distance from the target with `role:"impact"|"reachable"`. `omitted_ranges_csv_or_dash`/`did_you_mean_csv_or_dash` are comma-joined or `-`. `languages_csv` is comma-joined `slug:int` pairs sorted by slug (mirrors the JSON `languages` object). All `*_csv` fields backslash-escape `\` and `,` inside items so entry boundaries round-trip.

### 6.3 Structured Error Contract (`stderr`, Exit Code `2`)

- **With `--format jsonl`:** `{"v":1,"type":"error","code":"INVALID_PATTERN","command":"grep","message":"Empty pattern rejected","hint":"Pass a non-empty pattern or --allow-empty-pattern."}`
- **Default text mode and `--format tsv`:** `error[INVALID_PATTERN]: Empty pattern rejected (hint: pass a non-empty pattern or --allow-empty-pattern)`; TSV uses the same text error line on `stderr` (no TSV data row, no `# meta:`/`# cliffs:` record). `SYMBOL_AMBIGUOUS` errors additionally carry `candidates:["<node_id>",...]` (JSONL) / `(candidates: <node_id>, <node_id>)` appended before the hint (text/TSV), sorted by `(path, start_line, start_col, qname)`, H6-escaped in text/TSV.

Standard error codes (all exit `2`): `INVALID_ARGS`, `INVALID_PATTERN`, `INVALID_REGEX`, `PATTERN_COMPLEXITY`, `ROOT_NOT_FOUND`, `PATH_NOT_FOUND`, `PATH_ESCAPE`, `PERMISSION_DENIED`, `SPECIAL_FILE`, `BINARY_FILE`, `ENCODING_ERROR`, `INVALID_RANGE`, `RESOURCE_LIMIT`, `SYMBOL_AMBIGUOUS`, `INDEX_UNAVAILABLE`, `HASH_MISMATCH`, `INTERNAL_ERROR`.

**Resource-stop form:** (batch `read --stdin` excepted — §8.3 aggregate governs) a timeout/budget/resource-cap stop with `shown > 0` exits `0` with `meta` (`timed_out:true`/`truncated:true`, `completed:false`, `total:null`) and **no** §6.3 error record. With `shown == 0` it exits `2` with the §6.3 `RESOURCE_LIMIT` error record/line only (no data rows, no `meta`) in every format — the sole exception to the meta-bearing rule in §2.2.

**Hardening — error codes:** A missing exact symbol exits `1` as §2.2 requires; no `SYMBOL_NOT_FOUND` error code exists. `HASH_MISMATCH` (exit `2`) validates `--expect-hash`; `INDEX_UNAVAILABLE` also covers a strict stale-index error or a CSR-sidecar regeneration failure (a mismatch alone regenerates + warns `sidecar_mismatch`, never errors); a writer-lock timeout is `RESOURCE_LIMIT`.

---

## 7. Final Model-Facing Render Styles (E1 Resolved — `grammar` Locked; A / B / C Historical Alternatives)

Formats A, B, and C competed solely at the **final, model-facing `--render` layer** (Experiment E1). They are completely independent from `--format`. **E1 is resolved (per `DECISIONS.md` E1, commit `e9db83c`): `--render` is locked to `grammar` (A).** Styles B (`terminal`) and C (`textual`) are retained here as historical A/B/C alternatives only and were removed from the shipped CLI per the §10 disposition. Evidence: `benchmarks/e1_render_results.json` — `grammar` 8,405 B / 2,104 est. tokens vs `textual` 8,697 B / 2,176 and `terminal` 9,312 B / 2,330; `benchmarks/live_results.json` `e1_grammar` 1.00 pass rate; `benchmarks/hard_results.json` `e1_grammar` 1.00 pass rate vs `e1_textual` 0.80.

| Style | Flag | Example | Disposition |
|---|---|---|---|
| **A. Grammar Symbols** *(locked default per E1)* | `--render grammar` | `@src/auth/session.ts:42` / `$validateSession` / `=const u = validateSession(t)` / `→src/auth/middleware.ts:18` | **Locked** — lowest bytes/tokens and highest pass rate |
| **B. Terminal Symbols** *(historical alternative, removed from shipped CLI)* | `--render terminal` | `[MATCH] src/auth/session.ts:42` / `[SYMBOL] validateSession` / `[CODE] ...` / `[CALLER] ...` | Removed per §10 disposition (highest token cost) |
| **C. Textual Patterns** *(historical alternative, removed from shipped CLI)* | `--render textual` | `src/auth/session.ts:42 \| validateSession` / indented code / `callers: src/auth/middleware.ts:18` | Removed per §10 disposition (lower pass rate: 0.80 vs 1.00) |

**Text footer (exact grammar, every command):** data rows, then exactly one footer `completed:<bool> total:<int|unknown> shown:<N> truncated:<bool> skipped_counts:{ignored:N,hidden:N,binary:N,generated:N,too_large:N,permission_denied:N,sensitive:N} warnings:[<codes>]`, then an optional `# cliffs:` trailer (II.9) when cliffs is non-null. Grammar footer abbreviates keys (`#done c:<bool> t:<total> tr:<bool> s:<N> sk:ignored=N,hidden=N,binary=N,generated=N,too_large=N,permission_denied=N,sensitive=N w:[<codes>]` — `t:` is total, `tr:` is truncated) but carries the same seven counts and warnings; terminal footer uses `[META] completed=<bool> total=<int|unknown> shown=<N> truncated=<bool> skipped_counts={ignored:N,...} warnings=[<codes>]`. Per-command templates: `glob` path lines; `find` `<rank>. <path>:<line> score=<score> [<role>]`; `cache` rows per §8.5. With `--metadata`, every text data row is followed by `meta: bytes=<N> lines=<N> lang=<slug> enc=<enc> eol=<eol> hash=<hash> mtime=<mtime_ns>` (plus trailing ` [sensitive]` when sensitive; grammar style appends `;meta=...` on the row's header line (first line of the block), textual/terminal place the metadata line immediately after the payload's END marker and before the footer). The footer grammar gains an optional trailing ` hint:<text>` field (after warnings, before any `# cliffs:` trailer), omitted under `--no-hints` or when no hint applies. Templates cover `glob` (path lines + optional `[sensitive]`), `cache` (`<path> bytes=<N> entries=<N>`), `read` batches (per-entry `== <path> [<status>] ==` headers), snippet lines (matched line first, then context lines marked ` `), and `--full` units (header `== <path> <unit_range> ==`). Location-only rows render without symbol/text (`[MATCH] <path>:<line>` terminal, `@<path>:<line>` grammar). Counts rows render `path: <count>`; tree-summary rows render `<dir>/ files=<N>`; graph rows render per-op terminal labels `[CALLER]|[CALLEE]|[IMPORTS]|[IMPORTER]|[IMPACT]|[TYPE]|[PATH]|[SYMBOL]` with arrow direction by op (`callers`: `<node> <- <target>`; `callees`: `<target> -> <node>`; `imports`: `<target> imports <node>`; `importers`: `<node> imported-by <target>`; `impact`: `<target> !-> <node>` distance-annotated; `hierarchy`: `<node> extends <target>` up / `<target> extends <node>` down; `path`: `<n0> -> <n1> -> ...`; grammar mirrors with `->` on the data-flow direction); cache/admin rows render their §6.1 fields as `key=value` lines. Golden forms (grep snippet): textual `path:line | <symbol>\n  <N>:<text>` (context lines prefixed two spaces); terminal `[MATCH] path:line\n  [CODE] <text>`; grammar `@path:line\n$<symbol>\n=<text>`. Hint catalog (closed `hint:` strings): `hint: try --level full`, `hint: narrow with --path`, `hint: truncated - raise --limit`, `hint: no results - check ignore rules (.agent-searchignore)`. `--level full` find rows render the complete unit.

**Mandatory `--format text` templates (all commands):** header line(s) — **shipped style is grammar (locked per E1):** `@<path>:<line>` then `$<symbol>` then `=<line text>`. Historical templates (terminal: `[MATCH] <path>:<line>` / `[SYMBOL] <name>` / `[CODE] <line text>`; textual: `<path>:<line> | <symbol>` then indented code) are retained for reference only and removed from the shipped CLI. All follow exactly one deterministic footer using the **single grammar defined above** (carrying `completed`, `total`, `shown`, `truncated`, all seven `skipped_counts`, and `warnings`; grammar abbreviates keys but never drops fields). The footer is emitted on every **non-error** text invocation (after §6.3 text errors there is no footer and no meta). `--render` with `--format jsonl|tsv` (or any non-`grammar` render with non-text format) is `INVALID_ARGS` (§3.1).

---

## 8. Core Command Specifications

### 8.1 `grep` — Exact & Pattern Text Search

**Purpose:** Fast text search with ignore defaults, optional numeric scope coordinates, and hit-kind hints. Not a source-reading tool.

- **Detail & metadata:** `--loc` (default), `--snippet`/`--hit`, `--full` (optional complete enclosing unit), `--metadata` (orthogonal file properties).
- **Key flags:**
  - `--scope` — opt-in numeric enclosing declaration coordinates (`scope:start-end`), no extra source text. Plain `--loc` pays zero parse cost.
  - `--kind` (boolean, no argument; enables kind tags/filtering) and `--filter-kind KINDS` (comma-separated, repeatable = OR; requires `--kind` or implies it) — Tier-0 heuristic hit tags by default (`def`, `type`, `import`, `test`, `comment`, `string`, `config`, `use`, `unknown`). When optional Tier 1 AST support is enabled, matched files may be parsed lazily on demand, capped by the deterministic `--ast-budget-nodes 5000` work-unit budget (total AST nodes parsed across the query; allocated in deterministic `(path,line,col)` order, aborting mid-file at the cap; not a time budget, so output cannot vary with machine speed). Files beyond the budget keep `kind_method: heuristic` and the query emits `cap_reached:ast_budget` in `warnings`. `--scope` emits `scope_method` likewise. Output identifies the classification method (`kind_method: heuristic|ast|none`) and never presents heuristic tags as AST-verified. **Heuristic kind rules (normative, per line):** `def` — line matches `^\s*(def|fn|function|func|class|struct|interface|enum|type|macro_rules!)\b` or TS/JS `^\s*(export\s+)?(async\s+)?function\b` / `^\s*(export\s+)?(const|let|var)\s+\w+\s*=\s*(async\s*)?(\(|function)` / method-shaped `^\s*(pub\s+)?(async\s+)?fn\b`; `type` — `^\s*(type|interface|struct|enum|typedef)\b`; `import` — `^\s*(import|from|require\(|pub use|use\s)`; `test` — path is a test file (§II.3 rule) or line contains `#[test]`, `@Test`, `def test_`, `it(`, `test(`; `comment` — line is wholly a comment (`//`, `#`, `/*`, `*`, `--`, `<!--` prefixes after trim); `string` — match lies inside a quoted string on that line (quote-scan); `config` — file extension in `{toml,yaml,yml,json,ini,cfg,conf}`; `use` — any other match on a code line referencing a known name; else `unknown`. Precedence: `comment` > `string` > `def` > `type` > `import` > `test` > `config` > `use` > `unknown`. Heuristic enclosing scope: start = nearest preceding `def`-kind line (else `none`); end = the line before the next `def`-kind line at same-or-lower indent, else EOF (a same-line def scopes to that line only).
  - `--counts` — grouped hits per file (ordering: count DESC, then `path` ASC; `--counts` ordering **takes precedence** and `--sort` has no effect in counts mode) for triage; uses the `grep_count` row (§6.1).
  - `--fixed`/`-F`, `--regex`/`-E` (**default mode is regex**), `--smart-case`/`-S` (default), `--ignore-case`/`-i`, `--word`/`-w`. Regex dialect is the RE2/Rust-`regex` linear-time dialect: literals, classes, anchors, alternation, quantifiers, groups, `\b\d\w\s`, `(?i)`; backreferences/lookaround are `PATTERN_COMPLEXITY`. Matching is per physical line, leftmost non-overlapping; `col` is the 1-based Unicode-scalar column of the match start. Smart-case is case-sensitive iff the pattern contains any uppercase character; explicit `-i` overrides `-S`; `--word` matches at non-identifier boundaries (identifier characters are `[A-Za-z0-9_]` plus Unicode letters/digits per the pinned Unicode version in the build lock). Conflicting `-F`/`-E` is `INVALID_ARGS`.
  - `--type`/`--ext`/`--path`/`--exclude` (repeated include flags = OR; exclude = AND).
  - `--encoding auto|utf-8|utf-16|none` (default `auto`; `none` disables decoding/binary sniffing) and `--allow-empty-pattern` (default `false`; disables the empty-pattern rejection below).
  - `--sort path|none` (`path` default for determinism; `none` is the documented non-deterministic exception in §5.3 H10).
  - `--max-line-len 160` (display clamp for snippet/full text only — never affects matching; scalar chars; overflow emits first 160 scalars + `…` with `truncated:true` and `warnings:["cap_reached:max_line_len"]`; `--loc` unaffected), `--limit 50`, `--per-file 0` (`0` = unlimited; a positive value caps emitted matches per file before `--limit` applies), `--budget 0` (`0` = unlimited), `--timeout-ms 15000` (returns partial matches + `timed_out: true`).
- **Safety defaults:** Reject empty pattern `""` (`error[INVALID_PATTERN]`, exit `2`) unless `--allow-empty-pattern`, in which case it matches at every position `0..len(line)` inclusive (len+1 matches per line in scalar offsets, `col` = position+1; `--per-file`/`--limit` apply normally). Stream binary detection (`NUL` quit + UTF-16 BOM sniff; `--encoding none` opt-out). Soft-handle `EACCES` (count in `skipped_counts.permission_denied`).
- **Hardening H5 — incomplete is not "not found":** If a timeout, `--budget`, or any traversal cap stops `grep` or `find` with zero results, exit `2` with `RESOURCE_LIMIT`, never `1`; exit `1` requires exhaustive completion.

### 8.2 `glob` — Linear-Time File Discovery

**Purpose:** Instant file discovery by path pattern without reading file contents.

- **Shared pattern semantics** (identical in `grep --path` and `find --name`): no `/` matches basename at any depth; `/` anchors at `--root`; `**` matches 0+ dirs; `*`/`?` never cross `/`; `{a,b}` alternation; `[a-z]` POSIX class; `!pattern` exclusion. Compiled to a linear-time matcher (no backtracking regex). Segment grammar: `**` is special only as a whole segment or segment prefix/suffix (`a/**b` ≡ `a/*b`); `\x` escapes any metacharacter literally; `[!...]` negates a class, `[]...]` treats `]` literally first; `*`/`?` never match a leading-dot segment unless `--hidden` or the pattern segment starts with `.`; a trailing `/` matches directories only; matches are files unless the pattern ends in `/`.
- **Flags:** `--loc` (paths, default), `--metadata` (file properties), `--exclude`, `--type`/`--ext`, `--depth MIN..MAX` (grammar: `N` | `MIN..MAX` | `MIN..` | `..MAX`; reversed bounds `INVALID_ARGS`; depth = path segments below `--root`, root children = 1), `--tree-summary` (one row per immediate parent directory of matched files, `files`/`bytes` recursive aggregates under that directory, rows sorted by `path`; slash patterns anchor at `--root` per glob semantics; uses the `glob_tree` row), `--exhaustive` (disable `--limit` for this run to force an exact `total`), `--sort path|mtime|size|none`, `--limit 200`, `--timeout-ms 15000`, `--budget 0` (unlimited). `mtime`/`size` sorts require an exhaustive scan before emission (first `--limit` entries in sort order — `mtime_ns DESC, path ASC` / `size_bytes DESC, path ASC` — and therefore yield `completed:true` with an exact `total` and `omitted = total - shown` **in `entries` mode only** (counts/tree_summary/cache/admin omitted units are defined per-mode in §6.1 and never use this equation), unless a timeout/budget stops the scan, recorded via `completed:false`/`timed_out:true`/`total:null`). **Limit semantics (all commands):** sorted modes (`grep --sort path`, `glob path|mtime|size`, `find` after scoring) scan exhaustively then emit the first `--limit` (completed stays true); `--sort none` may stop traversal at `--limit` (completed:false, total:null); `--exhaustive` on glob disables `--limit` entirely (shown=total).

### 8.3 `read` — Exact, Context-Aware & Batched Source Retrieval

**Purpose:** Retrieve exact, unmodified source code and recover complete semantic units safely when requested.

#### Two Strictly Distinct Read Modes

1. **Exact Read (`read path:start-end`):**
   - The requested inclusive 1-based line interval is the target. Exact read never expands it to an enclosing function or substitutes another semantic unit.
   - **Never silently expands, shrinks, or rewrites the requested interval.** Safety ceilings may truncate emitted content. If that happens, report the actual `returned` range, `truncated: true`, and `truncated_by`; do not imply the entire requested interval was returned.
2. **Context-Aware Read (`read path:line --around N`, or explicit `--complete-unit`):**
   - Detects when the requested or surrounding window cuts through an enclosing semantic unit (function, method, class, struct, config block).
   - **Tier 0 core behavior (normative closure rule):** Find the enclosing block starting **at the requested line itself** (if the requested line opens a block or is a declaration start, that unit is the candidate), then scanning preceding lines for the nearest opener (line ending in `{`, `(`, `[`, or `:` at strictly smaller indent) and requiring a matching closer at that opener's indent with no dedent below it inside the span. Expand only when this closure verifies **and** the complete unit fits within the active read ceiling; `boundary_confidence` is `0.9` when closure verifies, else `0.6` and no expansion. `complete_unit:true` requires verified closure (confidence `>= 0.9`) and no truncation; otherwise `complete_unit:false`. A heuristic boundary is not an AST guarantee.
   - **Optional Tier 1 behavior:** When AST support is enabled for a supported language, use the parsed syntax tree for AST-backed boundaries (`boundary_method: ast`, confidence `1.0`). If parsing fails, is unsupported, or exceeds `--ast-budget-nodes`, fall back to the Tier-0 closure rule (`boundary_method: heuristic`, or `none` when closure also fails with `reason: boundary_unknown` plus `warnings:["fallback:ast_unavailable"]`). Reason precedence: `exceeds_budget` whenever the (heuristic or AST) unit does not fit the ceiling; `ast_unavailable` only when heuristic expansion actually returned a unit after AST failure; else `boundary_unknown`. — never label a heuristic result as AST-backed.
   - **Semantic Boundary Recovery Rule (NO artificial `3 × req_lines` cut!):**
     - If the complete enclosing unit fits within the active read ceiling (`max_lines` / `max_bytes`), retrieve the complete unit and report, for example:
       ```text
       requested: 67-80 → returned: 50-149 (expanded: true, complete_unit: true, boundary_method: ast)
       ```
     - If the complete enclosing unit exceeds the active ceiling, do not silently chop the function and pretend it is complete. Return the bounded requested/context window and report explicitly:
       ```text
       requested: 67-80 → returned: 67-80 (expanded: false, complete_unit: false, unit_range: 50-149, reason: exceeds_budget)
       ```
     - If no reliable boundary can be identified, return the requested window with `expanded: false, complete_unit: false, reason: boundary_unknown`.
   - **Boundary metadata:** Context-aware reads include `boundary_method: heuristic|ast|none` and `boundary_confidence` when a boundary was identified. `complete_unit: true` is permitted only when the full unit was returned without truncation. Tuple by outcome: closure verified + fits → (`heuristic|ast`, 0.9|1.0, unit_range set, reason null, complete_unit true); closure but over ceiling → (method of identification, confidence, unit_range set, reason `exceeds_budget`, complete_unit false); no closure → (`none`, null, unit_range null, reason `boundary_unknown`, complete_unit false). Exact reads do not need boundary metadata.

#### Reconciled Read Limits & Precedence (Explicit Contract)

| Limit | Default | Scope | Applies When | Override |
|---|---|---|---|---|
| `max_file_bytes` | `1,048,576` (1 MiB) | Per-file safety guard | Full-file reads with *no* range (`read path`): **preflight reject** — single read `RESOURCE_LIMIT` exit 2 with no content; batch entry `status:error`, `error_code:RESOURCE_LIMIT` | `--force` (bypasses only this preflight; then truncated by `max_bytes`/`max_lines`) or `--max-file-bytes N` |
| `max_bytes` | `131,072` (128 KiB) | Per-entry output ceiling | Every single read entry (ranged or full) | `--max-bytes N` |
| `max_lines` | `2,000` | Per-entry line ceiling | Every single read entry | `--max-lines N` |
| `max_line_chars` | `2,000` | Per-line character clamp | Every emitted line (UTF-8 codepoint-safe cut) | `--raw` or `--max-line-chars N` |
| `max_total_bytes` | `131,072` (128 KiB) | Aggregate batch ceiling | Total combined output of `read --stdin` / multi-target calls | `--max-total-bytes N` |

**Selector grammar:** `path` = whole file; `path:N` = exact single line N; `path:A-B` = exact lines A..B; `path:A-` = A..EOF. `A<1`, `B<A`, or non-numeric selectors are `INVALID_RANGE`. Canonical `requested`/`returned` are always `"A-B"`: whole file `1-<line_count>`, single line `N-N`, open-ended `A-<line_count>`; partial EOF overlap (A ≤ EOF < B) is an `ok` entry with `clamped:true`, `returned` clipped to EOF. Wholly out-of-range (A > EOF) is single-read `INVALID_RANGE` (exit 2, no row) or batch `status:range_oob`. `--around`/`--complete-unit` with an explicit range is `INVALID_ARGS`; with `path:N` it selects context-aware mode. Boundary fit is judged **pre-delta** against `min(per-entry ceilings, remaining max_total_bytes)`; if the unit does not fit, return the requested window unexpanded (never chop the unit) and apply delta/`max_total_bytes` only to that window.

**Precedence:** In a batch, `max_total_bytes` caps the remaining allowance across entries (`truncated_by: max_total_bytes` on the first entry that exceeds the remaining allowance, then `status: skipped_budget` for later entries). Within an entry, `max_bytes` and `max_lines` apply **independently** — output stops at whichever ceiling is hit first; `max_file_bytes` additionally guards un-ranged reads. `max_line_chars` is **not** an entry ceiling: it clamps each emitted line independently and is reported per line in `line_truncations`. Every entry-level cut emits `truncated: true`, `truncated_by` (`budget|max_bytes|max_lines|max_total_bytes|max_file_bytes`; precedence `budget` > entry ceilings at row level — a row withheld/shortened by `--budget` reports `budget`), `reached_eof`, `source_complete`, and `next_start_line` (equal to the *cut line itself* on mid-line entry truncation, never `last+1`). Default output preserves CRLF bytes exactly in every format; `--raw` disables only line prefixes and line-character clamping; it does **not** disable `max_file_bytes`, `max_bytes`, `max_lines`, or `max_total_bytes`. Precedence for un-ranged reads: `max_file_bytes` preflight (unless `--force`) → spool bound (`max_file_bytes`, or `max_bytes` when `--force`) → `max_bytes`/`max_lines` emission ceilings, whichever hits first, recorded in `truncated_by`.

#### I/O, Encoding & Formatting Rules

- **Buffered streaming I/O only (no `mmap`):** Prevents uncatchable `SIGBUS` crashes if a concurrent process truncates a file mid-read. Reject special/device files (`/dev/zero`, `/dev/urandom`, `/proc/*/fd/*`, FIFOs) with `SPECIAL_FILE`. All reads of one entry use a single opened descriptor; content is spooled **in memory** bounded in *decoded UTF-8 bytes* by a separate `max_spool_bytes = max_file_bytes` cap for un-ranged reads and by `max_bytes` for the extracted range (whole-file `--expect-hash` hashes via streaming the same descriptor without retaining the whole file; bytes beyond either bound are discarded after hashing and never parsed), so `hash` always streams the whole file from that same descriptor (regardless of emission truncation) and therefore describes exactly the file that was parsed/emitted from; file grows beyond the spool bound mid-entry stops emission at the bound with `truncated_by` set. Indexing parses from the same in-memory spool bounded by a separate `max_index_file_bytes = 16 MiB`: files over it are counted `too_large`, never partially parsed or hashed, and a post-read size/mtime recheck detects concurrent change (retry once, else `too_large`). Parsing input is the decoded UTF-8 spool (UTF-16/fallback decoded first; scalar columns counted on decoded lines); undecodable files are skipped for indexing with `fallback:encoding` warning and never partially parsed. No on-disk temp spool is used.
- **Fresh encoding & EOL fidelity:** Detect encoding from fresh disk bytes every call in order: UTF-8 BOM → UTF-16 LE/BE BOM → valid UTF-8 → fallback. Binary detection (grep: NUL sniff; read: binary check) precedes fallback decoding, so binary files are never lossy-decoded (`BINARY_FILE`, zero replacement chars). Fallback decoding is lossy UTF-8 (each invalid maximal subpart → one U+FFFD) with `warnings:["fallback:encoding"]`, applied identically for grep matches, read content, metadata, and indexing spool; `col` counts decoded scalars. Split physical lines **strictly on `\n`** (never `\f` form feed). Preserve `eol` (`lf` | `crlf` | `mixed` | `none`) and `eof_newline`; never normalize CRLF silently. `--raw` disables line prefixes and line-char clamping only; CRLF bytes are preserved in all modes. Line counting: `a\n` is one line with `eof_newline:true`; only a zero-byte file has zero lines.
- **Compact line numbers:** JSONL `content` and TSV `escaped_content` are **unprefixed** (raw source lines joined by `\n`, no trailing newline added beyond the source's own). Text mode (non-`--raw`) prefixes each emitted line with unpadded `N:` (provisional pending E3; see §10), including snippet context lines and delta added/changed lines (new-file numbers). `--raw` never prefixes in any format.
- **Empty & binary files:** An empty file returns one success record with `empty:true`, `requested:null`, `returned:null`, `content:""`, and its whole-file `hash` (JSONL/TSV per §6); text mode renders `(empty file · 0 lines · hash:<hash>)`. Binary files return `error[BINARY_FILE]` (exit `2`, or per-entry status `binary` in batch) with zero replacement chars.
- **Batch `read --stdin`:** Accepts line selectors (`path:a-b`) or JSONL, preserves strict input order, isolates per-entry errors (`ok`, `not_found`, `binary`, `range_oob`, `skipped_budget`, `error`), and emits Levenshtein ≤ 2 suggestions sorted by `(distance, path)` capped at 5. On `not_found`, Unicode NFC/NFD respellings inside `--root` are retried for every target; a unique respelling is used, multiple candidates leave the entry `not_found`. **Aggregate exit code:** `2` if any entry is `binary`/`range_oob`/`skipped_budget`/`error`, else `1` if no entry is `ok`, else `0`. Stdin JSONL input objects are `{"path":string,"range":string|null,"line":int|null}` (exactly one of `range`/`line` may be set; blank lines are skipped and do not consume `entry_index`); line-selector input is equivalent. Every non-`ok` row carries `error_code` (`PATH_NOT_FOUND|BINARY_FILE|INVALID_RANGE|RESOURCE_LIMIT|PERMISSION_DENIED|SPECIAL_FILE|HASH_MISMATCH`, else `INTERNAL_ERROR`).
- **Cross-command safety:** Optional `--expect-hash <hash>` compares `b3:` + hex BLAKE3 of the **whole file** streamed through the same descriptor/spool before any stdout is emitted (emission remains bounded by the entry ceilings; `max_file_bytes` does not reject ranged reads). Mismatch reports `HASH_MISMATCH` (exit `2`) and emits no content. Optional `--delta-from <token>` is **strictly opt-in** and asserts the caller currently holds the base lines in model context. **Delta store:** every successful, **untruncated and unclamped** read (subject to `--cache` and §9 sensitive rules; truncated/per-line-clamped/`--raw` reads set `delta_token:null`) records `delta_token = b3:` + BLAKE3(`path` `\n` `returned` `\n` canonical unprefixed source lines joined by `\n`, UTF-8, no trailing newline added) under a secondary index keyed by `delta_token` → `{path, returned, content_hash, canonical_lines, cache_key:(path, content_hash, schema_version, lang_slug, runtime_version, abi, grammar_commit, parser_hash, scanner_hash, scm_hash)}` (per-token LRU eviction inside the §8.5 256 MiB budget; on lookup verify only the **stored** entry's integrity (recomputed token from stored path/returned/lines + cache-key self-consistency; current file content/hash is never consulted — edited files are the delta case). Mismatch = `token_unknown` + evict). Diffs use a deterministic LCS line alignment (ties: delete-before-insert); `omitted_ranges` are emitted in **both** previous-returned and new coordinates (`[{"old":"10-42","new":"10-42"}]` in JSONL; TSV: `old10-42=new10-42,...`). The retained base after an applied delta is the reconstructed full returned range, re-stored under its new token. `--delta-from` looks the token up: found + same path + lines reconstructable → applied delta (`delta_applied:true`, `delta_reason:applied`, `omitted_ranges` in both coordinates, `content` = added/changed lines only, hashed pre-prefix/pre-escape); absent/evicted/`--cache off`/sensitive base → fail open with `delta_reason: token_unknown`; `token_mismatch` only when an entry exists but its stored path ≠ requested path or reconstruction hash ≠ token (entry retained, not evicted; a different returned range still applies the delta). Path mismatch → `token_mismatch` (entry retained); corrupt/unreadable entry **or reconstruction hash ≠ token** → `token_unknown` + evicted. The §8.5 fresh-hash validation and current-file cache-key matching never apply to the delta secondary index (stored-token integrity only — a schema/runtime/grammar bump does not invalidate delta bases).

### 8.4 `find` — Adaptive Retrieval Controller

**Purpose:** Solve orientation when an agent has an intent without knowing exact text or filenames, or needs combined exact metadata predicates in one call.

- **Dual-mode behavior:**
  - **Concept-intent mode (bare words):** `find "session expires logout"` — ranks candidates and may apply bounded, explicitly reported expansions (`expanded: expires→expiry, ttl`).
  - **Exact predicate mode (flags only):** `find --name '*.ts' --modified-since 7d` — strict hard constraints, **never** silently relaxed.
  - **Mixed mode:** Bare words rank/adapt *only inside* the set passing all hard constraints; mixed mode uses concept defaults.
  - **Baseline scoring (normative; BM25F/RRF/FTS5 are E5 variants only):** Tokenize query, paths, and content into lowercase Unicode tokens, splitting camelCase and non-alphanumeric boundaries (Python: whole tokens; Go/TS/Rust: camelCase-split plus whole token). `score = |query terms present in (path tokens ∪ content tokens)| / |distinct query terms|` (0 in the formula when no bare words — **predicate-only override: `score` is `1.0` and `role` is `unknown`** per §6.1); ties break by `path ASC, line ASC`. Roles (`def|use|test|config|unknown|impact|reachable`) come from the §8.1 kind rules (kind→role: `def`→def, `type`→def, `use`→use, `import`→use, `test`→test, `config`→config, `comment|string|unknown`→unknown; II.6 target-distance rows override with `impact`/`reachable`). Expansions are deterministic: for each query term, variants = repo-vocabulary terms sharing the term's stem under suffix stripping (`ies→y`, `es`, `s`, `ing`, `ed`, `ing→e` reversals included) **plus** entries from the normative synonym table (complete list: `expire|expires|expiry|ttl|timeout`, `auth|authentication|login|logout`, `config|configuration|settings`, `user|account|profile`, `session|token`, `error|failure|exception`, `create|add|insert`, `update|edit|modify`, `delete|remove`, `get|fetch|load`, `validate|verify|check`, `parse|decode`, `encode|serialize`, `cache|cached`, `test|spec`, `admin|administrator`), reported in `reasons` (e.g. `expanded:expires→expiry` via the synonym table). Score denominator is always the distinct **original** query terms; an expanded variant's presence counts toward its source term. Hard predicates are never relaxed. Facets are emitted in `meta.facets` (§6.1). **Anchor line:** the lowest line containing any (expanded) query term, else line 1 for predicate-only rows; `role` derives from that anchor's §8.1 kind. Expanded variants count toward term presence. Zero-score rows are included only in predicate/mixed mode (ranked after positive scores, `path ASC`). **Iteration:** repeat expansion (next morphological variant set) up to `max_iterations=3` until the result count enters `target_result_band` (5..15) or iterations exhaust; `facet_threshold=20` gates facet computation on the full set.
- **Cost-ordered pipeline:** Stage 0 traversal pruning → Stage 1 path/name/depth → Stage 2 type/size/empty → Stage 3 `modified-since`/VCS → Stage 4 single content pass → candidate scoring & bounded adaptation → output + facets + next-step hints.
- **Predicates (different kinds = AND; repeated same kind = OR, except repeated `--content` = AND):** `--name`, `--path`, `--exclude`, `--type`/`--ext`, `--size MIN..MAX` (grammar as §8.2; plain integer = bytes, suffixes `KiB`=1024/`MiB` binary; `--depth` origin = root children at 1), `--depth MIN..MAX`, `--empty`/`--nonempty`, `--changed` (tracked files differing from `HEAD` or `--changed-base` via `git diff --name-only <base>`; untracked files excluded), `--modified-since TIME` (formats: duration `7d|12h|30m`, ISO date `YYYY-MM-DD`, `@<epoch>`; default compares UTC Git commit date, falling back to filesystem mtime for uncommitted/no-commit files with `fallback:modified_since` warning; `--mtime` forces filesystem), `--content PAT` (`--regex`; file-scoped default, `--same-line` option).
- **Detail & metadata:** `--loc` (default), `--snippet`/`--hit` (snippet window per §4.1), `--full` (relevant complete unit per §8.3 boundary contract, with `expanded`/`complete_unit`/`reason` reported; the unit text populates the `snippet` field/column — find has no separate content field), `--metadata`.
- **Defaults:** `--limit 10` (concept) / `100` (predicate), `--budget 1200` (concept only; predicate mode has no default budget, i.e. unlimited), `--timeout-ms 15000`, `max_iterations = 3`, `target_result_band = 5..15`, `facet_threshold = 20`. *(Tunable via Experiment E5.)*

### 8.5 `cache` — Local Content-Hash Cache (Hardening H9)

**Purpose:** Inspect, prune, or clear the local cache.

- **Location:** Outside the repository root. A cache directory that resolves inside `--root` is rejected (`INVALID_ARGS`).
- **Permissions:** Owner only (directories `0700`, files `0600`, or the platform equivalent).
- **Integrity:** Validate each entry against the content hash of the fresh file and its own stored checksum. Treat a mismatch as a miss and report it on `stderr`.
- **Stored data:** Never store content from sensitive files (§9).
- **Modes:** `--cache auto` reads and writes normally; `--cache off` neither reads nor writes; `read-only` reads but never writes. Validating a cached entry against fresh bytes (§8.5 Integrity) applies in `auto` and `read-only` only to AST/scope cache entries — the delta secondary index is exempt (stored-token integrity only, §8.3).
- **Stored artifacts:** Entries are keyed by `(path, content_hash, schema_version, lang_slug, runtime_version, abi, grammar_commit, parser_hash, scanner_hash, scm_hash)` — the tuple for the file's `lang_slug` from the build lock (non-Tier-1/`other` files use explicit `"none"` placeholders for grammar/parser/scanner/scm/abi components) — and store AST/scope summaries and delta-base canonical lines only (any key-component mismatch is a miss/eviction); — never source payloads from sensitive files (§9) and never file contents for `grep`/`glob` reuse. Maximum total cache size is 256 MiB with LRU eviction by last-used time.
- **Subcommands:** `cache status` (one `cache_status` row: cache dir `path`, total `bytes`, `entries`, `oldest_ns`; exit `0`), `cache prune [--max-age-days N]` (evicts entries with `last_used_ns < now_ns - N days`, default 30, strict `<`; one `cache_prune_entry` row per removed entry: `path`, `removed:true`, `freed_bytes`; exit `0`, or `1` if nothing was pruned — named cache exception to §2.2 zero-result rule, since prune's result set is the removed entries), `cache clear` (removes all entries; one aggregate row `removed:<int count>`, `freed_bytes:<int>`; exit `0` even when already empty — the aggregate row is the result). All accept `--format`, `--root`, `--cache-dir`; `meta.mode` is `cache`; `total` counts entries affected/present per §6.1 mode table.

---

## 9. Configuration (`.agent-search.toml`) & Security Defaults

Precedence: **CLI flags > env vars (`AGENT_SEARCH_ROOT`, `AGS_*`) > repo `.agent-search.toml` > `~/.config/agent-search/config.toml` > v1.0 defaults.** The defined `AGS_*` variables are exactly: `AGS_ROOT` (alias for `AGENT_SEARCH_ROOT`; when both are set, `AGENT_SEARCH_ROOT` wins), `AGS_CACHE_DIR`, `AGS_LIMIT`, `AGS_BUDGET`, `AGS_TIMEOUT_MS`, `AGS_HIDDEN`, `AGS_NO_IGNORE`, `AGS_FOLLOW`, `AGS_CACHE`; any other `AGS_*` variable is ignored. Root resolution order (§5.4) and the H2 check below treat both names identically.

**Config/env key table (exhaustive):** `limit`(int>0), `budget`(int≥0), `timeout_ms`(int>0), `hidden`(bool), `no_ignore`(bool), `follow`(bool), `allow_escape`(bool, user config only), `allowed_roots`(string array, user config only), `cache_dir`(path, user config only), `cache`(enum), `min_confidence`(enum `ast|type_hint|heuristic|inferred`, Part II only), `ignore_patterns`(string array). Env forms: `AGS_LIMIT`, `AGS_BUDGET`, `AGS_TIMEOUT_MS`, `AGS_HIDDEN`, `AGS_NO_IGNORE`, `AGS_FOLLOW`, `AGS_CACHE`, `AGS_CACHE_DIR`, `AGS_ROOT`. Invalid types/values: the key is ignored and `config_ignored:<key>` is emitted. Repo config may only lower `limit`/`budget`/`timeout_ms`, add `ignore_patterns`, or raise `min_confidence`; every other repo key is ignored+warned.

**Hardening H1 — repo config is untrusted (an exception to the precedence above):** A repo `.agent-search.toml` is repository content. It may only lower limits and budgets, add ignore patterns, or raise `--min-confidence` (when Part II is active). Any other key from it (including symlink following, escape, `hidden`, `no-ignore`, raised limits, sensitive-file handling, roots, and the cache directory) is ignored and reported as `warnings:["config_ignored:<key>"]`. All other sources keep the order above. "Lower a limit" means replacing a default with a smaller positive integer; any repo-config attempt to raise a limit is ignored and warned.

**Hardening H2 — callers cannot widen containment on their own:** `--allow-escape` requires `allow_escape = true` in user config. A `--root` or `AGENT_SEARCH_ROOT` outside the repository resolved from `cwd` (or `cwd` itself when there is no marker) requires a matching `allowed_roots` entry in user config. Violations return `PATH_ESCAPE` (exit `2`).

- **Strictly offline:** Zero network calls by default; never executes repo scripts, build hooks, or plugins.
- **Filesystem containment:** Descriptor/handle-relative resolution inside `--root` prevents `../` and symlink TOCTOU escapes (CWE-22).
- **Sensitive-file hygiene:** `.env*` (except `.env.example`/`.sample`/`.template`), `*.pem`, `*.key`, `id_rsa*`, and `credentials.json` are flagged `sensitive:true` in `--metadata` (text renders `[sensitive]`) and excluded per H3 from every source-bearing `grep`/`find` output unless an explicit path operand targets the file.
- **Hardening H3 — sensitive files in all search output:** The exclusion above applies to every source-bearing output of `grep` and `find` (any level, any mode), not only concept snippets, unless an explicit path operand targets the file. Check both the requested path and the resolved symlink target. Also treat `.npmrc`, `.netrc`, `id_ed25519*`, and `*.tfstate` as sensitive.
- **Indirect prompt-injection marker (format-independent):** Every emitted repository-derived text payload—including snippets, excerpts, symbol names/signatures, and read content—is explicitly marked as untrusted. In JSONL the record's `path` field plus its `line`/`scope` (or `requested`/`returned` for `read`) fields supply the source coordinates; there is no `source_path` field. In TSV the `untrusted_repo_content` column is `true` when a repository-derived text payload is present, otherwise `false`. Text rendering brackets each payload with explicit `UNTRUSTED REPOSITORY CONTENT BEGIN/END` markers and escapes any identical marker sequence occurring inside the payload by suffixing occurrences of the BEGIN/END marker text with "-ESCAPED". Metadata-only rows do not need the marker. These markers communicate provenance; they do not sanitize or neutralize prompt injection.
- **Hardening H6 — forged output:** In `text` and `tsv` modes, escape control characters (including ANSI escapes, newlines, and bidirectional controls) in paths, symbol names, hints, `did_you_mean`, and other repository-derived metadata. Source content stays exact; when it contains such characters, add `control_chars` to `warnings`.
- **Hardening H7 — unforgeable delimiters:** Each `UNTRUSTED REPOSITORY CONTENT BEGIN/END` pair carries the first 32 hex chars (128 bits) of the BLAKE3 hash of the payload canonical bytes (exact unprefixed, unescaped source bytes of that payload, identically in every format), formatted `UNTRUSTED REPOSITORY CONTENT BEGIN <32hex>` … `UNTRUSTED REPOSITORY CONTENT END <same 32hex>`; escaping applies to any occurrence of the marker *text* (with or without id) inside the payload. This keeps output deterministic and source unaltered, since a payload cannot practically contain its own delimiter.
- **No archive auto-extraction:** Eliminates zip-bomb amplification.
- **Hardening H8 — resource limits:** `grep` and `find --content` use a linear-time regex engine (no backtracking). Caps and defaults: `max_file_bytes = 1,048,576` per searched file (larger files increment `skipped_counts.too_large`), search line buffer `65,536` bytes (longer lines are scanned in chunks and reported with `cap_reached:line_buffer`), `read --stdin` entries `1,000`, AST parse nodes governed by `--ast-budget-nodes`. Report every file or entry dropped by a cap (`skipped_counts.too_large` or `truncated_by`). These defaults are candidates for E8-core benchmarking but are binding until an experiment supersedes them.

---

## 10. End-to-End Benchmark Protocol (Primary Evaluation Gate)

Every change is evaluated against **total task cost** (§3.2) under identical models, tasks, and harness conditions. A benchmark manifest MUST be pre-registered before runs and MUST record: exact model IDs and versions plus sampling parameters (temperature/top-p/seed), harness name/version, per-task oracle/judge definition (per-run pass criterion, automated checker or pinned judge model+version), prompt/hint content hash, task corpus commit and task IDs, holdout split (benchmark tasks are disjoint from tuning tasks), random seeds, Agent-Search binary commit and build flags, pinned Blood compiler commit, baseline tool versions (`rg`/`fd`/`sed`/`head`), the provider tokenizer (primary counter for benchmark `model_tokens`; the §5.2 `ceil(bytes/4)` estimator is diagnostic for `--budget` only and never substituted), task timeout and retry rules, `lambda_*` weights, fixed sample size from a pre-registered power calculation, and the acceptance rule (below). Every `lambda_*` MUST be `> 0` with units token-equivalents per unit; defaults are `lambda_calls=1000` per tool call/round trip, `lambda_time=0.1` per ms, `lambda_rework=1000` per follow-up read, `lambda_retry=1000` per retry — all **uncalibrated placeholders** pilot-locked (values + rationale recorded) before main runs. The paired unit is the **task** (runs nested within tasks); sample size is fixed before runs — data-dependent extension/optional stopping is prohibited unless a sequential correction was pre-registered. Results report the full cost vector per cold/warm cell, pass rate, median, and the two named 95% CIs (cost: hierarchical bootstrap; pass-rate: task bootstrap — defined below). Cold and warm cache are separate cells and **each** cell must pass. **Acceptance rule (optional capabilities only):** an optional capability is promoted only if its paired 95% CI for `cost_units` is entirely below zero in every pre-registered cell **and** the paired pass-rate CI excludes regression beyond the pre-registered non-inferiority margin (default 1 percentage point where measurable, else the pilot-locked margin); otherwise it stays optional/backlog. Provisional shipped defaults are **not** promotion candidates under this rule — they are governed by the disposition clauses below and the core release gate evaluates the shipped configuration as-is. Attribution is by the deciding experiments themselves (E1 varies only render style, E3 only prefixes, E5 only concept scoring — factorial single-factor arms), never by the bundled Arm 2 vs Arm 1 gate. **Core release gate:** Arm 2 must beat Arm 1 on total cost (paired CI below zero, every cell, lambda-sensitivity ranges) for any v1.0 core release; failure blocks release alongside E8-core. Runs per task per cell are fixed at exactly **3** (pre-registered; more only via the pre-registered sequential rule). A task **passes** iff ≥2 of its 3 runs pass. Task aggregate = median of its run costs; the CI estimand is the **mean paired delta of task medians**, cost CI: 95% percentile hierarchical bootstrap (10,000 resamples, recorded seed) resampling tasks first, then runs within tasks **jointly across paired arms** (same resampled task/run indices for every arm), recomputing task medians/deltas per resample; a reference implementation accompanies the manifest; pass-rate CI: 95% percentile bootstrap over tasks only (resampling task pass indicators ≥2/3) — two named estimands, never mixed. Joint power is by pre-registered simulation: pilot correlation between cost and pass endpoints, marginal powers per endpoint, alpha allocation recorded in the manifest, resulting task count derived and locked before main runs. A pilot/calibration run (tuning tasks only) locks variance, discordance, and the non-inferiority margin into the manifest **before** main runs. Failed/timed-out runs are **included** as failures at the task timeout cost — never dropped. The power calculation MUST record `alpha=0.05`, `power=0.80`, minimum detectable cost effect, assumed cost variance, and paired pass-rate discordance, and derive task count from them; the 1-point margin is used only when discordance data sizes it measurably, otherwise the manifest sets a larger pre-registered margin. Cold/warm Tier-3 cells: **cold** = OS-cache purge (per-OS procedure §10.1) + Agent-Search cache cleared + fresh harness session; **warm** = one discarded warmup run of the same task; arm order is counterbalanced across tasks (recorded per run). The scalar is `cost_units_cell` using that cell's latency field (`wall_clock_latency_ms_cold|warm`); components are disjoint by per-execution precedence **retry > rework > first**: an execution after a failure counts only as `retry` (never also as follow-up), a subsequent read of an already-read range counts only as `follow_up_reads`, otherwise `first_executions`; tokens/calls/latency of penalty executions are still counted once in base components, penalties are the extra `lambda_*` terms only. `model_tokens` is counted per component with the manifest's provider tokenizer (instructions/scripts/tool outputs/final answer reported separately; §5.2 `ceil(bytes/4)` estimator is for `--budget` only). Acceptance must also hold under one-at-a-time 0.5×/2× perturbations of each `lambda_*` (2·|λ| pre-registered grid points, never the joint 81-combination grid) and per-component guardrails (`pass_rate`, latency, retry count must not regress beyond pre-registered margins); the primary estimand is the single cost CI with pass-rate as intersection-union gatekeeper (both must pass, so no multiplicity correction is required); failure of any check = not promoted. Arm prompts/recipes and hint token budgets are frozen in the manifest per arm (Arm 1 scripts validated as competent targeted reads). Provisional defaults (`N:` prefixes, `find` concept mode, budget/limit defaults, strategy confidences) **ship as v1.0 defaults marked provisional and are not frozen** (`--render` is **no longer provisional**: E1 is resolved and `--render` is locked to `grammar` as recorded in `DECISIONS.md`, with `textual`/`terminal` removed from the shipped CLI) (PPR `d`/iterations are provisional **within optional Part II only** and never ship as core defaults); the core release gate (Arm 2 vs Arm 1) evaluates the exact shipped Arm 2 configuration including these defaults, and they are frozen, replaced, or demoted in the next revision after their deciding experiment passes/fails (the experiment is never changed to fit the default), with dispositions: E1 resolved/locked to `grammar` per `DECISIONS.md` (commit `e9db83c`), losing `textual`/`terminal` styles removed from the `--render` enum; E3 failure → header-only becomes default; E5 failure → concept mode demoted to optional Part II; calibration failure → constants stay provisional and the capability stays unpromoted. Confidence/PPR constants are marked provisional with tuning ranges (`d ∈ [0.80,0.90]`, iterations ∈ [8,20]) tuned **only** on calibration fixtures disjoint from promotion fixtures, then locked.

### 10.1 Required Multi-Arm End-to-End Workflow Comparison

| Arm | Tooling | Purpose |
|---|---|---|
| **Arm 1 — Fair Shell Baseline** | Native `rg` + `fd` + targeted `sed`/`head` reads | Realistic baseline (**never** strawman full-file dumps) |
| **Arm 2 — Agent-Search Core** | `grep`, `glob`, `read`, `find` (no CodeGraph) | Measures value of retrieval levels, Tier-0 heuristic boundary recovery, and unified ignores |
| **Arm 2b — Coexistence (pile-on test)** | Arm 2 with `rg`/`fd` also available | Tests Principle 4 directly: does Agent-Search replace shell wandering or pile on top of it? **Pass rule (pre-registered):** shell-free condition: Arm 2 must beat Arm 1 (paired CI below zero) **and** Arm 2b cost ≤ Arm 2 cost + non-inferiority margin; pile-on condition: Arm 2b (both toolsets available) must beat Arm 1 (paired CI below zero). An Arm 2b worse than Arm 2 by more than the margin fails Principle 4 regardless of Arm 2 vs Arm 1; `enrich` means Arm 2b pass rate exceeds Arm 1 by a pre-registered margin at no greater cost. E7 passes only if adoption ≥ pre-registered rate **and** Arm 2/2b task success + total cost meet the same rule. |
| **Arm 3a — Core + Tier-1 AST only** | Core + optional Tier-1 AST scopes/boundaries | Isolates AST contribution |
| **Arm 3b — Core + Part II graph only** | Core + optional Part II graph | Isolates CodeGraph contribution |
| **Arm 3c — Core + AST + graph** | Core + both | Measures interaction only after 3a/3b are reported separately |

**Treatment mapping:** E5's lexical baseline is Arm 2 with concept scoring disabled (predicate/lexical `find` only); its `rg`+`glob` script arm is Arm 1 restricted to `rg`+`fd` pattern scripts. E6 sub-experiments map to arms as follows: II.6 flags = Arm 3b with/without each flag group; II.9 = Arm 3b with manifests on/off (honesty endpoints E8-graph); II.10 PPR = Arm 3b PPR-off vs PPR-on; MCP = 2×2 factorial (shell present/absent × CLI/MCP interface): CLI+shell (Arm 2b), CLI-only (Arm 2 without shell tools), MCP+shell, MCP-only — the wrapper effect is the interface main effect, never confounded with shell availability; cache = Arm 2 `--cache off` vs `auto`.

**External benchmark note:** Do not use SWE-bench Verified (contamination/flawed-test concerns are tracked in the benchmark manifest's source notes). Use a 3-tier suite instead: (1) **`LocBench` + multi-language `CrossCodeEval` slice** at pinned commits with recorded task IDs/counts and oracle, for localization accuracy only (never a total-cost claim by itself); (2) **`hyperfine`** warm (`--warmup 3, n >= 30`) plus per-OS cold-cache cells (`n >= 10`, never pooled across unlike methods: Linux `sync; echo 3 > drop_caches` as root with cache-state verification, macOS `purge` with verification, Windows freshly booted VM/runner with working-set emptying — OS-cache and Agent-Search-cache states recorded separately) for CLI latency/RSS only, with peak RSS from `/usr/bin/time -v` (Linux `Maximum resident set size`) / `time -l` (macOS `maximum resident set size`) sampled per run; (3) a pinned task set run inside **Harbor** comparing Arms 1, 2, 2b, 3a, 3b, 3c with **pass-rate delta reported alongside the full cost vector**. Tiers 1–2 are diagnostic and cannot promote a feature; only Tier 3 applies the acceptance rule.

### 10.2 Core Experiments

| ID | Experiment | Decides |
|---|---|---|
| **E1** | `--render` A (grammar) vs. B (terminal) vs. C (textual), ±legend — **resolved: `grammar` locked per `DECISIONS.md`** | Default model-facing render style (decided: `grammar`) |
| **E2** | `grep --scope` on vs. off | Value of numeric scope coordinates on follow-up reads |
| **E3** | `read` compact `N:` prefixes vs. header-only bodies | Default line-numbering style |
| **E4** | Exact vs. Context-Aware semantic boundary recovery | Default boundary-recovery policy & the `max_lines`/`max_bytes` ceilings that govern unit fit |
| **E5** | `find` concept mode vs. lexical baseline vs. `rg`+`glob` script | Whether adaptive `find` lowers total task cost (decides core status of concept mode) |
| **E6** (`E6-graph`, `E6-ii6`, `E6-ii9`, `E6-ppr`, `E6-mcp`, `E6-cache`) | Optional Part II `graph` vs. `grep` on callers/impact tasks; II.6 flags, II.9 manifests, II.10 PPR, MCP wrapper, and cache each get the mapped sub-experiment (arms above) with the same acceptance rule; includes confidence/gate calibration from measured precision/recall on pinned fixtures | Whether each Part II capability earns promotion; II.6/II.9/II.10/MCP/cache never promote by reviewer vote alone |
| **E7** | Zero-shot tool choice (catalog only, no hints) under Arms 2 and 2b | Adoption **plus** task success and total task cost (adoption alone cannot pass) |
| **E8-core** | Core honesty & edge-case suite (empty pattern, binary, CRLF, truncated unit, budget/timeout zero-result, sensitive exclusion) | 100% pass release blocker for core |
| **E8-graph** | Graph honesty suite (zero-caller symbol, cliffs, ambiguous symbol, stale index) | 100% pass blocker **only** for builds shipping Part II |
| **E9** | Louvain vs Leiden vs directory baseline on pinned fixture repos (modularity/structure metrics + Tier-3 task sub-arm) | Whether community detection enters Part II; no algorithm pre-selected |

---

# Part II — Optional Modules: Complete CodeGraph Spec & Optional MCP Wrapper

> **Status:** Complete specifications for optional modules and adjuncts:
> 1. **Built-In CodeGraph Engine (Sections II.1–II.7 and II.9–II.10):** Embedded `tree-sitter` + `.scm` tag queries + a single embedded SQLite store—zero user-installed runtime dependencies, no Docker, no Neo4j, no external daemon. AST and graph capabilities remain optional enhancements to the Tier-0 core. Promotion into the core baseline requires benchmark evidence that the relevant capability lowers total task cost.
> 2. **Optional MCP Wrapper (Section II.8):** Thin `stdio` wrapper exposing the CLI to MCP-only harnesses. **Never required** for shell or Code Mode usage. Promotion of any Part II capability (including II.6 flags, II.9, II.10, and the MCP wrapper) requires its §10 experiment to pass.

---

## II.1 Incremental Architecture Tiers

| Tier | Capability | Feeds | Build-Time Dependency |
|---|---|---|---|
| **Tier 0 — Core Baseline (v1.0)** | `grep`/`glob`/`read`/`find` with heuristic scope/tags and best-effort heuristic boundary recovery | Core CLI release | None |
| **Tier 1 — Optional Lazy Per-File AST** | On-demand `tree-sitter` parse (4 Tier-1 launch languages), cached by content hash | AST-backed `grep --scope`, AST-backed `read` boundary recovery, AST-backed `grep --kind` | Bundled C grammars |
| **Tier 2 — Flat Symbol Index** | Incremental `symbol → definitions` table | `find --has-symbol`, `graph symbol`, `read --symbol` | Embedded SQLite store |
| **Tier 3 — Relationship Graph** | `CALLS` / `IMPORTS` / `INHERITS` / `IMPLEMENTS` / `REFERENCES` edges | `graph callers/callees/impact/imports/importers/hierarchy/path` | Embedded SQLite store |

### Why Embedded `tree-sitter` + SQLite (Design Rationale)

- **True file-incremental indexing:** Re-parsing a single edited file with `tree-sitter` is designed to avoid full-project compiler rebuilds required by external SCIP indexers; any latency figure is a benchmark claim and must be measured under §10 before being quoted as a result.
- **Avoid abandoned frameworks:** Maintaining custom `.tsg` resolution grammars per language is unsustainable for small teams; this is a maintenance rationale, not a measured result.
- **Avoid external servers:** No Neo4j, Docker, or background daemon required to run any query.
- **Build-time grammar discipline:** Default Tier-1 bundle covers the **4 launch languages** (TypeScript/JS incl. TSX, Python, Go, Rust) with pure-C parsers and pure-C scanners (no C++ dependency), **except** the pinned TypeScript/TSX external scanner, which is C++ upstream: it is statically linked, hash-pinned in the build lock, and the sole permitted C++ component. A build lock pins, per language: tree-sitter runtime version and ABI, grammar repository commit, generated parser hash, generated scanner hash, and `.scm` query hash (SHA-256) with license notices. CI runs grammar load, `.scm` `Query::new()` compile checks, and golden-fixture tests for exactly that pinned lock set. Additional languages require a Part III candidate and benchmark before any `lang-extended` profile exists. Do **not** embed a WASM runtime just to load grammars inside the native binary. Release artifacts MUST statically link the runtime, grammars, and SQLite store, and CI MUST verify no bundled or non-system dynamic dependency (per-OS system-library allowlist, e.g. macOS `libSystem` only; all other load commands fail CI) and run the binary under an empty environment on every supported OS. The build lock MUST also record a passing conformance probe for the exact pinned Blood commit. Probe cases (versioned in the lock, normalized stdout `PROBE_OK <case>=1` lines, hashed): (1) C-FFI call into a C function, (2) callback registration+invocation, (3) structured-concurrency scope spawn/join, (4) static-link build+run of the probe binary with no dynamic deps (per-OS allowlist), (5) SQLite backup-API copy + `immutable=1` read + WAL→DELETE seal, (6) file-lock acquisition + timeout path, (7) directory fsync after rename, (8) tree-sitter C parser create/parse/destroy without leaks. A commit without a passing probe cannot be selected. **Current status (v1.0.3):** `probes/core_probe.sh` is currently a 2-line portable toolchain check, not yet the full 8-case conformance probe; the current store uses Blood's `bsqlite` pending verification of the II.2 conformance matrix and vendored SQLite `>= 3.51.3` via C-FFI (see §1 "Build Lock & Toolchain Status").

---

## II.2 Three-Stage Embedded Pipeline

```text
Stage 1: Parse (Parallel Worker Pool)
  - Embedded tree-sitter grammars for Tier-1 languages (TS/JS/TSX, Python, Go, Rust)
  - Declarative .scm tag queries extract: definitions, signatures, docstrings,
    call sites, imports, exports, type refs, inheritance, receivers
  - Two-tier content-hash check (stat_guard + racy-window check -> BLAKE3)
    skips unchanged files immediately; hash and parse read the **same**
    single-descriptor spool (retry on concurrent change; stored mtime/size/hash
    always describe the parsed bytes)

Stage 2: Resolve & Persist (Sealed SQLite Generation Store)
  - Write extracted entities to per-worker in-memory buffers -> merge sorted by `(rel_path, node_id, line, col)` (worker completion order never reaches the database) ->
    transactional SQLite flush (BEGIN IMMEDIATE) under the writer lock
  - Strategies 1-5 by default; Strategy 6 (`inferred`) only with graph index --inferred
  - Persist every extracted reference in `references`; resolution consumes those
    facts, writes `edges`, and updates `unresolved_count`
  - Incremental single-file update: in one transaction, delete the changed file's
    nodes (cascade; references whose dst_node_id pointed at deleted nodes are
    reset to status='pending' in the same transaction), delete that file's `cliff_anchors` by `(worktree_id, rel_path)`, insert new
    nodes/references/anchors, then re-resolve using persisted references from unchanged
    files (no reparse of unchanged files)
  - Defer secondary index creation during full bulk rebuilds

Stage 3: Serve (Stateless CLI Queries)
  - Plain queries run read-only inside one read transaction; --graph-sync auto
    writers serialize on the writer lock before the query
  - Zero daemon required to execute any command
```

### Storage, Worktree Isolation & Blood `bsqlite` Note

- **Default path:** per-repository directory `$XDG_CACHE_HOME/agent-search/<repo_root_hash>/` (Linux/macOS) or `%LOCALAPPDATA%\agent-search\<repo_root_hash>\` (Windows) containing only `CURRENT`, `graph.lock`, `graph.<pub_id>.sqlite` generations, and CSR sidecars — no live `graph.sqlite` or `-wal`/`-shm` siblings (builds occur in a temp dir outside this directory; §II.2). `<repo_root_hash>` is the first 16 hex chars of BLAKE3 of the canonical worktree root path (no `b3:` prefix — a colon is illegal in a Win32 path component). Keeps git working trees clean.
- **Connection setup:** Creator/writer connections set and assert `journal_mode=WAL` before publication; **read-only connections MUST NOT set `journal_mode`** (they cannot convert a database). Every connection sets `PRAGMA foreign_keys=ON` (assert it returns `1`), `busy_timeout=5000`, `synchronous=NORMAL`, `wal_autocheckpoint=1000`, `journal_size_limit=67108864` (64 MiB). Writes use `BEGIN IMMEDIATE`; statements are reset/finalized after use. Build and startup MUST assert the linked SQLite `>= 3.51.3` (`sqlite_version_number()`); a lower version fails the build/startup with `INDEX_UNAVAILABLE`. `bsqlite` MAY be used only after passing this matrix: (a) reports SQLite `>= 3.51.3`; (b) `PRAGMA foreign_keys=ON` honored with cascade-delete and orphan-reject tests; (c) concurrent readers plus one `BEGIN IMMEDIATE` writer with atomic rollback test; (d) WAL checkpoint/restart recovery test; (e) backup-API copy, `immutable=1` read, `journal_mode` WAL→DELETE sealing, and `CURRENT` pointer republication/rollback test. Default backend is vendored SQLite via C-FFI.
- **Writer lock & generation publication:** All writers (indexing, `--graph-sync auto`, compaction, sidecar publication) first acquire an OS file lock (`flock`/OFD/`LockFileEx`) on the stable descriptor `<cache_dir>/graph.lock` (independent of any `db_build_id`; never existence-as-lock), retrying for at most 5 s, then fail with `RESOURCE_LIMIT`. **Every** write — incremental, `--graph-sync auto`, or full rebuild — builds a new **immutable generation** `graph.<pub_id>.sqlite` in a temporary build directory **outside** the publication directory (so transient `-wal`/`-shm` siblings never appear beside published files; `<pub_id>` = fresh 32-hex CSPRNG per publication, distinct from `meta.db_build_id` which the backup copy preserves): copy the current generation via the SQLite backup API (or build fresh for rebuilds), apply the transaction, checkpoint, set `journal_mode=DELETE`, assert no `-wal`/`-shm` remain, close completely, fsync the sealed file, rename the sealed file alone into the publication directory, fsync file + parent directory, then publish by atomically replacing the `CURRENT` pointer whose content is `<pub_id> <db_build_id> <generation>` (POSIX `rename(2)` of a temp pointer; Windows `MoveFileEx(MOVEFILE_REPLACE_EXISTING)`) and fsyncing the parent directory again immediately after the rename, before acknowledging publication. Published generations are never mutated. Readers open the `CURRENT`-named file with `mode=ro&immutable=1`, then verify `CURRENT` still names the same `(pub_id, db_build_id, generation)` triple; on mismatch/ENOENT retry up to 3 times, then `RESOURCE_LIMIT`. Old generations are retired only after open handles drain. `.db-wal` is never deleted outside the lock.
- **`--graph-sync auto`:** Enumerates **all** stale files for the queried `worktree_id`, applies them in one transaction under the writer lock, and reports the post-sync `stale` count; enumeration/sync failure is `INDEX_UNAVAILABLE` (no partial silent query). `strict` errors (`INDEX_UNAVAILABLE`) if `stale > 0`; `off` queries as-is and reports `stale`.
- **Racy-window guard:** `meta.last_scan_ts` is Unix epoch **nanoseconds**, set at each completed scan. A file is racily clean—and must be re-hashed—when `mtime_ns + granularity_ns >= last_scan_ts` or its stored `(mtime_ns, size_bytes)` differs; granularity is stored per `(worktree_id, mount_id)` in `fs_granularity` (II.3), defaulting to `2,000,000,000` on coarse filesystems and `0` only when the filesystem reports nanosecond granularity.
- **Cross-branch / worktree isolation:** `files.worktree_id` is derived from the canonical worktree root alone (HEAD/branch is **not** part of the identity — that would churn on every commit); it scopes all mutable rows (`nodes`/`edges` inherit via `nodes.file_id -> files.worktree_id`; `references` carries it directly). Branch switches within one worktree are handled by **reconciliation**: every scan/index prunes rows for files absent from the current checkout and re-resolves affected references, so `git checkout`/`rebase`/`stash` never leak edges across branches. Immutable content-addressed AST blobs (`content_hash` keyed) may be shared across worktrees.

---

## II.3 Unified Property-Graph Schema (Single Authoritative DDL)

All field names, types, and identities match consistently across prose and DDL. `lang` is a closed tier-classification vocabulary: `typescript`, `javascript`, `tsx`, `python`, `go`, `rust`, `other`; `lang_slug` always stores the actual detected lowercase slug (e.g. `ruby`) for cliff grouping and `unsupported_lang:<lang_slug>` warnings; a file is `is_test = 1` iff its path contains a `test`, `tests`, `__tests__`, or `spec` segment **or** its basename matches `*_test.*`, `test_*.*`, `*.test.*`, or `*.spec.*` (otherwise `0`). `qname` joins enclosing scopes with `.` (for example `auth.validateSession`); the file node instead uses `qname = <rel_path>` and `name = <basename>`. Symbol `node_id` is `<esc(rel_path)>#<esc(qname)>@<start_line>:<start_col>` where `esc()` escapes backslash first then `#`, `@`, `:` within each segment (unescape = scan left-to-right treating `\x` as literal; round-trip golden tests include names containing all three), and `start_col` is the 1-based **Unicode-scalar** column of the `@name` capture (tree-sitter byte offset converted to a scalar count; every symbol kind MUST capture its name via `@name`) — the same scalar encoding used by grep/`call_col` everywhere; the file node uses `<rel_path>#<file>` with `start_line = end_line = 1`, `start_col = 1`. Each `files` row has exactly one `kind = 'file'` node, upserted transactionally before resolution (enforced by the partial unique index plus the integrity test below). Add a `CONTAINS` edge from each file node to each top-level symbol node; nested declarations use `CONTAINS` from their immediate parent. File-level `IMPORTS`/`EXPORTS` connect file nodes; symbol-level relationships connect symbol nodes. `graph path` resolves file operands to file nodes first. `nodes` and `edges` inherit worktree scope through `nodes.file_id -> files.worktree_id`. Overload calls resolve by receiver/arity/signature when the persisted reference supports it; otherwise no edge is fabricated (pending reference + `unresolved_count`). Integrity tests assert exactly-one file node per `files` row, exactly one incoming file `CONTAINS` per top-level symbol, duplicate-edge conflict, and cascade/orphan behavior under `PRAGMA foreign_keys=ON`.

```sql
CREATE TABLE meta (
  singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
  schema_version INTEGER NOT NULL,
  generation INTEGER NOT NULL DEFAULT 0,
  last_scan_ts INTEGER NOT NULL DEFAULT 0,
  db_build_id TEXT NOT NULL,
  inferred_enabled INTEGER NOT NULL DEFAULT 0 CHECK (inferred_enabled IN (0,1)),
  build_lock_hash TEXT NOT NULL DEFAULT ''
);
INSERT INTO meta(singleton, schema_version, db_build_id) VALUES (1, 1, '<32 hex chars, CSPRNG at database creation>');
CREATE TABLE fs_granularity (
  worktree_id TEXT NOT NULL,
  mount_id TEXT NOT NULL,
  granularity_ns INTEGER NOT NULL DEFAULT 2000000000 CHECK (granularity_ns >= 0),
  PRIMARY KEY (worktree_id, mount_id)
);

CREATE TABLE files (
  id INTEGER PRIMARY KEY,
  worktree_id TEXT NOT NULL,
  rel_path TEXT NOT NULL,
  lang TEXT NOT NULL CHECK (lang IN ('typescript','javascript','tsx','python','go','rust','other')),
  lang_slug TEXT NOT NULL CHECK (length(lang_slug) > 0 AND lang_slug = lower(lang_slug) AND (lang = 'other' OR lang = lang_slug)),
  content_hash TEXT NOT NULL,
  mtime_ns INTEGER NOT NULL,
  size_bytes INTEGER NOT NULL,
  is_test INTEGER NOT NULL DEFAULT 0 CHECK (is_test IN (0,1)),
  UNIQUE(worktree_id, rel_path)
);
CREATE INDEX idx_files_hash ON files(content_hash);

CREATE TABLE nodes (
  id INTEGER PRIMARY KEY,
  node_id TEXT NOT NULL,              -- symbols: path#qname@start_line:start_col; file: path#<file>
  file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK (kind IN ('file','module','class','interface','struct','enum','function','method','type','constant')),
  name TEXT NOT NULL,
  qname TEXT NOT NULL,                -- NOT UNIQUE (overloads/siblings allowed)
  start_line INTEGER NOT NULL CHECK (start_line >= 1),
  unit_start_line INTEGER NOT NULL DEFAULT 1 CHECK (unit_start_line >= 1),
  start_col INTEGER NOT NULL DEFAULT 1 CHECK (start_col >= 1),
  end_line INTEGER NOT NULL CHECK (end_line >= start_line),
  signature TEXT,
  is_exported INTEGER NOT NULL DEFAULT 0 CHECK (is_exported IN (0,1)),
  UNIQUE(file_id, node_id)
);
CREATE INDEX idx_nodes_file ON nodes(file_id);
CREATE INDEX idx_nodes_name_kind ON nodes(name, kind, id);
CREATE INDEX idx_nodes_qname ON nodes(qname, id);
CREATE INDEX idx_nodes_node_id ON nodes(node_id);
-- Exactly one file node per files row. File nodes are graph endpoints for
-- file-level IMPORTS/EXPORTS and path/impact queries.
CREATE UNIQUE INDEX idx_nodes_one_file_node
  ON nodes(file_id) WHERE kind = 'file';

CREATE TABLE edges (
  src_id INTEGER NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
  dst_id INTEGER NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
  edge_type TEXT NOT NULL CHECK (edge_type IN ('CONTAINS','DEFINES','CALLS','IMPORTS','EXPORTS','INHERITS','IMPLEMENTS','REFERENCES')),
  call_line INTEGER NOT NULL DEFAULT 0 CHECK (call_line >= 0), -- 0 = no source-site line; real lines are >= 1
  call_col INTEGER NOT NULL DEFAULT 0 CHECK (call_col >= 0),   -- 0 iff call_line = 0
  provenance TEXT NOT NULL CHECK (provenance IN ('ast','type_hint','heuristic','inferred')),
  strategy INTEGER NOT NULL CHECK (strategy BETWEEN 1 AND 6), -- 6 = opt-in inferred only
  confidence REAL NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0),
  PRIMARY KEY (src_id, edge_type, dst_id, call_line, call_col),
  CHECK ((call_line = 0) = (call_col = 0)),
  CHECK ((provenance='ast' AND strategy IN (1,2,3)) OR (provenance='type_hint' AND strategy=4) OR (provenance='heuristic' AND strategy=5) OR (provenance='inferred' AND strategy=6))
);
-- Single covering reverse index for callers / impact / reverse BFS:
CREATE INDEX idx_edges_in ON edges(dst_id, edge_type, src_id, confidence);

-- Persisted facts consumed by resolution (one row per extracted reference).
CREATE TABLE "references" (
  id INTEGER PRIMARY KEY,
  worktree_id TEXT NOT NULL,
  src_file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
  src_node_id TEXT NOT NULL,
  callee_text TEXT NOT NULL,
  receiver_text TEXT NOT NULL DEFAULT '',
  receiver_type TEXT NOT NULL DEFAULT '',
  import_binding TEXT NOT NULL DEFAULT '',
  module_specifier TEXT NOT NULL DEFAULT '',
  local_binding TEXT NOT NULL DEFAULT '',
  arity INTEGER NOT NULL DEFAULT -1,
  arg_types TEXT NOT NULL DEFAULT '',
  scope_qname TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL CHECK (kind IN ('call','import','type_ref','inherit','impl')),
  call_line INTEGER NOT NULL CHECK (call_line >= 1),
  call_col INTEGER NOT NULL CHECK (call_col >= 1),
  dst_file_id INTEGER,
  dst_node_id TEXT,
  candidate_node_ids TEXT NOT NULL DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','resolved','unresolved')),
  CHECK ((dst_file_id IS NULL) = (dst_node_id IS NULL)),
  CHECK (status <> 'resolved' OR dst_node_id IS NOT NULL),
  CHECK (status <> 'pending' OR dst_node_id IS NULL),
  FOREIGN KEY (src_file_id, src_node_id) REFERENCES nodes(file_id, node_id) ON DELETE CASCADE,
  FOREIGN KEY (dst_file_id, dst_node_id) REFERENCES nodes(file_id, node_id) ON DELETE SET NULL,
  UNIQUE(src_file_id, kind, callee_text, receiver_text, import_binding, call_line, call_col)
);
CREATE INDEX idx_refs_worktree_status ON "references"(worktree_id, status);
-- One row per worktree (unresolved candidates only; pending is reported separately by II.9):
CREATE VIEW unresolved_counts AS
  SELECT worktree_id, count(*) AS unresolved_count
  FROM "references" WHERE status = 'unresolved'
  GROUP BY worktree_id;

CREATE TABLE cliff_anchors (
  id INTEGER PRIMARY KEY,
  worktree_id TEXT NOT NULL,
  node_id TEXT NOT NULL,
  reason TEXT NOT NULL CHECK (reason IN ('unsupported_construct','dyn_dispatch')),
  rel_path TEXT NOT NULL,
  line INTEGER NOT NULL CHECK (line >= 1),
  col INTEGER NOT NULL CHECK (col >= 1),
  src_node_id TEXT,
  dst_node_id TEXT,
  UNIQUE(worktree_id, node_id, reason, line, col)
);
```

*`call_line = 0` (with `call_col = 0`) is the reserved sentinel for edges without a call-site line; valid source lines/cols begin at 1. Every primary-key component is non-null. `meta.generation` is incremented in **every** write transaction that changes `files`/`nodes`/`edges`/`references` (sidecar-only refresh and same-content compaction republication do **not** increment it — compaction republishes the same `(db_build_id, generation)` under a new `pub_id`; a `build_lock_hash` mismatch against the lock forces full rebuild + CSR regeneration, and the hash is part of every CSR key); `meta.schema_version` changes only on DDL change; `meta.db_build_id` is immutable for a database generation and is part of every CSR sidecar key (a rebuilt database restarts `generation` at 0 and must never validate a stale sidecar). `import_binding` is the imported (exported) source name; `local_binding` is the local alias bound in the source file (equal to `import_binding` when no `as`/aliasing occurs); `module_specifier` is the source module string as written; `arity = -1` means unknown; `arg_types` is a comma-joined list of raw trimmed captured type texts (`''` when unknown); `receiver_type` is the raw captured receiver type text (`''` when absent/not statically typed); `local_binding` as just defined (`''` when none); `candidate_node_ids` is a JSON array string of exact candidate `node_id`s (sorted; `'[]'` for pending/resolved rows — the default is valid JSON for every status). In `node_id` itself, literal `\#`, `\@`, `\:` within path/qname segments are backslash-escaped (backslash itself escaped first as `\\`) so separators parse unambiguously and round-trip. `receiver_text`/`import_binding` use `''` (never NULL) for absent values so the UNIQUE constraint deduplicates. When destination nodes are deleted, the same transaction **first** captures deleted `(file_id,node_id)` pairs into a temp table, executes `UPDATE "references" SET status='pending', dst_file_id=NULL, dst_node_id=NULL, candidate_node_ids='[]' WHERE worktree_id = <worktree_id> AND EXISTS (SELECT 1 FROM tmp_del_nodes d WHERE d.file_id = "references".dst_file_id AND d.node_id = "references".dst_node_id)` (paired tuples — never independent IN lists, which cross-match), and only then deletes the nodes (the composite FK `ON DELETE SET NULL` fires during the delete and merely nulls columns — ordering the UPDATE after the delete would match zero rows and never changes `status`), then re-resolves. Unresolved candidates are `"references"` rows with `status='unresolved'`; the global count is `COALESCE((SELECT SUM(unresolved_count) FROM unresolved_counts), 0)` (an empty view sums to 0, never NULL). Indexing-spool overflow (`>16 MiB`) stores a sentinel `files` row (`content_hash='too_large'`) with its nodes/edges/anchors purged, excluded from stale enumeration until size/mtime changes — never a perpetual-stale or invisible row.*

*(Note: experimental `pagerank`/`community_id` columns are outside this baseline schema (Part III backlog; seeded PPR is specified in II.10).)*

---

## II.4 Authoritative Call-Resolution & Confidence Contract

**Index-time resolution:** Run Strategies 1–5 in descending certainty and persist every extracted fact in `references` (II.3). **Strategy 6 is the sole opt-in `inferred` fallback** (unique global short-name match, confidence `0.50`); it is disabled by default, never uses fuzzy string similarity, and is enabled by passing `--inferred` to `graph index` or `graph rebuild` (sticky per database: `meta.inferred_enabled` records the last explicit choice); omitting the flag on a later run preserves the stored setting, and `--no-inferred` explicitly disables it (accepted by `index` and `rebuild`). If multiple unresolved candidates remain, record no fabricated edge: the `references` row becomes `status='unresolved'` and is counted by `unresolved_counts`.

| Provenance | Resolution Strategy | Confidence |
|---|---|---|
| `ast` | **1.** Same-scope local binding (`0.98`) · **2.** Intra-file definition (`0.95`) · **3.** Explicit import binding (`0.92`) | `0.92 – 0.98` |
| `type_hint` | **4.** Syntactically typed receiver / class method (`0.82`) | `0.82` |
| `heuristic` | **5.** Same-package / same-directory symbol match (`0.68`) | `0.68` |
| `inferred` | **6.** Opt-in unique-global-name fallback, only with `graph index --inferred` (`0.50`) | `0.50` |

**Non-call edge types** use fixed mappings (confidence gates apply identically): `CONTAINS`→`ast`/2/0.95, `DEFINES`→`ast`/2/0.95, `IMPORTS`→`ast`/3/0.92 (explicit import binding) else `heuristic`/5/0.68, `EXPORTS`→`ast`/3/0.92, `INHERITS`→`ast`/3/0.92 else `type_hint`/4/0.82, `IMPLEMENTS`→`ast`/3/0.92 when the implements clause is explicit, else `type_hint`/4/0.82 (receiver-inferred), `REFERENCES`→`ast`/2/0.95 (same-file) or `ast`/3/0.92 (imported). The DDL CHECK enforces provenance↔strategy pairing for every row.

The active Strategy-6 flag is stored in `meta.inferred_enabled`; toggling it (either direction) forces a full re-resolution of all `references` without reparsing (disabling deletes all strategy-6 edges and resets affected references to `resolved` under Strategies 1–5 or `unresolved`). Hash-skipped files never retain stale Strategy-6 state across a toggle.

**Calibration:** Strategy confidences and gates below are uncalibrated initial constants; E6 derives/revises them from measured precision/recall on pinned fixtures (II.5 refers to this table only). The `ast` gate (`>= 0.90`) intentionally admits only Strategies 1–3 assignments.

**Query-time default (`--min-confidence`):** Defaults to **`ast`** (`confidence >= 0.90`). Pass `--min-confidence type_hint` (`>= 0.80`), `heuristic` (`>= 0.65`), or `inferred` (`>= 0.50`) explicitly to widen results. `--min-confidence` filters queries only; it never creates edges.

### Strict Anti-Hallucination Contract

This contract applies to **every** exact-symbol surface: `graph symbol/callers/callees/impact/hierarchy/path`, `read --symbol` / `path#symbol` / `path#node_id`, `grep --exact-symbol`, `glob --has-symbol`, and `find --has-symbol`. Such queries **never** silently substitute a fuzzy match when a symbol is missing or has zero edges. A symbol operand may be a short name, a `qname`, or an exact `node_id` (`<rel_path>#<qname>@<start_line>:<start_col>`, or the file node form); an exact `node_id` resolves unambiguously.

1. **Missing exact symbol (all surfaces except `read --symbol`/`path#symbol`; only when `stale=0` and no frontier `pending` references — otherwise `completed:false`, `total:null` plus `cliffs`/`stale_files`):** Exit `1` with `completed:true`, `total:0`, `shown:0`. Emit labeled `did_you_mean: [...]` suggestions only—**never** run traversal on a suggestion automatically. (`read --symbol` misses are the sole exception: one `not_found` row + meta `total:1`, `shown:1`, exit `1` — rule 2/§6.1.)
2. **Existing symbol, zero verified edges, no cliff/cap/pending/stale (primary traversals only — `graph callers/callees/impact/hierarchy/path`):** Exit `1` with `completed:true`, `total:0`, `cliffs:null`. Match-count surfaces (`grep --exact-symbol`, `glob/find --has-symbol`) instead count matches/files under their own schemas. Exceptions: `graph symbol` counts returned **definitions** (exit `0` on a hit); ancillary annotations (`grep --callers`, `read --with-callers`) never override the primary operation's totals/exit code. `read --symbol` missing emits one `not_found` read row plus meta (`total:1`, `shown:1`) and exits `1`.
3. **Existing symbol, zero verified edges, stopped at a cliff:** Exit `1`, `completed:false`, `total:null`, non-null `cliffs` (II.9). Exact `total:0` is forbidden because a cliff proves the traversal is not exhaustive.
4. **Ambiguous short name:** If multiple definitions share the exact short name and no exact `node_id` was supplied, emit `error[SYMBOL_AMBIGUOUS]` (exit `2`) listing every exact candidate `path#qname@start_line:start_col`, sorted by `(path, start_line, start_col, qname)`. `--all-matches` (below) instead returns all candidates and exits `0`.

---

## II.5 `graph` Command Surface & Traversal Discipline

All `graph` subcommands follow the exact same **Exit Codes (`0`/`1`/`2`)** and **Stdout Purity Contract** (deterministic stdout; volatile timings/cache hits on `stderr` via `--stats`) as Part I.

| Subcommand | Syntax | Purpose |
|---|---|---|
| `status` | `graph status` | Index health, node/edge counts, languages, stale file count, schema version |
| `index` | `graph index [--incremental\|--full] [--inferred\|--no-inferred]` (default `--incremental`; modes mutually exclusive) | Build or incrementally refresh `graph.sqlite`; `--inferred` also enables Strategy 6 |
| `rebuild` | `graph rebuild [--inferred\|--no-inferred]` | Drop/recreate schema and rebuild from scratch (the only operation that drops the schema; differs from `index --full`, which recomputes all rows without dropping) |
| `symbol` | `graph symbol <NAME\|NODE_ID> [--all-matches]` | Exact definition(s), signature, export status, caller/callee counts |
| `callers` | `graph callers <NAME\|NODE_ID> [--depth N] [--max-nodes N] [--include-tests] [--all-matches]` | Incoming `CALLS` / `REFERENCES` edges |
| `callees` | `graph callees <NAME\|NODE_ID> [--depth N] [--max-nodes N] [--all-matches]` | Outgoing `CALLS` edges |
| `impact` | `graph impact <SYMBOL\|FILE\|NODE_ID> [--depth N] [--include-tests] [--all-matches]` | Blast radius: direct & transitive dependents grouped by distance & role |
| `imports` | `graph imports <FILE> [--depth N]` | Module dependencies imported by `FILE` |
| `importers` | `graph importers <FILE> [--depth N]` | Modules importing `FILE` |
| `hierarchy` | `graph hierarchy <TYPE\|NODE_ID> [--direction up\|down\|both] [--all-matches]` | `INHERITS` / `IMPLEMENTS` / override tree |
| `path` | `graph path <FROM\|NODE_ID> <TO\|NODE_ID> [--depth N]` | Shortest call/import path connecting two symbols or files (`--depth` default `5`) |

### Universal CodeGraph Flags

| Flag | Default | Meaning |
|---|---|---|
| `--graph-sync MODE` | `auto` | `auto` (sync all stale files for the queried worktree in one transaction before querying), `strict` (error `INDEX_UNAVAILABLE` if stale), `off` (query as-is, reporting `stale: N`) |
| `--min-confidence LVL` | `ast` | Minimum provenance: `ast` (`>= 0.90`), `type_hint` (`>= 0.80`), `heuristic` (`>= 0.65`), `inferred` (`>= 0.50`) |
| `--depth N` | `1` (`impact`: `2`; `path`: `5`) | Hard traversal depth cap (`max 5` on recursive queries; larger values are `INVALID_ARGS`) |
| `--direction up\|down\|both` | `up` | `hierarchy` direction (`up` = ancestors, `down` = descendants, `both`) |
| `--max-nodes N` | `50` | Hard visited-node cap preventing hub blowups |
| `--budget TOKENS` | `2000` | Output-token cap |
| `--include-tests` | `false` | Include test files (`is_test = 1`) for incoming-edge queries (`callers`, `impact`); all other subcommands always include tests (targets/edges from test files are returned) |
| `--all-matches` | `false` | On ambiguous exact-symbol operands, return every candidate instead of `SYMBOL_AMBIGUOUS` (candidates sorted by `(path, start_line, start_col, qname)`; `--all-matches` addresses ambiguity only — for `symbol` exit `0` when ≥1 candidate, for traversal commands the subcommand’s unit rule (II.4 rule 2) still governs zero verified edges) |
| `--rank ppr` | off | Opt-in Seeded PPR ranking (II.10); accepted by `callers`, `callees`, `impact`, `path` |
| `--seed SEEDS` | — | Repeatable or comma-separated exact symbol/`node_id`/file list for `--rank ppr`; required with `--rank ppr`, invalid otherwise |
| `--timeout-ms N` | `15000` | Wall-clock traversal timeout for graph subcommands (resource stop per §6.3) |
| `--no-graph` | `false` | Force Tier-0 non-graph fallback |

**Per-op row construction:** `symbol`/`status`/`index`/`rebuild` use admin/symbol rows (§6.1, no edge fields). Traversal rows: `target` = queried operand node_id, `node` = result node_id, `path` = node's file path, `line`/`col` = call site for edge rows (path endpoint rows: definition site; `imports`/`importers` file rows: import statement site or `0` sentinel→dash in TSV), `depth` = BFS distance, `edge_type`/`provenance`/`confidence` = the traversed edge (`path` interior rows: edge used to reach the node; final row: destination with edge fields dash/null). TSV renders sentinel `0` line/col and absent edge fields as `-`.

### Safe Traversal Algorithms

- **`graph path` (Shortest Path):** Implement **host-side balanced bidirectional BFS** over `edges` (forward) and `idx_edges_in` (reverse) using two parent maps. Cuts search frontier from $O(b^d)$ to $O(b^{d/2})$, guarantees strict cycle safety, avoids SQLite recursive CTE string-path overhead, and supports instant cancellation.
- **`callers` / `callees` / `impact` (Bounded Reachability):** Remember that SQLite `UNION` does **not** terminate cycles if `depth` is projected in the recursive CTE. Always enforce `depth <= 5`, a delimited cycle guard (`instr(path, ',' || id || ',') = 0`), a hard visited-row ceiling applied in deterministic `(depth, node_id)` selection order (identical on every run — shown/total/cliffs never depend on planner/worker timing), and unary `+edge_type` if the planner ever prefers low-selectivity `edge_type` ahead of `src_id`/`dst_id`.
- **Per-subcommand total units:** `symbol` — definitions; `callers`/`callees` — edges (multiple call sites = multiple rows); `impact` — distinct dependent nodes; `imports`/`importers` — distinct files; `hierarchy` — type nodes; `path` — path nodes (single shortest path; exact `total` = path length only when `completed:true` — cliff-only no-path searches emit meta `total:null` + cliffs + `did_you_mean` exit `1`; cap-stopped zero-row searches use the §6.3 error-only `RESOURCE_LIMIT` form exit `2`; cap-stopped searches with rows emit meta `completed:false`, `total:null`, exit `0`); `status|index|rebuild` — admin rows (§6.1). `shown`/`omitted` count rows of that unit.
- **Example `jsonl` row (`graph`):**
  `{"v":1,"type":"graph","op":"callers","target":"src/auth/session.ts#validateSession@64:1","node":"src/auth/middleware.ts#authMiddleware@12:1","path":"src/auth/middleware.ts","line":18,"col":3,"depth":1,"edge_type":"CALLS","provenance":"ast","confidence":0.95,"score":null,"seed_provenance":null,"untrusted_repo_content":true,"metadata":null}`

---

## II.6 Optional Cross-Command Integration Flags *(Active Only When Part II Enabled)*

When Part II is enabled, existing commands gain clean optional flags without breaking core Part I defaults. Each flag group is gated by its §10 E6 sub-experiment; II.6 flags obey the II.4 anti-hallucination contract and II.9 cliffs where they traverse. Without Part II, these flags are `INVALID_ARGS` (except `--no-graph`):

- **`grep`:** `--symbol-only` (keep AST symbol hits only, eliminating comments/strings) · `--exact-symbol NAME` (strict symbol-table match) · `--callers NAME` / `--callees NAME` (inline edge annotations, depth `1`).
- **`glob`:** `--has-symbol NAME` (files defining exact symbol without opening contents) · `--imports FILE` / `--imported-by FILE` · `--orphans` (files with zero incoming `IMPORTS` edges).
- **`read`:** `path#symbol` / `--symbol NAME` (exact symbol body retrieval; `NAME` may be a `qname` or exact `node_id`) · `--signature-only` (decorators, generics, receiver, return type, Rust `where` clause, doc comment; output: `content` = signature lines only, `requested`/`returned` = the symbol's unit range, `complete_unit:false` (a signature alone is never the full unit), `expanded:false`, `boundary_method:"none"`, `boundary_confidence:null`, `unit_range:"<unit_start_line>-<end_line>"`, `reason:"signature_only"`, `requested`/`returned` = the same unit range from the definition node's unit span (distinct from the `@name` capture position); combining with an exact `path:range` selector is `INVALID_ARGS`) · `--with-callers` / `--with-callees`.
- **`find`:** `--has-symbol NAME` · `--impact-of TARGET` · `--reachable-from TARGET`.

---

## II.7 Realistic Accuracy Bounds, Blind Spots & `.scm` Maintenance

### Accuracy Measurement (No Compiler/LSP)

No numeric accuracy range is normative in this specification. Accuracy is measured only by the pinned E6 fixtures (Tier-1 languages only: TypeScript/JavaScript/TSX, Python, Go, Rust), with ground truth versioned in the benchmark manifest; results are reported per language as precision/recall with confidence intervals. Misses show up honestly as unresolved edges (`references.status='unresolved'`) rather than wrong edges. Any previously circulated estimate is a non-normative hypothesis until E6 measures it.

### Known Language Blind Spots (Disclose Honestly in Output)

- **TypeScript / JavaScript:** `tsconfig.json` `paths` aliases, barrel `index.ts` re-exports (`export * from`), JSX component invocations, dynamic object registries, fluent `this` builders, DI tokens.
- **Python:** `__init__.py` re-exports, `self.`/`cls.` resolution without class-scope binding, duck typing, decorators, dynamic dispatch (`getattr(obj, "method")()`).
- **Go:** Implicit interface satisfaction (structural typing), embedded structs (promoted methods), package names differing from directory names, generated files (`*.pb.go`).
- **Rust:** Trait method calls from imported impls, generic `impl` blocks, proc-macros / `macro_rules!` expansion.

*(Dynamic-dispatch warning: whenever querying an interface, trait, or virtual method, emit an explicit warning noting static graphs may miss runtime implementers.)*

**Extraction misses:** Constructs above that yield no `references` row (JSX invocations, barrel re-exports, DI tokens, promoted/embedded methods, macro expansions) are recorded at index time as `unsupported_construct` cliff anchors on the enclosing parsed node; a traversal touching such an anchor in the queried files can never emit `completed:true`/`total:0` (II.9).

### `.scm` Tag Query Maintenance & Graceful Degradation

- **Vendoring & pinning:** The build lock (II.1 rationale) pins runtime version/ABI, grammar commits, generated parser/scanner hashes, and Aider/upstream `tags.scm` hashes with license notices. An `.scm` hash proves only that the query file is unchanged; compatibility is proven by the CI gate against the pinned grammar. Do **not** track unpinned `nvim-treesitter`.
- **CI gate:** Run grammar load, `Query::new()` compile checks, and golden fixture tests (defs, refs, imports, impls, line spans) for all 4 Tier-1 languages on every grammar/query bump for exactly the pinned lock set.
- **Graceful degradation:** Unsupported languages remain searchable via `grep`/`glob`/`read` with `warnings: ["unsupported_lang:<lang>"]`; parse `ERROR` subtrees skip uncertain nodes without aborting the file; `--no-graph` drops cleanly to Tier 0. Cliff exemplars never include content from unparsed files (II.9).

---

## II.8 Optional MCP Wrapper (`agent-search mcp`, Non-Core)

> **Status:** Strictly **optional convenience wrapper** for users whose AI harnesses cannot run shell CLIs or Code Mode scripts. **Not required for v1.0 core.**
>
> **Trade-off note (hypothesis, not a measured result):** Adding standalone MCP tools *on top of* shell access can raise total task cost if models run both instead of replacing `rg`; the E6 MCP 2×2 factorial (shell present/absent × CLI/MCP, §10.1) decides this. Whenever your harness supports shell or Code Mode, **prefer the native CLI directly.**

If enabled via `agent-search mcp`, the wrapper enforces these strict contracts:

1. **Pure `stdio` transport:** `stdout` carries **exclusively** JSON-RPC 2.0 frames. Every log, warning, and diagnostic routes to `stderr`. CI tests launching the server with an empty environment (`env -i`).
2. **Minimal tool surface (≤ 5 tools):** Expose thin wrappers mapping 1:1 to `grep`, `glob`, `read`, `find`, and (when Part II is active) `graph`. Keep descriptions concise with 1–2 concrete examples on ambiguous parameters only—never bloat the session catalog.
3. **Structured outputs:** Each tool's `outputSchema` is `{v:1, command, exit_code, results:[...], meta:{...}, cliffs:null|{...}}` where `results` are the CLI's JSONL data rows verbatim and `meta` is the CLI `meta` record verbatim (including `warnings` and `skipped_counts`). On error, return an MCP tool error whose text is the CLI's structured error JSON (§6.3) and whose `structuredContent` is `{code, message, hint}`; `exit_code` is preserved from the CLI and is never 0 on error. Return a serialized JSON text block fallback alongside `structuredContent` for older MCP clients.
4. **Conservative annotations:** Set `readOnlyHint: true`, `openWorldHint: false`, `idempotentHint: true` (when meaningful), explicitly documenting that MCP annotations are **hints, not security guarantees**.
5. **Security parity:** Inherits every Part I containment, secret-hygiene, resource-limit, and `"untrusted_repo_content": true` rule directly from the CLI core—zero duplicated logic.

---

## II.9 Blind-Spot Manifests & Resolution-Cliff Sentinels

**Dimension:** Context Management. **Primary metric:** false-dead-code conclusions (zero-result traversals misread as proven `total:0`) per benchmark task; decided by E6-graph/E8-graph. This section is mandatory whenever Part II traversal commands run; it does not by itself promote any capability into core.

Traversal commands (`graph callers`, `graph callees`, `graph impact`, `graph hierarchy`, `graph path`, `graph imports`, `graph importers`, `grep --callers`/`--callees`, `find --impact-of`/`--reachable-from`, `read --with-callers`/`--with-callees`, `glob --imports`/`--imported-by`/`--orphans`) track two parallel sets during single-pass BFS. **Classification:** primary traversals = all `graph` subcommands and `find --impact-of`/`--reachable-from`; ancillary traversals = `grep --callers`/`--callees`, `read --with-callers`/`--with-callees` only (never alter the primary operation's `completed`/`total`/`shown`/exit code — their cliffs are advisory only). `glob --imports`/`--imported-by`/`--orphans` are **primary** traversals (their output is wholly graph-derived: their cliffs force `completed:false`/`total:null` like any primary traversal). **Frontier scope:** cliff sites count only when encountered while expanding a node at depth < requested depth; sites first seen at exactly the requested depth do not affect completion or cliffs. Exemplar format is `rel_path:line:col` (`line:col` omitted when unknown), plus `|src_node_id>dst_node_id` for edge-anchored reasons; site identity is `(rel_path, line, col, src_node_id, dst_node_id)` (reason excluded — one site gets exactly one primary reason by the precedence above after grouping).
1. **Verified edges** meeting the **active** `--min-confidence` gate (default `ast`, `>= 0.90`).
2. **Resolution cliffs** along the queried traversal frontier where traversal stopped at a known blind spot instead of proving zero callers.

### v1 Reason Codes (Zero-Heuristic Facts Only)

- **`low_confidence`:** Candidate edge exists in the index with confidence **below the active `--min-confidence` gate** (scope: `frontier`).
- **`unresolved`:** A persisted `references` row on the frontier is `status='unresolved'` (zero or multiple candidates; scope: `frontier`). Reverse traversal matches unresolved rows by `dst_node_id`/`candidate_node_ids` when present, else by `(callee_text, receiver_text, scope_qname)` against the visited target's `name`/`qname`.
- **`pending`:** A persisted `references` row on the frontier is `status='pending'` (not yet resolved; scope: `frontier`) — forces `completed:false`.
- **`unsupported_construct`:** An extraction-miss anchor (II.7) on the frontier (scope: `frontier`).
- **`stale_index`:** Reported as the separate repo object `stale_files` (never summed into frontier counts); `--graph-sync off` with `stale>0` forces `completed:false`.
- **`unparsed_lang`:** **Repo-level** count of non-Tier-1/unparsed files from the `files` table, grouped by `lang_slug` (scope: `repo`; explicitly global, never frontier-scoped; unit: files). Never fabricated per-site edges or full-repo text scans during BFS.
- **`dyn_dispatch`:** Syntactically explicit dynamic dispatch boundary anchored to an indexed symbol (e.g., interface/trait call, `getattr`/computed member call) (scope: `frontier`).
- *(Framework-specific `di_container` and macro heuristics are deferred post-MVP to avoid brittle maintenance across frameworks.)*

### Output & Guardrail Contract

- **Mandatory whenever traversal is non-exhaustive:** Whenever a **primary** traversal stops at a cliff or resource cap—regardless of verified count—emit the `cliffs` object (§6.1) with `completed:false` and `total:null`, exactly one primary reason per frontier site by precedence `unsupported_construct > dyn_dispatch > unresolved > pending > low_confidence`. **Precedence at zero rows:** a cap-caused zero-row stop uses the §6.3 error-only form (no meta/cliffs); a cliff-only zero-row stop emits meta+cliffs exit `1`. **Repo-only `unparsed_files_by_lang`:** non-empty when `frontier_total=0` and no resource cap is **informational**: `cliffs` is emitted with `frontier_total:0` and the repo list, but `completed` stays `true` and an exact `total:0` is permitted when the frontier itself is clean (it never blocks a clean traversal of another language). Ancillary traversals (§II.9 intro) emit advisory cliffs only and never force primary `completed:false`/`total:null`/exit changes. Exit: cliff-only zero-verified stops exit `1`; timeout/budget/`--max-nodes` zero-verified stops exit `2` (`RESOURCE_LIMIT`); reaching requested `--depth` is neither a cliff nor `capped`. Only a fully examined traversal with no cliff/cap/pending/stale may emit exact `total:0` with `cliffs:null` (II.4 rule 2). Text-mode trailer example: `# cliffs: verified_edges=0 frontier_total=2 (dyn_dispatch:2 (+0 omitted)) unparsed_files_by_lang=[ruby:1] stale_files=0 capped=false`.
- **Bounded schema & traversal scope:** Materialize structural cliff records only where anchored to indexed symbols/edges/`references`, plus the explicitly global `unparsed_lang` repo counts from the `files` table. Forbid per-identifier raw-text scanning of unparsed files during BFS.
- **Deterministic, parser-safe framing:** Sort reason codes lexicographically; break capped exemplar ties by `(rel_path, line, col)` where a persisted `call_col`/`references.call_col` exists, else by `(rel_path, line, edge_type, src_node_id, dst_node_id)` from stable edge identity. Emit `cliffs` in the JSONL `meta` record; in TSV emit `# cliffs: <compact JSON>` on `stderr` immediately after `# meta:` (§6.2); in text mode emit the `# cliffs:` trailer above on stdout.
- **Hard exemplar caps with explicit omission:** Cap exemplars at **3 per reason code**; `omitted = count - len(exemplars)` is always reported (text: `(+N omitted)`)—never silently drop cliff counts.

---

## II.10 Query-Conditioned PageRank / Seeded PPR

**Dimension:** Context Optimization. **Primary metric:** top-k hub relevance within the caller’s live seed set (E6 PPR sub-experiment, §10 acceptance rule). Seeded PPR is an opt-in Part II module only; unconditional/global PageRank remains a Part III candidate. `--rank ppr` is accepted by `graph callers`, `graph callees`, `graph impact`, and `graph path` (§II.5). For `graph path`, the traversal origin is `<FROM>`, the universe is nodes reachable from `<FROM>` within bounds, and PPR only annotates path nodes with `score`/`seed_provenance` — it never reorders or replaces the single shortest path.

Opt-in task-relative ranking (`--rank ppr --seed <symbols|files>`) replaces global static PageRank hubs (`logger`, `utils`, `config`) with hubs bridging the caller's live seed set (matched `grep` hits, failing stack-trace symbols, or `git diff` lines). `--seed` is repeatable and/or comma-separated; each value is an exact short name, `qname`, `node_id`, or file path operand resolved through II.4 (missing/ambiguous seeds are reported, never guessed).

### Algorithm & Storage Model

- Node universe = `nodes` reachable within the requested bounds, selected in `(BFS depth from traversal origin, node_id ASC)` order truncated to `--max-nodes` (`capped:true` when truncated). Per-subcommand edge types and orientation for `P`: `callers`/`impact` use **reversed** CALLS(+REFERENCES/IMPORTS) adjacency (edge stored target→caller becomes caller→target in `P`); `callees`/`imports`/`path` use stored forward direction; dangling nodes are those with zero outgoing edges in that oriented graph. Load adjacency from `edges`, filter per-edge by the active `--min-confidence`, **then** aggregate (identical on DB-load and CSR-load paths). CSR entries MUST retain `(src_id, dst_id, edge_type, call_line, call_col, confidence, provenance, test_flag)` per distinct edge, where `test_flag = files.is_test` of the **source** file (sole use: `--include-tests=false` excludes edges with `test_flag=1` from incoming traversals); the sidecar header carries `format_version=1` plus a serialized node table `(id, node_id)` sorted by `node_id` (the sole id→node_id source at load; validated against the `(db_build_id, generation)` tag — mismatch regenerates). Sidecar is a full-graph superset for the worktree (bounds applied at load, not in the key). `test_flag` edges are excluded **before** BFS universe selection/truncation when `--include-tests=false` (callers/impact only), identically on DB and CSR load paths. Seeds deduplicate by resolved `node_id`; `--all-matches` expands ambiguous seeds to all candidates. Teleport is over `S ∩ universe` renormalized to sum 1; resolved seeds outside the universe emit `seed_skipped:<node_id>`; empty intersection (all resolved seeds outside the universe): if exclusion was caused by `--max-nodes` truncation/`capped:true`, it is a resource stop → exit `2` `RESOURCE_LIMIT` (§6.3 form); otherwise (uncapped bounds; exclusion due only to requested `--depth` bounds) the traversal is **exhaustive within the requested bounds**: exit `1`, `completed:true`, `total:0`, `shown:0`, `cliffs:null` (no fabricated sentinel), and `seed_skipped:<node_id>` per excluded seed. Teleport renormalizes only when `S'` is non-empty (never div-by-zero). Parallel edges aggregate by summing weight `1` per distinct `(edge_type, call_line, call_col)` into `A[src][dst]`.
- Damping `d` = locked post-calibration value (initial provisional default `0.85`, tuning range §10). Let `P` be the row vector in canonical `node_id ASC` order, `P0 = teleport` over `S' = S ∩ universe` only (uniform over deduplicated resolved seeds **inside** the universe: `teleport[i] = 1/|S'|` if `i ∈ S'`, else `0`; seeds outside the universe contribute no mass). `A[src][dst] = aggregated_weight(src→dst) / out_degree(src)` where `out_degree(src) = Σ_dst aggregated_weight(src→dst)` (weight-sum, never neighbour/edge counts; `0` iff the sum is `0`, and dangling uses that same predicate). Dangling mass `dangling = Σ P[j]` over out-degree-0 nodes. `P' = d·(P·A + dangling·teleport) + (1-d)·teleport`. Run exactly the locked iteration count from `P0` (initial provisional default **12**; fixed once locked, no range at runtime, no early stop), single-threaded sequential `f64` accumulation iterating neighbours sorted by destination `node_id`, no parallel reductions or fast-math. Quantized scores are integer micro-scores `round_half_even(score × 10^6)`; ordering is (`micro_score DESC, node_id ASC`) and emitted `score` is `micro_score / 10^6` rounded to 6 decimals.

### Mandatory Guardrails

- **Strict determinism:** Canonical node ordering, fixed iteration count (12), specified damping/teleport/dangling rules above, and deterministic tie-breaking (`quantized_score DESC, node_id ASC`) make output byte-identical for identical inputs.
- **Sidecar integrity:** A CSR sidecar is built from one read snapshot under the writer lock, published by atomic temp-file rename, and tagged with the same canonical tuple `(format_version, build_lock_hash, db_build_id, worktree_id, schema_version, generation)` used at creation, header, and load. On any mismatch the sidecar MUST be regenerated deterministically from the database and `sidecar_mismatch` emitted in `meta.warnings` after successful regeneration; if regeneration fails, exit `2` with `INDEX_UNAVAILABLE`. Stale ranks are never served.
- **Provenance & seed-failure precedence:** Each ranked node carries `seed_provenance: {seeds:[...], path:[node_ids...]}` (lexicographically smallest shortest seed-to-node path by BFS parent tie-break on `node_id`, capped at `--depth`) and a top-level `score` field — never the scalar edge `provenance`. Never fall back to global PageRank. Precedence: syntactic malformation → `INVALID_ARGS`/2; any ambiguous seed → `SYMBOL_AMBIGUOUS`/2 **unless `--all-matches`** (which expands it to all candidates for teleport); not-found seeds → `seed_unresolved:<raw input>` stdout warnings and continue if ≥1 seed resolves; zero resolved seeds → PPR-ranked mode performs **no traversal**: exit `1`, `completed:false`, `total:null`, `shown:0`, `cliffs:null`, warnings `seed_unresolved:<raw input>` (explicit named §2.2 exception; `total:0` is NOT emitted because no traversal ran — this is never evidence of zero callers/paths); sidecar failure → `INDEX_UNAVAILABLE`/2; writer-lock timeout → `RESOURCE_LIMIT`/2. Iterations run, final L1 residual, active `--min-confidence`, and sidecar status appear on `stderr` via `--stats` when enabled.

---

# Part III — Experimental Backlog (Unapproved Research Candidates)

**Do NOT implement these as locked v1.0 baseline requirements.** Each item enters a future release *only* if an isolated benchmark proves it lowers total task cost:

| Candidate | Optimization Dimension | Status / Question to Test |
|---|---|---|
| **Unconditional `--map` / `--hubs` Repo Maps & Global PageRank** | Context Optimization | Hypothesis: unconditional static maps/global hubs may increase total task cost; test under §10 before any claim. Seeded PPR is specified opt-in in **Part II.10**; this row covers only unconditional/global variants. |
| **Louvain / Leiden Community Detection** | Context Optimization | Research backlog (E9, to be defined with metric/arm before any claim; neither algorithm is pre-selected). Defer until directory/package structure proves insufficient. |
| **BM25F Per-Field Length Normalization & RRF (`k=60`)** | Context Optimization | Candidate scoring upgrade for `find` only. Compare against simpler baseline in E5. |
| **FTS5 Engine/Indexing for `find`** | Context Optimization | Candidate is the FTS5 engine/index only (E5 variant); the §8.4 tokenization rules are baseline, not part of this candidate. *Not* part of `grep`. |
| **Regex Intent Router** | Context Optimization | Unproven optimization for routing among existing commands (`grep`/`find`/`graph` subcommands only in v1.0; `trace`/`map` are not v1.0 commands). Validate against zero-shot tool choice (E7). |
| **`cAST` Recursive Split-Then-Merge** | Context Optimization | Candidate boundary-recovery refinement beyond enclosing declaration boundaries (E4). |
| **TOON-Header Tabular Serialization** | Output Compression | Separate `--format` experiment (new ID required; A/B/C are `--render` styles and cannot test TOON): round-trip fidelity, Code Mode parse-error rate, and total task cost must pass before any `--format` change. |
| **Hashline Anchors (`--lines=hash`)** | Output Compression | Harness-dependent experiment; adds input tokens per line every turn. Only useful if target harness validates `xxh32` anchors on edit. |
| **Semantic-Contract Fingerprints (`[mut,io,err\|hash]`)** | Output Compression | **Rejected:** Shallow intraprocedural `.scm` tags create false reassurance over wrapped side effects and bloat `--loc`/`--signature-only`. Revisit *only* as a plain language-agnostic normalized body-AST hash inside explicit `--delta-from`. |
| **Shared Cloud Graph & Team Analytics** | Business / Scale | Future commercial extension; not part of the local CLI spec. |

---

# Part IV — Exploratory Monetization & Launch Strategy

> **Status:** Exploratory business notes—not a binding engineering contract.
> **Revised 2026-12-27:** Zero-budget bootstrap sequence, buyer research findings, and first paid offer added. This section assumes the project has no cash budget and the founder's only investable resource is time.

## IV.1 Reconciled Licensing Direction

- **Local CLI license:** **Selected: MIT** (`Copyright (c) 2026 Effizienzal`, `https://github.com/Effizienzal/agent-search`; see `LICENSE`). **Do NOT use AGPLv3 for the local CLI**—corporate AGPL stop-lists block frictionless developer installs at work, and subprocess CLI invocations rarely trigger copyleft obligations anyway. (v1.0.2 offered "MIT or Apache-2.0"; v1.0.3 records MIT as the locked choice.)
- **What stays free forever:** The complete single-developer local CLI (`grep`, `glob`, `read`, `find`, `cache`) with zero artificial crippleware.
- **No license gating for monetization:** Do not add AI-lab bans, source-available claws, or feature lockouts. Recent community signals show that restrictive licenses and subscription paywalls generate backlash and can cost official open-source status.

## IV.2 Three Monetization Options (Reconciled Reality)

| Plan | What You Sell | Realistic Buyer | Directional Signals (unverified) | Zero-Budget Fit |
|---|---|---|---|---|
| **1. Open-Core Team Cloud** | Always-warm shared monorepo index, PR pre-indexing, team token-cost analytics, SSO/RBAC/audit logs | Engineering teams (10–500 devs) | Highest ARR ceiling if local CLI earns repeat corporate use; requires server infra & source-code trust (offer BYOC/self-hosted). | **Build last.** Only after prepaid design partners or LOIs make it customer-funded. |
| **2. Productized Audits, Connectors & Support SLAs** | Repo-tuning audits (`total task cost` reduction), private enterprise connectors, signed LTS releases, private support | AI-heavy mid/enterprise orgs | Fastest path to first cash flow with zero server overhead; scales with hours unless productized. | **Start here.** Deliverable from a laptop with no server; charge upfront. |
| **3. Enterprise Embedding / OEM + Commercial Packs** | Annual licenses for closed-source AI IDEs/harnesses bundling advanced structural packs | AI dev-tool vendors | Viable *only* after significant GitHub traction. Paid solo skill packs have near-zero moat because users regenerate them in minutes. | **Defer.** Needs traction and inbound vendor demand first. |

**Research signals (last 30 days, Nov 27 – Dec 27, 2026; partial-source coverage):**
- **Stars are not revenue.** A Reddit thread on a 14.3K-star project reporting 8 sponsors drew comments that sponsorships pay little and that consulting on top of the project is the realistic path ([r/micro_saas](https://www.reddit.com/r/micro_saas/comments/1ye4c7x/)).
- **Visible scale is open core plus paid operations.** NetBox Labs raised an $85M Series C around its NetBox Cloud and Enterprise editions ([SiliconANGLE](https://siliconangle.com/2026/12/14/network-visibility-startup-netbox-labs-nabs-85m-investment-backed-by-tech-giants/)); Odoo reached a €10B valuation on freemium open source plus subscriptions ([Tech.eu](https://tech.eu/2026/12/09/belgian-software-scaleup-odoo-valued-at-eur10b-in-secondary-sale/)). Practitioner commentary placed pricing power in managed hosting, SSO, audit logs, and SLAs rather than paywalling developer ergonomics early. *(All Part IV figures are anecdotal-unverified signals (no in-spec definition/date/methodology recorded); no Part IV threshold gates any engineering decision without §10 evidence.)*
- **License and paywall backlash is real.** Restrictive "no AI lab" terms and subscription fatigue drew criticism; avoid both.
- **Coverage caveat:** web search, Instagram, TikTok, and Podcasts lanes did not return usable data for this research run. Treat these as directional signals, not proof of demand.

*(Reality check on donations (unverified directional figures — no source link, population, or methodology is recorded in this document; all Part IV thresholds are unvalidated hypotheses with the denominators stated inline): do not treat sponsorships as a primary income plan.)*

## IV.3 Zero-Budget Bootstrap Rules

- **Spend $0 until a customer pays:** GitHub Releases for binaries, README or GitHub Pages for the site, existing free demo tooling (VHS, asciinema), GitHub Issues/Discussions or plain email for contact. No ads, paid design, servers, custom domain, or incorporation before a customer requires it or payments justify it. Keep proper records and meet local tax/registration obligations.
- **Every offer is prepaid:** Collect 100% upfront for small fixed-scope jobs; require at least a 50% deposit for larger ones. Never perform custom work before cash arrives.
- **Sell time, not infrastructure:** Productize a narrow audit/setup/support engagement that can be delivered from a laptop. If a buyer wants hosted features, offer a paid setup or self-hosted deployment first.
- **Let a customer fund the product:** Do not build the team cloud, run servers, or add paid-tier features until a design partner prepays for them or 3–5 teams sign LOIs. Prefer a self-hosted/BYOC path until recurring revenue exists.
- **Time is the only budget:** Cap sales and outreach hours weekly; do not quit other income for this.
- **No paid acquisition:** Launch and sell through free channels—Show HN, relevant subreddits, X, communities already using coding agents, stargazers, issue commenters, and referrals.

## IV.4 First Paid Offer: Agent-Search Readiness Audit

Sell one fixed-scope service before building anything else:

- **What the buyer gets:** Lightweight audit protocol (explicitly exempt from §10 promotion sample-size/acceptance rules): Arms 1, 2, 2b (plus 3a/3b when licensed) on the customer repo, 3 runs per arm, median cost/pass reported with the §10 manifest fields recorded where applicable — customer audits are sales activities, **not** §10 promotion evidence; `total task cost` before/after; config, ignore-rule, and retrieval-workflow changes; written report; short walkthrough call.
- **Out of scope:** Custom feature development, unlimited follow-up, hosted infrastructure, security audits.
- **Pricing and payment:** Fixed fee sized as roughly 1–2 days of skilled work; collect upfront. First three customers may receive a founding-customer rate in exchange for a public case study and reference.
- **Delivery:** No server required; run on your laptop or the customer's machine. Agree on input access, turnaround, and success measure before starting.
- **Goal:** Three paid audits or LOIs, each producing a reusable case study and benchmark. This is both revenue and the sales proof for Plan 1.

## IV.5 60–90 Day Post-Launch Decision Gate

Measure **weekly organic usage and buyer signals**—ignore launch-day stars alone:

- **Double down commercially:** Repeat corporate-org installs/PRs, daily CI/multi-dev use, **≥ 3–5 paid audits/retainers/LOIs** (count gate — required) on the service offer; percentage conversion (denominator: unique qualified prospects contacted, minimum sample 100) is diagnostic only and can never substitute for the count gate. Building the paid team-cloud alpha additionally requires prepaid design partners **and** the relevant Part III/§10 acceptance evidence for any cloud-graph capability (this gate is advisory commercially; §10 evidence governs the build decision). *(Part IV gates are advisory business heuristics; they never by themselves freeze engineering scope or authorize building/deciding a capability — §10 evidence governs every engineering decision.)*
- **Pivot the wedge:** High solo stars with steep Week-3 retention drop, 0 paid SaaS, *but* inbound requests for company setup/audits → productize audits, CI/compliance setup, or fixed-fee support.
- **High-leverage OSS portfolio mode:** Low repeat retention, 0 paying leads, <$200/mo sponsors at Day 90 → pause commercial work and keep clean MIT/Apache benchmarks (engineering scope remains §10-governed; this bullet freezes nothing).

## IV.6 Launch Checklist

- [ ] 15-second `README.md`: plain-English tagline (no AI hype), 1-command install, explicit default-skip/non-goal box, 4-question License & Telemetry FAQ.
- [ ] `<20s` CI-generated **VHS `.tape` GIF** + linked **asciinema `.cast`** proof.
- [ ] Reproducible `benchmarks/` folder showing **Arms 1, 2, 2b, 3a–3c** (§10.1), raw traces, and **known failure modes**.
- [ ] One-page "Agent-Search for teams" offer on free hosting: readiness-audit scope, price or "request quote", contact form, and a note that the local CLI stays free under MIT (`Copyright (c) 2026 Effizienzal`, `https://github.com/Effizienzal/agent-search`).
- [ ] Opt-in, privacy-safe signal capture only—weekly active repos/orgs, repeat use, CI/multi-dev usage, inbound requests. Never upload source; if a signal cannot be collected without trust risk, use interviews or GitHub traffic instead.
- [ ] Invoice and payment method ready before the first sales call; payment terms stated in the offer.
- [ ] Direct-outreach list of 20 warm prospects (people already using coding agents or who starred/commented on the repo).
- [ ] **Show HN:** Concrete utility title (≤ 50–65 chars, avoid leading with "AI"), hand-written maker comment, live Q&A for 4–6 hours.

## IV.7 First Seven Days (Zero Budget)

1. **Days 1–2:** Finish the README, demo GIF, benchmark folder, and License/Telemetry FAQ.
2. **Day 3:** Publish the team offer page and contact form.
3. **Day 4:** Post the Show HN.
4. **Days 5–7:** Contact the 20 warm prospects directly, book calls, and ask for referrals from stargazers and issue commenters.

**Definition of done:** three paid audits or LOIs and a first invoice. Revenue from those audits is the funding for any later product work.
