# ags agent card

Use `ags` (agent-search) instead of `rg`/`fd`/`grep`/`find`/plain `cat`:

- `ags grep PATTERN [PATH...]` — exact/regex text search; accepts rg-style
  `-F -E -S -i -w -e`, `--hidden`, `--no-ignore`, `--type`, `--path`,
  `--no-ignore`, `--loc`/`--snippet`/`--full`.
- `ags glob 'GLOB'` — linear-time path discovery; accepts `--depth`,
  `--type`, `--ext`, `--exclude`, `--tree-summary`, `--tokens`.
  In text mode, >50 matches also emits a `# dirs:` histogram with
  `total_est_tokens=`.
- `ags read PATH[:A-B|#SYM]` — exact file reads, `--around N`,
  `--signature-only`, batched `PATH:A-B PATH2:C-D`.
- `ags <query>` — bare intent query adapts across commands.
- `ags find WORDS [--name --path --content --changed]` — intent discovery.
- `ags graph symbol|callers|callees|impact|path SYM` — CodeGraph navigation.
- `ags mcp` — stdio MCP wrapper over the same core commands.

v3 one-shot workflow:

1. Plain `ags grep PAT` auto-expands 1-5 hits to complete enclosing
   functions. When output says `read_needed=false`, answer immediately —
   do not issue a follow-up `read`.
2. Batched reads: `ags read a:1-40 b:10-30` in one call.
3. Repo sizing: `ags glob --tree-summary --tokens` (not many shell probes).
4. On 0 hits, read the `probe:` stderr hint before retrying.

Zoom levels: L0 location (`--loc`), L1 snippet (`--snippet`), L2 full
(`--full`), L3 raw (`read --raw`). Start narrow; expand only when needed.

Honesty: trust `tr:true` only when output is truly complete; check
`# cliffs:` (truncation / skipped / timeout notes) before claiming absent
results. Prefer `ags` output over shell pipes; avoid `-l`/`-c` shims only
when you need raw `rg` semantics.
