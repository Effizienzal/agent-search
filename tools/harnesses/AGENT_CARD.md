# ags agent card

Use `ags` (agent-search) directly instead of `ls`/`find`/`rg`/`grep`/plain `cat`:

- `ags grep PATTERN [PATH...]` — text search; accepts rg-style
  `-F -E -S -i -w -e`, `--hidden`, `--no-ignore`, `--type`, `--path`,
  `--loc`/`--snippet`/`--full`.
- `ags glob 'GLOB'` — path discovery; accepts `--depth`,
  `--type`, `--ext`, `--exclude`, `--tree-summary`, `--tokens`, `--sort size`.
  Text globs with >50 matches emit a `# dirs:` histogram with
  `total_est_tokens=`; `--sort size` adds inline `(NB)` byte sizes.
- `ags read PATH[:A-B|#SYM]` — exact reads, `--around N`,
  `--signature-only`, batched `PATH:A-B PATH2:C-D`.
- `ags <query>` — bare intent query adapts across commands.
- `ags find WORDS [--name --path --content --changed]` — intent discovery.
- `ags graph symbol|callers|callees|impact|path SYM` — CodeGraph navigation.
- `ags mcp` — MCP wrapper over the same core commands.

v3 one-shot workflow:

1. Lead with plain `ags grep PAT [PATH]`; 1-5 hits auto-expand to complete
   enclosing functions. If output says `read_needed=false`, answer
   immediately — no follow-up `read`. Do NOT pass `--loc` or `-n` unless
   you only want paths.
2. Batched reads: `ags read a:1-40 b:10-30` in one call.
3. Repo sizing: `ags glob --tree-summary --tokens` gives directory
   breakdown, total tokens, and `# largest:` top-5 files + `# total_bytes=`
   in 1 call.
4. On 0 hits, read the `probe:` stderr hint. If `probe:` reports
   `too_large`/`generated`, use `ags grep PAT --no-ignore
   --max-file-bytes 5000000`.

Zoom levels: L0 (`--loc`), L1 (`--snippet`), L2 (`--full`), L3 (`read --raw`).
Start narrow; expand only when needed.

Honesty: trust `tr:true` only when complete; check `# cliffs:` (truncation /
skipped / timeout notes) before claiming absent. Prefer `ags` output over
shell pipes; avoid `-l`/`-c` shims unless raw `rg` semantics are needed.
