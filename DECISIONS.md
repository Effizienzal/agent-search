# Decisions

Short record of locked choices that intentionally supersede provisional spec defaults. Keep each entry concise (decision, date, evidence).

## E1 — Lock `--render` to `grammar`

- **Decision:** `--render` is locked to `grammar` (no `textual` or `terminal` style switcher in shipped CLI).
- **Date:** 2026-12-28 (recorded in `DECISIONS.md` on 2026-12-30; commit `e9db83c`).
- **Evidence:**
  - `benchmarks/e1_render_results.json`: `grammar` used **8,405 bytes / 2,104 est. tokens** vs `textual` **8,697 bytes / 2,176 est. tokens** and `terminal` **9,312 bytes / 2,330 est. tokens** across the 6 E1 queries.
  - `benchmarks/live_results.json` (T1–T5, `vercel/deepseek/deepseek-v4.1-flash-1214` low): `e1_grammar` **1.00** pass rate (25 total calls).
  - `benchmarks/hard_results.json` (H1–H5, same model): `e1_grammar` **1.00** pass rate (vs `e1_textual` **0.80**).
- **Spec note:** Back-port this decision into `Agent_Search_Spec_V1_0_2.md` §3.1, §7, and §10 when the spec file is available in the repo.
- **Enforced by:** `tools/verify.sh` checks that `README.md` documents `--render` locked to `grammar` and `./agent-search --help` exposes `--render grammar`.
