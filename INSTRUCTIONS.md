# Install `agent-search` (`ags`) with your AI Agent

Hand this file (or its URL) to your coding agent to install and verify `ags` with zero Node/`npx` dependencies.

## 1. Install the binary

**macOS (arm64) / Linux (x86_64, arm64):**

```sh
curl -fsSL https://raw.githubusercontent.com/Effizienzal/agent-search/main/install.sh | sh
```

**Windows (x86_64, experimental in Blood `0.x`):**

```powershell
irm https://raw.githubusercontent.com/Effizienzal/agent-search/main/install.ps1 | iex
```

Verify installation (ensure `~/.local/bin` on Unix or `%LOCALAPPDATA%\Programs\agent-search\bin` on Windows is on `PATH`):

```sh
ags --version
ags grep "TODO" --limit 5
```

If prebuilt release binaries are not published for your platform yet (for example, Intel macOS), build from source with Blood `0.0.25`:

```sh
blood build agent_search.main -o ./agent-search
ln -sf agent-search ags
mkdir -p ~/.local/bin
ln -sf "$(pwd)/agent-search" ~/.local/bin/agent-search
ln -sf "$(pwd)/ags" ~/.local/bin/ags
```

## 2. Wire `ags` into your agent

- **CLI-capable harnesses (recommended):** Prefer the native `ags` CLI when shell or Code Mode is available. Copy [.agents/skills/ags/SKILL.md](.agents/skills/ags/SKILL.md) into your harness's skills directory (for example, `.agents/skills/ags/` for Antigravity/OpenCode or `.claude/skills/ags/` for Claude Code).
- **MCP-only harnesses (`[optional]`, Part II.8):** Register `ags mcp` as a stdio MCP server only when shell access is unavailable.
- **Per-harness compatibility:** See [docs/harnesses.md](docs/harnesses.md) for the 7-harness matrix, `--strict` caveats, and exit-code behavior.

## 3. Smoke-check

```sh
ags glob --tree-summary
ags read README.md:1-10
```

Expected exit codes: `0` (results/ok), `1` (exhaustive zero / missing exact symbol / zero-verified graph stop), `2` (error or resource-cap stop).
