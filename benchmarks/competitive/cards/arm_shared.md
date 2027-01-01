# arm_1a — Shell Reference

## Search and find
- `rg -n pat` prints line numbers; `rg -e pat1 -e pat2` matches alternatives; `rg -t ts` and `rg -g "src/**/*.ts"` scope searches.
- `rg -l` lists files, `rg -c` counts per file, `rg -C 3` adds context, and `rg -i` ignores case.
- `fd "\.ts$" src` finds files; `fd -t f -e go` filters type, `fd -d 2` limits depth, and `fd -H` includes hidden paths.

## Read ranges and sizes
- `sed -n '40,90p' file` prints a range; `nl -ba file | sed -n '40,90p'` numbers lines.
- `head -n 60 file` and `tail -n 40 file` show edges; `wc -l` counts lines; `du -sh dir` summarizes size, and `du -ah dir | sort -h | tail` finds large files.
- Add context with `sed -n "$((line-5)),$((line+25))p" file`.

## Symbols and history
- Search definitions with `rg -n "function name|class Name|def name"` and bare symbols for usages and callers.
- `git log --oneline -- path` lists path commits; `git log -L 10,20:file` traces lines; `git blame -L 10,20 file` attributes them.
- `git log -S text -- path` finds commits adding or removing text; `git show SHA` inspects changes.

## Workflow
- Locate with rg or fd and read a tight sed or nl range.
