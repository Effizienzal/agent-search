# Feature Map & Final Pre-Publish Gate (`agent-search` / `ags` v1.0.3)

> **Purpose:** Self-contained, executable pre-publish feature map and gate checklist for `agent-search` (`ags`) `1.0.3` (wire schema `"1.0.3"`). Reflects the actual repository state as of `2026-12-30` (`package.blood` `version: "1.0.3"`, `src/cli.blood` `VERSION = "1.0.3"`, `toolchain: "0.0.25"`).
> **Execution order:** Build release binary → `tools/verify.sh` & `tools/compat_smoke.sh` → Feature Map (§1) live drives → Stages A–B (§2) `clean` → Tag/Release (`release.yml`) → Stage C (§2) pre-post launch check.
> **Baseline preconditions:** Release binary built with `blood build agent_search.main --release --opt 3 -o ./agent-search` (after `blood pkg fetch`), `blood.lock` pinned to 40-hex commit + probe hashes, clean isolated temp fixture repo for destructive/ignore tests, `./agent-search --version` printing `agent-search 1.0.3`.
> **Proof format:** Literal command, `stdout`, `stderr`, exit code (`0` = ok/results, `1` = exhaustive zero / missing exact symbol / zero-verified graph stop, `2` = error or resource-cap stop). Artifacts must survive cleanup.
> **Run-level outcome:** `clean` *(ship)* | `changed` *(update map or fix doc/lock drift, rerun)* | `blocked` *(product regression — stop launch)*.

> **Reference status (repo reality check, verified 2026-12-30 on `d37857c` + dirty v1.0.3 working tree):**
> - **Present:** `docs/Agent_Search_Spec_V1_0_3.md`, `docs/harnesses.md`, `DECISIONS.md`, `CHANGELOG.md`, `INSTRUCTIONS.md`, `skills/ags/SKILL.md`, `integrations/opencode/use-ags/index.ts`, `benchmarks/run.sh`, `benchmarks/results/v1.0.2/`, `benchmarks/results/v1.0.3/`.
> - **Absent:** `final_verification_and_performance_plan.md`, `readme_spec_drift_postmortem.md`, `benchmarks/demo.gif` (only `benchmarks/demo.tape` is tracked; `vhs` not installed on this host).
> - **Resolved in working tree (previously listed as gaps):**
>   1. `blood.lock` updated to `# Build lock for agent-search v1.0.3` and `schema = "1.0.3"` (verified by `tools/verify.sh`).
>   2. `benchmarks/run.sh` and `benchmarks/README.md` updated to `v1.0.3`; `benchmarks/results/v1.0.3/cli_results.json` and 8 `hyperfine_*.json` files generated with `GATE=PASS` (exit `0`).
>   3. `read --history[=N]` (F8) shells out to `git rev-parse --is-inside-work-tree` and `git log -L` (`src/cmd/read_cmd.blood:1326-1390`), **not** loose git object parsing — packed repos work (verified live after `git gc --aggressive` and by `tests/commands_tests.blood:638-739`).
> - **Actual remaining caveats / pre-tag blockers:**
>   1. Uncommitted working tree (32 modified files + untracked `benchmarks/results/v1.0.3/`, `skills/`, `feature_map_and_prepublish_gate.md`). Commit and tag before `release.yml`.
>   2. `read --history[=N]` only executes on the `path#SYM` / `--symbol` path (requires `ags graph index` first, else `INDEX_UNAVAILABLE` exit `2`), requires `git` on `PATH`, and is silently ignored on line ranges (`path:A-B`).
>   3. `benchmarks/demo.gif` is not yet rendered (`vhs` missing on this host).
>   4. `install.ps1` (Windows x86_64) and Linux install targets were not runtime-tested on this macOS arm64 host; 3 of 7 harnesses (`codex`, `hermes`, `cursor`) are not installed locally.

---

## 1. Feature Map (Drive Every Feature Live Before Launch)

### Core Search (`core-search`)

* **Sub-features:** `grep-exact`, `grep-regex`, `grep-multi-pattern` (**F2**), `glob-ignore-prune`, `glob-tree-tokens` (**F6**), `sort-size` (**F6**), `presets` (**F9**), `minified-skip-code-8` (**B1**)
* **Entry points:** `ags grep`, `ags glob`
* **Drive:**
  * Preconditions: Clean fixture repo containing `.gitignore`, `.agent-searchignore`, Tier-1 source files (`.ts`, `.js`, `.py`, `.go`, `.rust`), prose/data files (`.md`, `.json`, `.txt`), and a minified `.js` bundle (`>110` avg scalars/line, line `>1000` chars, and `>2048` bytes if single-line per `src/ignore.blood:60`).
  * `ags grep "validateSession" --format text` → `exit 0`, deterministic match lines, production files ranked above tests.
  * `ags grep -e "fn parse_args" -e "fn walk_tree" src/ --type rust --snippet --format text` (**F2**) → `exit 0`, matches either pattern (repeatable OR).
  * `ags grep --patterns-file patterns.txt --format text` (**F2**) → `exit 0`, reads one pattern per line.
  * `ags glob "**/*.ts" --depth ..3 --format text` → `exit 0`, zero ignored/VCS/binary files listed.
  * `ags glob --tree-summary --tokens --format text` (**F6**) → `exit 0`, directory summary with token estimates.
  * `ags glob "*" --sort size --format text` (**F6**) → `exit 0`, ordered by file size.
  * `ags grep "validate" --code-only --format text` and `ags grep "install" --docs-only --format text` (**F9**) → `exit 0`; verify `--code-only --docs-only` together fails `exit 2`, and explicit `--ext`/`--type` overrides preset defaults.
  * `ags grep "needle" --format jsonl --metadata` on fixture with minified `.js` and long-line `.md`/`.json` (**B1**) → `exit 0` or `1`; trailing `meta` counts minified `.js` under `skipped_counts.minified` (code `8`, not `generated` code `4`), does **not** skip `.md`/`.mdx`/`.txt`/`.rst`/`.adoc`/`.csv`/`.tsv`/`.json`/`.jsonl`/`.yaml`/`.yml`/`.toml`/`.log`. Re-run with `--no-ignore` → minified `.js` is scanned (`minified: 0`).
  * `ags grep "__definitely_missing__" --format text` → `exit 1` (exhaustive zero results).
* **Gotchas:** Use Tier-1 languages (`--type ts|js|py|go|rust`) in docs/examples; never `--type blood`. Verify `README.md` says *"respects `.gitignore`/`.ignore`/`.agent-searchignore`/`.gitattributes`"* (never *"ignores `.gitignore`"*).

### Bounded, Batched, Outline, Trace & History Reads (`read-unit`)

* **Sub-features:** `read-range`, `read-complete-unit`, `read-around`, `read-batched-multi`, `read-expect-hash`, `read-stdin-trace` (**F1**), `read-outline` (**F3**), `read-signature-only-guard` (**F3**), `read-history` (**F8**)
* **Entry points:** `ags read`
* **Drive:**
  * Preconditions: Fixture repo with valid file hash, known function boundaries, and a `paths.txt` containing at least one valid path and one missing path.
  * `ags read src/main.ts:10-40 --format text` → `exit 0`, bounded lines without full-file dump.
  * `ags read src/main.ts:15 --complete-unit --format text` → `exit 0`, full enclosing unit.
  * `ags read src/main.ts:15 --around 2 --format text` → `exit 0`, context window (expands to enclosing unit if it fits budget).
  * `ags read src/main.ts:1-20 src/other.ts:5-15 --format text` → `exit 0`, both spans returned in **1 process call**.
  * `ags read src/main.ts --complete-unit --format text` → `exit 2` (`INVALID_ARGS`, requires `:LINE`).
  * `ags read src/main.ts:15 --complete-unit --around 2 --format text` → `exit 2` (mutually exclusive).
  * `ags read src/main.ts:1-5 --expect-hash deadbeef --format text` → `exit 2` (`HASH_MISMATCH`).
  * `ags read --stdin --trace < paths.txt --format text` (**F1**) → `exit 0` when at least one row resolves; missing paths emit `PATH_NOT_FOUND` trace rows instead of failing the batch.
  * `ags read src/main.ts --outline --format text` (**F3**) → `exit 0`, lists symbols in file.
  * `ags read src/main.ts --signature-only --format text` (**F3**) → `exit 2` (`INVALID_ARGS`; bare `--signature-only` requires `path#SYM` or `--symbol NAME`).
  * `ags read src/main.ts#validateSession --history=5 --format jsonl` (**F8**) → run `ags graph index` first (else `exit 2` `INDEX_UNAVAILABLE`); `exit 0` in a git repo (loose or packed objects), attaches `"history": [...]` array; in a non-git dir emits warning `history_unavailable:not_a_git_repo`.
* **Gotchas:**
  * `--trace` is only valid with `--stdin` (conflicts with `--around`/`--raw`/`--expect-hash`/`--symbol`/`--outline`/`--history`).
  * `--outline` conflicts with `--complete-unit`/`--around`/`--symbol`/`--raw`/`--stdin`/`--signature-only`/`--history`.
  * `--history[=N]` conflicts with `--stdin`/`--outline`/`--raw`.
  * **F8 actual behavior:** `src/cmd/read_cmd.blood:1326-1390` shells out to `git rev-parse --is-inside-work-tree` and `git log -L` (works on packed repos — verified after `git gc --aggressive`). Caveat: it only runs on the `path#SYM` / `--symbol` branch (requiring `graph index` first and `git` on `PATH`), and silently ignores `--history` on line ranges (`path:A-B`).

### Adaptive Find, Cache & Output Spill (`find-cache-spill`)

* **Sub-features:** `find-words-predicates`, `cache-status-prune-clear`, `spill-auto-off` (**F4**), `spill-cache-accounting` (**F4**)
* **Entry points:** `ags find [WORDS...]`, `ags cache status|prune|clear`, `--spill auto|off`
* **Drive:**
  * Preconditions: Isolated `--cache-dir <tmp>` directory outside the repo.
  * `ags find session expiry --type ts --format text` → `exit 0`, ranked results (`find` is marked `[provisional]` in `README.md`).
  * Run a truncated query with default `--spill auto`: `ags grep "e" --limit 2 --format jsonl --cache-dir <tmp>` (**F4**) → `exit 0`, trailing `meta` has `"truncated":true`, `"spill_path":"<outside-repo>"`, and `"spill_bytes":<n>`. Verify the spill file exists **outside** the repo and contains the full output.
  * Re-run with `--spill off` → trailing `meta` has no spill file written.
  * Re-run with `--spill auto --cache off` → falls back to OS temp directory outside the repo.
  * `ags cache status --cache-dir <tmp> --format text` (**F4**) → `exit 0`, prints `bytes=`, `entries=`, `oldest_ns=`, `spill_entries=`, `spill_bytes=`.
  * `ags cache prune --max-age-days 30 --cache-dir <tmp>` → `exit 0` if entries pruned, or **`exit 1`** if nothing aged out (named spec §8.5 exception in `docs/Agent_Search_Spec_V1_0_3.md:406`); `ags cache clear --cache-dir <tmp>` → `exit 0`.
* **Gotchas:** `--spill` defaults to `auto` and only writes when output is truncated (and not timed out with zero shown).

### Output Contracts, Schema `1.0.3` & Exit Codes (`output-contracts`)

* **Sub-features:** `render-grammar-locked` (**E1**), `format-tsv-stderr`, `format-jsonl-schema-1-0-3` (**F5**), `skip-counters-8-9-10` (**F5**), `untrusted-framing`, `exit-codes-012`
* **Entry points:** `--render grammar`, `--format text|tsv|jsonl`, `--metadata`
* **Drive:**
  * Preconditions: `DECISIONS.md` records **E1**, **B1**, **F1**, **F3**, **F4**, **F5**.
  * `ags grep "validateSession" --format text --cache-dir <tmp>` → must **not** contain `;meta=`.
  * `ags grep "validateSession" --format text --metadata --cache-dir <tmp>` → must contain `;meta=bytes=`.
  * `ags grep "validateSession" --format tsv --metadata --cache-dir <tmp>` → deterministic `stdout` rows; `# meta:` (and `# cliffs:` when non-null) on **`stderr`**, never mixed into `stdout`.
  * `ags grep "validateSession" --format jsonl --metadata --cache-dir <tmp>` (**F5**) → trailing record has `"type":"meta"` and `"schema":"1.0.3"`; non-meta rows must **not** carry `"schema"`. `skipped_counts` must include all 10 keys: `ignored`, `hidden`, `binary`, `generated`, `too_large`, `permission_denied`, `sensitive`, `minified` (code `8`), `non_utf8` (code `9`), `parse_error` (code `10`).
  * Verify `grep`/`read`/`find` wrap repo text in `UNTRUSTED REPOSITORY CONTENT BEGIN/END <nonce>` markers.
  * Verify exit codes: `0` (hit/ok), `1` (exhaustive zero), `2` (`PATH_ESCAPE` on `--root /`, invalid args, missing file).
* **Gotchas:** `tsv` is the default when piped; agents should pass `--format text` on discovery calls.

### `[optional]` CodeGraph & MCP (`optional-modules`)

* **Sub-features:** `graph-index`, `graph-callers`, `graph-completeness-flags` (**F7**), `graph-cliffs-quiet`, `graph-ppr`, `mcp-env-i`
* **Entry points:** `ags graph ...` `[optional]`, `ags mcp` `[optional]`
* **Drive:**
  * Preconditions: Fixture repo with Tier-1 code (`ts`/`js`/`tsx`/`py`/`go`/`rust`) and clean temp env (`env -i`).
  * `ags graph index --cache-dir <tmp>` → `exit 0`.
  * `ags graph callees main --quiet --cache-dir <tmp>` → `exit 0` when verified edges exist, or `exit 1` on cliff-only/zero-verified stop; preserves `# meta:` and `# cliffs:` on `stderr` (TSV mode; `# cliffs:` is on `stdout` in `text` mode).
  * Trigger completeness flags (**F7**): on a repo with stale/unparsed files, dynamic imports, or unresolved symbol-name matches, verify `graph` JSON/text reports `corpus_inadequate`, `dynamic_import_boundary`, `unresolved_callers_possible`, and `unresolved_name_matches` (`> 0` emits *"zero results are NOT proof of no usage"*).
  * `env -i PATH=/usr/bin:/bin ./agent-search mcp` with JSON-RPC 2.0 `initialize` + `notifications/initialized` + `tools/list` → valid JSON-RPC 2.0 frames on `stdout`, empty `stderr`, `grep` present in tool list.
* **Gotchas:** `README.md` must label both `graph` and `mcp` as `[optional]` and state *"Prefer the native CLI when shell or Code Mode is available."*

### Build Pin, Installer, Skill & Repo Hygiene (`build-hygiene`)

* **Sub-features:** `blood-lock-hashes`, `clean-repo-layout`, `verify-sh`, `compat-smoke-sh`, `installer-skill-default`, `agents-md-prompt`, `release-archive-skill`
* **Entry points:** `blood.lock`, `tools/verify.sh`, `tools/compat_smoke.sh`, `install.sh`, `install.ps1`, `.github/workflows/release.yml`, `skills/ags/SKILL.md`
* **Drive:**
  * Preconditions: No compiled `agent-search` or `ags` binary tracked in git index.
  * `sh tools/verify.sh` → `exit 0`; prints `exit=0 commit=<sha>`. Verifies:
    * `blood.lock` 40-hex compiler commit + `probes/core_probe.sh` / `probes/core_probe.out` hashes + live probe output.
    * `README.md` guard rails: E1 grammar lock, *"respects `.gitignore`/`.ignore`/`.agent-searchignore`/`.gitattributes`"*, no *"ignores `.gitignore`"*, no `--type blood`, `[optional]` labels for `graph`/`mcp`, native CLI preferred over `mcp`, `--metadata` for `;meta=`, `schema:"1.0.3"` on trailing `meta`, `# cliffs:` on `stderr`, exit codes `0`/`1`/`2`, pre-alpha & `find` provisional warnings, `UNTRUSTED REPOSITORY CONTENT` framing, no `--complete-unit --around`, default-skip/non-goal box, 4-question License & Telemetry FAQ.
    * Hygiene: no hardcoded `/Users/...` or `/home/...` paths in tooling/scripts, `blood.lock` toolchain matches `package.blood`, `ci.yml`, and `release.yml`, `blood pkg fetch` runs before `blood check`, `json_str()` escaping in `tests/*_tests.blood`.
    * `skills/ags/SKILL.md` exists and `install.sh` dry-run defaults (`install_skill: 1`, `agents_md: ask`, `--no-install-skill` → `0`, `--no-agents-md` → `no`, `--update-agents-md` → `yes`).
  * `sh tools/compat_smoke.sh --with-e8` → `exit 0`; checks `graph callees --quiet` stderr, `jsonl` `schema:"1.0.3"` placement, `--metadata` gating `;meta=bytes=`, `ags mcp` under `env -i`, exit codes `0`/`1`/`2`, `PATH_ESCAPE`, and `blood test -k e8`.
  * Verify `.github/workflows/release.yml` packages `skills/ags/SKILL.md` in both `tar.gz` (macOS/Linux) and `zip` (Windows) archives alongside binary, `LICENSE`, and `README.md`.
* **Gotchas:**
  * Version string alone (e.g. `Blood 0.0.25`) is **not** a valid `blood.lock`.
  * `blood.lock` comment & `schema = "1.0.3"` are now updated in the working tree and verified by `tools/verify.sh` (commit before tagging `v1.0.3`).

---

## 2. Final Pre-Publish Progression Gate

### Stage A — Performance & Task-Eval Gate

* [x] Update `benchmarks/run.sh` and `benchmarks/README.md` from `v1.0.2` to `v1.0.3` so output lands in `benchmarks/results/v1.0.3/`.
* [x] Run `benchmarks/run.sh` and confirm 4-line `GATE=PASS` summary (`exit 0`) with provenance (`head:d37857c3`, `sha256:27492cf12d53`, `timer:hyperfine`, `grep:5.16ms(40.3%rg)`, `glob:2.26ms`, `read:1.59ms`, `find:26.97ms/12.61MiB`).
* [ ] Commit raw JSON/traces under `benchmarks/results/v1.0.3/` (currently untracked in working tree; `n=5` pilot deltas remain labeled directional until held-out `>=10` tasks show CI upper bound `< 0`).

### Stage B — Installer, Skill & 7-Harness Compatibility Gate

Canonical reference: `docs/harnesses.md` and `INSTRUCTIONS.md`.

* [x] Test `install.sh` (macOS arm64) in a clean `env -i` environment with zero Blood and zero Node/`npx` installed (mock local release archive via `AGS_BASE_URL=file://...`):
  * Verified `SKILL.md` is installed as a **real directory (no symlinks)** by default across all 10 detected harness dirs + symlink replacement + `~/.agents/skills/ags` fallback (`--no-install-skill` opts out).
  * Verified `AGENTS.md` guidance block (`<!-- ags:begin --> ... <!-- ags:end -->`) prompts `[Y/n]` on interactive TTY, is skipped on non-TTY unless `--update-agents-md` is passed, updates idempotently (count `1` after 2 runs), and is suppressed by `--no-agents-md`.
  * Verified `--uninstall` removes `agent-search` and `ags`.
* [ ] Test `install.sh` on Linux `x86_64`/`arm64` and `install.ps1` on Windows `x86_64` (experimental; `pwsh` not installed on this macOS host — CI/release workflow covers Linux/Windows builds).
* [ ] Test `INSTRUCTIONS.md` end-to-end against live GitHub Releases URL once `v1.0.3` is published.
* [ ] Verify all **7 harnesses** discover `ags` (recorded local versions as of `2026-12-30`; 4 installed, 3 absent):
  * [ ] **Antigravity (`agy 1.6.4`):** `.agents/skills/ags/SKILL.md` present (real file); `~/.gemini/skills/ags/SKILL.md` absent globally on this host.
  * [x] **OpenCode (`opencode v2.7.0`):** `.agents/skills/ags/SKILL.md` + `~/.config/opencode/skills/ags/SKILL.md` + `~/.config/opencode/plugins/use-ags/index.ts` present.
  * [ ] **Claude Code (`2.1.358`):** `~/.claude/skills/ags/SKILL.md` absent globally on this host (not yet installed via `install.sh`).
  * [ ] **Codex CLI:** not installed on this host.
  * [ ] **Pi (`1.11.0`, `earendil-works/pi`):** `~/.agents/skills/ags/SKILL.md` absent globally on this host (reads project `.agents/skills/ags/SKILL.md`).
  * [ ] **Hermes (`NousResearch/hermes-agent`):** not installed on this host.
  * [ ] **Cursor:** not installed on this host.
* [x] Keep any "hard block" claim out of `README.md` unless verified per harness (note: `--strict` native-tool blocking is never default; see `docs/harnesses.md` caveats).

### Stage C — Launch & Pre-Post Readiness *(Post-Tag, Before Public Announcement)*

* [x] `LICENSE` + 4-question `License & Telemetry FAQ` live in `README.md` (verified `2026-12-30`).
* [x] Explicit **What `ags` skips by default & non-goals** box live in `README.md` (verified `2026-12-30`).
* [ ] Render `benchmarks/demo.gif` from `benchmarks/demo.tape` (`vhs` not installed on this host) and verify `README.md` links.
* [x] Verify `blood.lock` `schema = "1.0.3"` and `CHANGELOG.md` `[1.0.3]` release notes match the working tree (commit before pushing tag `v1.0.3`).
* [ ] Confirm GitHub Actions `release.yml` succeeds on `refs/tags/v1.0.3` (macOS arm64, Linux x86_64, Linux arm64, experimental Windows x86_64) and publishes `SHA256SUMS.txt` + archives containing `skills/ags/SKILL.md`.
* [ ] Prepare launch copy (concise title, concrete utility, link to reproducible pilot benchmarks with directional caveats).

---

### Final Sign-Off Record

| Pass Date | Commit SHA | `benchmarks/run.sh` | `tools/verify.sh` | `tools/compat_smoke.sh` | Run Outcome (`clean`/`changed`/`blocked`) | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| `2026-12-30` | `d37857c` *(dirty)* | `GATE=PASS` (`exit 0`, `40.3%rg`) | `exit=0 commit=d37857c` | `passed` (`--with-e8`) | `changed` | Core feature drives (100% pass), `blood check/test (81/81)/lint`, and `install.sh` (`env -i`) all pass. Fixed 7 stale/wrong doc notes in this map + `CHANGELOG.md` `[1.0.2]` label. Open before tag: commit working tree, note `read --history` symbol-only/silent-on-range caveat, render `demo.gif`, test Windows/Linux installers & 3 uninstalled harnesses. |
