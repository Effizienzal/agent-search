# `agent-search` (`ags`) v2.0 Rebirth — Unit 6 Ablation & Gate Report

Date: `2026-12-30` (UTC)  
Frozen Binary Commit: `9c6d0dcd2f136f69b1b053c8c04600ff9b268a9c` (Units 0–5 verified)  
Frozen Binary SHA-256: `35d655090ffecb1e3bed385b2924d5895e7a6536295788b20d775ddd4c0c0b37` (`7,486,681` bytes)

---

## 1. CLI Microbenchmark Gate (`benchmarks/run.sh`)

```text
GATE=PASS
PROVENANCE=head:fbbd2687 sha256:35d655090ffe timer:hyperfine
CLI=grep:6.27ms(35.9%rg) glob:2.56ms read:1.75ms find:31.83ms/13.77MiB
```

---

## 2. Deterministic Local Ablations (`$0` API)

| Unit | Ablation Check | ON (v2.0 Default) | OFF (Ablated) | Delta / Keep Decision |
| :--- | :--- | :--- | :--- | :--- |
| **Unit 2** (Output caps) | `grep err . --format text` on `repo_truncation` (`T6.3`) | `636 B` (`23 ms`, exit `0`) | `1,335 B` (`--shape none --budget 0`) | **-52.4% bytes** → **KEEP** |
| **Unit 3** (Surface + errors) | Bare `ags MAX_WEBHOOK_RETRIES` on `repo_trivial_const` (`T5.3`) | `[route=grep]`, `142 B`, `15 ms`, exit `0` | `--no-infer`: exit `2` (`INVALID_ARGS`) | Eliminates 1-call lookup retry → **KEEP** |
| **Unit 4** (Lazy graph) | `graph index` / `graph callers OrderLineItem` on `repo_ts_oversized` (`T2.4`) | `429 ms` index / `3 ms` lazy callers (exit `0`/`1`, cliffs reported) | v1.0.3 `16 MiB`: `120,000 ms` timeout (6/6) | **280× faster**, eliminates 120s timeouts → **KEEP** |
| **Unit 5** (Adoption) | `tools/unit5_adoption_test.sh` (shims, hooks, install/uninstall) | 32/32 checks PASS (passthrough byte-for-byte + routed log + clean uninstall) | `AGS_PASSTHROUGH=1` bypasses `ags` | Verified drop-in & reversible → **KEEP** |

---

## 3. Paired Benchmark Gate (`arm_2` v2.0 vs `arm_1a`, `n = 8` stratified cold tasks)

- **Command:**
  `AGS_BIN="$PWD/agent-search" python3 benchmarks/competitive/run_suite.py --tasks T1.1,T1.4,T2.4,T3.1,T4.1,T5.3,T6.2,T6.3 --arms arm_1a,arm_2 --cells cold --runs 1 --concurrency 2 --max-spend-usd 0.12`
- **Additional `arm_3` `T2.4` check:**
  `AGS_BIN="$PWD/agent-search" python3 benchmarks/competitive/run_suite.py --tasks T2.4 --arms arm_3 --cells cold --runs 1 --concurrency 1 --max-spend-usd 0.03`
- **Unit 6 Spend:** `$0.060619` (16 paired trials) + `$0.014836` (`arm_3` `T2.4`) = **`$0.075455`**

### Headline Comparison (Same 8 Stratified Tasks, Cold)

| Metric | `arm_1a` (Unit 6) | `arm_2` v1.0.3 (Unit 1) | `arm_2` v2.0 (Unit 6) | v2.0 vs v1.0.3 | v2.0 vs `arm_1a` |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **Pass Rate** | `7/8` (`87.5%`) | `8/8` (`100.0%`) | **`8/8` (`100.0%`)** | `0.0 pp` | **`+12.5 pp`** |
| **Total Tokens (8 tasks)** | `51,214` | `98,488` | **`55,404`** | **`-43.7%`** | `+8.2%` |
| **Mean / Median Tokens** | `6,402` / `4,907` | `12,311` / `7,119` | **`6,926` / `4,563`** | **`-43.7%` / `-35.9%`** | `+8.2%` / **`-7.0%`** |
| **Tokens / Solved Task** | `7,316` | `12,311` | **`6,926`** | **`-43.7%`** | **`-5.3%`** |
| **Cost / Solved Task** | `$0.004226` | `$0.006127` | **`$0.003879`** | **`-36.7%`** | **`-8.2%`** |
| **Suite Retries (symmetric)** | `7` | `31` | **`19`** | **`-38.7%`** | `+12` |
| **`arm_3` `T2.4` `graph_index_ms`** | N/A | `120,000 ms` (timeout) | **`370 ms` (PASS)** | **`-99.7%`** | `< 500 ms` target met |

### Excess Token Decomposition (`arm_2` v2.0 vs `arm_1a`, `n = 8`)

| Bucket | v1.0.3 Excess | v2.0 Excess | Improvement |
| :--- | ---: | ---: | ---: |
| Retries | `+23,716` | `+6,105` | **`-74.3%`** |
| Oversized output (`>4,800 B`) | `+11,251` | **`-1,124`** | **`-110.0%`** (now below `arm_1a`) |
| Extra calls | `+24,112` | **`-2,714`** | **`-111.3%`** (now below `arm_1a`) |
| Other (residual) | `+10,354` | `+1,923` | **`-81.4%`** |
| **Total Excess** | **`+69,433`** | **`+4,190`** | **`-94.0%`** |

### Paired Hierarchical Bootstrap 95% CI (`n = 8`, `10,000` resamples, `arm_2 - arm_1a`)

- **Mean token delta (`arm_2 - arm_1a`):** `+523.75` tokens, 95% CI `[-1,948.1, +2,371.4]` (spans `0`)
- **Mean cost delta (`arm_2 - arm_1a`):** `+$0.000181`/trial, 95% CI `[-$0.001, +$0.001]` (spans `0`)

---

## 4. Honest §4.4 Verdict: `INCONCLUSIVE` for full `GO` (`PIVOT`-eligible today)

- **What passed:** v2.0 cut excess tokens vs `arm_1a` by **94.0%** (`+69,433 → +4,190`), beat `arm_1a` on **pass rate** (`100%` vs `87.5%`), **median tokens** (`4,563` vs `4,907`), **tokens/solved task** (`6,926` vs `7,316`, `-5.3%`), and **cost/solved task** (`$0.00388` vs `$0.00423`, `-8.2%`), and eliminated `T2.4` graph index timeouts (`370 ms` vs `120,000 ms`). All 4 core units (2, 3, 4, 5) showed positive measured deltas and are kept.
- **What remains for full §4.4 `GO`:** At `n = 8` on 1 model family (constrained by the 87%-left Vercel monthly quota), the 95% CI on `Δcost` spans `0` (`[-$0.001, +$0.001]`), and the 4-family Cross-Model Gate (`≥ 40` paired tasks/family across DeepSeek, Claude, GPT, Gemini) has not yet been run.
