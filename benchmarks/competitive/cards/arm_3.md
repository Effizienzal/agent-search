# arm_3 — ags Full Reference (Core + CodeGraph)

## Core search
- `ags grep pat [PATH]` with `-e`, `--patterns-file`, `--loc`, `--counts`, `--type`, and `--limit`.
- Symbol filters: `--symbol-only`, `--exact-symbol NAME`, and `--callers NAME`.
- `ags glob "src/**/*.ts" --tree-summary --tokens --sort size`; graph filters `--has-symbol` and `--imports`.

## Read
- `ags read PATH:A-B` batches ranges; `path:LINE --around N` adds context; `path:LINE --complete-unit` expands to the enclosing unit.
- `--outline` shows structure and `--raw` skips decoration; `path#SYM` resolves symbols with `--signature-only`, `--with-callers`, `--history[=N]`.

## CodeGraph
- `ags graph index` builds or refreshes the index.
- `ags graph symbol NAME` finds definitions; `callers NAME` and `callees NAME` trace edges.
- `ags graph impact TARGET` lists affected nodes and `ags graph path FROM TO` finds a call path; also `imports`, `importers`, and `rebuild`.

## Find and cache
- `ags find words` combines `--name`, `--path`, `--content`, `--changed`, `--has-symbol`, and `--impact-of TARGET`; `cache status` or `clear`.

## Workflow
- Search with grep, verify with graph, then read ranges or complete units using symbol, callers, and callees.
