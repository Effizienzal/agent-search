# `agent-search` (`ags`) v2.0 Rebirth — Unit 0 Baseline Lock

Captured: `2026-12-30` (UTC)  
Baseline Commit: `6172b6e31e61e0414b846bc5f21f0ddc19bf8240` (tag `v1.0.3`)  
Host: `macOS 27.3.1` (`Darwin arm64`)

---

## 1. Toolchain & CLI Versions

| Tool | Version | Path |
| :--- | :--- | :--- |
| `blood` | `0.0.25 (store vintage #e480e909)` | `~/.blood/bin/blood` |
| `ags` (installed) | `agent-search 1.0.3` | `~/.local/bin/ags` |
| `rg` | `ripgrep 16.0.0 (+pcre2)` | `/opt/homebrew/bin/rg` |
| `fd` | `fd 10.5.2` | `/opt/homebrew/bin/fd` |
| `python3` | `Python 3.15.3` | `/opt/homebrew/bin/python3` |
| `hyperfine` | used by `benchmarks/run.sh` | — |

---

## 2. Canonical Build, Test, Verify & Bench Commands

All commands below were executed from a fresh `git clone` of the repository (note: the local dev working tree contains an untracked, `.gitignore`-d symlink `docs/AGENTS.md -> ../AGENTS.md` which causes `blood check` to error with `docs/AGENTS.md: is a symbolic link, and a load reads only a package's own regular files`; fresh clones do not contain `docs/` and pass cleanly; resolved 2027-01-01: symlinks removed from `docs/`).

| Stage | Command | Result |
| :--- | :--- | :--- |
| Fetch deps | `blood pkg fetch` | `pkg: 3 verified dependencies` (exit 0) |
| Build | `blood build agent_search.main -o ./agent-search` | `ok: built agent_search.main -> ./agent-search` (exit 0) |
| Check | `blood check` | `ok: check` (exit 0) |
| Test | `blood test` | `ok listed=0 picked=81 executed=81 passed=81 failed=0 skipped=0 refused=0` (exit 0) |
| Lint | `blood lint` | exit 0 (advisory lints only, 0 errors) |
| Verify | `tools/verify.sh` | `exit=0 commit=6172b6e` (all hygiene, lockfile, probe, README, CLI & MCP checks OK) |
| Compat smoke | `tools/compat_smoke.sh` | `compat_smoke passed` (exit 0) |
| Bench | `benchmarks/run.sh` | `GATE=PASS` (exit 0) |

---

## 3. Binary Footprint & CLI Microbenchmarks (`v1.0.3`)

- **Binary size:** `7,370,953` bytes (~7.03 MiB)
- **Binary SHA-256:** `27492cf12d531dfa043b81c5ba22713042d38292339837187d902cf39d610160`
- **Grep output vs `rg`:** `40.3%` of `rg` bytes (`1,510` B vs `3,751` B)
- **Protocol:** `hyperfine`, 5 warmups, 50 runs, 5 RSS runs (`ags-warm`, OS page cache warm)

| Benchmark | Command | Median (ms) | p95 (ms) | Peak RSS (MiB) | Stdout (B) |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `rg_grep` | `rg -n validate_command .` | `5.25` | `6.61` | `5.08` | `3,751` |
| `ags_grep_loc` | `./agent-search grep validate_command --format text` | `5.21` | `5.30` | `4.69` | `1,510` |
| `ags_grep_jsonl` | `./agent-search grep validate_command --format jsonl` | `5.22` | `5.53` | `4.72` | `11,500` |
| `find_glob` | `find . -maxdepth 2 -name '*.blood'` | `2.51` | `2.60` | `1.11` | `563` |
| `ags_glob` | `./agent-search glob '*.blood' --format text` | `2.26` | `2.39` | `3.44` | `987` |
| `sed_read` | `sed -n 1,60p src/main.blood` | `2.13` | `2.21` | `1.08` | `1,727` |
| `ags_read_exact` | `./agent-search read src/main.blood:1-60 --format text` | `1.62` | `1.69` | `3.38` | `2,216` |
| `ags_find_concept` | `./agent-search find dispatch cli --format text` | `27.04` | `28.93` | `12.64` | `917` |

---

## 4. Harness Versions & §3.5 Official Documentation Verification

Checked `2026-12-30` per Section 0 Rule 4 of `Ags_V2_Reborn_Blueprint.md`.

| Harness | Local Version | Docs Checked (URL & Date) | Agreement with Blueprint §3.5 |
| :--- | :--- | :--- | :--- |
| **Claude Code** | `2.1.358` (`~/.local/bin/claude`) | `https://code.claude.com/docs/en/tools`, `https://code.claude.com/docs/en/hooks` (`2026-12-30`) | **Confirmed.** Native macOS/Linux/WSL builds (v2.1.117+) remove standalone `Grep`/`Glob` tools and route search via `Bash` using embedded `ugrep`/`bfs` (Windows & npm builds retain `Grep`/`Glob`). `PreToolUse` on `Bash` receives `tool_input.command` on `stdin` and can return `hookSpecificOutput.updatedInput` alongside `permissionDecision` (`ask`/`allow`/`deny`); never auto-approve solely because of a rewrite. |
| **OpenCode** | `v2.7.0` (`~/.local/bin/opencode`) | `https://opencode.ai/docs/plugins`, `https://opencode.ai/docs/custom-tools` (`2026-12-30`) | **Confirmed (V2 API details pinned).** V2 plugins import from `@opencode/plugin` (not legacy `@opencode-ai/plugin`), export `Plugin.define({ id, setup(ctx) })`, live under `.opencode/plugins/` with `"plugins"` config key, and override built-in tools by matching effective tool name or via `ctx.tool.transform(editor)`. Local `.opencode/tools/<name>.ts` also overrides by filename. |
| **Pi** | `1.11.0` (`~/.local/bin/pi`) | `@earendil-works/pi-coding-agent` extension docs (`github.com`, `2026-12-30`) | **Confirmed.** Extensions override built-in tools (`read`, `grep`, `find`, `bash`) by calling `pi.registerTool({ name: "<builtin>", ... })` with the exact built-in name. |
| **Antigravity (`agy`)** | `1.6.4` (`~/.local/bin/agy`) | Local CLI | Installed; `codexbar` reports Antigravity CLI signed out (`offline`). |
| **Codex CLI** | Not installed | Deferred to Unit 5 | Verify docs before wiring per §3.5. |
| **Cursor** | Not installed | Deferred to Unit 5 | Verify docs before wiring per §3.5. |
