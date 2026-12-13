"""Final-report tables (.tex + .csv) and figures (.pdf + .png) from results/final_* -> ../final/.

  python make_final.py            # uses whatever runs exist so far (missing runs are skipped)
"""
import ast
import csv
import json
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from analyze import RES, boot_ci, load, metrics, paired_boot

OUT = Path(__file__).parent.parent / "final"
OUT.mkdir(exist_ok=True)
SEEDS = [1, 2, 3]
ORDERS = [0, 1, 2]
BUILDS = [("Self-maker (90)", "selfmaker"), ("Frontier-maker (90)", "frontiermaker"),
          ("Frontier-maker + outcome verif. (90)", "fmoutcome")]

DEV = [("Base (no toolbox)", [f"final_dev_base_s{s}" for s in SEEDS], None),
       ("Unverified (40)", [f"final_dev_unverified_s{s}" for s in SEEDS], ["unverified"]),
       ("Self-maker (40)", [f"final_dev_selfmaker_s{s}" for s in SEEDS], ["selfmaker"]),
       ("Frontier-maker (40)", [f"final_dev_frontiermaker_s{s}" for s in SEEDS], ["frontiermaker"]),
       ("Docs-only Frontier-maker (40)", [f"final_dev_docsfm_s{s}" for s in SEEDS], ["frontiermaker"])] + \
      [(lab, [f"final_build_{k}_o{o}_eval_dev" for o in ORDERS], [f"final_build_{k}_o{o}" for o in ORDERS])
       for lab, k in BUILDS]
TEST = [("Base (no toolbox)", [f"final_test_base_s{s}" for s in SEEDS], None)] + \
       [("Self-maker (40)", ["final_test40_selfmaker_s1"], ["selfmaker"]),
        ("Frontier-maker (40)", [f"final_test40_frontiermaker_s{s}" for s in SEEDS], ["frontiermaker"]),
        ("Docs-only Frontier-maker (40)", [f"final_test40_docsfm_s{s}" for s in SEEDS], ["frontiermaker"])] + \
       [(lab, [f"final_build_{k}_o{o}_eval_test" for o in ORDERS], [f"final_build_{k}_o{o}" for o in ORDERS])
        for lab, k in BUILDS] + \
       [("Docs-only Frontier-maker (90)", [f"final_build_frontiermaker_o{o}_docs_test" for o in ORDERS],
         [f"final_build_frontiermaker_o{o}" for o in ORDERS])]
T0 = [("Base (midway, T=0)", ["base_dev", "base_dev_r2"], None),
      ("Frontier-maker (midway, T=0)", ["frontiermaker_eval_dev", "frontiermaker_eval_dev_r2"], ["frontiermaker"]),
      ("Docs-only Frontier-maker (T=0)", ["final_dev_docsfm_t0_r1", "final_dev_docsfm_t0_r2"], ["frontiermaker"])]


def runs_of(names, full=None):
    rs = [load(n) for n in names]
    rs = [r for r in rs if r]
    if full:  # keep only complete runs (all tasks of the split) for the main numbers
        rs = [r for r in rs if len(r) == full]
    return rs


def build_cost(tb):
    """Toolbox-building cost of one build stream: maker (+ its retries) and the worker solving the train tasks."""
    stream = load(tb)
    maker = sum(l["maker_info"].get("cost", 0) for l in stream if isinstance(l.get("maker_info"), dict))
    worker = sum(l.get("cost", 0) or 0 for l in stream)
    return maker, worker, len(stream)


def ci_str(t):
    e, lo, hi = t[:3]
    return "--" if e is None else f"{e:.1f} [{lo:.1f}, {hi:.1f}]"


def diff_str(t):
    d, lo, hi, p = t
    return "--" if d is None else f"{d:+.1f} [{lo:+.1f}, {hi:+.1f}]"


def table(conds, split_n, tag, base_runs=None):
    rows, figrows = [], []
    for label, names, tbs in conds:
        rs = runs_of(names, split_n)
        if not rs:
            continue
        pooled = [l for r in rs for l in r]
        m = metrics(pooled)
        tgc, sgc = boot_ci(rs, "task"), boot_ci(rs, "scenario")
        is_base = tbs is None
        dt = paired_boot(rs, base_runs, "task") if base_runs and not is_base else (None,) * 4
        ds = paired_boot(rs, base_runs, "scenario") if base_runs and not is_base else (None,) * 4
        cost_task = sum(l.get("cost", 0) or 0 for l in pooled) / len(pooled)
        bc = None
        if tbs and all((RES / t / "stream").exists() for t in tbs):
            costs = [build_cost(t) for t in tbs]
            bc = sum(c[0] + c[1] for c in costs) / len(costs)
        row = {"condition": label, "runs": len(rs), "n_tasks": len(pooled),
               "TGC": tgc[0], "TGC_lo": tgc[1], "TGC_hi": tgc[2],
               "dTGC": dt[0], "dTGC_lo": dt[1], "dTGC_hi": dt[2], "dTGC_p": dt[3],
               "SGC": sgc[0], "SGC_lo": sgc[1], "SGC_hi": sgc[2],
               "dSGC": ds[0], "dSGC_lo": ds[1], "dSGC_hi": ds[2], "dSGC_p": ds[3],
               "steps": m["steps"], "tools_offered_pct": None if is_base else m["offered"],
               "tool_call_rate": None if is_base else m["tool_call_rate"],
               "TGC_when_called": m["TGC_when_called"], "worker_cost_per_task": cost_task,
               "build_cost_per_toolbox": bc, "fail_types": dict(m["fail_types"])}
        rows.append(row)
        figrows.append((label, tgc))
        print(f"[{tag}] {label:40s} runs={len(rs)} TGC {ci_str(tgc)}  dTGC {diff_str(dt)} p={dt[3]}  "
              f"SGC {ci_str(sgc)}  dSGC {diff_str(ds)}  call-rate {row['tool_call_rate']}  ${cost_task:.4f}/task")
    if not rows:
        return rows
    # break-even vs base (cost per solved task): N* = B / (p*c0/p0 - c)
    base = rows[0] if conds[0][2] is None else None
    for r in rows:
        r["breakeven_tasks"] = None
        if base and r is not base and r["build_cost_per_toolbox"] and base["TGC"]:
            c0, p0 = base["worker_cost_per_task"], base["TGC"] / 100
            c, p = r["worker_cost_per_task"], r["TGC"] / 100
            denom = p * c0 / p0 - c
            r["breakeven_tasks"] = r["build_cost_per_toolbox"] / denom if denom > 0 else float("inf")
    with open(OUT / f"tab_{tag}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    tex = []
    for r in rows:
        f1 = lambda v, d=1: "--" if v is None else f"{v:.{d}f}"  # noqa: E731
        dtg = "--" if r["dTGC"] is None else f"{r['dTGC']:+.1f}\\,{{\\scriptsize[{r['dTGC_lo']:+.1f}, {r['dTGC_hi']:+.1f}]}}"
        be = r["breakeven_tasks"]
        be = "--" if be is None else ("never" if be == float("inf") else f"{be:,.0f}")
        tex.append(f"{r['condition']} & {r['TGC']:.1f}\\,{{\\scriptsize[{r['TGC_lo']:.1f}, {r['TGC_hi']:.1f}]}} & {dtg} & "
                   f"{r['SGC']:.1f}\\,{{\\scriptsize[{r['SGC_lo']:.1f}, {r['SGC_hi']:.1f}]}} & {r['steps']:.1f} & "
                   f"{f1(r['tool_call_rate'], 0)} & {f1(r['TGC_when_called'], 0)} & {100 * r['worker_cost_per_task']:.2f} & "
                   f"{f1(r['build_cost_per_toolbox'], 2)} & {be} \\\\")
    (OUT / f"tab_{tag}.tex").write_text(
        "% condition & TGC [95% CI] & dTGC vs base [95% CI] & SGC [95% CI] & steps & tool-call rate % & "
        "TGC|tool called & worker cents/task & build $/toolbox & break-even tasks (cost per solved task)\n"
        + "\n".join(tex) + "\n")
    fig_ci(figrows, tag)
    return rows


def fig_ci(figrows, tag):
    fig, ax = plt.subplots(figsize=(4.6, 0.42 * len(figrows) + 0.7))
    ys = list(range(len(figrows)))[::-1]
    for y, (label, (e, lo, hi)) in zip(ys, figrows):
        col = "#8a8a8a" if label.startswith("Base") else "#257de0"
        ax.plot([lo, hi], [y, y], color=col, lw=2, solid_capstyle="round")
        ax.plot([e], [y], "o", color=col, ms=7, mec="white", mew=1.5)
        ax.text(hi + 1, y, f"{e:.1f}", va="center", fontsize=8, color="#333333")
    base = figrows[0][1][0] if figrows[0][0].startswith("Base") else None
    if base is not None:
        ax.axvline(base, color="#8a8a8a", lw=1, ls=":")
    ax.set_yticks(ys)
    ax.set_yticklabels([r[0] for r in figrows], fontsize=8)
    ax.set_xlabel("Task Goal Completion, % (95% bootstrap CI)", fontsize=8)
    ax.tick_params(axis="x", labelsize=8)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", color="#e6e6e6", lw=0.6)
    ax.set_axisbelow(True)
    fig.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(OUT / f"fig_tgc_{tag}.{ext}", dpi=300)
    plt.close(fig)


def toolbox_table():
    from run import task_list
    rows = []
    fig, ax = plt.subplots(figsize=(3.6, 2.4))
    colors = ["#257de0", "#f47230", "#00b894"]
    for (label, k), col in zip(BUILDS, colors):
        tbs = [f"final_build_{k}_o{o}" for o in ORDERS]
        stats = []
        for o, tb in zip(ORDERS, tbs):
            stream = load(tb)
            if not stream:
                continue
            tools = [json.loads(p.read_text()) for p in (RES / tb / "toolbox").glob("*.json")]
            maker, worker, n = build_cost(tb)
            checks = Counter(l["maker_info"].get("check") for l in stream if isinstance(l.get("maker_info"), dict))
            stats.append({"n": n, "accepted": sum(1 for l in stream if l.get("new_tool")), "size": len(tools),
                          "hardcoded": 100 * sum(t["hardcoded"] for t in tools) / max(len(tools), 1),
                          "params": sum(len(ast.parse(f"def {t['signature']}: pass").body[0].args.args) for t in tools)
                          / max(len(tools), 1),
                          "stream_TGC": 100 * sum(l["success"] for l in stream) / n,
                          "maker_cost": maker, "worker_cost": worker, "checks": dict(checks)})
            by_id = {l["task_id"]: l for l in stream}
            seq = [by_id[t]["toolbox_size"] for t in task_list("train", 90, o) if t in by_id]
            ax.plot(range(1, len(seq) + 1), seq, color=col, lw=1.6, alpha=0.9,
                    label=label.replace(" (90)", "") if o == ORDERS[0] else None)
        if not stats:
            continue
        avg = lambda k2: sum(s[k2] for s in stats) / len(stats)  # noqa: E731
        checks = Counter()
        for s in stats:
            checks.update(s["checks"])
        rows.append({"condition": label, "builds": len(stats), "train_tasks": avg("n"), "accepted": avg("accepted"),
                     "size": avg("size"), "hardcoded_pct": avg("hardcoded"), "mean_params": avg("params"), "stream_TGC": avg("stream_TGC"),
                     "maker_cost": avg("maker_cost"), "stream_worker_cost": avg("worker_cost"),
                     "build_cost": avg("maker_cost") + avg("worker_cost"), "checks_used": dict(checks),
                     "sizes": [s["size"] for s in stats]})
        print("[toolbox]", rows[-1])
    ax.set_xlabel("training tasks seen", fontsize=8)
    ax.set_ylabel("toolbox size", fontsize=8)
    ax.tick_params(labelsize=8)
    ax.legend(fontsize=7, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(OUT / f"fig_growth90.{ext}", dpi=300)
    plt.close(fig)
    if rows:
        with open(OUT / "tab_toolbox.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        with open(OUT / "toolbox_table.csv", "w", newline="") as f:  # poster version: means over task orders
            w = csv.DictWriter(f, fieldnames=["condition", "builds", "train_tasks", "kept", "size", "pct_hardcoded",
                                              "mean_params", "stream_TGC", "build_cost_usd"])
            w.writeheader()
            for r in rows:
                w.writerow({"condition": r["condition"], "builds": r["builds"], "train_tasks": round(r["train_tasks"], 1),
                            "kept": round(r["accepted"], 1), "size": round(r["size"], 1),
                            "pct_hardcoded": round(r["hardcoded_pct"], 1), "mean_params": round(r["mean_params"], 2),
                            "stream_TGC": round(r["stream_TGC"], 1), "build_cost_usd": round(r["build_cost"], 3)})
        (OUT / "tab_toolbox.tex").write_text(
            "% condition & builds & accepted/90 & size & hard-coded % & stream TGC & maker $ & stream worker $ & total build $\n"
            + "\n".join(f"{r['condition']} & {r['builds']} & {r['accepted']:.1f} & {r['size']:.1f} & {r['hardcoded_pct']:.0f} & "
                        f"{r['stream_TGC']:.1f} & {r['maker_cost']:.2f} & {r['stream_worker_cost']:.2f} & {r['build_cost']:.2f} \\\\"
                        for r in rows) + "\n")


POSTER_COLS = ["condition", "runs", "TGC", "TGC_lo", "TGC_hi", "SGC", "SGC_lo", "SGC_hi", "dTGC_vs_base", "dTGC_lo",
               "dTGC_hi", "steps", "cost_cents", "tool_use_rate", "TGC_tool_used", "TGC_no_tool",
               "n_success_no_tool", "n_success_tool"]
POSTER_DEV = [("Base", DEV[0][1]), ("Unverified", DEV[1][1]), ("Self-maker", DEV[2][1]),
              ("Frontier-maker", DEV[3][1]), ("Docs-only", DEV[4][1]), ("Frontier worker", ["frontierworker_dev"])]
POSTER_TEST = [("Base", TEST[0][1]),
               ("Self-maker (40)", ["final_test40_selfmaker_s1"]),
               ("Frontier-maker (40)", [f"final_test40_frontiermaker_s{s}" for s in SEEDS]),
               ("Docs-only (40)", [f"final_test40_docsfm_s{s}" for s in SEEDS]),
               ("Self-maker (90)", TEST[4][1]), ("Frontier-maker (90)", TEST[5][1]),
               ("Frontier-maker + outcome verif. (90)", TEST[6][1]), ("Docs-only (90)", TEST[7][1])]


def poster_numbers(conds, split_n, path):
    base = runs_of(conds[0][1], split_n)
    rows = []
    for name, runs in conds:
        rs = runs_of(runs, split_n)
        if not rs:
            continue
        allt = [l for r in rs for l in r]
        used = [l for l in allt if l.get("tools_called")]
        notused = [l for l in allt if not l.get("tools_called")]
        has_tb = any(l.get("tools_offered") for l in allt)
        t, sg = boot_ci(rs, "task"), boot_ci(rs, "scenario")
        d = paired_boot(rs, base, "task") if base and name != "Base" else (0.0, 0.0, 0.0, None)
        r1 = lambda v: "" if v is None else round(v, 1)  # noqa: E731
        rows.append(dict(
            condition=name, runs=len(rs), TGC=r1(t[0]), TGC_lo=r1(t[1]), TGC_hi=r1(t[2]),
            SGC=r1(sg[0]), SGC_lo=r1(sg[1]), SGC_hi=r1(sg[2]),
            dTGC_vs_base=r1(d[0]), dTGC_lo=r1(d[1]), dTGC_hi=r1(d[2]),
            steps=r1(sum(l["n_steps"] for l in allt) / len(allt)),
            cost_cents=round(100 * sum(l.get("cost", 0) or 0 for l in allt) / len(allt), 2),
            tool_use_rate=r1(100 * len(used) / len(allt)) if has_tb else "",
            TGC_tool_used=r1(100 * sum(l["success"] for l in used) / len(used)) if used else "",
            TGC_no_tool=r1(100 * sum(l["success"] for l in notused) / len(notused)) if has_tb and notused else "",
            n_success_no_tool=sum(l["success"] for l in notused) if has_tb else "",
            n_success_tool=sum(l["success"] for l in used) if has_tb else ""))
    if rows:
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=POSTER_COLS)
            w.writeheader()
            w.writerows(rows)
    return rows


def extra_csvs(dev_rows, test_rows):
    """build_cost.csv, breakeven.csv (from the dev/test tables); toolbox_table.csv is written by toolbox_table()."""
    rows = []
    for label, k in BUILDS:
        for o in ORDERS:
            tb = f"final_build_{k}_o{o}"
            if not (RES / tb / "stream").exists() or not load(tb):
                continue
            maker, worker, n = build_cost(tb)
            rows.append({"condition": label, "order": o, "train_tasks": n, "maker_and_verification_usd": round(maker, 4),
                         "stream_worker_usd": round(worker, 4), "total_build_usd": round(maker + worker, 4)})
    for label, tb in [("Self-maker (40, midway)", "selfmaker"), ("Frontier-maker (40, midway)", "frontiermaker"),
                      ("Unverified (40, midway)", "unverified")]:
        maker, worker, n = build_cost(tb)
        rows.append({"condition": label, "order": 0, "train_tasks": n, "maker_and_verification_usd": round(maker, 4),
                     "stream_worker_usd": round(worker, 4), "total_build_usd": round(maker + worker, 4)})
    if rows:
        with open(OUT / "build_cost.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    be = []
    for split, rs in [("dev", dev_rows), ("test_normal", test_rows)]:
        for r in rs or []:
            if r.get("build_cost_per_toolbox") is None or r["condition"].startswith("Base"):
                continue
            be.append({"split": split, "condition": r["condition"], "TGC": round(r["TGC"], 1),
                       "worker_cost_per_task_usd": round(r["worker_cost_per_task"], 5),
                       "build_cost_usd": round(r["build_cost_per_toolbox"], 4),
                       "base_TGC": round(rs[0]["TGC"], 1), "base_cost_per_task_usd": round(rs[0]["worker_cost_per_task"], 5),
                       "breakeven_tasks_cost_per_solved": "never" if r["breakeven_tasks"] == float("inf")
                       else (None if r["breakeven_tasks"] is None else round(r["breakeven_tasks"]))})
    if be:
        with open(OUT / "breakeven.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(be[0]))
            w.writeheader()
            w.writerows(be)


def size_effect():
    """final/size_effect.csv: one row per (split, toolbox size, mode, maker). Uses complete runs; if a condition has
    none yet, its partial runs are used and complete_runs=0 flags it."""
    M = {"selfmaker": "Self-maker", "frontiermaker": "Frontier-maker", "fmoutcome": "Frontier-maker+outcome"}
    spec = [("dev", 57, "", "base", "", DEV[0][1], [])]
    for k, mk in [("selfmaker", "selfmaker"), ("frontiermaker", "frontiermaker")]:
        spec.append(("dev", 57, 40, "callable", M[k], [f"final_dev_{k}_s{s}" for s in SEEDS], [mk]))
    spec.append(("dev", 57, 40, "docs-only", M["frontiermaker"], [f"final_dev_docsfm_s{s}" for s in SEEDS], ["frontiermaker"]))
    for k in M:
        spec.append(("dev", 57, 90, "callable", M[k], [f"final_build_{k}_o{o}_eval_dev" for o in ORDERS],
                     [f"final_build_{k}_o{o}" for o in ORDERS]))
    spec.append(("test", 168, "", "base", "", TEST[0][1], []))
    spec.append(("test", 168, 40, "callable", M["selfmaker"], ["final_test40_selfmaker_s1"], ["selfmaker"]))
    spec.append(("test", 168, 40, "callable", M["frontiermaker"], [f"final_test40_frontiermaker_s{s}" for s in SEEDS],
                 ["frontiermaker"]))
    spec.append(("test", 168, 40, "docs-only", M["frontiermaker"], [f"final_test40_docsfm_s{s}" for s in SEEDS],
                 ["frontiermaker"]))
    for k in M:
        spec.append(("test", 168, 90, "callable", M[k], [f"final_build_{k}_o{o}_eval_test" for o in ORDERS],
                     [f"final_build_{k}_o{o}" for o in ORDERS]))
    spec.append(("test", 168, 90, "docs-only", M["frontiermaker"], [f"final_build_frontiermaker_o{o}_docs_test" for o in ORDERS],
                 [f"final_build_frontiermaker_o{o}" for o in ORDERS]))
    bases = {"dev": runs_of(DEV[0][1], 57), "test": runs_of(TEST[0][1], 168)}
    rows = []
    for split, n, size, mode, maker, names, tbs in spec:
        rs = runs_of(names, n)
        complete = len(rs)
        if not rs:
            rs = runs_of(names)
        if not rs:
            continue
        allt = [l for r in rs for l in r]
        used = [l for l in allt if l.get("tools_called")]
        t = boot_ci(rs, "task")
        d = paired_boot(rs, bases[split], "task") if mode != "base" and bases[split] else (None,) * 4
        sizes = [len(list((RES / tb / "toolbox").glob("*.json"))) for tb in tbs if (RES / tb / "toolbox").exists()]
        r1 = lambda v: "" if v is None else round(v, 1)  # noqa: E731
        rows.append({"split": split, "toolbox": size, "mode": mode, "maker": maker,
                     "n_orders": len(rs) if size == 90 else (1 if size == 40 else ""), "n_runs": len(rs),
                     "TGC": r1(t[0]), "TGC_lo": r1(t[1]), "TGC_hi": r1(t[2]),
                     "dTGC_vs_base": r1(d[0]), "dTGC_lo": r1(d[1]), "dTGC_hi": r1(d[2]),
                     "tool_use_rate": r1(100 * len(used) / len(allt)) if mode != "base" else "",
                     "TGC_tool_used": r1(100 * sum(l["success"] for l in used) / len(used)) if used else "",
                     "toolbox_size": r1(sum(sizes) / len(sizes)) if sizes else "",
                     "complete_runs": complete, "n_task_runs": len(allt)})
    with open(OUT / "size_effect.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print("[size]", r)


if __name__ == "__main__":
    import shutil
    base_dev = runs_of(DEV[0][1], 57)
    dev_rows = table(DEV, 57, "dev", base_dev)
    test_rows = table(TEST, 168, "test", runs_of(TEST[0][1], 168))
    table(T0, 57, "dev_t0", runs_of(T0[0][1], 57))
    toolbox_table()
    extra_csvs(dev_rows, test_rows)
    pd = poster_numbers(POSTER_DEV, 57, OUT / "poster_numbers_dev.csv")
    pt = poster_numbers(POSTER_TEST, 168, OUT / "poster_numbers_test.csv")
    size_effect()
    head = "test" if pt else "dev"
    if (OUT / f"poster_numbers_{head}.csv").exists():
        shutil.copy(OUT / f"poster_numbers_{head}.csv", OUT / "poster_numbers.csv")
        print("headline poster_numbers.csv <-", head)
