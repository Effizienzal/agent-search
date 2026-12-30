# AGENTS.md

Shared engineering rules for coding agents working in this repository (Antigravity orchestrator + OpenCode worker).

## Environment Guardrail (T3 Code + Antigravity + OpenCode, NOT Cursor)

Imported skills from Cursor's `pstack` plugin live as real directories under `.agents/skills/<name>/SKILL.md` (no symlinks; manual invocation only). Before following any imported skill step:

1. **Control plane is T3 Code (macOS local dev)** — ignore `~/.cursor/`, `.cursor/rules/`, `pstack-models.mdc`, `agent-transcripts/`, `cursor-team-kit`, or Cursor Custom Modes.
2. **Delegation:** Replace Cursor `Task` / `poteto-agent` / `subagent_type` calls with T3 Code's `delegate_task` (routing implementation work to the configured OpenCode worker with a scoped brief: target files, relevant spec excerpt, and exact verification command).
3. **Model slugs:** Ignore hardcoded Cursor model slugs. Use the active session model.
4. **Git & PRs:** Leave changes on the local branch unless explicitly asked; do not auto-open PRs or create extra worktrees inside T3's isolated worktree.
5. **Skill paths:** Read/write dev-repo imported skills under `.agents/skills/` as real directories, never `.cursor/skills/` or `.claude/skills/`.
6. **Missing tools/paths:** Translate to the local CLI/T3 equivalent or flag briefly before acting.

## Core Working Rules

- **Bug-fix loop:** failing test → shrink repro → minimal fix → regression test (report failing-before and passing-after evidence).
- **Verify locally before closing:** run `blood pkg fetch`, `blood check`, `blood test`, `blood lint`, `tools/verify.sh`, and `tools/compat_smoke.sh`.
- **No noisy comments:** only write comments explaining non-obvious invariants or why.
- **Back-port locked decisions:** whenever a provisional rule is locked after testing, append a short entry to `DECISIONS.md` (decision, date, evidence).

## Repo Layout

- `src/` — Blood source files (`namespace agent_search`: core at `src/`, commands in `src/cmd/`, CodeGraph in `src/graph/`, MCP wrapper in `src/mcp/`)
- `tests/` — Blood test suites (`*_tests.blood`)
- `probes/` — compiler/toolchain conformance probe and expected output
- `tools/` — verification and local utility scripts (`tools/verify.sh`, `tools/ags-report`, `tools/ags_logger_shim.c`)
- `benchmarks/` — reproducible benchmark scripts and JSON results

## Rule-to-Enforcer Table (`/correct`)

| Mistake Class | Rule | Enforcer | Status |
| --- | --- | --- | --- |
| Unverified CLI examples in README | Every command in `README.md` Quick Start must execute against a real fixture and match documented exit codes (e.g. `read` `--complete-unit`/`--around` require `:LINE` and are mutually exclusive). | `tools/verify.sh` (fixture smoke run) | Active |
| Linguistic inversion on ignore defaults | State *"respects `.gitignore`/`.ignore`/`.agent-searchignore`/`.gitattributes`, VCS internals, vendor/build/lockfiles, generated, and sensitive-file skips by default"* — never *"ignores `.gitignore`"*. | `tools/verify.sh` (README wording check) | Active |
| Dogfooding bias in language examples | Use Tier-1 languages (`--type ts`, `--type js`, `--type py`, `--type go`, `--type rust`) in primary `grep`/`find` examples; note other extensions are lexical-only. | `tools/verify.sh` (flags `--type blood` in README) | Active |
| Flattening optional modules into core | Label `graph` and `mcp` as `[optional]` in `README.md`, and note that `mcp` prefers the native CLI when shell or Code Mode is available. | `tools/verify.sh` (README label check) | Active |
| Lockfile summarized as version only | `blood.lock` must pin a 40-hex compiler commit hash, `harness_sha256`, and `output_sha256`, matching the files, live probe output, and `toolchain` version in `package.blood` and CI/Release workflows. | `tools/verify.sh` (hash, probe, and version-sync check) | Active |
| Hardcoded machine-local binary paths | Resolve repo/binary paths from script location, env, or compile-time `-DREAL_AGS_BIN`; never commit `/Users/...` or `/home/...` in tooling. | `tools/verify.sh` (user-home path scan over `tools/`, `probes/`, `install.sh`, `benchmarks/*.{py,sh}`) | Active |
| Cross-file Blood version or fetch drift | `blood.lock` is the sole source of Blood version; `ci.yml` and `release.yml` must pin that exact version and run `blood pkg fetch` before `blood check`. | `tools/verify.sh` (workflow pin and step-order check) | Active |
| Raw path interpolation in JSON/TOML tests | Escape path-like variables with `json_str()` in `tests/*_tests.blood`, never raw `\"$root\"` / `\"$path\"` / `\"$old_file\"`. | `tools/verify.sh` (test fixture interpolation scan) | Active |
| Installer or harness-doc drift | Keep `install.sh` (`--help`, `--dry-run`) and `docs/harnesses.md` (`earendil-works/pi`, `NousResearch/hermes-agent`) aligned with supported options and harnesses. | `tools/verify.sh` (`install.sh` smoke + harness check) | Active |
| POSIX-only path helpers | Handle both `/` and `\` plus Windows drive letters in `src/pathutil.blood` (note: `path_depth`, `clean_rel`, `is_vcs_path`, `split_path_parts` still check `0x2f` only). | Partial (`tests/mcp_tests.blood` regression tests; shared `is_sep_byte` pending) | Partial |
| Locked decision flagged as drift | Record locked overrides in `DECISIONS.md` (e.g., E1 `--render grammar`) and cross-check against `README.md` and `--help`. | `tools/verify.sh` (DECISIONS cross-check) | Active |
| Over-summarized output formats | Document `;meta=...` requires `--metadata`, `schema:"1.0.2"` is on the trailing JSONL `meta` record, and TSV emits `# cliffs:` on `stderr` after `# meta:` when non-null. | `tools/verify.sh` (README output-format check) | Active |
| Missing spec caveats in README | Include Blood pre-alpha warning, `find` provisional status, canonical exit codes `0`/`1`/`2`, and security/honesty notes (`UNTRUSTED`, offline, sensitive skips). | `tools/verify.sh` (README caveats check) | Active |
| Compiled binary tracked in git | Keep compiled `/agent-search` and `/ags` ignored via `.gitignore` and out of git index. | `.gitignore` + `tools/verify.sh` | Active |
