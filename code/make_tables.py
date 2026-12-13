"""Write LaTeX tables + figure for the midway report from results/."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from run import task_list
from analyze import RES, load, metrics, toolbox_stats

OUT = Path(__file__).parent.parent / "midway"
COND = [("Base (no toolbox)", ["base_dev", "base_dev_r2"], None),
        ("Unverified toolbox", ["unverified_eval_dev", "unverified_eval_dev_r2"], "unverified"),
        ("Self-maker", ["selfmaker_eval_dev", "selfmaker_eval_dev_r2"], "selfmaker"),
        ("Frontier-maker", ["frontiermaker_eval_dev", "frontiermaker_eval_dev_r2"], "frontiermaker"),
        ("Frontier worker (ref.)", ["frontierworker_dev"], None)]


def cost(logs):
    return sum(l.get("cost", 0) for l in logs) / len(logs)


def fmt(vals):
    m = sum(vals) / len(vals)
    return f"{m:.1f}" if len(vals) == 1 else f"{m:.1f}\\,{{\\scriptsize[{min(vals):.0f}--{max(vals):.0f}]}}"


rows = []
for label, runs, tb in COND:
    ms, cs, all_logs = [], [], []
    for r in runs:
        logs = load(r)
        if logs:
            ms.append(metrics(logs)); cs.append(cost(logs)); all_logs += logs
    if not ms:
        continue
    size = toolbox_stats(tb)["size"] if tb else None
    pooled = metrics(all_logs)
    wc = pooled["TGC_when_called"]
    reuse = "--" if not tb else f"{pooled['reuse']:.0f}"
    rows.append(f"{label} & {fmt([m['TGC'] for m in ms])} & {fmt([m['SGC'] for m in ms])} & "
                f"{pooled['steps']:.1f} & {100*sum(cs)/len(cs):.2f} & {'--' if size is None else size} & {reuse} & "
                f"{'--' if wc is None else f'{wc:.0f}'} \\\\")
    print(label, [round(m["TGC"], 1) for m in ms], [round(m["SGC"], 1) for m in ms], "pooled", pooled["fail_types"],
          "reuse", pooled["reuse"], "TGC|called", wc,
          "n_called", sum(bool(l.get("tools_called")) for l in all_logs))
(OUT / "tab_main.tex").write_text("\n".join(rows) + "\n")

rows = []
for label, _, tb in COND:
    if not tb:
        continue
    s = toolbox_stats(tb)
    stream = load(tb)
    proposed = sum(1 for l in stream if isinstance(l.get("maker_info"), dict)
                   and any(isinstance(a, dict) for a in l["maker_info"]["attempts"]) or l.get("new_tool"))
    tools = [json.loads(p.read_text()) for p in (RES / tb / "toolbox").glob("*.json")]
    self_contained = 100 * sum("access_token" not in t["signature"] for t in tools) / max(len(tools), 1)
    nparams = sum(t["signature"].count(",") + 1 for t in tools) / max(len(tools), 1)
    mcost = sum((l.get("maker_info") or {}).get("cost", 0) if isinstance(l.get("maker_info"), dict) else 0 for l in stream)
    rows.append(f"{label} & {s['accepted']}/{s['stream_n']} & {s['size']} & {s['hardcoded']:.0f} & "
                f"{self_contained:.0f} & {nparams:.1f} & {s['stream_TGC']:.1f} \\\\")
    print(tb, s, "self-contained", self_contained, "params", nparams, "maker cost", round(mcost, 3))
(OUT / "tab_tools.tex").write_text("\n".join(rows) + "\n")

fig, ax = plt.subplots(figsize=(3.2, 2.0))
for label, _, tb in COND:
    if not tb:
        continue
    by_id = {l["task_id"]: l for l in load(tb)}
    stream = [by_id[t] for t in task_list("train", 40, 0) if t in by_id]
    sizes = [l["toolbox_size"] for l in stream]
    ax.plot(range(1, len(sizes) + 1), sizes, label=label.replace(" toolbox", ""))
ax.set_xlabel("training tasks seen")
ax.set_ylabel("toolbox size")
ax.legend(fontsize=7, frameon=False)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(OUT / "fig_growth.pdf")
