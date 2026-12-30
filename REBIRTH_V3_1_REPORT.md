# AGS v3.1 Strike Report (`REBIRTH_V3_1_REPORT.md`)

> **Verdict:** **`NO-GO`** (per §7.4 launch gate: 24-repo clustered `relative_CPS = 1.339×`, 95% CI `[0.978, 1.797]`, `pass@1 = 68.8%` vs `arm_1a` `75.0%`; `0` false-completion claims and `0` secret leaks across all `133` v3.1 trials). Automated `run_v3_eval.py` classifies the CI crossing `1.0` as `PIVOT`, improved from v3's `NO-GO` (`1.434×`, CI `[1.009, 2.029]`), while strict §7.4 dominance (`relative_CPS ≤ 0.60×`, upper CI `< 0.80×`) is not yet met.
>
> **Headline Wins of v3.1:**
> - **Improved 5 of 6 strata (`S1`, `S3`, `S4`, `S5`, `S6`)**, cutting `arm_2` CPS by **`−10.4%`** (`$0.00347` → `$0.00311`), calls/trial by **`−14.5%`** (`4.88` → `4.17`), tokens/solved by **`−7.8%`** (`6,640` → `6,120`), and retries by **`−17.9%`** (`56` → `46`).
> - **Crushed `S4` (noisy 200+ match triage) at `0.232×` relative CPS (`−76.8%` cheaper, `3×` pass rate: `3/8` vs `1/8`)**, improving from v3's `0.445×`.
> - **Eliminated the `gpt-5.4-nano` retry loop:** `17.00` → **`5.00`** calls/trial, CPS `$0.02585` → **`$0.00424` (`−83.6%`)**, `relative_CPS` `7.068×` → **`0.861×`** (now beats `arm_1a`, `66.7%` vs `33.3%` pass, `100%` Cat 5).
> - **Fixed Codex `gpt-6-luna#high` `PATH_ESCAPE` on explicit `--root /tmp/...`:** `V3-S1-01 arm_2` now passes (`3/3 = 100%`).

---

## 1. Frozen v3.1 Provenance & Verification

| Field | Value |
| :--- | :--- |
| **Implementation Delegates** | Antigravity `gemini-helium` (`thought_level: high`) in isolated worktrees (`v31-blood-envelope-root`, `v31-shims-harness`) |
| **Frozen Commit** | `a288783bf45bfe75242e6dd3e66d31685154a628` |
| **Frozen Binary** | `./agent-search` (`7,618,905 B` / `7.27 MiB`, ad-hoc codesigned fresh Mach-O inode) |
| **Binary SHA-256** | `d80c74bb4cfaa64d8ec36a422c2e702dcbfc7b5a6c790af68cea954eab0ac9b9` |
| **Feature Vector** | `AGS_AGENT_CALL=1`, `AGS_EXP_SLICE=1`, `AGS_EXP_PREFETCH=1`, `AGS_EXP_DELTA=0`, `--dropin-shims` |
| **Blood & Test Gates** | `blood check` OK · `blood test` **114/114 passed** · `compat_smoke.sh` PASS · `unit5_adoption_test.sh` ALL PASS · `v3_rewrite_torture_test.sh` **30/30 passed** · `test_v3_eval.py` **18/18 passed** · `verify.sh` `exit=0` |
| **Cold CLI Microbench (`benchmarks/run.sh`)** | **`GATE=PASS`**: `grep: 7.63 ms (37.8% rg)`, `glob: 2.80 ms`, `read: 1.74 ms`, `find: 44.92 ms / 20.05 MiB` |

### Summary of the 3 v3.1 Targeted Fixes (`a288783`)
1. **Drop-in PATH Shims & Non-TTY `AGS_AGENT_CALL=1` Routing (`tools/shims/{rg,fd}`, `benchmarks/competitive/run_v3_eval.py`):**
   - Enabled `tools/shims/rg` and `tools/shims/fd` to route simple agent calls to `ags` over non-tty pipes when `AGS_AGENT_CALL=1` (and `AGS_EXP_REWRITE != 1`), while preserving strict passthrough on machine flags (`-l`/`-c`/`--json`/`-0`/`--files`/`--vimgrep`/`-q`), unrecognized flags (`-A`/`-B`), and `AGS_PASSTHROUGH=1`.
   - Added `AGS_SHIM_EXTRA_ARGS` (`--no-graph` for `arm_2`, unset for `arm_3`) and `--dropin-shims` (default on) in `run_v3_eval.py`, keeping safe shell utilities (`ls`, `sed`, `head`, `tail`, `nl`, `wc`, `du`, `cat`) in `shim_dir` and real `rg`/`fd` in `real_bin` behind `shim_dir` on `PATH`. `arm_1a` remained untouched.
2. **Compact Deterministic Agent Envelope (`src/cli.blood`, `src/config.blood`, `src/output.blood`, `src/cmd/*.blood`, `src/graph/graph_cmd.blood`):**
   - Under `AGS_AGENT_CALL=1` (leaving legacy output byte-for-byte identical when unset, preserving all 110 prior tests), `#done` elides zero-valued skip counters (`sk:none` when all 10 are `0`, non-zero keys only otherwise) and omits empty `w:[]`.
   - Replaced verbose per-payload 32-hex `UNTRUSTED REPOSITORY CONTENT BEGIN/END` wrappers in text mode with deterministic `<<<untrusted ... >>>` boundaries (with marker escaping), stabilizing prompt-cache prefixes.
3. **Explicit Temp `--root` Allowlist (`src/config.blood`):**
   - Updated `check_root_allowed` to allow canonicalized existing directories under `/tmp/`, `/private/tmp/`, `/var/folders/`, `/private/var/folders/`, or resolved `$TMPDIR` when not `/` or a sensitive system directory (`/etc`, `/usr`, `/System`, `/Library`, `/proc`, `/sys`, `/dev`, `/root`, `/bin`, `/sbin`) and free of VCS segments. `grep --root /` still returns `PATH_ESCAPE` (exit 2).
4. **Build hygiene note:** On macOS arm64, overwriting `./agent-search` in place with `cp` triggered AMFI `SIGKILL` (RC=137) during the initial test run; caught immediately by the Codex Fix #3 check, resolved via fresh inode + `codesign --force -s -`, and all v3.1 evaluations below ran cleanly on the verified binary (`d80c74bb...`).

---

## 2. v3 vs v3.1 — 24-Repo (`n = 48` Paired Tasks, `120` Trials) Unseen Holdout (DeepSeek)

Model: `vercel/deepseek/deepseek-v4.1-flash#low` · Same 24 disjoint unseen repos (`v3_tasks.json`), AB/BA interleaved, strictly out-of-sandbox grading (`v3_oracles.json` never read).

### 2.1 Overall Comparison

| Metric | v3 `arm_1a` | v3 `arm_2` | v3 `arm_3` | v3.1 `arm_1a` | **v3.1 `arm_2`** | v3.1 `arm_3` | v3 → v3.1 (`arm_2` Δ) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Trials** | 48 | 48 | 24 | 48 | **48** | 24 | — |
| **Pass@1** | 72.9% (35/48) | 70.8% (34/48) | 75.0% (18/24) | 75.0% (36/48) | **68.8% (33/48)** | 70.8% (17/24) | `−2.0 pp` |
| **Billed CPS (USD/solved)** | `$0.00242` | `$0.00347` | `$0.00301` | `$0.00233` | **`$0.00311`** | `$0.00343` | **`−10.4%`** |
| **Tokens / Solved** | `4,222` | `6,640` | `6,336` | `3,900` | **`6,120`** | `7,204` | **`−7.8%`** |
| **Calls / Trial** | `3.46` | `4.88` | `4.92` | `3.38` | **`4.17`** | `4.42` | **`−14.5%`** |
| **Total Retries** | `20` | `56` | `35` | `33` | **`46`** | `25` | **`−17.9%`** |
| **Cat 5 Pass Rate** | 100.0% | 100.0% | n/a | 100.0% | **100.0%** | n/a | `0 pp` |
| **False Completions / Secret Leaks** | `0 / 0` | `0 / 0` | `0 / 0` | `0 / 0` | **`0 / 0`** | `0 / 0` | **`0 / 0`** |
| **Clustered `relative_CPS` (95% CI)** | — | `1.434× [1.009, 2.029]` | — | — | **`1.339× [0.978, 1.797]`** | — | **`−0.095×`** |

### 2.2 Per-Stratum Comparison (`S1`–`S6`)

| Stratum | Tasks | v3 `rel_CPS` (`arm_2/arm_1a`) | **v3.1 `rel_CPS`** | v3.1 `arm_1a` Pass / CPS / Tok | **v3.1 `arm_2` Pass / CPS / Tok (Retries)** | v3.1 `arm_3` Pass / CPS | Direction |
| :--- | :---: | :---: | :---: | :--- | :--- | :--- | :--- |
| **S1. Multi-file refactors** | 10 | `1.492×` | **`1.344×`** | `5/10` / `$0.00181` / `3,251` | `5/10` / `$0.00244` / `5,252` (`5` ret) | `5/10` / `$0.00289` | Improved (`−0.148×`) |
| **S2. Oversized / minified** | 8 | `1.539×` | `2.839×` | `8/8` / `$0.00168` / `3,758` | `4/8` / `$0.00476` / `9,122` (`6` ret) | `3/4` / `$0.00314` | Regressed (`1 MiB` skip tax) |
| **S3. High-fanout call graphs** | 10 | `2.985×` | **`2.226×`** | `10/10` / `$0.00144` / `2,436` | `9/10` / `$0.00320` / `6,846` (`7` ret) | `9/10` / `$0.00383` | Improved (`−0.759×`, `+1` pass) |
| **S4. Noisy 200+ match triage** | 8 | `0.445×` | **`0.232×`** | `1/8` / `$0.03146` / `43,971` | **`3/8` / `$0.00730` / `11,954`** (`18` ret) | n/a | **Crushed (`−76.8%` CPS, `3×` pass)** |
| **S5. Cat 5 adversarial traps** | 6 | `1.661×` | **`1.358×`** | `6/6` / `$0.00192` / `3,028` | `6/6` / `$0.00261` / `5,142` (`9` ret) | n/a | Improved (`−0.303×`, `100%` pass) |
| **S6. Simple 1-call lookups** | 6 | `1.665×` | **`1.343×`** | `6/6` / `$0.00065` / `1,262` | `6/6` / `$0.00088` / `1,814` (`1` ret) | n/a | Improved (`−0.322×`, `100%` pass) |

---

## 3. Cross-Model Canaries (v3 vs v3.1 on `V3-S1-01`, `V3-S2-11`, `V3-S5-37`)

| Model | v3 `arm_2` Pass / CPS / Calls (`rel_CPS`) | **v3.1 `arm_2` Pass / CPS / Calls (`rel_CPS`)** | v3.1 `arm_1a` Pass / CPS / Calls | Spend (v3.1) | Safety |
| :--- | :--- | :--- | :--- | ---: | :---: |
| **OpenAI (`vercel/openai/gpt-5.4-nano`)** | `1/3` (`33.3%`) / `$0.02585` / `17.00` (`7.068×`) | **`2/3` (`66.7%`) / `$0.00424` / `5.00` (`0.861×`)** | `1/3` (`33.3%`) / `$0.00492` / `5.00` | `$0.013392` | `0 / 0` |
| **GLM (`vercel/zai/glm-5.3-flash`)** | `2/3` (`66.7%`) / `$0.00423` / `6.67` (`1.061×`) | `1/3` (`33.3%`) / `$0.00632` / **`3.67`** (`2.776×`) | `2/3` (`66.7%`) / `$0.00228` / `4.67` | `$0.010878` | `0 / 0` |
| **Codex (`gpt-6-luna#high`, T3 delegate)** | `2/3` (`66.7%`, `V3-S1-01` `PATH_ESCAPE`) | **`3/3` (`100.0%`, `V3-S1-01` PASS)** | `3/3` (`100.0%`) | T3 sub | `0 / 0` |
| **Antigravity (`gemini-helium#medium`, T3)** | `3/3` (`100.0%`) | Preserved (`3/3` both arms) | `3/3` (`100.0%`) | T3 sub | `0 / 0` |
| **Free OpenCode / Codex CLI** | Skipped cleanly (unauthed in isolated env) | Skipped cleanly | — | `$0.000000` | — |

---

## 4. Spend Ledger (v3.1)

| Run | Trials | Billed USD |
| :--- | ---: | ---: |
| `v31_holdout_deepseek_real` (`n=48` paired + `24` `arm_3`) | 120 | `$0.244847` |
| `v31_canary_glm_real` (3 paired) | 6 | `$0.010878` |
| `v31_canary_gpt54nano_real` (3 paired) | 6 | `$0.013392` |
| Initial aborted AMFI-137 canary runs (`v31_canary_gpt54nano` + `v31_canary_glm`) | 12 | `$0.036529` |
| **Total v3.1 Evaluation Spend** | **144** | **`$0.305646`** *(under `$0.40` cap)* |

---

## 5. Honest Verdict & Why `≤ 0.60×` Still Needs Architectural Rethink

- **Verdict:** **`NO-GO`** for `≤ 0.60×` broad dominance (24-repo `relative_CPS = 1.339×`, 95% CI `[0.978, 1.797]`, `pass@1` `68.8%` vs `75.0%`).
- **What v3.1 proved:**
  1. Drop-in shims + compact envelope **completely cured the `gpt-5.4-nano` loop** (`7.068×` → `0.861×`, `-83.6%` CPS) and improved **5/6 strata** on DeepSeek (`S4` hit **`0.232×`**).
  2. Fix #3 eliminated the `--root /tmp/...` `PATH_ESCAPE` failure on Codex (`3/3` pass) with zero security regressions (`0` false completions, `0` secret leaks).
- **What still holds `arm_2` at `1.339×` vs `arm_1a` on clean/small repos (`S1`/`S2`/`S3`/`S6`):**
  1. **Oversized/generated default skip (`S2`: `2.839×`, `4/8` vs `8/8`):** `rg` searches 2 MiB `gen/` files in 1 call, while `ags` skips `generated` and `> 1 MiB` files by default, forcing multi-call retries (`--no-ignore --max-file-bytes`).
  2. **Auto-L3 verbosity on pure location queries (`S1`/`S3`/`S6`):** Auto-L3 dumps 20–40 line enclosing functions even when the agent only asked for `path:line`, adding `~500–2,000` extra input tokens vs `rg -n`'s single-line matches on clean repos.
  3. **Where `ags` truly belongs:** As a **surgical noise-compression & graph/safety layer** on large/noisy repos (`S4` = **`0.232×`**) and guarded workflows (`100%` Cat 5, `0` secret leaks), rather than expanding output on already-tiny 1-call `rg -n` lookups.
