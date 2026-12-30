# Agent-search benchmarks (Spec §10)

Reproducible benchmark harness and pilot results for `agent-search` (`v1.0.3`).

## Files

- `manifest.json`: pre-registered benchmark manifest (binary commit, model, `lambda_*` weights, bootstrap seed, T1-T5 task definitions)
- `tier2_latency.py` / `tier2_results.json`: Tier 2 warm CLI latency and peak RSS (`/usr/bin/time -l`) versus `rg` / `find` / `sed`
- `e1_render_bench.py` / `e1_render_results.json`: Experiment E1 byte/token comparison across `--render textual`, `--render grammar`, and `--render terminal`
- `live_results.json`: live real-work pilot (20 parallel runs: 4 arms by 5 tasks) with `opencode` `vercel/deepseek/deepseek-v4.1-flash-1214` (`variant: low`)
- `hard_results.json`: zero-shot hard multihop pilot suite (`H1`-`H5`) for the same four arms and model
- `bootstrap_ci.py`: Spec §10 reference paired hierarchical bootstrap 95% CI calculator
- `demo.tape`: VHS tape demonstrating `ags grep`, `ags glob --tree-summary`, `ags read`, `ags find`, and `ags cache status`; renders `benchmarks/demo.gif`
- `run.sh` / `results/v1.0.3/cli_results.json`: v1.0.3 benchmark gate runner and recorded CLI latency, RSS, output hashes, and pilot stats with provenance (historical v1.0.2 results remain in `results/v1.0.2/`)
- `competitive/` / `competitive/SCORECARD.md`: 24-task, 7-arm unbiased competitive benchmark suite (isolated holdout repos, parity cards, real `fd`/`ast-grep`/LSP competitors, blinded grader, hierarchical bootstrap CIs; 527 trials run on `vercel/deepseek/deepseek-v4.1-flash#low`, `$1.7503`)

## Spec §10.1 status

Recorded:

- Tier 2 warm latency and peak RSS (`tier2_results.json`)
- Experiment E1 render byte/token comparison (`e1_render_results.json`)
- Live pilot calls/pass rates for T1-T5 (`live_results.json`)
- Hard multihop pilot calls/pass rates for H1-H5 (`hard_results.json`)
- v1.0.3 gate runner provenance and pilot stats (`results/v1.0.3/cli_results.json`)

Pending (this README reports no numbers for these):

- Full Spec §10.1 weighted scoring (`lambda_calls`, `lambda_time`, `lambda_rework`, `lambda_retry`) over a complete task set
- Held-out >=10-task suite and significance claims for the paired hierarchical bootstrap 95% confidence intervals from `bootstrap_ci.py` (the recorded n=5 pilot CIs in `results/v1.0.3/cli_results.json` are directional only)
- Any task arms beyond the T1-T5 and H1-H5 pilots

## Run locally

```sh
python3 benchmarks/tier2_latency.py 30
python3 benchmarks/e1_render_bench.py
vhs benchmarks/demo.tape
```
