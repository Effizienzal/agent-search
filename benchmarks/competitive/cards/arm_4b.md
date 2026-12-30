# arm_4b — LSP Tool Reference

## LSP commands
- `python3 lsp_tool.py definition FILE LINE COL --root DIR` jumps from a use site to its definition.
- `python3 lsp_tool.py references FILE LINE COL --root DIR` lists all reference sites.
- `python3 lsp_tool.py document-symbols FILE --root DIR` lists symbols in one file.
- `python3 lsp_tool.py workspace-symbol QUERY --root DIR` searches symbols across the workspace.
- `python3 lsp_tool.py call-hierarchy FILE LINE COL --direction in|out|both --root DIR` shows callers or callees.
- Positions are 1-indexed `LINE` and `COL`; `--root` sets the project root.

## Read
- `Read` returns a file with line numbers; use `offset` and `limit` for precise ranges.
- Read the full definition after `definition` resolves it, and read each referenced site from `references`.
- For large files, page with `offset` and `limit` rather than reading everything.
- Batch independent `Read` calls when inspecting several results.

## Languages
- Supports TypeScript, Python, Go, and Rust via installed language servers.
- Unsupported languages exit with `2` and an unsupported_language message; rely on `Read` for those files.

## Workflow
- Start from a known location or `workspace-symbol` query, resolve definitions and references, then use `call-hierarchy` for callers and callees.
- Gather the definition and relevant call sites with `Read` before answering; confirm imports and types by reading the enclosing range.
- On edit tasks, apply changes and run the project test runner.
- Use document-symbols to list a file outline quickly, call-hierarchy for callers, and Read targeted ranges for details.
