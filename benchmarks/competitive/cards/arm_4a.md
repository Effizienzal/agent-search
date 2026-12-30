# arm_4a — Structural CLI Reference

## Text search and files
- `rg -n pat` prints lines; `rg -e pat1 -e pat2` matches alternatives; `rg -t ts` and `rg -g "src/**/*.ts"` scope searches.
- `fd "\.ts$" src -d 2 -t f -e ts` finds files; `fd -H` includes hidden paths.

## Structural search with sg
- `sg --pattern 'function $F($$$) { $$$ }' --lang ts src` matches syntax, not text.
- Use `$A` for one node and `$$$ARGS` for many; match calls with `sg --pattern '$OBJ.$METHOD($$$)' --lang ts`.
- Use `sg --lang py --pattern 'def $F($$$): $$$' src` scopes by language and `--json` yields matches.
- Prefer sg for definitions, declarations, and call shapes that regexes approximate poorly.

## Read ranges and sizes
- `sed -n '40,90p' file` prints lines; `nl -ba file | sed -n '40,90p'` numbers them.
- `head -n 60`, `tail -n 40`, `wc -l`, and `du -sh dir` inspect edges, lines, and size.

## History
- `git log --oneline -- path`, `git log -L 10,20:file`, and `git blame -L 10,20 file`.
- `git log -S text -- path` finds introducing or removing commits and `git show SHA` inspects changes.

## Workflow
- Use sg for structure, rg for literals, and fd with sed for discovery and ranges.
