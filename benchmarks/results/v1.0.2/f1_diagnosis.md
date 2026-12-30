# F1 — Trace Diagnosis & Usage-Log Audit (`agent-search` / `ags` v1.0.2)

Date: 2026-12-30  
Sources inspected:
- Personal usage log: `~/.local/share/agent-search/usage.jsonl` (73 prior events + 4 from this session: 62 `ags_call`, 11 `blocked_legacy`; exit codes `0`=44, `1`=1, `2`=9, `127`=8 earlier)
- v0.1 pilot summaries: `benchmarks/live_results.json`, `benchmarks/hard_results.json`, `benchmarks/tier2_results.json`, `benchmarks/e1_render_results.json`
- Source code inspection: `src/cli.blood`, `src/io.blood`, `src/cmd/glob_cmd.blood`, `src/cmd/grep_cmd.blood`, `src/cmd/find_cmd.blood`, `tools/ags_logger_shim.c`, `docs/harnesses.md`

> **Gap note:** Full raw LLM turn-by-turn transcripts for v0.1 T3 (11 calls), T5 (4 calls), H1 (`textual` fail), H3 (4 calls), and H4 (18 calls) are not committed in this repository; diagnosis below combines the v0.1 summary JSONs with the live `usage.jsonl` error/latency logs and direct code inspection.

## 1. Functional & UX Bugs Found in `usage.jsonl` (Live Evidence)

| # | Evidence (`usage.jsonl`) | Root Cause in Source | Impact / Fix |
| --- | --- | --- | --- |
| 1 | Events #66–#68: `ags glob '*' --depth 1..3 benchmarks` returned all 52 repo files | `src/cmd/glob_cmd.blood:314-340` compiles every positional arg as a glob pattern (union with `'*'`); trailing directory paths are never treated as search subdirs | Agents trying `glob <pat> <dir>` get the entire repo and waste calls. Fix: treat existing directory positional args (without glob metachars) as path scope prefixes (or `--path`), with tests. |
| 2 | Events #54–#55: `ags grep -n '10.1' ...` and `ags grep -nE '...'` → exit `2` | `src/cli.blood:738` rejects `-n` and combined short flags (`-nE`) with generic `Unknown flag: -n (hint: run agent-search --help for usage)` | High retry cost for `rg`/`grep`-trained agents. Fix: emit targeted 1-line `hint:` explaining `ags` always prints line numbers and flags must be separate (`-E`, `-i`, `-F`, `-S`, `-w`). |
| 3 | Event #64: `ags find log trace eval benchmark --name` → exit `2` | `.agents/skills/ags/SKILL.md` lists `[--name --path --changed --modified-since --content]` without `<VALUE>` placeholders, so agents pass `--name` as a boolean | Fix `SKILL.md` to show `--name GLOB --path GLOB --content PAT --modified-since SPEC` and clarify `--scope` is boolean (event #31). |
| 4 | Event #31: `ags grep ... --scope 'a,b,c' --snippet` → exit `2` / empty | `--scope` is a boolean flag; positional args after pattern supply paths. Agent tried using `--scope` like a file filter | Clarify in `SKILL.md` and `grep --help`/hint: pass `PATH...` positionally (or `--path GLOB`). |
| 5 | Events #34, #39–#46: `rc=127` in `usage.jsonl` | `tools/ags_logger_shim.c` hardcodes `REAL_AGS_BIN`; shim binary pointed to a moved/missing path | Keep `REAL_AGS_BIN` synced via `ags-report`/rebuild note; shim also adds ~14.5 ms/call (`fork`+`pipe`+`poll`+JSONL append), so benchmark `./agent-search` directly, never the shim. |
| 6 | Events #28–#29: `ags read /abs/path` and `ags --root /other/dir` → `PATH_ESCAPE` | Intentional boundary check (`src/boundary.blood`) rejects paths outside cwd/repo root unless in `allowed_roots` | Expected security behavior; keep strict boundary intact. Mention in `SKILL.md` to use relative paths or configure `allowed_roots`. |
| 7 | Event #48: pre-tool hook blocked a `python3` script containing `os.listdir` | Hook regex false-positive on `listdir` / `ls` | Not in this repo's source (plugin hook); note for follow-up. |

## 2. Agent Call-Count Bottlenecks (v0.1 Pilot Data + Code)

- **Test-file pollution (`H1`, `T2/T3`, general ranking):**
  - `src/cmd/grep_cmd.blood:729` (`g_is_test_path`) and `src/cmd/find_cmd.blood:458` (`find_is_test_path`) **do not match `_tests.` or `.tests.`** (e.g., `*_tests.blood`).
  - `src/cmd/grep_cmd.blood:1332` (`g_cmp_row_path`) sorts purely lexicographically by `path` — production files are **not** ranked ahead of test files.
  - `src/cmd/find_cmd.blood:1393` (`find_cmp_row`) sorts by `(score DESC, path ASC, line ASC)` — test files tie with production files and can outrank them alphabetically.
- **Zero-shot skill gaps (`H3`, `H4`, `T3`, `T5`):**
  - `benchmarks/hard_results.json` notes zero-shot arms had no CLI cheat sheet. `.agents/skills/ags/SKILL.md` needs explicit 1-shot examples for:
    - batch `read` (`ags read a.ts:10-40 b.ts:5-25`)
    - `ags graph callers <sym>` (cuts caller-chain loops from 4+ calls to 1–2)
    - `--complete-unit` (requires `:LINE`)
    - exact `find` value flags (`--name GLOB`, `--path GLOB`, `--content PAT`, `--modified-since SPEC`)
    - `grep` `--scope` is boolean (use positional `PATH...` or `--path GLOB`)

## 3. Performance Root Causes (`find` = 177.85 ms / 16 MiB vs `grep` = 42.94 ms / 4.8 MiB)

Direct timed baseline (30 runs, warm, `./agent-search`, `2026-12-30`):
- `rg`: 52.83 ms med / 4.95 MiB / 1,646 B
- `ags grep`: 42.94 ms med / 4.81 MiB / 753 B (-54% bytes)
- `ags glob`: 13.18 ms med / 3.30 MiB / 951 B
- `ags read`: 26.30 ms med / 3.66 MiB / 2,175 B
- `ags find`: **177.85 ms med / 16.05 MiB** / 644 B
- `sed`: 9.76 ms med / 1.09 MiB / 1,722 B
- Logger shim overhead: +14.5 ms (`shim_grep` 59.37 ms vs `./agent-search` 44.87 ms)

**Root causes in `src/cmd/find_cmd.blood` & `src/io.blood`:**
1. **`src/cmd/find_cmd.blood:1132-1230` (`find_cand_from_entry`):** reads and decodes every file, stores full `content: str` in `Vec<FindCand>` for the entire repo simultaneously, tokenizes every line of every file, pushes **every non-deduplicated token occurrence** (`.clone()`) into `vocab_raw: Vec<str>`, then sorts `vocab_raw`.
2. **Redundant token storage:** populates both `c.tokens: Set<str>` and `c.token_lines: Map<str, u64>` with identical keys.
3. **Deep clones in expansion loop (`find_cmd.blood:1874-1891`):** calls `find_positive_count(cands.clone(), active_terms.clone())` up to 4 times — deep-cloning the entire repo's file contents + token maps each round.
4. **Redundant line splitting (`find_build_row`):** calls `split_raw_lines(c.content)` a second time even for location-only rows.
5. **Unconditional hashing + LF/CRLF byte scan (`src/io.blood:71-85`):** `spool_file` computes BLAKE3 and iterates every single byte of every file for LF/CRLF counts even when `--metadata` and `--expect-hash` are off.

## 4. Harness & Release-Doc Drift (`final_verification_and_performance_plan.md` §5)

1. `docs/harnesses.md` lists **Gemini CLI** and **Generic MCP-only** instead of **Pi** (`earendil-works/pi`) and **Hermes** (`NousResearch/hermes-agent`) from §5.1.
2. `install.sh` lacks Rosetta detection (`sysctl -n sysctl.proc_translated`), `--install-skill`, `--dry-run`, `--uninstall`, `--version <tag>`, and `--prefix`.
3. `INSTRUCTIONS.md` lacks explicit OS/harness auto-detection and real-directory skill-copy steps (no symlinks).
4. `benchmarks/run.sh` (4-line `GATE=` summary) and `benchmarks/results/v1.0.2/` do not exist yet; `hyperfine` is not installed locally (we can support `hyperfine` when present and fall back to Python `perf_counter_ns` with explicit note, or use `blood bench`).
