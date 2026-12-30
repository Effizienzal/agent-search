# arm_1b — Harness Native Tool Reference

## Grep
- `Grep` takes a regex `pattern` with optional `path`, `glob`, and `type`.
- `output_mode` selects `content` (default, with line numbers), `files_with_matches`, or `count`.
- `-n` shows line numbers, `-i` ignores case, and `-A`, `-B`, `-C` add context lines; `head_limit` caps results.
- Scope with `glob: "*.ts"` for path patterns or `type: "go"` for a language.

## Glob
- `Glob` lists paths by pattern, for example `**/*.ts` or `src/**/*.py`.
- Provide `path` to anchor under a directory and sort by modification when freshness matters.

## Read
- `Read` returns a file with line numbers; pass `offset` and `limit` for a precise range.
- Call `Read` on several files in parallel when triaging and keep ranges tight around hits.
- Re-read around a hit to capture the whole function or block before reasoning; page large files with `offset` and `limit`.

## List
- `List` shows directory entries; use it to confirm layout before globbing, then run tests after edits.

## Workflow
- Start broad with `Glob` or `Grep` at `files_with_matches` level, then switch to content mode and `Read` ranges.
- Search symbol names for definitions and call sites; keep outputs small and run tests after edits.
- Use `multiline: true` for cross-line patterns, prefer `files_with_matches` for triage, and verify edits by reading changed lines.
