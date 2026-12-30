# Changelog

All notable changes to this project will be documented in this file.

Format follows [Keep a Changelog](https://keepachangelog.com/), and this project
adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.3]

### Added

- Installer now bundles and installs `skills/ags/SKILL.md` into detected harness skill directories by default (`--no-install-skill` / `-NoInstallSkill` to opt out) and prompts `[Y/n]` before adding an idempotent `ags` guidance block to `AGENTS.md` (`--update-agents-md` / `--no-agents-md`, `-UpdateAgentsMd` / `-NoAgentsMd`).
- F1: `read --stdin --trace` diagnostics (exit `0` when any row resolves; missing paths emit `PATH_NOT_FOUND` rows).
- F2/F6–F8: multi-pattern `grep -e`/`--patterns-file`, `read --outline`, `read --history[=N]`, `glob --tree-summary --tokens`, and spill metadata (`spill_path`/`spill_bytes`).
- F4: `--spill auto|off` (default `auto`; spill files live outside the repo and fall back to OS temp under `--cache off`).
- F9: `--code-only` / `--docs-only` presets with explicit `--ext`/`--type` taking precedence.
- F5: wire schema `"1.0.3"` and `minified`/`non_utf8`/`parse_error` skip counters (skip codes `8`/`9`/`10`).

### Changed

- B1: `looks_minified` honors `--no-ignore` and exempts prose/data extensions; minified files count as code `8` instead of `generated` (`4`).
- F3: bare `read --signature-only` without `#SYM`/`--symbol` now fails with `INVALID_ARGS` (exit `2`); use `--outline` to list symbols.

### Fixed

- `src/main.blood`: `--version` now prints `${VERSION}` (`1.0.3`) instead of hardcoded `1.0.2`.
- Skip counters and metadata schema assertions updated across README, verification scripts, and core/E8 tests.

## [1.0.2]

- Previous release. See `git log` and the GitHub releases page for the
  change history leading to this version; notable changes from this point
  on will be recorded here.

### Added

### Changed

### Fixed
