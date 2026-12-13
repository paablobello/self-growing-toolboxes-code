# Final results

Generated from `code/results/` by three scripts (run inside `code/`):

| Script | Writes | Notes |
|---|---|---|
| `python report_numbers.py` | `report_numbers.md`, `size_effect_cluster.csv` | **Source of truth for the report and poster.** Scenario-cluster bootstrap CIs, every in-text number. Needs only `results/`. |
| `python make_final.py` | `tab_*.{csv,tex}`, `fig_*.{pdf,png}`, `poster_numbers*.csv`, `size_effect.csv`, `build_cost.csv`, `breakeven.csv`, `tab_toolbox.*`, `toolbox_table.csv` | Same point estimates, but its CIs resample **tasks** (about 20% narrower). Not used for published intervals. Needs AppWorld installed (reads the train task order). |
| `python scripts_final/failure_candidates.py final_dev_frontiermaker final_dev_selfmaker final_dev_unverified` then `python scripts_final/failure_examples.py` | `failure_candidates.json`, `failure_examples.md` | The failure types are hand labels stored in `failure_examples.py`. |

Setup of the runs: worker Qwen3-32B (OpenRouter, non-thinking), nucleus decoding T=0.7 / top-p 0.8 / top-k 20 unless marked T=0.
Tool maker at T=0. BM25 top-3 tools. Runs pooled per task. Δ = paired bootstrap vs Base on the same split.
"Tool-use rate" = share of task runs whose code calls at least one offered tool.

- dev (57 tasks): Base / Unverified / Self-maker / Frontier-maker / Docs-only use the midway 40-task toolboxes, seeds 1-3.
  "(90)" rows: toolboxes built on all 90 train tasks, task orders 0/1/2, one eval run each (pooled over orders).
- test_normal (168 tasks): Base seeds 1-3; midway 40-task toolboxes (Frontier-maker callable + docs-only, seeds 1-3;
  Self-maker callable, seed 1 only); (90) toolboxes, orders 0/1/2.
- dev_t0: temperature-0 comparison with the midway table (docs-only rerun at T=0, 2 runs).

The outcome check was applied to 84 of 270 maker calls (only when the source train task was solved; 42 accepted);
the rest used the execution check.

Headline: the 40-task Frontier-maker gain on dev (+9.4) does NOT transfer to test_normal (callable 7.1 vs Base 11.9;
docs-only 12.1 = Base). Always report dev and test side by side.
