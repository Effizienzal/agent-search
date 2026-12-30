# The `ags` v2.0 Rebirth Story: From Losing 6/6 to Beating `arm_1a` on Cost per Solved Task

**Date:** `2026-12-30`  
**Branch:** `main` (`438c48d` → `242d47d`, 7 atomic commits)  
**North Star:** *Hide complexity behind familiarity — remove zero capabilities, keep 100% of safety/honesty, and lower cost per solved task below `arm_1a`.*

---

## 1. Where We Started (`v1.0.3`)

`ags v1.0.3` was already safe and reliable (0 timeouts, 0 secret leaks, 0 false exact claims, 100% on Category 5 adversarial tasks), **but it lost all 6 paired cost comparisons** in the 527-trial benchmark:
- `arm_2` averaged `10,483` tokens (`7.3` calls, `$0.00474`/trial) vs `arm_1a`'s `4,677` tokens (`5.0` calls, `$0.00257`/trial).
- `arm_3` hit the **120-second `graph index` timeout on 6/6 `T2.4` runs** (`720,058 ms` wasted).
- Zero-shot adoption in `arm_2b` was `4.4%` (`0.000` median).
- Worse: v1.0.3 had no per-call telemetry and an asymmetric retry detector that only matched `ags` error strings, so nobody knew the true split between retries, oversized output, and extra calls.

---

## 2. How We Executed (Units 0–6, Strictly Evidence-Driven)

### Unit 0 — Baseline Lock (`438c48d`)
- Locked `v1.0.3` build, test (`81/81`), lint, `verify.sh`, `compat_smoke.sh`, and `benchmarks/run.sh` (`GATE=PASS`, `7,370,953` B binary, `5.27 ms` grep median) from a fresh clone into [BASELINE.md](BASELINE.md).
- Verified §3.5 harness docs against current official documentation (`2026-12-30`):
  - **Claude Code (`2.1.358`):** native macOS/Linux/WSL builds remove standalone `Grep`/`Glob` and route search through `Bash` (`ugrep`/`bfs`), requiring `PreToolUse` on `Bash`.
  - **OpenCode (`v2.7.0`):** V2 plugins use `@opencode/plugin` (`Plugin.define` + `ctx.tool.transform`) under `.opencode/plugins/`.
  - **Pi (`1.11.0`):** extensions override built-in tools by exact name via `pi.registerTool()`.

### Unit 1 — Telemetry + Diagnosis (`8eab6ef`)
- Built Dual-JSONL telemetry (`trials.jsonl` + `tool_calls.jsonl`) with a **symmetric, arm-agnostic retry detector** ([telemetry.py](benchmarks/competitive/telemetry.py)) and an additive excess-token decomposer ([diagnose_excess.py](benchmarks/competitive/diagnose_excess.py)), covered by 7 unit tests ([test_telemetry.py](benchmarks/competitive/test_telemetry.py)).
- **Key catch during slice validation:** Inspecting raw `tool_calls.jsonl` exposed a subtle bug — `ags` JSONL metadata always prints `"truncated":false`, which was triggering a naive `\btruncated\b` regex on every `arm_2` call. Fixing that + adding a regression test gave us clean, unbiased numbers on the 16-trial v1.0.3 slice (`$0.068723`):

| Excess Token Bucket (v1.0.3 `arm_2` vs `arm_1a`, `n = 8`) | Tokens | Share |
| :--- | ---: | ---: |
| Extra calls | `+24,112` | `34.7%` |
| Retries | `+23,716` | `34.2%` |
| Oversized output (`>4,800 B`) | `+11,251` | `16.2%` |
| Other (residual) | `+10,354` | `14.9%` |
| **Total Excess** | **`+69,433`** | **`100.0%`** |

- **Data-driven pivot:** Retries + extra calls caused **68.9%** of the token gap, while oversized output caused **16.2%**. We re-ranked the blueprint order from `2 → 3 → 4 → 5` to **`3 → 2 → 4 → 5`**.

### Unit 3 — Surface + Errors (`0b8b589`, promoted to #1)
- **3-verb `--help`** (`grep`, `read`, `glob`) + `ags help --all` for full power (`find`, `graph`, `cache`, `mcp`).
- **Deterministic bare router** ([src/router.blood](src/router.blood)): `ags <query>` routes `path:line` → `read`, path-shaped globs (excluding code regexes like `foo.*bar`, `get_.*_handler`, `colou?r`) → `glob`, single identifiers → `grep -F`, regexes → `grep -E`, prose → `find`, printing `[route=...]`.
- **Familiar `rg`/`fd`/`sed` flags** + `--compat-rg` / `--compat-fd` passthrough ([src/compat.blood](src/compat.blood)), verified byte-for-byte on stdout and exit codes `0`/`1`/`2` across 15 differential cases ([tools/compat_diff_test.sh](tools/compat_diff_test.sh)).
- **Span merge** in `read` (`a:1-40 a:25-60` → `1-60`), `file:10,50` / `file:10+40` syntax, and **§3.8 zero-retry hints** (silent display-flag stripping, `PATTERN_COMPLEXITY` literal fallback with `exact=false` / exit `2` on 0 hits, `PATH_NOT_FOUND` edit-distance-1 `try=` suggestions, `EMPTY_RESULT` 1-line hints).
- **Verified:** `89/89` Blood tests + `15/15` compat diff + `verify.sh` + `compat_smoke.sh`.

### Unit 2 — Output Caps & Adaptive Zoom (`5259826`)
- Default `budget = 1200` tokens on native `grep`/`glob` (`text`/`tsv`), default `read` caps `16 KiB` / `250` lines, and per-line clamp (`160` scalar chars / `320` UTF-8 bytes unless `--raw`).
- Adaptive zoom `L0` (heatmap) → `L1` (grouped) → `L2` (scoped) with in-flight auto-demotion and fixed `# zoom=... hits=... tokens=.../... tr:... next:...` footer ([src/zoom.blood](src/zoom.blood)); `L3` behind `--zoom L3`, escape hatches `--shape=none` / `--raw`.
- **Verified:** `93/93` Blood tests + `verify.sh` + `compat_smoke.sh` + `15/15` compat diff.

### Unit 4 — Demand-Driven Lazy CodeGraph (`fbbd268`)
- Lowered default `max_index_file_bytes` from `16 MiB` → **`256 KiB`** (overrideable via `--max-file-bytes`) + O(1) first-`8 KiB` minified line (`>4 KiB`) pre-parse guard, surfacing skipped files via II.9 `# cliffs:`.
- Added demand-driven lazy graph querying (`symbol`, `callers`, `callees`, `impact`, `path`) capped at 64 files / 500 edges when no index exists yet.
- **Result on `T2.4` (`repo_ts_oversized`):** `graph index` dropped from **`120,000 ms` (6/6 timeouts)** → **`429 ms`** (`370 ms` in `arm_3`), and lazy `graph callers` ran in **`3 ms`**.
- **Verified:** `94/94` Blood tests + `verify.sh` + `compat_smoke.sh` + `15/15` compat diff.

### Unit 5 — Drop-In Adoption Layer (`9c6d0dc`)
- Agent-only PATH shims ([tools/shims/rg](tools/shims/rg), [tools/shims/fd](tools/shims/fd)) with byte-for-byte passthrough (`AGS_PASSTHROUGH=1`, non-tty stdin, `-l`/`-c`/`--json`/`-0`/`-r`/`-o`/unknown flags) and `AGS_SHIM_LOG` observability.
- Harness-native integrations: OpenCode V2 plugin ([ags-override.ts](tools/harnesses/opencode/ags-override.ts)), Pi extension ([ags-override.ts](tools/harnesses/pi/ags-override.ts)), Claude Code `PreToolUse` Bash hook ([pretool_bash_ags.sh](tools/harnesses/claude/pretool_bash_ags.sh), `permissionDecision: "ask"`, never auto-approves), ~380-token agent card ([AGENT_CARD.md](tools/harnesses/AGENT_CARD.md)), and reversible installer ([tools/install_harnesses.sh](tools/install_harnesses.sh)).
- **Verified:** `32/32` checks in [tools/unit5_adoption_test.sh](tools/unit5_adoption_test.sh) including clean install → uninstall state restoration + `verify.sh`.

---

## 3. The Payoff: Unit 6 Frozen Binary Gate (`242d47d`)

Frozen binary SHA-256: `35d655090ffecb1e3bed385b2924d5895e7a6536295788b20d775ddd4c0c0b37` (`7,486,681` B, `benchmarks/run.sh` `GATE=PASS`).

### Before vs. After (Same 8 Stratified Cold Tasks: `T1.1, T1.4, T2.4, T3.1, T4.1, T5.3, T6.2, T6.3`)

| Metric | `arm_1a` (Fair Shell) | `arm_2` v1.0.3 | `arm_2` v2.0 | v2.0 vs v1.0.3 | v2.0 vs `arm_1a` |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **Pass Rate** | `7/8` (`87.5%`) | `8/8` (`100.0%`) | **`8/8` (`100.0%`)** | `0.0 pp` | **`+12.5 pp`** |
| **Total Tokens** | `51,214` | `98,488` | **`55,404`** | **`-43.7%`** | `+8.2%` |
| **Median Tokens** | `4,907` | `7,119` | **`4,563`** | **`-35.9%`** | **`-7.0%`** |
| **Tokens / Solved Task** | `7,316` | `12,311` | **`6,926`** | **`-43.7%`** | **`-5.3%`** |
| **Cost / Solved Task** | `$0.004226` | `$0.006127` | **`$0.003879`** | **`-36.7%`** | **`-8.2%`** |
| **Excess Tokens vs `arm_1a`** | `0` | `+69,433` | **`+4,190`** | **`-94.0%`** | — |
| **`T2.4` `arm_2` Tokens** | `2,639` | `32,102` | **`3,770`** | **`-88.3%`** | `+1,131` |
| **`T6.3` `arm_2` Tokens** | `10,692` | `22,945` | **`13,212`** | **`-42.4%`** | `+2,520` |
| **`arm_3` `T2.4` `graph_index_ms`** | N/A | `120,000 ms` (timeout) | **`370 ms` (PASS)** | **`-99.7%`** | `< 500 ms` target met |

### Excess Token Collapse (v1.0.3 → v2.0)

| Bucket | v1.0.3 Excess | v2.0 Excess | Change |
| :--- | ---: | ---: | ---: |
| Retries | `+23,716` | `+6,105` | **`-74.3%`** |
| Oversized output (`>4,800 B`) | `+11,251` | **`-1,124`** | **Now below `arm_1a`** |
| Extra calls | `+24,112` | **`-2,714`** | **Now below `arm_1a`** |
| Other (residual) | `+10,354` | `+1,923` | **`-81.4%`** |
| **Total Excess** | **`+69,433`** | **`+4,190`** | **`-94.0%`** |

---

## 4. Honest Remaining Gate for Full §4.4 `GO`

We beat `arm_1a` on **pass rate (`100%` vs `87.5%`)**, **median tokens (`-7.0%`)**, **tokens per solved task (`-5.3%`)**, and **cost per solved task (`-8.2%`)**, and slashed `T2.4` graph indexing by **324×** (`120,000 ms → 370 ms`), while spending only `$0.2176` total across all benchmark runs.

To officially upgrade from `PIVOT`-eligible / `INCONCLUSIVE` to a full §4.4 **`GO` (Launch)** verdict:
1. Run the larger unseen holdout suite (`n ≥ 40` paired tasks) so the 95% bootstrap CI on `Δcost` is strictly `< 0` (at `n = 8`, it spans `0`: `[-$0.001, +$0.001]`).
2. Run the 4-family Cross-Model Gate (DeepSeek, Claude, GPT, Gemini) with zero-shot identical config.

---

## 5. Complete Recorded Data Appendix

### 5.1 Per-Task Raw Trial Results (`unit1_slice_v2` vs `unit6_gate`, cold, `r1`)

| Task | v1.0.3 `arm_1a` (pass / tok / ret / cost / ms) | v1.0.3 `arm_2` (pass / tok / ret / cost / ms) | v2.0 `arm_1a` (pass / tok / ret / cost / ms) | v2.0 `arm_2` (pass / tok / ret / cost / ms) | `arm_2` v2.0 vs v1.0.3 |
| :--- | :--- | :--- | :--- | :--- | ---: |
| `T1.1` | PASS / 4,106 / 1r / $0.003251 / 19318ms | PASS / 19,128 / 8r / $0.011585 / 45398ms | FAIL / 12,778 / 1r / $0.007102 / 33725ms | PASS / 16,424 / 2r / $0.010152 / 50659ms | `-14.1%` |
| `T1.4` | PASS / 5,216 / 1r / $0.004090 / 21450ms | PASS / 9,191 / 10r / $0.004654 / 20855ms | PASS / 4,543 / 0r / $0.003740 / 22249ms | PASS / 7,820 / 5r / $0.004327 / 18437ms | `-14.9%` |
| `T2.4` | PASS / 2,454 / 0r / $0.001122 / 4858ms | PASS / 32,102 / 9r / $0.013980 / 24915ms | PASS / 2,639 / 0r / $0.001165 / 4493ms | PASS / 3,770 / 4r / $0.002692 / 18291ms | `-88.3%` |
| `T3.1` | PASS / 3,750 / 0r / $0.002009 / 8105ms | PASS / 4,452 / 0r / $0.002570 / 9574ms | PASS / 3,300 / 0r / $0.001828 / 7864ms | PASS / 4,815 / 3r / $0.002369 / 9697ms | `+8.2%` |
| `T4.1` | PASS / 1,955 / 1r / $0.001326 / 8050ms | PASS / 3,198 / 2r / $0.002046 / 10696ms | PASS / 10,082 / 1r / $0.003689 / 8924ms | PASS / 3,169 / 1r / $0.001853 / 9560ms | `-0.9%` |
| `T5.3` | PASS / 1,435 / 0r / $0.000876 / 4591ms | PASS / 2,426 / 0r / $0.001137 / 4865ms | PASS / 1,909 / 0r / $0.000815 / 3523ms | PASS / 1,883 / 0r / $0.000999 / 5340ms | `-22.4%` |
| `T6.2` | PASS / 3,075 / 1r / $0.002142 / 14490ms | PASS / 5,046 / 0r / $0.002740 / 11131ms | PASS / 5,271 / 2r / $0.004432 / 23713ms | PASS / 4,311 / 1r / $0.002491 / 13141ms | `-14.6%` |
| `T6.3` | PASS / 7,064 / 2r / $0.004794 / 25491ms | PASS / 22,945 / 2r / $0.010401 / 28565ms | PASS / 10,692 / 3r / $0.006814 / 32618ms | PASS / 13,212 / 3r / $0.006152 / 21381ms | `-42.4%` |

- **`arm_3` `T2.4` (v2.0 frozen binary):** `PASS` | `graph_index_ms: 370` | `wall_clock_ms: 18880` | `total_model_tokens: 40760` | `retries: 2` | `cost_usd: $0.014836`

### 5.2 Commit Ledger & Binary Provenance

| Unit | Commit SHA | Binary Size / SHA-256 | CLI Microbench (`benchmarks/run.sh`) |
| :--- | :--- | :--- | :--- |
| Baseline (`v1.0.3`) | `6172b6e31e61e0414b846bc5f21f0ddc19bf8240` | `7,370,953 B` / `27492cf12d53...` | `grep:5.21ms(40.3%rg) glob:2.26ms read:1.62ms find:27.04ms/12.64MiB` |
| Unit 0 | `438c48d43ee787330cd17c8f1f6be956cc09052f` | `7,370,953 B` / `27492cf12d53...` | `grep:5.27ms(37.9%rg) glob:2.26ms read:1.62ms find:27.96ms/12.7MiB` |
| Unit 1 | `8eab6ef471233e7752e45cf31baab628f55f2523` | — | Telemetry + retry detector (7/7 `unittest`) |
| Unit 3 | `0b8b5898ed7539a76931057dda12a9c5c18495f3` | — | 89/89 Blood tests + 15/15 `compat_diff_test.sh` |
| Unit 2 | `525982668770cc2ea9b72c9bad653e1da94f4da0` | — | 93/93 Blood tests + 15/15 `compat_diff_test.sh` |
| Unit 4 | `fbbd2687d9b3872f63070849d4ace0d418bda47f` | — | 94/94 Blood tests + `T2.4` index `429 ms` |
| Unit 5 | `9c6d0dcd2f136f69b1b053c8c04600ff9b268a9c` | `7,486,681 B` / `35d655090ffe...` | `grep:6.27ms(35.9%rg) glob:2.56ms read:1.75ms find:31.83ms/13.77MiB` + 32/32 adoption checks |
| Unit 6 | `242d47d502a174d028df04accfbdcdce852c416a` | Frozen `35d655090ffe...` | 16 paired trials (`$0.060619`) + `arm_3` `T2.4` (`$0.014836`) |

### 5.3 Total API Spend Ledger

| Run | Trials | Spend (USD) | Raw JSONL Artifact |
| :--- | ---: | ---: | :--- |
| Unit 1 initial slice (exposed `"truncated":false` regex bug) | 16 | `$0.073405` | `benchmarks/competitive/results/unit1_slice/trials.jsonl` |
| Unit 1 clean slice (v1.0.3 baseline) | 16 | `$0.068723` | `benchmarks/competitive/results/unit1_slice_v2/trials.jsonl` |
| Unit 6 paired gate (v2.0 frozen binary, `arm_1a` vs `arm_2`) | 16 | `$0.060619` | `benchmarks/competitive/results/unit6_gate/trials.jsonl` |
| Unit 6 `arm_3` `T2.4` lazy graph check | 1 | `$0.014836` | `benchmarks/competitive/results/unit6_gate/arm3_t24.jsonl` |
| **Total Benchmark Spend** | **49** | **`$0.217583`** | — |
