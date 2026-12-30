# Agent-Search Benchmarks (Spec §10)

Reproducible benchmark harness and pilot results for `agent-search` (`v1.0.2`).

## Files

- `manifest.json` — pre-registered benchmark manifest (binary commit, model, `lambda_*` weights, bootstrap seed, T1–T5 task definitions)
- `tier2_latency.py` / `tier2_results.json` — Tier 2 warm CLI latency & peak RSS (`/usr/bin/time -l`) vs `rg` / `find` / `sed`
- `e1_render_bench.py` / `e1_render_results.json` — Experiment E1 byte/token comparison across `--render textual`, `--render grammar`, and `--render terminal`
- `live_results.json` — live real-work pilot (20 parallel runs: 4 arms × 5 tasks) with `opencode` `vercel/deepseek/deepseek-v4.1-flash-1214` (`variant: low`)
- `hard_results.json` — zero-shot hard multihop pilot suite (`H1`–`H5`) for the same four arms and model
- `bootstrap_ci.py` — Spec §10 reference paired hierarchical bootstrap 95% CI calculator
- `demo.tape` — VHS tape demonstrating `ags grep`, `ags glob --tree-summary`, `ags read`, `ags find`, and `ags cache status`; renders `benchmarks/demo.gif`

## Spec §10.1 status

Recorded:

- Tier 2 warm latency and peak RSS (`tier2_results.json`)
- Experiment E1 render byte/token comparison (`e1_render_results.json`)
- Live pilot calls/pass rates for T1–T5 (`live_results.json`)
- Hard multihop pilot calls/pass rates for H1–H5 (`hard_results.json`)

Pending (not yet recorded; no numbers are reported for these):

- Full Spec §10.1 weighted scoring (`lambda_calls`, `lambda_time`, `lambda_rework`, `lambda_retry`) over a complete task set
- Paired hierarchical bootstrap 95% confidence intervals from `bootstrap_ci.py` over recorded live runs
- Any task arms beyond the T1–T5 and H1–H5 pilots

## Run Locally

```sh
python3 benchmarks/tier2_latency.py 30
python3 benchmarks/e1_render_bench.py
vhs benchmarks/demo.tape
```
