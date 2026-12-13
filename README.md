# Who Should Build the Tools? Self-Growing Toolboxes for Small Language Model Agents

Code for the final project of CS599 B1 Advanced NLP (Boston University, Fall 2026).
Pablo Bello, Jaime Bernal, Alejo Paullier.

- Report: [`report/final_report.pdf`](report/final_report.pdf) (LaTeX source in [`report/`](report/))
- Every number in the report, with its 95% interval: [`final/report_numbers.md`](final/report_numbers.md)

## What the code does

A small open-weight model (Qwen3-32B) solves [AppWorld](https://github.com/stonybrooknlp/appworld) tasks by writing
Python against app APIs in a ReAct loop. After each training task, a **tool maker** turns the agent's code into one
reusable Python function. The function is kept only if it passes a check (it runs, or it completes its source task),
and later tasks get the top 3 tools by BM25. We compare tools written by the small model itself (**Self-maker**) and
by Claude Sonnet 5.5 (**Frontier-maker**), plus a **docs-only** control that shows the same docstrings without making
the tools callable.

## Repository layout

```
code/                 harness and analysis (run everything from inside code/)
  agent.py            ReAct loop: the worker writes Python, AppWorld runs it (25 steps max)
  toolbox.py          toolbox, BM25 retrieval (top 3), tool maker prompt, execution and outcome checks
  llm.py              OpenRouter client, decoding settings, retries, 300 s wall-clock deadline per call
  run.py              CLI: base | build | eval
  analyze.py          metrics for one or more runs
  report_numbers.py   every number in the report, scenario-cluster bootstrap -> final/report_numbers.md
  make_final.py       extra tables and figures in final/
  scripts_final/      the exact shell scripts that launched our runs, failure analysis, spend guard
final/                tables, figures and CSVs generated from our runs
report/               report source (ACL style), figure scripts, PDF
```

## Setup and data

You need Python 3.11, an [OpenRouter](https://openrouter.ai) API key, and the AppWorld data.

```bash
cd code
python3.11 -m venv .venv && source .venv/bin/activate     # or: uv venv --python 3.11
pip install -r requirements.txt                           # appworld, rank-bm25, requests, matplotlib
appworld install
appworld download data                                    # downloads the AppWorld tasks into code/data
cp ../.env.example .env                                   # then put your OpenRouter key in code/.env
```

Environment variables, read from `code/.env` (see [`.env.example`](.env.example)); no key is included here:

| Variable | Needed | Default | What it does |
|---|---|---|---|
| `OPENROUTER_API_KEY` | yes | -- | your OpenRouter key |
| `WORKER_MODEL` | no | `qwen/qwen3-32b` | the worker model |
| `MAKER_MODEL` | no | same as the worker | the tool maker; set `anthropic/claude-sonnet-5.5` for Frontier-maker builds |
| `LLM_CALL_DEADLINE` | no | `300` | seconds before an API call is retried |

`appworld download data` fetches the official AppWorld task data (train: 90 tasks, dev: 57, test-normal: 168). See the
[AppWorld repository](https://github.com/stonybrooknlp/appworld) if the download fails.

**Why our raw runs are not here.** AppWorld distributes its tasks encrypted and asks that public copies of the data
or of anything derived from it stay encrypted. Our run records (one JSON per task, with full trajectories) and the
toolboxes contain task text and API outputs, so they are not in this public repository. Re-running the commands below
recreates them in `code/results/`. The aggregated numbers we report are in `final/`.

## Reproduce the results

All commands run inside `code/`. Each run writes `results/<name>/<task_id>.json` and can be resumed: a task that
already has a JSON is skipped. `--nucleus` sets the worker's decoding to T=0.7, top-p 0.8, top-k 20 (without it the
worker decodes at temperature 0). `--seed` shuffles the training task order, `--decode-seed` is the sampling seed.

```bash
# 1. Baseline (no toolbox), three seeds, on dev and test-normal
for s in 1 2 3; do
  python run.py base --split dev         --nucleus --decode-seed $s --workers 2 --name final_dev_base_s$s
  python run.py base --split test_normal --nucleus --decode-seed $s --workers 2 --name final_test_base_s$s
done

# 2. Build toolboxes on all 90 training tasks, in three orders
python run.py build --split train --n 90 --seed 0 --nucleus --decode-seed 0 --name final_build_selfmaker_o0
MAKER_MODEL=anthropic/claude-sonnet-5.5 \
python run.py build --split train --n 90 --seed 0 --nucleus --decode-seed 0 --name final_build_frontiermaker_o0
MAKER_MODEL=anthropic/claude-sonnet-5.5 \
python run.py build --split train --n 90 --seed 0 --nucleus --decode-seed 0 --verify outcome --name final_build_fmoutcome_o0
# repeat with --seed 1 and --seed 2 (names ..._o1, ..._o2)

# 3. Evaluate a frozen toolbox (callable tools, or docstrings only)
python run.py eval --split test_normal --toolbox final_build_frontiermaker_o0 --nucleus --decode-seed 1 --workers 4
python run.py eval --split test_normal --toolbox final_build_frontiermaker_o0 --nucleus --decode-seed 1 --workers 4 --docs-only

# 4. Metrics
python analyze.py final_test_base_s1 final_build_frontiermaker_o0_eval_test
```

The 40-task toolboxes in the report were built once at temperature 0 on 40 random training tasks, and then
evaluated with three decode seeds:

```bash
python run.py build --split train --n 40 --seed 0 --name selfmaker
python run.py build --split train --n 40 --seed 0 --no-verify --name unverified
MAKER_MODEL=anthropic/claude-sonnet-5.5 python run.py build --split train --n 40 --seed 0 --name frontiermaker
```

The exact commands for every run in the report, with their run names, are in `code/scripts_final/` (`phase1.sh`,
`builds.sh`, `test40.sh`, `base_test.sh`, ...). They write their output to `code/logs/`, so run `mkdir -p logs` first.

Without any runs, `python ../report/scripts/make_figs.py` already redraws Figure 2 from the aggregated numbers in
`final/size_effect_cluster.csv`. Once all runs exist, `python report_numbers.py` recomputes every number and interval in the report
(`final/report_numbers.md`), and `python ../report/scripts/make_figs.py` and `python ../report/scripts/make_growth.py`
redraw the report figures.

**Cost and time.** Our full set of final runs cost about $61 on OpenRouter (about $73 including the pilot runs).
Qwen3-32B runs at about 23 tokens/s, so a dev evaluation takes tens of minutes and a 90-task build takes hours.
`python scripts_final/spend_guard.py <dollars>` stops all runs at a spending cap.

## Build the report

```bash
cd report && pdflatex main && bibtex main && pdflatex main && pdflatex main
```

Use pdfLaTeX; XeLaTeX-based engines break lines differently.
