# arm_2 — ags Core Reference (--no-graph)

## Grep
- `ags --no-graph grep pat [PATH]` searches with ignore defaults; `-e PAT` repeats alternatives and `--patterns-file FILE` loads patterns.
- Plain `ags grep PAT` auto-expands 1-5 hits to complete enclosing functions: if output says `read_needed=false`, answer immediately with no follow-up `read`.
- `--loc` returns locations, `--snippet` adds context, and `--counts` gives per-file counts; pass only one level at a time.
- `--filter-kind` and `--scope` narrow results; `--type ts` and `--path GLOB` scope corpus; `--limit N` caps results.
- On 0 hits, read the `probe:` stderr hint before changing the query.

## Glob
- `ags --no-graph glob "src/**/*.ts"` discovers files; `--tree-summary --tokens` gives per-directory sizing, and `--sort size` orders rows.
- Text-mode globs with >50 matches also print a `# dirs:` histogram (top dirs + `total_est_tokens=`) before `#done`.

## Read
- `ags --no-graph read PATH:A-B` returns numbered lines; batch several ranges in one call: `ags read a:1-40 b:10-30`.
- `path:LINE --around N` adds context; `path:LINE --complete-unit` expands to the enclosing unit.
- `--outline` shows structure and `--raw` skips decoration; `path#SYM` resolves a symbol and `--history[=N]` surfaces history where available.

## Find and cache
- `ags --no-graph find words` combines `--name`, `--path`, `--content`, `--same-line`, `--changed`, and `--modified-since`.
- `ags --no-graph cache status` or `cache clear` manages the cache.

## Workflow
- One-shot: grep plain first and trust `read_needed=false` when present; otherwise batch reads. Use `ags glob --tree-summary --tokens` for repo sizing rather than shell probes.
