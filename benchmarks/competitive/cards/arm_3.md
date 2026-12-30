# arm_3 — ags Full Reference (Core + CodeGraph)

Use `ags` directly; never call `ls`/`find`/`rg`/`grep`.

## Core search
- Lead with plain `ags grep PAT [PATH]`. 1-5 hits auto-expand to exact enclosing functions; `read_needed=false` → answer immediately, no follow-up `read`.
- Do NOT pass `--loc` or `-n` unless you only want paths; `--loc`/`--snippet`/`--counts` are one level at a time.
- Flags: `-e`, `--patterns-file`, `--type`, `--path GLOB`, `--limit N`, `--scope`, `--filter-kind`.
- On 0 hits, check the `probe:` stderr hint. For `too_large`/`generated` files: `ags grep PAT --no-ignore --max-file-bytes 5000000`.
- Symbol filters: `--symbol-only`, `--exact-symbol NAME`, `--callers NAME`.
- `ags glob "src/**/*.ts" --sort size` appends inline `(NB)` byte sizes.
- `ags glob --tree-summary --tokens` gives directory breakdown, total tokens, and `# largest:` top-5 files + `# total_bytes=` in 1 call. Text >50 files adds `# dirs:` + `total_est_tokens=`. Graph filters: `--has-symbol`, `--imports`.

## Read
- `ags read PATH:A-B` batches ranges: `ags read a:1-40 b:10-30`; `path:LINE --around N` adds context; `--complete-unit` expands to enclosing unit.
- `--outline` shows structure; `--raw` skips decoration; `path#SYM` resolves symbols with `--signature-only`, `--with-callers`, `--history[=N]`.

## CodeGraph
- `ags graph index` builds/refreshes the index.
- `ags graph symbol NAME` finds definitions; `callers NAME` and `callees NAME` trace edges.
- `ags graph impact TARGET` lists affected nodes; `ags graph path FROM TO` finds a call path; also `imports`, `importers`, `rebuild`.

## Find and cache
- `ags find words` combines `--name`, `--path`, `--content`, `--changed`, `--has-symbol`, `--impact-of TARGET`; `cache status` or `clear`.

## Workflow
- One-shot: plain grep first; if `read_needed=false`, answer immediately. Otherwise batch reads. Use `glob --tree-summary --tokens` for repo sizing/largest files, graph to verify, `probe:` hints on empty queries.
