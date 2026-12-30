# Install `agent-search` (`ags`) with your AI Agent

Machine-readable install-and-verify runbook. Zero Node/`npx` dependencies.

## 1. Detect OS/arch and prerequisites

```sh
uname -s                          # Darwin | Linux
uname -m                          # arm64 | x86_64 | aarch64
sysctl -n sysctl.proc_translated  # macOS only: 1 = Rosetta (Apple Silicon) -> darwin-arm64
```
Windows PowerShell: `$env:PROCESSOR_ARCHITECTURE` (`AMD64` / `ARM64`).
Verify `curl` exists, plus `sha256sum` (Linux) or `shasum -a 256` (macOS).

## 2. Install

Prefer download-then-inspect-then-run:

```sh
curl -fsSLO https://raw.githubusercontent.com/Effizienzal/agent-search/main/install.sh
sh install.sh --install-skill
```

```powershell
# Windows (x86_64, experimental): download-and-inspect or one-liner
irm https://raw.githubusercontent.com/Effizienzal/agent-search/main/install.ps1 | iex
```

Installer flags: `--dry-run`, `--version <tag>`, `--prefix <dir>` (`<dir>/bin` unless `<dir>` ends in `/bin`), `--uninstall`, `--install-skill`, `-h`.
If no prebuilt binary exists (e.g. non-Rosetta Intel macOS), build from source with Blood `0.0.25`: `blood build agent_search.main -o ./agent-search`, then place `agent-search` and an `ags` symlink on `PATH`.

## 3. Detect harness and install `SKILL.md`

Check for `.agents/`, `.claude/`, `~/.hermes/`, `.opencode/`, `.cursor/`. Copy `SKILL.md` as a **real directory (no symlinks)** into each detected harness skill directory:

- `.agents/skills/ags/` (Antigravity, OpenCode, Codex CLI, Pi, Cursor)
- `.claude/skills/ags/` (Claude Code; OpenCode fallback)
- `~/.hermes/skills/ags/` (Hermes)
- `.opencode/skills/ags/`, `.cursor/skills/ags/` if those dirs exist

`[optional]` `ags mcp` is stdio MCP for shell-restricted setups. Prefer the native CLI when shell or Code Mode is available. See `docs/harnesses.md`.

## 4. Verify

```sh
ags --version
ags glob '*' --limit 5
```

Report the installed binary path and harness skill path(s). Exit code `0` means ok or results, `1` means exhaustive zero or missing symbol or zero-verified graph stop, and `2` means error or resource-cap stop.
