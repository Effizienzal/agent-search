# arm_2 — ags Core Reference (--no-graph)

## Grep
- `ags --no-graph grep pat [PATH]` searches with ignore defaults; `-e PAT` repeats alternatives and `--patterns-file FILE` loads patterns.
- `--loc` returns locations, `--snippet` adds context, and `--counts` gives per-file counts.
- `--filter-kind` and `--scope` narrow results; `--type ts` and `--path GLOB` scope corpus; `--limit N` caps results.

## Glob
- `ags --no-graph glob "src/**/*.ts"` discovers files; `--tree-summary`, `--tokens`, and `--sort size` shape output.

## Read
- `ags --no-graph read PATH:A-B` returns numbered lines; batch several `PATH:A-B` operands in one call.
- `path:LINE --around N` adds context; `path:LINE --complete-unit` expands to the enclosing unit.
- `--outline` shows structure and `--raw` skips decoration; `path#SYM` resolves a symbol and `--history[=N]` surfaces history where available.

## Find and cache
- `ags --no-graph find words` combines `--name`, `--path`, `--content`, `--same-line`, `--changed`, and `--modified-since`.
- `ags --no-graph cache status` or `cache clear` manages the cache.

## Workflow
- Search with grep, locate with glob or find, then read tight ranges or complete units with `--limit` control.
