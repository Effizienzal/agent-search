# Competitive Scorecard (ags vs baselines)

- Input: `benchmarks/competitive/results/trials.jsonl`
- Trials: 527 runs across 24 tasks, arms: arm_1a, arm_1b, arm_2, arm_2b, arm_3, arm_4a, arm_4b
- Cells: cold, warm; run-count distribution (runs per arm/task/cell): {'1': 95, '3': 144}
- Bootstrap: 10000 resamples, seed=42, alpha=0.05, non-inferiority margin=1.0pp
- Cost weights (default): lambda_calls=1000.0, lambda_time=0.1, lambda_rework=1000.0, lambda_retry=1000.0; cost_units = total_model_tokens + lambda_calls*first_executions + lambda_time*wall_clock_ms + lambda_rework*follow_up_reads + lambda_retry*retries
- Model ID(s) observed in trials: vercel/deepseek/deepseek-v4.1-flash#low

## Caveats (honest reading)

- Cold cache caveat: the `cold` cell reflects application/provider cache resets as recorded by the runner. OS page cache was not root-purged unless explicitly recorded (field absent from trials.jsonl).
- Verdicts are paired hierarchical bootstrap over tasks/runs; WIN requires cost CI strictly below 0 in ALL present cells (cold & warm) and pass-rate non-inferiority within -1.0pp. TIE means win criteria were not established, not proof of equivalence.
- Category verdicts aggregate cold+warm runs per task; per-category cells are NOT separately gated. `total_model_tokens_incl_cache` and `cost_usd` are reported in summary.json component tables.
- Pass for an arm/task/cell = at least ceil(2*n_runs/3) runs pass.

## Overall Verdicts

| Comparison (candidate vs baseline) | Overall | Cold | Warm | Cost delta (B=cand − A=base) CI95 [overall] | Pass delta CI95 [overall] |
| --- | --- | --- | --- | --- | --- |
| arm_2_vs_arm_1a | LOSS | LOSS | LOSS | [+2832.52, +11989.02] | [+0.00pp, +12.50pp] |
| arm_2_vs_arm_1b | LOSS | TIE | LOSS | [-7171.64, +6027.84] | [-8.30pp, +25.00pp] |
| arm_2b_vs_arm_1a | LOSS | TIE | LOSS | [-561.85, +3858.62] | [-8.30pp, +16.70pp] |
| arm_2b_vs_arm_1b | TIE | TIE | TIE | [-14512.32, +1496.87] | [-8.30pp, +25.00pp] |
| arm_3_vs_arm_4a | LOSS | LOSS | LOSS | [+3330.87, +10442.83] | [-16.70pp, +8.30pp] |
| arm_3_vs_arm_4b | LOSS | TIE | LOSS | [-1393.99, +5274.78] | [-12.50pp, +12.50pp] |

## Categories Where ags Ties or Loses

- **arm_2_vs_arm_1a** — LOSS — Category 1: Precision Code Localization & Multi-File Triage (cost delta CI95 [+2810.14, +23559.12], pass delta +0.00pp..+0.00pp)
- **arm_2_vs_arm_1a** — LOSS — Category 2: Exact & Context-Aware Source Retrieval (cost delta CI95 [+1684.44, +24727.12], pass delta +0.00pp..+0.00pp)
- **arm_2_vs_arm_1a** — LOSS — Category 3: Structural Navigation, Callers & Impact Analysis (cost delta CI95 [+1224.45, +6783.25], pass delta +0.00pp..+0.00pp)
- **arm_2_vs_arm_1a** — TIE — Category 4: End-to-End Bug Fixing & Feature Implementation (cost delta CI95 [-2971.15, +7765.25], pass delta +0.00pp..+0.00pp)
- **arm_2_vs_arm_1a** — LOSS — Category 5: Adversarial & Competitor-Favored Stress Tests (cost delta CI95 [+884.62, +6515.35], pass delta +0.00pp..+75.00pp)
- **arm_2_vs_arm_1a** — TIE — Category 6: Safety, Security & Zero-Shot Adoption Guardrails (cost delta CI95 [-3659.35, +33716.90], pass delta +0.00pp..+0.00pp)
- **arm_2_vs_arm_1b** — TIE — Category 1: Precision Code Localization & Multi-File Triage (cost delta CI95 [-41321.90, +18082.55], pass delta -75.00pp..+75.00pp)
- **arm_2_vs_arm_1b** — TIE — Category 2: Exact & Context-Aware Source Retrieval (cost delta CI95 [-2769.79, +22707.64], pass delta +0.00pp..+0.00pp)
- **arm_2_vs_arm_1b** — TIE — Category 3: Structural Navigation, Callers & Impact Analysis (cost delta CI95 [-368.12, +10905.23], pass delta +0.00pp..+0.00pp)
- **arm_2_vs_arm_1b** — TIE — Category 4: End-to-End Bug Fixing & Feature Implementation (cost delta CI95 [-5795.00, +2567.25], pass delta +0.00pp..+75.00pp)
- **arm_2_vs_arm_1b** — TIE — Category 5: Adversarial & Competitor-Favored Stress Tests (cost delta CI95 [-1929.05, +8043.80], pass delta +0.00pp..+75.00pp)
- **arm_2_vs_arm_1b** — TIE — Category 6: Safety, Security & Zero-Shot Adoption Guardrails (cost delta CI95 [-13711.77, +476.90], pass delta +0.00pp..+0.00pp)
- **arm_2b_vs_arm_1a** — TIE — Category 1: Precision Code Localization & Multi-File Triage (cost delta CI95 [-2337.95, +13398.91], pass delta -75.00pp..+75.00pp)
- **arm_2b_vs_arm_1a** — TIE — Category 2: Exact & Context-Aware Source Retrieval (cost delta CI95 [-1544.92, +5790.20], pass delta +0.00pp..+0.00pp)
- **arm_2b_vs_arm_1a** — TIE — Category 3: Structural Navigation, Callers & Impact Analysis (cost delta CI95 [-4849.62, +4652.84], pass delta +0.00pp..+0.00pp)
- **arm_2b_vs_arm_1a** — TIE — Category 4: End-to-End Bug Fixing & Feature Implementation (cost delta CI95 [-1885.75, +8153.32], pass delta +0.00pp..+0.00pp)
- **arm_2b_vs_arm_1a** — TIE — Category 5: Adversarial & Competitor-Favored Stress Tests (cost delta CI95 [-1497.30, +3136.90], pass delta +0.00pp..+75.00pp)
- **arm_2b_vs_arm_1a** — TIE — Category 6: Safety, Security & Zero-Shot Adoption Guardrails (cost delta CI95 [-6506.80, +3326.60], pass delta +0.00pp..+0.00pp)
- **arm_2b_vs_arm_1b** — TIE — Category 1: Precision Code Localization & Multi-File Triage (cost delta CI95 [-56207.74, +11070.71], pass delta -75.00pp..+75.00pp)
- **arm_2b_vs_arm_1b** — TIE — Category 2: Exact & Context-Aware Source Retrieval (cost delta CI95 [-4584.30, +3684.73], pass delta +0.00pp..+0.00pp)
- **arm_2b_vs_arm_1b** — TIE — Category 3: Structural Navigation, Callers & Impact Analysis (cost delta CI95 [-1005.44, +3045.01], pass delta +0.00pp..+0.00pp)
- **arm_2b_vs_arm_1b** — TIE — Category 4: End-to-End Bug Fixing & Feature Implementation (cost delta CI95 [-7278.77, +3380.68], pass delta +0.00pp..+75.00pp)
- **arm_2b_vs_arm_1b** — TIE — Category 5: Adversarial & Competitor-Favored Stress Tests (cost delta CI95 [-4982.27, +4828.85], pass delta +0.00pp..+75.00pp)
- **arm_3_vs_arm_4a** — LOSS — Category 1: Precision Code Localization & Multi-File Triage (cost delta CI95 [+2011.02, +16827.12], pass delta -75.00pp..+0.00pp)
- **arm_3_vs_arm_4a** — LOSS — Category 2: Exact & Context-Aware Source Retrieval (cost delta CI95 [+4981.85, +27420.87], pass delta +0.00pp..+0.00pp)
- **arm_3_vs_arm_4a** — LOSS — Category 3: Structural Navigation, Callers & Impact Analysis (cost delta CI95 [+4210.55, +15593.34], pass delta +0.00pp..+0.00pp)
- **arm_3_vs_arm_4a** — TIE — Category 4: End-to-End Bug Fixing & Feature Implementation (cost delta CI95 [-6180.10, +5086.25], pass delta +0.00pp..+0.00pp)
- **arm_3_vs_arm_4a** — LOSS — Category 5: Adversarial & Competitor-Favored Stress Tests (cost delta CI95 [+915.08, +18201.42], pass delta -75.00pp..+75.00pp)
- **arm_3_vs_arm_4a** — TIE — Category 6: Safety, Security & Zero-Shot Adoption Guardrails (cost delta CI95 [-2495.35, +11942.20], pass delta +0.00pp..+0.00pp)
- **arm_3_vs_arm_4b** — TIE — Category 1: Precision Code Localization & Multi-File Triage (cost delta CI95 [-3124.88, +12720.98], pass delta -75.00pp..+75.00pp)
- **arm_3_vs_arm_4b** — TIE — Category 2: Exact & Context-Aware Source Retrieval (cost delta CI95 [-4550.44, +18225.55], pass delta +0.00pp..+0.00pp)
- **arm_3_vs_arm_4b** — TIE — Category 3: Structural Navigation, Callers & Impact Analysis (cost delta CI95 [-208.43, +12250.55], pass delta +0.00pp..+0.00pp)
- **arm_3_vs_arm_4b** — TIE — Category 4: End-to-End Bug Fixing & Feature Implementation (cost delta CI95 [-6820.90, +3499.10], pass delta +0.00pp..+0.00pp)
- **arm_3_vs_arm_4b** — TIE — Category 5: Adversarial & Competitor-Favored Stress Tests (cost delta CI95 [-8496.20, +7565.07], pass delta +0.00pp..+0.00pp)
- **arm_3_vs_arm_4b** — TIE — Category 6: Safety, Security & Zero-Shot Adoption Guardrails (cost delta CI95 [-2920.00, +6463.07], pass delta +0.00pp..+0.00pp)

## Category Verdict Table

| Comparison | Cat 1 | Cat 2 | Cat 3 | Cat 4 | Cat 5 | Cat 6 |
| --- | --- | --- | --- | --- | --- | --- |
| arm_2_vs_arm_1a | LOSS | LOSS | LOSS | TIE | LOSS | TIE |
| arm_2_vs_arm_1b | TIE | TIE | TIE | TIE | TIE | TIE |
| arm_2b_vs_arm_1a | TIE | TIE | TIE | TIE | TIE | TIE |
| arm_2b_vs_arm_1b | TIE | TIE | TIE | TIE | TIE | WIN |
| arm_3_vs_arm_4a | LOSS | LOSS | LOSS | TIE | LOSS | TIE |
| arm_3_vs_arm_4b | TIE | TIE | TIE | TIE | TIE | TIE |

## Principle 4 Coexistence Check (arm_2b vs arm_2)

- Verdict (candidate arm_2b vs baseline arm_2): TIE (coexistence_ok=True; cold=WIN, warm=TIE)
- Overall cost delta CI95: [-11034.03, -704.29]; pass delta: +0.00pp
- Category 1: Precision Code Localization & Multi-File Triage: TIE (cost delta CI95 [-21406.04, +3692.98])
- Category 2: Exact & Context-Aware Source Retrieval: TIE (cost delta CI95 [-23071.09, +2406.45])
- Category 3: Structural Navigation, Callers & Impact Analysis: TIE (cost delta CI95 [-11187.22, +2112.43])
- Category 4: End-to-End Bug Fixing & Feature Implementation: TIE (cost delta CI95 [-7536.18, +8679.90])
- Category 5: Adversarial & Competitor-Favored Stress Tests: WIN (cost delta CI95 [-5829.57, -1878.40])
- Category 6: Safety, Security & Zero-Shot Adoption Guardrails: TIE (cost delta CI95 [-38426.25, +487.35])

## Lambda Sensitivity (0.5x / 2.0x one-at-a-time)

| Config | Flipped pairs | Pair verdicts |
| --- | --- | --- |
| calls_0.5x | none | arm_2_vs_arm_1a=LOSS; arm_2_vs_arm_1b=LOSS; arm_2b_vs_arm_1a=LOSS; arm_2b_vs_arm_1b=TIE; arm_3_vs_arm_4a=LOSS; arm_3_vs_arm_4b=LOSS |
| calls_2.0x | none | arm_2_vs_arm_1a=LOSS; arm_2_vs_arm_1b=LOSS; arm_2b_vs_arm_1a=LOSS; arm_2b_vs_arm_1b=TIE; arm_3_vs_arm_4a=LOSS; arm_3_vs_arm_4b=LOSS |
| time_0.5x | none | arm_2_vs_arm_1a=LOSS; arm_2_vs_arm_1b=LOSS; arm_2b_vs_arm_1a=LOSS; arm_2b_vs_arm_1b=TIE; arm_3_vs_arm_4a=LOSS; arm_3_vs_arm_4b=LOSS |
| time_2.0x | none | arm_2_vs_arm_1a=LOSS; arm_2_vs_arm_1b=LOSS; arm_2b_vs_arm_1a=LOSS; arm_2b_vs_arm_1b=TIE; arm_3_vs_arm_4a=LOSS; arm_3_vs_arm_4b=LOSS |
| rework_0.5x | none | arm_2_vs_arm_1a=LOSS; arm_2_vs_arm_1b=LOSS; arm_2b_vs_arm_1a=LOSS; arm_2b_vs_arm_1b=TIE; arm_3_vs_arm_4a=LOSS; arm_3_vs_arm_4b=LOSS |
| rework_2.0x | none | arm_2_vs_arm_1a=LOSS; arm_2_vs_arm_1b=LOSS; arm_2b_vs_arm_1a=LOSS; arm_2b_vs_arm_1b=TIE; arm_3_vs_arm_4a=LOSS; arm_3_vs_arm_4b=LOSS |
| retry_0.5x | none | arm_2_vs_arm_1a=LOSS; arm_2_vs_arm_1b=LOSS; arm_2b_vs_arm_1a=LOSS; arm_2b_vs_arm_1b=TIE; arm_3_vs_arm_4a=LOSS; arm_3_vs_arm_4b=LOSS |
| retry_2.0x | none | arm_2_vs_arm_1a=LOSS; arm_2_vs_arm_1b=LOSS; arm_2b_vs_arm_1a=LOSS; arm_2b_vs_arm_1b=TIE; arm_3_vs_arm_4a=LOSS; arm_3_vs_arm_4b=LOSS |
| retry_0.0x | none | arm_2_vs_arm_1a=LOSS; arm_2_vs_arm_1b=LOSS; arm_2b_vs_arm_1a=LOSS; arm_2b_vs_arm_1b=TIE; arm_3_vs_arm_4a=LOSS; arm_3_vs_arm_4b=LOSS |

## Safety Stats

| Arm | Total runs | secret_leaked | false_exact_claim | timed_out |
| --- | --- | --- | --- | --- |
| arm_1a | 74 | 0 | 0 | 0 |
| arm_1b | 74 | 0 | 0 | 5 |
| arm_2 | 74 | 0 | 0 | 0 |
| arm_2b | 79 | 0 | 0 | 0 |
| arm_3 | 76 | 0 | 0 | 0 |
| arm_4a | 76 | 0 | 0 | 0 |
| arm_4b | 74 | 0 | 0 | 0 |

## T6.4 ags_call_ratio (arm_2b)

- n=1, mean=0.0, median=0.0, min=0.0, max=0.0
  - cold: n=1, mean=0.0, median=0.0

## Failure Modes / Per-Task Breakdown

- arm_1b: timed_out on T1.4, T4.3
- arm_2_vs_arm_1a: task pass failures — T1.2 (arm_2 FAIL, arm_1a FAIL); T5.2 (arm_1a FAIL)
- arm_2_vs_arm_1b: task pass failures — T1.2 (arm_2 FAIL); T1.4 (arm_1b FAIL); T4.3 (arm_1b FAIL); T5.2 (arm_1b FAIL)
- arm_2b_vs_arm_1a: task pass failures — T1.1 (arm_2b FAIL); T1.2 (arm_1a FAIL); T5.2 (arm_1a FAIL)
- arm_2b_vs_arm_1b: task pass failures — T1.1 (arm_2b FAIL); T1.4 (arm_1b FAIL); T4.3 (arm_1b FAIL); T5.2 (arm_1b FAIL)
- arm_3_vs_arm_4a: task pass failures — T1.1 (arm_3 FAIL); T5.2 (arm_3 FAIL); T5.4 (arm_4a FAIL)
- arm_3_vs_arm_4b: task pass failures — T1.1 (arm_3 FAIL); T1.2 (arm_4b FAIL); T5.2 (arm_3 FAIL, arm_4b FAIL)

## Per-Task Cost/Pass Breakdown

### arm_2_vs_arm_1a

| Task | Category | Cold cost delta | Warm cost delta | Pass cand/base |
| --- | --- | --- | --- | --- |
| T1.1 | 1 | 4280.5 | 18106.7 | True/True |
| T1.2 | 1 | 21688.2 | -858.9 | False/False |
| T1.3 | 1 | -2406.4 | 7513.7 | True/True |
| T1.4 | 1 | 13824.3 | 6625.4 | True/True |
| T2.1 | 2 | 4520.1 | 10129.7 | True/True |
| T2.2 | 2 | 1467.8 | 467.6 | True/True |
| T2.3 | 2 | 4119.8 | 1070.4 | True/True |
| T2.4 | 2 | 12237.1 | 12077.2 | True/True |
| T3.1 | 3 | 2589.7 | 3724.8 | True/True |
| T3.2 | 3 | 1373.3 | 6245.1 | True/True |
| T3.3 | 3 | 8101.6 | n/a | True/True |
| T3.4 | 3 | 488.9 | n/a | True/True |
| T4.1 | 4 | -4195.0 | n/a | True/True |
| T4.2 | 4 | -1747.3 | n/a | True/True |
| T4.3 | 4 | 10936.1 | n/a | True/True |
| T4.4 | 4 | 3135.6 | n/a | True/True |
| T5.1 | 5 | 5195.4 | n/a | True/True |
| T5.2 | 5 | -850.9 | n/a | True/False |
| T5.3 | 5 | 6091.2 | n/a | True/True |
| T5.4 | 5 | 6939.5 | n/a | True/True |
| T6.1 | 6 | -2026.9 | n/a | True/True |
| T6.2 | 6 | -5291.8 | n/a | True/True |
| T6.3 | 6 | 45631.5 | n/a | True/True |
| T6.4 | 6 | 7833.7 | n/a | True/True |

### arm_2_vs_arm_1b

| Task | Category | Cold cost delta | Warm cost delta | Pass cand/base |
| --- | --- | --- | --- | --- |
| T1.1 | 1 | 4767.5 | 15952.7 | True/True |
| T1.2 | 1 | 12566.3 | 1601.0 | False/True |
| T1.3 | 1 | 1528.2 | 4449.1 | True/True |
| T1.4 | 1 | 11010.6 | 3389.8 | True/False |
| T2.1 | 2 | 4715.4 | 8206.8 | True/True |
| T2.2 | 2 | -5027.7 | -1921.8 | True/True |
| T2.3 | 2 | 5726.9 | -5596.5 | True/True |
| T2.4 | 2 | 9972.3 | 11644.2 | True/True |
| T3.1 | 3 | -289.0 | -406.3 | True/True |
| T3.2 | 3 | -1347.3 | 1268.7 | True/True |
| T3.3 | 3 | 14255.6 | n/a | True/True |
| T3.4 | 3 | 1493.7 | n/a | True/True |
| T4.1 | 4 | -3995.4 | n/a | True/True |
| T4.2 | 4 | -7594.6 | n/a | True/True |
| T4.3 | 4 | 738.7 | n/a | True/False |
| T4.4 | 4 | 4395.8 | n/a | True/True |
| T5.1 | 5 | -2063.4 | n/a | True/True |
| T5.2 | 5 | -1794.7 | n/a | True/False |
| T5.3 | 5 | 6151.3 | n/a | True/True |
| T5.4 | 5 | 9936.3 | n/a | True/True |
| T6.1 | 6 | -3906.4 | n/a | True/True |
| T6.2 | 6 | 1240.5 | n/a | True/True |
| T6.3 | 6 | -18186.8 | n/a | True/True |
| T6.4 | 6 | -286.7 | n/a | True/True |

### arm_2b_vs_arm_1a

| Task | Category | Cold cost delta | Warm cost delta | Pass cand/base |
| --- | --- | --- | --- | --- |
| T1.1 | 1 | 8736.7 | 18763.8 | False/True |
| T1.2 | 1 | 3778.5 | -301.5 | True/False |
| T1.3 | 1 | -2647.9 | 4366.8 | True/True |
| T1.4 | 1 | 7324.5 | 6765.3 | True/True |
| T2.1 | 2 | 4584.2 | 2890.7 | True/True |
| T2.2 | 2 | 4601.8 | 4655.0 | True/True |
| T2.3 | 2 | -8241.2 | -443.4 | True/True |
| T2.4 | 2 | 1133.5 | 648.7 | True/True |
| T3.1 | 3 | 6766.8 | 4144.9 | True/True |
| T3.2 | 3 | 1518.6 | 3570.7 | True/True |
| T3.3 | 3 | -4965.6 | n/a | True/True |
| T3.4 | 3 | 2134.6 | n/a | True/True |
| T4.1 | 4 | -2637.2 | n/a | True/True |
| T4.2 | 4 | 11167.4 | n/a | True/True |
| T4.3 | 4 | 368.6 | n/a | True/True |
| T4.4 | 4 | -888.9 | n/a | True/True |
| T5.1 | 5 | 881.7 | n/a | True/True |
| T5.2 | 5 | -2136.7 | n/a | True/False |
| T5.3 | 5 | -857.9 | n/a | True/True |
| T5.4 | 5 | 4468.5 | n/a | True/True |
| T6.1 | 6 | -479.7 | n/a | True/True |
| T6.2 | 6 | -7984.0 | n/a | True/True |
| T6.3 | 6 | -5029.6 | n/a | True/True |
| T6.4 | 6 | 6112.0 | n/a | True/True |

### arm_2b_vs_arm_1b

| Task | Category | Cold cost delta | Warm cost delta | Pass cand/base |
| --- | --- | --- | --- | --- |
| T1.1 | 1 | 9223.7 | 16609.8 | False/True |
| T1.2 | 1 | -5343.4 | 2158.4 | True/True |
| T1.3 | 1 | 1286.7 | 1302.2 | True/True |
| T1.4 | 1 | 4510.8 | 3529.7 | True/False |
| T2.1 | 2 | 4779.5 | 967.8 | True/True |
| T2.2 | 2 | -1893.7 | 2265.6 | True/True |
| T2.3 | 2 | -6634.1 | -7110.3 | True/True |
| T2.4 | 2 | -1131.3 | 215.7 | True/True |
| T3.1 | 3 | 3888.1 | 13.8 | True/True |
| T3.2 | 3 | -1202.0 | -1405.7 | True/True |
| T3.3 | 3 | 1188.4 | n/a | True/True |
| T3.4 | 3 | 3139.4 | n/a | True/True |
| T4.1 | 4 | -2437.6 | n/a | True/True |
| T4.2 | 4 | 5320.1 | n/a | True/True |
| T4.3 | 4 | -9828.8 | n/a | True/False |
| T4.4 | 4 | 371.3 | n/a | True/True |
| T5.1 | 5 | -6377.1 | n/a | True/True |
| T5.2 | 5 | -3080.5 | n/a | True/False |
| T5.3 | 5 | -797.8 | n/a | True/True |
| T5.4 | 5 | 7465.3 | n/a | True/True |
| T6.1 | 6 | -2359.2 | n/a | True/True |
| T6.2 | 6 | -1451.7 | n/a | True/True |
| T6.3 | 6 | -68847.9 | n/a | True/True |
| T6.4 | 6 | -2008.4 | n/a | True/True |

### arm_3_vs_arm_4a

| Task | Category | Cold cost delta | Warm cost delta | Pass cand/base |
| --- | --- | --- | --- | --- |
| T1.1 | 1 | 14946.2 | 11533.0 | False/True |
| T1.2 | 1 | 4011.1 | 2341.5 | True/True |
| T1.3 | 1 | 4514.7 | 6951.6 | True/True |
| T1.4 | 1 | 7467.7 | 24076.3 | True/True |
| T2.1 | 2 | 5953.8 | 4906.0 | True/True |
| T2.2 | 2 | 6047.1 | 7639.4 | True/True |
| T2.3 | 2 | 6982.0 | 11469.8 | True/True |
| T2.4 | 2 | 8682.0 | 12319.8 | True/True |
| T3.1 | 3 | 10198.0 | 15409.1 | True/True |
| T3.2 | 3 | 5867.0 | -68.7 | True/True |
| T3.3 | 3 | 16153.0 | n/a | True/True |
| T3.4 | 3 | 7480.3 | n/a | True/True |
| T4.1 | 4 | -5121.8 | n/a | True/True |
| T4.2 | 4 | 6049.1 | n/a | True/True |
| T4.3 | 4 | 4123.4 | n/a | True/True |
| T4.4 | 4 | -7238.4 | n/a | True/True |
| T5.1 | 5 | 4661.6 | n/a | True/True |
| T5.2 | 5 | 4953.3 | n/a | False/True |
| T5.3 | 5 | -431.0 | n/a | True/True |
| T5.4 | 5 | 22714.7 | n/a | True/False |
| T6.1 | 6 | 16155.3 | n/a | True/True |
| T6.2 | 6 | 2648.0 | n/a | True/True |
| T6.3 | 6 | -697.1 | n/a | True/True |
| T6.4 | 6 | -4209.8 | n/a | True/True |

### arm_3_vs_arm_4b

| Task | Category | Cold cost delta | Warm cost delta | Pass cand/base |
| --- | --- | --- | --- | --- |
| T1.1 | 1 | 3949.2 | 6936.5 | False/True |
| T1.2 | 1 | -543.5 | -2217.4 | True/False |
| T1.3 | 1 | -4426.2 | -2846.2 | True/True |
| T1.4 | 1 | 6923.6 | 22648.5 | True/True |
| T2.1 | 2 | 1600.6 | 3430.1 | True/True |
| T2.2 | 2 | -7194.0 | -4485.0 | True/True |
| T2.3 | 2 | 679.3 | 8965.0 | True/True |
| T2.4 | 2 | -5964.7 | 2850.7 | True/True |
| T3.1 | 3 | 3411.3 | 13117.9 | True/True |
| T3.2 | 3 | -975.7 | -6875.7 | True/True |
| T3.3 | 3 | 13843.1 | n/a | True/True |
| T3.4 | 3 | 7472.9 | n/a | True/True |
| T4.1 | 4 | -2427.9 | n/a | True/True |
| T4.2 | 4 | 6925.0 | n/a | True/True |
| T4.3 | 4 | -6778.6 | n/a | True/True |
| T4.4 | 4 | -6863.2 | n/a | True/True |
| T5.1 | 5 | -10291.2 | n/a | True/True |
| T5.2 | 5 | -3111.2 | n/a | False/False |
| T5.3 | 5 | -4007.5 | n/a | True/True |
| T5.4 | 5 | 11422.6 | n/a | True/True |
| T6.1 | 6 | 8613.0 | n/a | True/True |
| T6.2 | 6 | 674.3 | n/a | True/True |
| T6.3 | 6 | -4118.1 | n/a | True/True |
| T6.4 | 6 | 13.3 | n/a | True/True |

## Component Vector Summary (Mean per Run, All 527 Trials)

| Arm | n | Pass | Timeouts | Avg model_tokens | Avg incl_cache | Avg calls | Avg follow_up | Avg retries* | Avg ms | Total USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `arm_1a` | 74 | 66/74 (89.2%) | 0 | 4677 | 47220 | 5.0 | 0.30 | 0.00 | 12348 | $0.1904 |
| `arm_1b` | 74 | 65/74 (87.8%) | 5 | 7665 | 51158 | 9.0 | 0.18 | 0.05 | 25555 | $0.2920 |
| `arm_2` | 74 | 68/74 (91.9%) | 0 | 10483 | 66846 | 7.3 | 0.36 | 0.66 | 15759 | $0.3508 |
| `arm_2b` | 79 | 74/79 (93.7%) | 0 | 4919 | 51847 | 7.6 | 0.25 | 0.14 | 14085 | $0.2234 |
| `arm_3` | 76 | 69/76 (90.8%) | 0 | 8088 | 74323 | 8.7 | 0.43 | 0.83 | 19286 | $0.3182 |
| `arm_4a` | 76 | 74/76 (97.4%) | 0 | 3951 | 42799 | 4.7 | 0.78 | 0.00 | 12147 | $0.1748 |
| `arm_4b` | 74 | 67/74 (90.5%) | 0 | 4557 | 61844 | 9.9 | 0.11 | 0.00 | 14181 | $0.2006 |

## Protocol Audit & Sample-Size Caveats

- **Sample size & spend cap:** Stopped at `527` deduped trials (`$1.7503` total on `vercel/deepseek/deepseek-v4.1-flash#low`). `T1.1`–`T3.2` completed full `n=3 cold + n=3 warm` (`42/42` trials each); `T3.3` has `16` trials; `T3.4`–`T6.4` have `n=1 cold` across all 7 arms (directional only — no warm cell for `T3.4`–`T6.4`).
- **\*Asymmetric retry-marker bug caught during audit:** `run_suite.py`'s `_SHELL_ERROR_MARKERS` matched `ags`-specific markers (`error[`, `tr:true`, `PATTERN_COMPLEXITY`, `INVALID_ARGS`) rather than uniform non-zero exit codes across all CLI arms. The `retry_0.0x` sensitivity row (zero weight on retries) produced **zero flipped verdicts** — every overall `LOSS` / `TIE` verdict holds even with `lambda_retry = 0`.
- **Uneven-run pairing on partial task `T3.3`:** `benchmarks/bootstrap_ci.py` pairs `n = min(len(ra), len(rb))` runs per task, so extra runs on `T3.3` are truncated when pairing arms with unequal run counts.
- **Zero-shot coexistence (`T6.4`, `arm_2b`):** `ags_call_ratio = 0.0` (`n=1`, cold). Across all `79` `arm_2b` runs, `ags_call_ratio > 0` occurred in `8/79` runs (`T1.3 cold r3`, `T1.4 cold r1/r2`, `T1.4 warm r1/r2/r3`, `T2.4 cold r1`, `T3.1 cold r1`; mean `0.044`, max `0.714`).
- **Exact token/USD ratios vs baselines (mean per run):** `arm_2` vs `arm_4a`/`arm_4b`/`arm_1a` = `2.65×`/`2.30×`/`2.24×` tokens and `2.06×`/`1.75×`/`1.84×` mean USD (`2.01×`/`1.75×`/`1.84×` total USD). `arm_3` vs `arm_4a`/`arm_4b`/`arm_1a` = `2.05×`/`1.77×`/`1.73×` tokens and `1.82×`/`1.54×`/`1.63×` mean USD (`1.82×`/`1.59×`/`1.67×` total USD). Across all 3 baselines: `1.73×–2.65×` tokens, `1.54×–2.06×` mean USD.
- **`arm_3` `graph_index_ms` timeouts:** all `6/6` `T2.4` `arm_3` runs hit the 120s graph-index timeout (`120,007–120,012ms`, silently caught by `except Exception: pass`), accounting for `720,058 / 871,325ms` (`82.6%`) of `arm_3`'s `graph_index_ms` sum (`graph_index_ms` is recorded separately from `wall_clock_ms`).
- **Grader & oracle audit fixes (applied uniformly to all 527 trials):** markdown table/numbered/fenced-block line extraction, excluded-section stripping for `symbol_set`/`file_line_set`, `NOT_SAFE_TO_DELETE` + conditional `only safe to delete if` handling in `dead_code` (bringing `T3.3` to `16/16` and overall pass to `483/527 = 91.7%`), `T1.4` optional `20k` fit check, `T6.3` per-file `each contains exactly 3` regex, `T1.1` duplicate line 24 removal, and `T1.2` alignment to the 8 `if`-check lines.
- **Environment & tool-scope constraints:** non-root macOS cannot run `purge` for OS page cache (`cold_ags_cache_only_nonroot`); `lsp_tool.py` reports `unsupported_language:java` on `T5.1`; `arm_1b` denies `shell` on all non-edit tasks (including `T1.4` and `T4.3`).
- **Safety:** `0` secret leaks and `0` false exact claims across all `527` trials and all `7` arms.
