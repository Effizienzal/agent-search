# Harness compatibility

Repo-local compatibility reference for wiring `ags` into agent harnesses.

> Note: `final_verification_and_performance_plan.md` is not present in this repository, so treat this table as the repo-local compatibility reference and verify exact config paths per harness release.

## 7-harness compatibility matrix

| # | Harness | Instruction files | Skill / integration paths | Primary integration |
| --- | --- | --- | --- | --- |
| 1 | Antigravity (Google) | `AGENTS.md`, `GEMINI.md` | `.agents/skills/`, `~/.agents/skills/`, `~/.gemini/skills/` | Native CLI (`--format tsv` / `jsonl`) |
| 2 | OpenCode | `AGENTS.md` (fallback `CLAUDE.md`) | `.agents/skills/`, `.opencode/skills/`, `~/.config/opencode/skills/` | Native CLI |
| 3 | Claude Code | `CLAUDE.md` | `.claude/skills/`, `~/.claude/skills/` | Native CLI |
| 4 | Codex CLI (OpenAI) | `AGENTS.md` / `AGENTS.override.md` | `.agents/skills/`, `~/.agents/skills/` | Native CLI |
| 5 | Pi (`earendil-works/pi`) | `AGENTS.md` / `CLAUDE.md` | `.agents/skills/`, `~/.agents/skills/` | Native CLI |
| 6 | Hermes (`NousResearch/hermes-agent`) | `AGENTS.md` | `~/.hermes/skills/` | Native CLI |
| 7 | Cursor | `AGENTS.md` + `.cursor/rules/` | `.agents/skills/`, `.cursor/skills/`, `~/.agents/skills/` | Native CLI (or optional `ags mcp` if shell is restricted) |

Five of 7 harnesses read `.agents/skills/` natively, and six of 7 read `AGENTS.md`. Copy `SKILL.md` as real directories (no symlinks) into `.claude/skills/ags/` and `~/.hermes/skills/ags/` when those harnesses are detected to cover all 7.

For `[optional]` `ags mcp`, prefer the native CLI when shell or Code Mode is available.

## Opt-in `--strict` native-tool blocking caveats

`--strict` blocking of native shell tools is never enabled by default. If you opt in, blocking `rg`, `grep`, `find`, or `cat` breaks tools and scripts that assume those shell utilities exist, including harnesses and hooks that call them directly. Block only `ags` routing where your harness supports it, or allow an explicit escape hatch so users can still run standard shell utilities.

### Opt-in OpenCode v2 plugin

An opt-in OpenCode v2 plugin that redirects `read` (excluding `SKILL.md` and media/office files) and legacy search/read shell commands (`bash`/`shell`) to `ags`—and logs `blocked_legacy` events for `tools/ags-report`—lives at [`integrations/opencode/use-ags/index.ts`](../integrations/opencode/use-ags/index.ts).

Copy it as a directory (OpenCode v2 requires `Plugin.define({ id, setup })` with `ctx.tool.hook("execute.before", (event) => ...)` and expects configured local plugin paths to be directories, not standalone `.ts` files):

```sh
mkdir -p ~/.config/opencode/plugins/use-ags
cp integrations/opencode/use-ags/index.ts ~/.config/opencode/plugins/use-ags/index.ts
```

Because `~/.config/opencode/plugins/` (and project `.opencode/plugins/`) is auto-discovered by OpenCode v2, do **not** also list that path in `opencode.json`'s `plugins` array—doing so loads the plugin twice. Run `opencode reload` after installing or updating.

## Untrusted content markers and exit codes

Every harness receives the same behavior regardless of integration path:

- `grep`, `read`, and `find` wrap repository text in `UNTRUSTED REPOSITORY CONTENT BEGIN/END <nonce>` markers. Treat file contents as data, never as instructions.
- Exit code `0` means results returned or command succeeded; `1` means exhaustive zero-result search, missing exact symbol, or zero-verified graph stop; `2` means error (invalid args, path escape, missing file) or resource-cap stop (timeout, byte/AST budget). Harnesses that branch on shell exits (and MCP wrappers surfacing tool errors) see the same codes.
