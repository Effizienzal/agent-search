---
name: ags
description: Fast reference for agent-search (ags) — replacing rg/grep/fd/find/ls/cat/head/tail/sed, batch reads, delta reads, CodeGraph, and II.6 cross-command flags.
---

# `ags` (`agent-search`)

## Pick the right command
| Instead of | Use |
|---|---|
| `rg` / `grep` | `ags grep PAT [--loc\|--snippet\|--full] [--scope] [--kind] [--counts] [PATH...]` |
| `ls` / `fd` / `find` | `ags glob PAT [--depth N..M] [--tree-summary] [--metadata]` |
| `cat` / `head` / `tail` / `sed -n` | `ags read PATH:A-B [PATH2:C-D ...] [--around N\|--complete-unit]` |
| Concept / predicate search | `ags find WORDS [--name GLOB --path GLOB --content PAT --modified-since SPEC --changed]` |
| Call graph / impact | `ags graph symbol\|callers\|callees\|impact\|imports\|importers\|hierarchy\|path SYM` |

## Flag traps (verified against `usage.jsonl`)
- `find` flags take values: `--name GLOB`, `--path GLOB`, `--content PAT`, `--modified-since SPEC`; `--changed` is boolean. Never pass bare `--name --path --content`.
- `grep --scope` is a **boolean flag** annotating the enclosing scope; it does not take a pattern/path. Restrict files with positional `PATH...` or `--path GLOB`.
- `grep` always prints line numbers; there is no `-n`. Short flags cannot be combined: use `-E`, `-i`, `-F` separately.

## 1-shot patterns
- Batch read: `ags read a.ts:10-40 b.ts:5-25`
- Complete enclosing unit: `ags read path/to/file.ts:42 --complete-unit` (`:LINE` required; mutually exclusive with `--around`)
- Call-chain lookup: `ags graph callers <symbol>` (instead of multi-hop grep loops)

## Defaults & rules
- Start narrow: `--loc` (coords only) → `--snippet` (± `--snippet-lines 0..2`) → `--full` (enclosing unit).
- Also: `ags read --stdin`; extras `--metadata`, `--delta-from <delta_token>`, `--expect-hash b3:...`, `--format tsv|jsonl`.
- Exit codes: `0` found/ok · `1` exhaustive zero · `2` error (on `stderr`). Footer: `#done c:<done> t:<total|?> tr:<trunc> s:<shown> sk:... w:[...]`.

## CodeGraph & cross-command flags (Part II)
- Index: `ags graph index` (`rebuild`, `--inferred`, `--graph-sync auto|strict|off`).
- Query flags: `--depth N`, `--min-confidence ast|type_hint|heuristic|inferred`, `--all-matches`, `--rank ppr --seed s1,s2`.
- `grep`: `--symbol-only | --exact-symbol NAME | --callers NAME | --callees NAME`
- `glob`: `--has-symbol NAME | --imports FILE | --imported-by FILE | --orphans`
- `read`: `path#symbol | --symbol NAME [--signature-only] [--with-callers] [--with-callees]`
- `find`: `--has-symbol NAME | --impact-of TARGET | --reachable-from TARGET`
