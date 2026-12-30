# arm_3 — ags Full Reference (Core + CodeGraph)

## Core search
- `ags grep pat [PATH]` with `-e`, `--patterns-file`, `--loc`, `--counts`, `--type`, and `--limit`; pass only one retrieval level.
- Plain `ags grep PAT` auto-expands 1-5 hits to complete enclosing functions. When output has `read_needed=false`, answer immediately — no follow-up `read`.
- On 0 hits, check the `probe:` stderr hint before retrying with a different query.
- Symbol filters: `--symbol-only`, `--exact-symbol NAME`, and `--callers NAME`.
- `ags glob "src/**/*.ts" --tree-summary --tokens --sort size` is the repo-sizing call; text output >50 files includes a `# dirs:` histogram and `total_est_tokens=`. Graph filters: `--has-symbol` and `--imports`.

## Read
- `ags read PATH:A-B` batches ranges: `ags read a:1-40 b:10-30`; `path:LINE --around N` adds context; `path:LINE --complete-unit` expands to the enclosing unit.
- `--outline` shows structure and `--raw` skips decoration; `path#SYM` resolves symbols with `--signature-only`, `--with-callers`, `--history[=N]`.

## CodeGraph
- `ags graph index` builds or refreshes the index.
- `ags graph symbol NAME` finds definitions; `callers NAME` and `callees NAME` trace edges.
- `ags graph impact TARGET` lists affected nodes and `ags graph path FROM TO` finds a call path; also `imports`, `importers`, and `rebuild`.

## Find and cache
- `ags find words` combines `--name`, `--path`, `--content`, `--changed`, `--has-symbol`, and `--impact-of TARGET`; `cache status` or `clear`.

## Workflow
- One-shot: plain grep first; if `read_needed=false`, answer immediately. Otherwise batch reads. Use `glob --tree-summary --tokens` for sizing, graph for verification, and check `probe:` hints on empty results.
