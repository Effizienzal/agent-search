# Authorship

*Last updated: 2026-12-30*

This file documents the **human creative contribution** behind agent-search.
Copyright protection for AI-assisted works depends on human authorship and
jurisdiction-specific originality standards; this record distinguishes human
architecture, selection, arrangement, judgment, and direction from
machine-assisted implementation. See [Why This File Exists](#why-this-file-exists).

## Human Author

**Effizienzal** — Architecture, design, product decisions, and creative direction.
Contact: via GitHub (@Effizienzal)

## Decisions

Significant human-made decisions and the reasoning behind them. (Evidence:
ADRs, design docs, commit history.)

- Built as a native, offline-by-default CLI in Blood, pinning the exact
  pre-alpha compiler (`0.0.25`) and dependency hashes in `blood.lock`, despite
  the toolchain risk that choice carries.
- Locked `--render` to `grammar` (decision E1, 2026-12-28):
  benchmark evidence (`benchmarks/`) showed grammar at 8,405 bytes / 1.00
  pass rate versus `textual` and `terminal`, and the lock is enforced by
  `tools/verify.sh`.
- Set the output contract: wire schema `"1.0.2"`, exit codes `0`/`1`/`2`, and
  deterministic formats (text/tsv/jsonl).
- Chose ignore and security defaults: respects `.gitignore`/`.ignore`/
  `.agent-searchignore`/`.gitattributes`, VCS internals, vendor/build/
  lockfiles, generated, and sensitive-file skips by default; repository text
  is fenced with `UNTRUSTED` markers for agents.
- Split core commands (`grep`/`glob`/`read`/`find`/`cache`) from the
  `[optional]` `graph` CodeGraph and `[optional]` `mcp` wrapper.
- Shipped zero-Node, checksum-verified `install.sh`/`install.ps1` installers
  with harness setup support in the installers.
- Tier-1 language support for TypeScript/JavaScript, Python, Go, and Rust;
  other extensions (including `.blood`) are lexical-only.

## Exercise of Judgment

Where human judgment shaped, rejected, or refined the work — selection among
alternatives, tradeoffs accepted, AI output overridden, quality bars enforced.

- Rejected the `textual`/`terminal` render styles on token and pass-rate
  evidence rather than preference alone (E1 benchmarks in `benchmarks/`).
- Enforced quality bars mechanically: gates in `tools/verify.sh` (README
  wording, lockfile hash sync, installer drift, test-fixture escaping)
  reject drift that prose review alone missed.
- Kept `find` explicitly provisional and made unresolved graph edges visible
  as `# cliffs:` instead of presenting best-effort results as certain.
- Recorded locked overrides alongside their benchmark evidence so
  documentation, `--help`, and behaviour stay aligned.

## Goal Setting & Direction

The problem being solved, the intended users, the goals, and the non-goals that
steered the project. Generated output was produced in service of these
human-set goals.

Problem: coding agents burn context on noisy, oversized, or unsafe
repository retrieval, and need compact, deterministic, machine-readable
results they can trust as data rather than instructions.

Intended users: AI coding agents (and the humans operating them across
harnesses such as OpenCode, Claude Code, Antigravity, Hermes, and Pi).

Goals: fast native performance, offline-by-default operation with no
telemetry, token-compact grammar output, and explicit honesty about skips,
caps, and unresolved edges.

Non-goals: `ags` is not an LLM or embeddings database, has no cloud
indexing, vector store, or hidden ranking (outside the provisional `find`
heuristics), is not a compiler/LSP replacement, and is not an auto-editor.

## Art Direction

Visual identity, design system, UX patterns, tone, and aesthetic choices —
human-authored selection and arrangement.

- The compact `grammar` output voice (`@path:line`, `=snippet`, `#done ...`)
  and its text/tsv/jsonl rendering rules were human-selected and arranged for
  agent consumption, locked by the E1 decision.
- Agent-first UX patterns: context-aware `read` (`--complete-unit`/`--around`),
  batched and stdin reads, protective `UNTRUSTED` fencing, and explicit
  exit-code semantics distinguishing empty results from resource-cap stops.
- Visual identity and tone: `assets/icon.svg` mark and terse, honesty-first
  documentation (provisional/`[optional]` labels, caveats, and state what
  was skipped) rather than marketing copy.

## AI Implementation

Code implementation was assisted by **OpenCode and Antigravity (orchestrated
via T3 Code)**. The AI generated syntax, function bodies, and boilerplate
under human architectural direction and iterative review. The human author
provided specifications, constraints, and benchmark evidence, review and
refinement, and all debugging and integration decisions; quality gates in
`tools/verify.sh` were used to verify output rather than accepting it
blindly. Development session logs are retained locally as contemporaneous
evidence of the creative direction process.

## Legal & Copyright

Architecture and design copyright (c) 2026-present Effizienzal.

Implementation was assisted by AI coding tools under human direction, review,
and integration. Provider output terms are recorded for transparency but are
not treated as a substitute for source provenance, license-compatibility
review, or human authorship documentation:

Jurisdiction note: the author operates across multiple jurisdictions. This
record is written to the strictest applicable standard — demonstrable human
creative control (selection, arrangement, and substantial modification) is
documented concretely, consistent with the US human-authorship position on
AI-assisted works and with the EU "own intellectual creation" standard.
This file is a factual authorship record, not legal advice.

The project does not intentionally vendor GPL, AGPL, or LGPL code, and
AI-generated output is reviewed as source code — not pasted blindly — to avoid
reproducing public code without compatible licensing and required notices.

## Why This File Exists

Copyright protection for AI-assisted works depends on human authorship and
jurisdiction-specific originality standards. This file documents the human
creative process behind agent-search so the project can distinguish human
architecture, selection, arrangement, and review from machine-assisted
implementation details — and so that authorship can be evidenced if ever
questioned.
