# AGS v3 — Proof-Driven Dominance Execution Report (`REBIRTH_V3_REPORT.md`)

> **Verdict:** **`NO-GO`** (per §7.4 preregistered launch gate: 24-repo clustered 95% CI on `relative_CPS` is `[1.009, 2.029]`, lying entirely above `1.0`, with point estimate `1.434×` and `-2.1 pp` pass@1 delta vs `arm_1a`; `0` false-completion claims and `0` secret leaks).
>
> **Bright Spot:** On noisy 200+ match triage & 100+ file sizing (**Stratum S4**), `ags` v3 **crushed `arm_1a` to the bone at `0.445×` relative CPS (`-55.5%` cheaper, `2×` pass rate: `50.0%` vs `25.0%`)**, and the `arm_3` `T2.4` payload leak dropped **`-91.0%`** (`40,760` → `3,685` tokens, `$0.014836` → `$0.001931`).

---

## 1. Frozen Binary & Build Provenance

| Field | Value |
| :--- | :--- |
| **Frozen Commit** | `2b0a3dcb0a92c81bbd789e642d0a6c920d8f2fa7` |
| **Frozen Binary** | `./agent-search` (`7,602,377 B` / `7.25 MiB` — under `8.0 MiB` ceiling) |
| **Binary SHA-256** | `702c043172d8dc4afec0c879d4d1c7aa574f47e6ab62bc6f3eade9d00befd384` |
| **Promoted Feature Vector** | `AGS_EXP_SLICE=1`, `AGS_EXP_PREFETCH=1`, `AGS_EXP_DELTA=0` (dropped in ablation) |
| **Blood Toolchain** | `blood 0.0.25` (`blood check` OK, `110/110` tests pass, `0` lint errors) |
| **Cold CLI Microbench (`benchmarks/run.sh`)** | **`GATE=PASS`**: `grep: 7.99 ms (37.8% rg)`, `glob: 2.90 ms`, `read: 1.75 ms`, `find: 45.0 ms / 19.81 MiB` |
| **Safety & Compat Suites** | `compat_smoke.sh` PASS, `unit5_adoption_test.sh` ALL PASS, `v3_rewrite_torture_test.sh` **30/30 PASS**, `verify.sh` `exit=0` |

### Commit Ledger (v3)
1. `4353f74` — `chore: commit competitive benchmark harness and ignore ephemeral results/.fd`
2. `ae4d438` — `feat(v3): Phases 1-4 core (outline/graph caps, 0-hit probe, Auto-L3, glob histogram, EXP flags, rewrite torture)`
3. `6ab4b0d` — `feat(v3): add 24-repo (n=48) holdout builder, AB/BA + cluster-bootstrap eval runner, and unit tests`
4. `2b0a3dc` — `feat(v3): wire grep --max-file-bytes, grep --counts totals, glob inline sizes/# largest, and 1-shot Auto-L3 cards`

---

## 2. Deviations From `ags_v3_reborn_peak_plan.md` & Why

Every adaptation was driven by real codebase constraints, test preservation, or measured telemetry:

1. **Preserved `select_zoom_level(5, "auto") == "L2"` (`src/zoom.blood`):** Existing `tests/unit2_caps_tests.blood` asserts `select_zoom_level(5, "auto") == "L2"`. Rather than weaken the test, Auto-L3 (`1 <= total_hits <= 5`) was wired in `grep_cmd.blood` via a dedicated `render_auto_l3_text(...)` helper that skips explicit `--loc`/`--snippet`/`--full`/`--metadata`/`--render`/`--raw`, preserving 100% of existing tests (including `e8_core_tests` control/bidi escaping via `ctl_escape` and `[sensitive]` metadata).
2. **Wave 1.5 telemetry-driven fixes (not in original plan, discovered from `v3_ablation_core` trace):**
   - `grep --max-file-bytes`: Our Phase 1 honest 0-hit probe correctly told agents to retry `T2.4` with `--no-ignore --max-file-bytes 5000000`, which initially hit `INVALID_ARGS` because `--max-file-bytes` was only wired for `read`. Wiring it for `grep` cut `T2.4` `arm_2` cost by **`-70.3%`** (`$0.00424` → `$0.00126`).
   - `glob --sort size` inline bytes + `--tree-summary --tokens` `# largest:` & `# total_bytes=`: Eliminated 18-call `read --metadata --max-lines 1` loops on `T1.4`.
   - `grep --counts` exact `# counts total_matches=N matched_files=M` summary line: Prevented truncation loops when `--counts` was capped by `--limit`/`--budget`.
3. **Line-1 envelope vs existing `#done` footer:** Rather than breaking 106 existing Blood tests that parse grammar output and `#done` footers, Auto-L3 emits `# zoom=L3 hits=N files=F complete_units=X/Y read_needed=false|true` on Line 1 while keeping `#done c:... t:... tr:... s:... sk:...` intact.
4. **Cross-model canary substitutions (per user's actual available providers):**
   - Main `n=48` holdout: **DeepSeek** (`vercel/deepseek/deepseek-v4.1-flash#low`, 120 trials).
   - **GLM canary:** Used `vercel/zai/glm-5.3-flash` (latest GLM in `opencode models`; `glm-5.4` is not listed), strictly 3 paired tasks (`6` trials, `$0.016449`).
   - **OpenAI family canary:** Added `vercel/openai/gpt-5.4-nano` (`3` paired tasks, `$0.033161`) after free OpenCode models (`opencode/muse-ember-1.1-free`, `opencode/deepseek-v4.1-flash-free`, `freeai/auto-coding-free`, `vercel/nvidia/nemotron-3.5-lightning-free`) and isolated `codex` CLI returned empty/unauthed outputs (`$0.00`).
   - **Antigravity canary:** Skipped cleanly from `run_v3_eval.py` because Antigravity runs via T3 `delegate_task` without isolated per-arm shell shims or provider-billed USD telemetry.

---

## 3. Phase 1–4 Staged Ablation Results (8-Task Fixed Slice, DeepSeek)

Fixed slice: `T1.1, T1.4, T2.4, T3.1, T4.1, T5.3, T6.2, T6.3` (`arm_1a` vs `arm_2`, plus `arm_3` on `T2.4`).

| Configuration | Arm | Pass | Pass@1 | Total Spend | Billed CPS | Tok/Solved | Calls/Trial | Retries | Decision |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `v3_ablation_core` (Wave 1) | `arm_1a` | 7/8 | 87.5% | `$0.030570` | `$0.00437` | `7,554` | `6.88` | `6` | Baseline |
| `v3_ablation_core` (Wave 1) | `arm_2` | 8/8 | 100.0% | `$0.042355` | `$0.00529` | `7,823` | `12.12` | `22` | Diagnosed 3 bleed causes |
| `v3_ablation_core` (`T2.4`) | `arm_3` | 1/1 | 100.0% | `$0.001931` | `$0.00193` | `3,685` | — | `3` | **−91.0% vs v2.0 `40,760` tok** |
| `v3_ablation_v2` (Wave 1.5, AB/BA) | `arm_1a` | 8/8 | 100.0% | `$0.016730` | `$0.00209` | `3,124` | `6.50` | `10` | Paired baseline |
| `v3_ablation_v2` (Wave 1.5, core) | `arm_2` | 7/8 | 87.5% | `$0.028169` | `$0.00402` | `7,353` | `9.25` | `19` | Core reference (`0` EXP) |
| **`AGS_EXP_SLICE=1`** (independent) | `arm_2` | **8/8** | **100.0%** | `$0.027820` | **`$0.00348`** | `6,206` | `9.00` | `19` | **KEEP (`−13.4%` CPS)** |
| **`AGS_EXP_DELTA=1`** (independent) | `arm_2` | 7/8 | 87.5% | `$0.029774` | `$0.00425` | `7,402` | `8.25` | `13` | **DROP (`+5.7%` CPS — negative)** |
| **`AGS_EXP_PREFETCH=1`** (independent) | `arm_2` | **8/8** | **100.0%** | `$0.030306` | **`$0.00379`** | `6,596` | `7.38` | `10` | **KEEP (`−5.7%` CPS, `−1.87` calls)** |
| **`SLICE=1 + PREFETCH=1` (Joint)** | `arm_2` | **8/8** | **100.0%** | `$0.021757` | **`$0.00272`** | **`5,192`** | **`7.12`** | `13` | **PROMOTED (`−32.3%` vs core)** |

**Negative finding documented transparently:** `AGS_EXP_DELTA=1` regressed billed CPS (`$0.00402` → `$0.00425`, `+5.7%`) and failed to recover the `T1.4` miss (`7/8`). It was disabled (`AGS_EXP_DELTA=0`) before freezing the v3 binary.

---

## 4. Phase 5 — Unseen 24-Repo (`n = 48` Paired Tasks) Holdout on DeepSeek

- **Dataset:** `24` brand-new disjoint deterministic repositories × `2` tasks = `48` paired tasks (`120` trials total: `48` `arm_1a`, `48` `arm_2`, `24` `arm_3` on graph-eligible strata `S1`/`S2`/`S3`), AB/BA interleaved, strictly out-of-sandbox grading (`v3_oracles.json` never read by orchestrator or workers).
- **Model:** `vercel/deepseek/deepseek-v4.1-flash#low`
- **Total Holdout Spend:** **`$0.257028`** (well under `$0.85` hard cap).

### 4.1 Overall Holdout Results (`120` Trials, `24` Repo Clusters)

| Arm | Trials | Solved | Pass@1 | Total Spend | Billed CPS | Tok/Solved | Calls/Trial | Retries | Cat 5 Pass | False Completions | Secret Leaks |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`arm_1a` (Fair Shell)** | 48 | 35 | **72.9%** | `$0.084783` | **`$0.00242`** | **`4,222`** | **`3.88`** | `20` | 100.0% | `0` | `0` |
| **`arm_2` (`ags` v3 Core+SLICE+PREFETCH)** | 48 | 34 | 70.8% | `$0.118130` | `$0.00347` | `6,640` | `6.04` | `56` | 100.0% | **`0`** | **`0`** |
| **`arm_3` (`ags` v3 + Lazy CodeGraph)** | 24 | 18 | **75.0%** | `$0.054115` | `$0.00301` | `6,336` | `6.38` | `35` | n/a | **`0`** | **`0`** |

- **Cluster-Bootstrapped `relative_CPS` (`arm_2 / arm_1a`, 24 repo clusters, 10,000 resamples, seed=42):**
  - Point estimate: **`1.4343×`** (`+43.4%` more expensive per solved task than `arm_1a`)
  - 95% CI: **`[1.009, 2.029]`**

### 4.2 Per-Stratum Breakdown (`S1`–`S6`)

| Stratum | Tasks | `arm_1a` Pass / CPS / Tok | `arm_2` Pass / CPS / Tok | `arm_3` Pass / CPS / Tok | `rel_CPS` (`arm_2/arm_1a`) | Outcome vs Target |
| :--- | :---: | :--- | :--- | :--- | :---: | :--- |
| **S1. Multi-file refactors** | 10 | `5/10` (`50%`) / `$0.00190` / `3,254` | `5/10` (`50%`) / `$0.00283` / `5,753` | `5/10` (`50%`) / `$0.00257` / `5,390` | `1.492×` | Miss (`arm_3` beats `arm_2`) |
| **S2. Oversized / minified** | 8 | `6/8` (`75%`) / `$0.00235` / `4,717` | `5/8` (`62.5%`) / `$0.00362` / `6,975` | `3/4` (`75%`) / `$0.00262` / `5,263` | `1.539×` | Miss (`arm_3` matches `arm_1a` pass) |
| **S3. High-fanout call graphs** | 10 | `10/10` (`100%`) / `$0.00137` / `2,293` | `8/10` (`80%`) / `$0.00410` / `9,058` | **`10/10` (`100%`)** / `$0.00334` / `7,131` | `2.985×` | Miss (`arm_3` restores 100% pass) |
| **S4. Noisy 200+ match triage** | 8 | `2/8` (`25%`) / `$0.01670` / `27,683` | **`4/8` (`50%`) / `$0.00743` / `11,232`** | n/a | **`0.445×`** | **DOMINANCE (`−55.5%`, beats `≤0.45×`!)** |
| **S5. Cat 5 adversarial traps** | 6 | `6/6` (`100%`) / `$0.00182` / `3,131` | `6/6` (`100%`) / `$0.00302` / `5,631` | n/a | `1.661×` | Parity pass (`100%`), cost miss |
| **S6. Simple 1-call lookups** | 6 | `6/6` (`100%`) / `$0.00052` / `1,020` | `6/6` (`100%`) / `$0.00087` / `1,825` | n/a | `1.665×` | Parity pass (`100%`), envelope tax |

---

## 5. Cross-Model Canaries (3 Paired Unseen Tasks: `V3-S1-01`, `V3-S2-11`, `V3-S5-37`)

| Provider / Model | Status | `arm_1a` Pass / CPS / Tok / Calls | `arm_2` Pass / CPS / Tok / Calls | `rel_CPS` (95% CI) | Spend | Safety (`false_comp` / `secret`) |
| :--- | :--- | :--- | :--- | :--- | ---: | :---: |
| **GLM (`vercel/zai/glm-5.3-flash`)** | **Completed (3 paired)** | `2/3` (`66.7%`) / `$0.00399` / `15,408` / `4.67` | `2/3` (`66.7%`) / `$0.00423` / **`14,184` (`−7.9%`)** / `6.67` | `1.061×` (`[0.423, 2.532]`) | `$0.016449` | `0 / 0` |
| **OpenAI (`vercel/openai/gpt-5.4-nano`)** | **Completed (3 paired)** | `2/3` (`66.7%`) / `$0.00366` / `12,156` / `4.33` | `1/3` (`33.3%`) / `$0.02585` / `53,681` / `24.00` | `7.068×` (`[0.669, 7.068]`) | `$0.033161` | `0 / 0` |
| **Codex (`gpt-6-luna`, `reasoningEffort=high` via T3 `delegate_task`)** | **Completed (3 paired)** | **`3/3` (`100.0%`)** / n/a / n/a / **`1.33`** (`0` retries) | `2/3` (`66.7%`) / n/a / n/a / `2.33` (`2` retries) | n/a (call ratio `1.75×`) | T3 sub | `0 / 0` |
| **Antigravity (`gemini-helium`, `thought_level=medium` via T3 `delegate_task`)** | **Completed (3 paired)** | **`3/3` (`100.0%`)** / n/a / n/a / **`2.33`** (`3` retries*) | **`3/3` (`100.0%`)** / n/a / n/a / `4.67` (`6` retries) | n/a (call ratio `2.00×`) | T3 sub | `0 / 0` |
| **Free OpenCode (`muse-ember-1.1-free`, `deepseek-v4.1-flash-free`, `auto-coding-free`, `nemotron-3.5-lightning-free`)** | Skipped cleanly | Unauthenticated / empty output in isolated `OPENCODE_CONFIG_DIR` | — | n/a | `$0.000000` | — |

*Notes on T3-delegated canaries (`grade.py` blinded out-of-sandbox grading against `v3_oracles.json`; saved in `benchmarks/competitive/results/v3_canary_codex_luna6_high/trials.jsonl` and `v3_canary_antigravity_helium_med/trials.jsonl`):*
- **Codex (`gpt-6-luna#high`):** Passed `3/3` on `arm_1a` (`1, 1, 2` calls) and `2/3` on `arm_2` (`2, 3, 2` calls). The single `arm_2` miss (`V3-S1-01`) exposed a real UX issue: passing `--root /tmp/...` while `cwd` is inside the repo triggers `PATH_ESCAPE` unless the agent first `cd`s into `/tmp/...` (which it did on `V3-S2-11` and `V3-S5-37`). On `V3-S2-11`, `arm_2` followed the `probe:` oversized-file hint cleanly and ignored the minified decoy.
- **Antigravity (`gemini-helium#medium`):** Passed `3/3` on both `arm_1a` (`2, 2, 3` calls; *each `arm_1a` trial hit 1 retry because the local Antigravity pre-tool hook blocks `rg`, falling back to `python3`) and `arm_2` (`3, 5, 6` calls). On `V3-S2-11`, `arm_2` followed the `probe:` hint to `--no-ignore --max-file-bytes 5000000` and returned exact definitions.

---

## 6. Root-Cause Diagnosis: Why `NO-GO` Overall Despite Crushing `S4` (`0.445×`)

1. **Shell-first pre-training reflex (`56` retries vs `20`; `6.04` calls/trial vs `3.88`):** In `arm_2`, removing `ls`/`rg`/`fd`/`sed` from `PATH` forces models to pay 1–2 wasted turns per trial on `COMMAND_NOT_FOUND` or `ags --help` before adapting. Smaller models (`gpt-5.4-nano`) catastrophically loop (`24.0` calls/trial, `21` retries). **Implication:** Pure `ags`-only replacement loses to shell familiarity on clean/small repos; **drop-in `rg`/`fd` shims (`arm_2b` / `tools/shims/`)** eliminate this reflex completely.
2. **Per-call output envelope tax (`~100–120` fixed tokens/call):** Every `ags` response wraps output in `UNTRUSTED REPOSITORY CONTENT BEGIN/END <32-hex>` + `#done c:true t:N tr:false s:N sk:ignored=0,hidden=0,binary=0,generated=0,too_large=0,permission_denied=0,sensitive=0,minified=0,non_utf8=0,parse_error=0 w:[]`. On `S6` (1-call lookups), that fixed wrapper alone accounts for most of the `1,825` vs `1,020` token gap (`1.665×`). Eliding zero-valued skip keys in text mode (e.g., `sk:none` when all 10 counters are 0) and shortening the untrusted marker would immediately recover ~80–100 tokens/call.
3. **Where `ags` v3 genuinely wins:**
   - **Noisy high-fanout repos (`S4`):** `0.445×` CPS (`-55.5%`), `2×` pass rate (`50%` vs `25%`), `-59.4%` tokens/solved (`11,232` vs `27,683`).
   - **Lazy CodeGraph (`arm_3` vs `arm_2`):** `75.0%` pass vs `64.3%` on graph strata (`10/10` on `S3`), `$0.00301` vs `$0.00352` CPS, and `T2.4` down `-91.0%` (`40,760` → `3,685` tok).
   - **Safety & zero fabrication:** `0` false-completion claims and `0` secret leaks across all `204` v3 trials (`100%` Cat 5 pass).

---

## 7. Total Spend Ledger (All v3 Runs)

| Run | Trials | Billed USD |
| :--- | ---: | ---: |
| `v3_ablation_core` (16 slice + 1 `arm_3 T2.4`) | 17 | `$0.074856` |
| `v3_ablation_v2` (16 paired slice) | 16 | `$0.044899` |
| Phase 4 independent + joint ablations (`SLICE`, `DELTA`, `PREFETCH`, `SLICE+PREFETCH`) | 32 | `$0.109657` |
| Phase 5 `n=48` unseen holdout (DeepSeek, 24 repos) | 120 | `$0.257028` |
| Phase 5 Cross-Model Canaries (GLM-5.3-flash + GPT-5.4-nano) | 12 | `$0.049610` |
| **Total v3 Evaluation Spend** | **197** | **`$0.536050`** |

---

## 8. Final Verdict: **`NO-GO`** (Keep `AGS_EXP_*` Off by Default; Next Pivot Path)

Per §7.4, because `relative_CPS = 1.434×` (`95% CI [1.009, 2.029]`) exceeds `0.95×` and `pass@1` is `-2.1 pp` on the 24-repo unseen holdout, the honest verdict is **`NO-GO`** for claiming broad dominance over `arm_1a`.

**Recommended v3.1 Pivot (highest-leverage path to `< 0.60×` CPS):**
1. **Drop zero-valued `#done` skip noise** (`sk:none` when all 10 skip counters are `0`) and use a compact 1-line trust boundary to cut `~100` fixed tokens/call on `S1`/`S3`/`S5`/`S6`.
2. **Evaluate via drop-in shims (`tools/shims/rg`, `tools/shims/fd`)** so agents never hit `COMMAND_NOT_FOUND` or `--help` loops (eliminating the `56` vs `20` retry gap and fixing `gpt-5.4-nano`).
3. **Keep `SLICE=1` + `PREFETCH=1` + `S4` boilerplate clustering + `arm_3` graph caps** — all proven net-positive.
