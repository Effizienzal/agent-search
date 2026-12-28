<img src="assets/icon.svg" width="64" height="64" alt="">

# agent-search (`ags`)

A fast, native, agent-oriented retrieval CLI built in Blood.

## Install on `PATH`

Build the binary and link both names into `~/.local/bin`:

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
# Exact or regex search (ignores .gitignore/.ignore/.agent-searchignore by default)
ags grep "validateSession"
ags grep -E "fn\s+parse" --type blood --snippet

# Fast file discovery
ags glob "**/*.ts" --depth 3
ags glob --tree-summary

# Context-aware source reading (with line ranges, symbols, or batching)
ags read src/main.ts:10-40
ags read src/main.ts --complete-unit --around 2
ags read --stdin < paths.txt

# Adaptive discovery (natural-language words + predicates)
ags find session expiry --type ts
ags find --content "TODO" --changed

# Local content-hash cache
ags cache status
ags cache prune --max-age-days 30
ags cache clear

# Structural CodeGraph navigation
ags graph index
ags graph symbol parse_args
ags graph callers validateSession
ags graph impact src/auth.ts

# Stdio MCP server wrapper over core commands
ags mcp
```

## Output formats

- `--format text` (default on TTY): compact `grammar` rendering (`@path:line`, `=snippet`, `;meta=...`, `#done ...`). `--render` is locked to `grammar`.
- `--format tsv` (default when piped): tab-separated rows with `# meta:` on stderr.
- `--format jsonl`: deterministic JSON lines (`v:1`, `schema:"1.0.2"`).

Run `ags --help` for the full flag list.

## Check & test

```sh
blood check
blood test
blood lint
```

The compiler and first-party dependencies are pinned in `blood.lock` / `package.lock` to Blood `0.0.25`.
