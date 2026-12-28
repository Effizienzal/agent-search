<img src="assets/icon.svg" width="64" height="64" alt="">

# agent-search

A fast, native, agent-oriented retrieval CLI (`agent-search`, short alias `ags`) built in Blood.

## Build & test

```sh
blood test
blood check
blood lint
blood build agent_search.main -o ./agent-search
ln -sf agent-search ags
```

The compiler and first-party dependencies are pinned in `blood.lock` / `package.lock` to Blood `0.0.25`
(commit `427981f4d5a53da52eaa1f70b75170bd23c2de46`). Package sources use `regex` and `toml` from that release.

## Implemented (core milestone)

- Shared CLI layer: universal flags, per-command validation, `--` separator, TTY-aware default format.
- Config/root layer: `.agent-search.toml` (untrusted repo rules), user config, `AGENT_SEARCH_ROOT`/`AGS_*` env vars,
  root resolution, H2 containment/allowed_roots checks, unified ignore rules (`.gitignore`, `.ignore`,
  `.agent-searchignore`, `.gitattributes`), sensitive-file detection and `skipped_counts`.
- Output layer: deterministic `jsonl` (`v:1`, `schema:"1.0.2"`), `tsv` (with `# meta:` on stderr), and `text`
  (`--render textual|grammar|terminal`) with footers, hints, budget estimation, structured errors and exit codes
  `0`/`1`/`2`, plus untrusted-repository-content markers and control-character escaping.
- `glob`: linear-time glob matcher (`*`, `?`, `**`, `{a,b}`, `[a-z]`, `!`), `--depth`, `--tree-summary`,
  `--exhaustive`, `--sort path|mtime|size|none`, `--metadata`, `--exclude`, `--type`/`--ext`, limits/budgets/timeouts.
- `read`: exact and context-aware Tier-0 boundary recovery, limits/precedence, streaming I/O with whole-file
  BLAKE3, encoding/EOL fidelity (UTF-8/BOM/UTF-16/fallback, binary rejection), `--raw`, batched `--stdin`
  (line selectors and JSONL), `--expect-hash`, and opt-in `--delta-from` with a content-token delta store.

`grep`, `find`, the `cache` command, and Part II (`graph`/`mcp`) are the next milestones; the modules are kept
separate so they plug into the same CLI/config/output/ignore core.
