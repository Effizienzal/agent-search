# arm_2 — ags Core Reference (--no-graph)

Use `ags` directly; do not waste turns calling `ls`/`find`/`rg`/`grep`.

## Grep
- Lead with plain `ags grep PAT [PATH]`. 1-5 hits auto-expand to exact enclosing functions; if output says `read_needed=false`, answer immediately — no follow-up `read`.
- Do NOT pass `--loc` or `-n` unless you only want paths. `--loc`/`--snippet`/`--counts` are one level at a time.
- `-e PAT` repeats alternatives; `--patterns-file FILE` loads patterns.
- `--filter-kind`, `--scope`, `--type ts`, `--path GLOB`, `--limit N` narrow results.
- On 0 hits, read the `probe:` stderr hint. For oversized/generated files when `probe:` reports `too_large`/`generated`: `ags grep PAT --no-ignore --max-file-bytes 5000000`.

## Glob
- `ags glob "src/**/*.ts"` discovers files; `--sort size` appends inline `(NB)` sizes.
- `ags glob --tree-summary --tokens` gives directory breakdown, total estimated tokens, and `# largest:` top-5 files + `# total_bytes=` in 1 call.
- Text globs with >50 matches also print a `# dirs:` histogram (top dirs + `total_est_tokens=`) before `#done`.

## Read, find, cache
- `ags read PATH:A-B` returns numbered lines; batch ranges in one call: `ags read a:1-40 b:10-30`.
- `path:LINE --around N` adds context; `--complete-unit` expands to the enclosing unit; `--outline` shows structure, `--raw` skips decoration; `path#SYM` resolves a symbol; `--history[=N]` surfaces history.
- `ags find words` combines `--name`, `--path`, `--content`, `--same-line`, `--changed`, `--modified-since`.
- `ags cache status` or `cache clear` manages the cache.

## Workflow
- One-shot: plain grep first and trust `read_needed=false`; otherwise batch reads. Use `ags glob --tree-summary --tokens` for repo sizing and largest files rather than shell probes.
