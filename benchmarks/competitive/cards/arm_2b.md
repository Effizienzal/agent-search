# arm_2b — Combined Tool Reference

## ags core
- `ags --no-graph grep pat` with `-e`, `--patterns-file`, `--loc`, `--snippet`, `--counts`, and `--type`.
- `ags --no-graph glob "src/**/*.ts" --tree-summary --tokens --sort size`.
- `ags --no-graph read PATH:A-B`, `path:LINE --around N`, `--complete-unit`, `path#SYM`, and `--history[=N]`.
- `ags --no-graph find words --name --path --content --same-line --changed --modified-since`; `cache status` or `clear`.

## Shell baseline
- `rg -n -e pat -t ts` and `rg -l` search text; `fd "\.ts$" src -d 2 -t f` finds files.
- `sed -n '40,90p' file`, `nl -ba`, `head -n 60`, and `wc -l` read and size files.
- `git log --oneline -- path`, `git log -L 10,20:file`, and `git blame -L 10,20 file`.

## Native tools
- `Grep` with `pattern`, `path`, `glob`, `type`, and `output_mode`; `Glob` path patterns; `List` directory entries.
- `Read` takes `file_path` with `offset` and `limit`.

## Workflow
- Prefer ags for structured search and ranges; use shell or native tools when direct.
