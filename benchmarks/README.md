# Agent-Search Benchmarks (Spec §10)

Reproducible benchmark harness and pilot results for `agent-search` (`v1.0.2`).

## Files

- `manifest.json` — pre-registered benchmark manifest (binary commit, model, `lambda_*` weights, bootstrap seed, T1–T5 task definitions)
- `tier2_latency.py` / `tier2_results.json` — Tier 2 warm CLI latency & peak RSS (`/usr/bin/time -l`) vs `rg` / `find` / `sed`
- `e1_render_bench.py` / `e1_render_results.json` — Experiment E1 byte/token comparison across `--render textual`, `--render grammar`, and `--render terminal`
- `live_results.json` — live real-work pilot (20 parallel runs: 4 arms × 5 tasks) with `opencode` `vercel/deepseek/deepseek-v4.1-flash-1214` (`variant: low`)
- `bootstrap_ci.py` — Spec §10 reference paired hierarchical bootstrap 95% CI calculator

## Run Locally

```sh
python3 benchmarks/tier2_latency.py 30
python3 benchmarks/e1_render_bench.py
```
