"""Every number in the final report and poster, recomputed from results/ with scenario-cluster bootstrap CIs.

  python report_numbers.py        # writes ../final/report_numbers.md and ../final/size_effect_cluster.csv

make_final.py resamples tasks; the report and poster resample whole scenarios (the 3 tasks of a scenario are
correlated), so this script is the source of truth for the published intervals. It needs only results/ (no AppWorld
install, no API key). Sections follow the report: Table 1, Table 2, Table 3, in-text comparisons, cost, appendix.
"""
import ast
import csv
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from analyze import RES, failure_type, load, scen_of

OUT = Path(__file__).parent.parent / "final"
S, O, B = [1, 2, 3], [0, 1, 2], 10000

# key -> (split, toolbox, mode, maker, run names).  Rows of size_effect_cluster.csv are in this order.
RUNS = {
    "dev_base": ("dev", "", "base", "", [f"final_dev_base_s{s}" for s in S]),
    "dev_unv40": ("dev", "40", "callable", "Unverified", [f"final_dev_unverified_s{s}" for s in S]),
    "dev_sm40": ("dev", "40", "callable", "Self-maker", [f"final_dev_selfmaker_s{s}" for s in S]),
    "dev_fm40": ("dev", "40", "callable", "Frontier-maker", [f"final_dev_frontiermaker_s{s}" for s in S]),
    "dev_docs40": ("dev", "40", "docs-only", "Frontier-maker", [f"final_dev_docsfm_s{s}" for s in S]),
    "dev_sm90": ("dev", "90", "callable", "Self-maker", [f"final_build_selfmaker_o{o}_eval_dev" for o in O]),
    "dev_fm90": ("dev", "90", "callable", "Frontier-maker", [f"final_build_frontiermaker_o{o}_eval_dev" for o in O]),
    "dev_fmo90": ("dev", "90", "callable", "Frontier-maker+outcome", [f"final_build_fmoutcome_o{o}_eval_dev" for o in O]),
    "test_base": ("test", "", "base", "", [f"final_test_base_s{s}" for s in S]),
    "test_sm40": ("test", "40", "callable", "Self-maker", ["final_test40_selfmaker_s1"]),
    "test_fm40": ("test", "40", "callable", "Frontier-maker", [f"final_test40_frontiermaker_s{s}" for s in S]),
    "test_docs40": ("test", "40", "docs-only", "Frontier-maker", [f"final_test40_docsfm_s{s}" for s in S]),
    "test_sm90": ("test", "90", "callable", "Self-maker", [f"final_build_selfmaker_o{o}_eval_test" for o in O]),
    "test_fm90": ("test", "90", "callable", "Frontier-maker", [f"final_build_frontiermaker_o{o}_eval_test" for o in O]),
    "test_fmo90": ("test", "90", "callable", "Frontier-maker+outcome", [f"final_build_fmoutcome_o{o}_eval_test" for o in O]),
    "test_docs90": ("test", "90", "docs-only", "Frontier-maker", [f"final_build_frontiermaker_o{o}_docs_test" for o in O]),
    # temperature-0 comparison (midway setting) and the frontier-worker reference
    "t0_base": ("t0", "", "base", "", ["base_dev", "base_dev_r2"]),
    "t0_fm40": ("t0", "40", "callable", "Frontier-maker", ["frontiermaker_eval_dev", "frontiermaker_eval_dev_r2"]),
    "t0_docs40": ("t0", "40", "docs-only", "Frontier-maker", ["final_dev_docsfm_t0_r1", "final_dev_docsfm_t0_r2"]),
    "fw_dev": ("fw", "", "base", "", ["frontierworker_dev"]),
}
N_TASKS = {"dev": 57, "test": 168, "t0": 57, "fw": 57}
BUILDS40 = [("Unverified 40", ["unverified"]), ("Self 40", ["selfmaker"]), ("Frontier 40", ["frontiermaker"])]
BUILDS90 = [("Self 90", [f"final_build_selfmaker_o{o}" for o in O]),
            ("Frontier 90", [f"final_build_frontiermaker_o{o}" for o in O]),
            ("Frontier 90 + outcome", [f"final_build_fmoutcome_o{o}" for o in O])]

L = {k: [load(n) for n in v[4]] for k, v in RUNS.items()}
for k, runs in L.items():  # every run must be complete and free of harness errors
    for name, logs in zip(RUNS[k][4], runs):
        assert len(logs) == N_TASKS[RUNS[k][0]], (name, len(logs))
        assert not any(l.get("error") for l in logs), name


def per_task(runs):
    """{task_id: mean success over the runs}"""
    d = defaultdict(list)
    for r in runs:
        for l in r:
            d[l["task_id"]].append(float(l["success"]))
    return {k: sum(v) / len(v) for k, v in d.items()}


P = {k: per_task(v) for k, v in L.items()}


def boot(a, b=None, unit="scenario", seed=0):
    """TGC of a (or paired difference a - b, in points) with a 95% percentile bootstrap interval.
    unit='scenario' resamples whole scenarios (all 3 tasks together); unit='task' resamples tasks."""
    groups = defaultdict(list)
    for t in a:
        groups[scen_of(t) if unit == "scenario" else t].append(t)
    keys, rng = sorted(groups), random.Random(seed)

    def stat(ks):
        ts = [t for k in ks for t in groups[k]]
        return 100 * sum(a[t] - (b[t] if b else 0) for t in ts) / len(ts)

    bs = sorted(stat([keys[rng.randrange(len(keys))] for _ in keys]) for _ in range(B))
    return stat(keys), bs[int(0.025 * B)], bs[int(0.975 * B) - 1]


def ci(t, sign=False):
    f = "+.1f" if sign else ".1f"
    return f"{t[0]:{f}} [{t[1]:{f}}, {t[2]:{f}}]"


def pooled(k):
    return [l for r in L[k] for l in r]


def base_of(k):
    return {"dev": "dev_base", "test": "test_base", "t0": "t0_base"}.get(RUNS[k][0])


def tgc(logs):
    return 100 * sum(l["success"] for l in logs) / len(logs) if logs else float("nan")


def sgc(k):
    v = []
    for r in L[k]:
        sc = defaultdict(list)
        for l in r:
            sc[scen_of(l["task_id"])].append(l["success"])
        v += [all(x) for x in sc.values() if len(x) == 3]
    return 100 * sum(v) / len(v)


md = ["# Report numbers (generated by code/report_numbers.py; do not edit by hand)", "",
      "95% percentile bootstrap, 10,000 resamples of whole scenarios, runs pooled per task. "
      "Δ = paired difference to Base on the same tasks, in points."]

# ---------- Table 1 ----------
md += ["", "## Table 1: TGC, Δ vs. Base, tool use", "",
       "| key | runs | TGC [95% CI] | Δ vs Base [95% CI] | sig. | tool use % | Δ CI if tasks were resampled |", "|---|---|---|---|---|---|---|"]
rows_csv, widths_t, widths_d, flips = [], [], [], []
for k, (split, tb, mode, maker, names) in RUNS.items():
    t = boot(P[k])
    bk = base_of(k)
    d = boot(P[k], P[bk]) if bk and bk != k else None
    dt = boot(P[k], P[bk], unit="task") if d else None
    allt = pooled(k)
    used = [l for l in allt if l.get("tools_called")]
    use = 100 * len(used) / len(allt)
    sig = "" if d is None else ("yes" if d[1] > 0 or d[2] < 0 else "no")
    md.append(f"| {k} | {len(L[k])} | {ci(t)} | {ci(d, True) if d else '--'} | {sig} | "
              f"{use:.1f} | {ci(dt, True) if dt else '--'} |")
    if split in ("dev", "test"):
        tt = boot(P[k], unit="task")
        widths_t.append((tt[2] - tt[1]) / (t[2] - t[1]))
        if d:
            widths_d.append((dt[2] - dt[1]) / (d[2] - d[1]))
            if (dt[1] > 0 or dt[2] < 0) != (d[1] > 0 or d[2] < 0):
                flips.append(k)
        sizes = []
        for n in names:  # toolbox behind each run: final_dev_<tb>_s1 -> <tb>; final_build_x_o0_eval_dev -> final_build_x_o0
            m = re.match(r"(final_build_[a-z]+_o\d)_", n)
            tbn = m.group(1) if m else {"Unverified": "unverified", "Self-maker": "selfmaker",
                                        "Frontier-maker": "frontiermaker"}.get(maker)
            if tbn:
                sizes.append(len(list((RES / tbn / "toolbox").glob("*.json"))))
        r1 = lambda x: f"{x:.1f}"  # noqa: E731
        rows_csv.append({"split": split, "toolbox": tb, "mode": mode, "maker": maker,
                         "n_orders": "" if not tb else (len(L[k]) if tb == "90" else 1), "n_runs": len(L[k]),
                         "TGC": r1(t[0]), "TGC_lo": r1(t[1]), "TGC_hi": r1(t[2]),
                         "dTGC_vs_base": r1(d[0]) if d else "", "dTGC_lo": r1(d[1]) if d else "", "dTGC_hi": r1(d[2]) if d else "",
                         "tool_use_rate": r1(use) if mode != "base" else "",
                         "TGC_tool_used": r1(tgc(used)) if used else "",
                         "toolbox_size": r1(sum(sizes) / len(sizes)) if sizes else "",
                         "complete_runs": len(L[k]), "n_task_runs": len(allt)})
with open(OUT / "size_effect_cluster.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows_csv[0]))
    w.writeheader()
    w.writerows(rows_csv)
mean = lambda v: sum(v) / len(v)  # noqa: E731
md += ["", f"Task-level intervals are {100 * (1 - mean(widths_t)):.0f}% narrower for TGC and "
           f"{100 * (1 - mean(widths_d)):.0f}% narrower for Δ ({100 * (1 - mean(widths_t + widths_d)):.0f}% over both). "
           f"Differences whose significance changes with task-level resampling: {', '.join(flips) or 'none'}.",
       "", "Width of the dev TGC intervals (points): " +
       ", ".join(f"{k} {boot(P[k])[2] - boot(P[k])[1]:.1f}" for k in RUNS if RUNS[k][0] == "dev")]

md += ["", "### TGC per run (seed or build order)", ""]
for k in RUNS:
    line = f"- {k}: " + " / ".join(f"{tgc(r):.1f}" for r in L[k])
    bk = base_of(k)
    if bk and bk != k and RUNS[k][1] == "90":
        line += "  (Δ vs Base per order: " + " / ".join(f"{100 * mean([per_task([r])[t] - P[bk][t] for t in P[k]]):+.1f}" for r in L[k]) + ")"
    md.append(line)

# ---------- Table 2 ----------
md += ["", "## Table 2: runs with and without a tool call", "",
       "| key | called: runs | TGC | Base on same tasks | successes | no call: runs | TGC | Base on same tasks | successes |",
       "|---|---|---|---|---|---|---|---|---|"]
for k in RUNS:
    bk = base_of(k)
    if not bk or bk == k or RUNS[k][0] == "t0":
        continue
    allt = pooled(k)
    cells = []
    for part in ([l for l in allt if l.get("tools_called")], [l for l in allt if not l.get("tools_called")]):
        b = 100 * mean([P[bk][l["task_id"]] for l in part]) if part else float("nan")
        cells += [str(len(part)), f"{tgc(part):.1f}", f"{b:.1f}", str(sum(l["success"] for l in part))]
    md.append(f"| {k} | " + " | ".join(cells) + " |")
docs_called = [l for l in pooled("test_docs90") if l.get("tools_called")]
md += ["", f"Docs-only 90 on test: {len(docs_called)} runs try to call a note; "
           f"{sum(any('NameError' in (s['output'] or '') for s in l['steps']) for l in docs_called)} of them hit a NameError."]

# ---------- paired comparisons quoted in the text ----------
md += ["", "## Paired comparisons between conditions (scenario bootstrap)", ""]
for a, b in [("test_docs40", "test_fm40"), ("test_fm40", "test_fm90"), ("test_fmo90", "test_fm90"),
             ("dev_fmo90", "dev_fm90"), ("test_docs40", "test_docs90"), ("dev_docs40", "dev_fm40")]:
    md.append(f"- {a} − {b}: {ci(boot(P[a], P[b]), True)}")

# ---------- Table 3 ----------
md += ["", "## Table 3: toolbox builds", "",
       "| toolbox | kept | size | hard-coded % | params | stream TGC | solved per build | maker $ | worker $ | build $ | checks used | accepted after outcome check |",
       "|---|---|---|---|---|---|---|---|---|---|---|---|"]
n_params = lambda t: len(ast.parse(f"def {t['signature']}: pass").body[0].args.args)  # noqa: E731
for label, tbs in BUILDS40 + BUILDS90:
    st = []
    checks, oc_acc, solved = Counter(), 0, []
    for tb in tbs:
        stream = load(tb)
        tools = [json.loads(p.read_text()) for p in (RES / tb / "toolbox").glob("*.json")]
        mi = [l["maker_info"] for l in stream if isinstance(l.get("maker_info"), dict)]
        checks.update(m.get("check") or "midway (no field)" for m in mi)
        oc_acc += sum(1 for l in stream if isinstance(l.get("maker_info"), dict)
                      and l["maker_info"].get("check") == "outcome" and l.get("new_tool"))
        solved.append(sum(l["success"] for l in stream))
        st.append({"n": len(stream), "kept": sum(1 for l in stream if l.get("new_tool")), "size": len(tools),
                   "hard": 100 * mean([t["hardcoded"] for t in tools]), "par": mean([n_params(t) for t in tools]),
                   "stream": tgc(stream), "maker": sum(m.get("cost", 0) for m in mi),
                   "worker": sum(l.get("cost", 0) or 0 for l in stream)})
    a = lambda key: mean([s[key] for s in st])  # noqa: E731
    md.append(f"| {label} | {a('kept'):.1f}/{a('n'):.0f} | {a('size'):.1f} | {a('hard'):.1f} | {a('par'):.2f} | {a('stream'):.1f} | "
              f"{', '.join(map(str, solved))} | {a('maker'):.2f} | {a('worker'):.2f} | {a('maker') + a('worker'):.2f} | "
              f"{dict(checks)} | {oc_acc} |")

# ---------- failure analysis ----------
cands = json.loads((OUT / "failure_candidates.json").read_text())
md += ["", "## Failure analysis (dev, 40-task toolboxes)", "",
       f"{len(cands)} runs where an offered tool was called, no call raised an exception, and the task failed: " +
       ", ".join(f"{k} {v}" for k, v in sorted(Counter(re.sub(r'final_dev_|_s\d', '', c['run']) for c in cands).items())) +
       ". Types are in final/failure_examples.md."]

# ---------- cost ----------
md += ["", "## Cost", ""]
bc, bq = mean([l.get("cost", 0) or 0 for l in pooled("dev_base")]), P["dev_base"]
fw = mean([l.get("cost", 0) or 0 for l in pooled("fw_dev")])
p0, pf = mean(list(bq.values())), mean(list(P["fw_dev"].values()))
md += [f"- Base worker: {100 * bc:.2f} cents/task on dev, {100 * bc / p0:.2f} cents per solved task.",
       f"- Sonnet 5.5 as worker: {100 * fw:.2f} cents/task ({fw / bc:.1f}x Base), {100 * fw / pf:.2f} cents per solved task "
       f"({(fw / pf) / (bc / p0):.2f}x Base)."]
for k, label, build in [("dev_fm40", "Frontier 40 on dev", "frontiermaker")]:
    c, p = mean([l.get("cost", 0) or 0 for l in pooled(k)]), mean(list(P[k].values()))
    stream = load(build)
    bcost = sum(l["maker_info"].get("cost", 0) for l in stream if isinstance(l.get("maker_info"), dict)) + \
        sum(l.get("cost", 0) or 0 for l in stream)
    md.append(f"- {label}: {100 * c:.2f} cents/task; break-even on cost per solved task after "
              f"{bcost / (p * bc / p0 - c):.0f} tasks (build ${bcost:.2f}).")
tot = defaultdict(float)
for d in sorted(RES.iterdir()):
    files = list(d.glob("*.json")) + list((d / "stream").glob("*.json"))
    for f in files:
        l = json.loads(f.read_text())
        tot["final" if d.name.startswith("final_") else "midway"] += (l.get("cost", 0) or 0) + (
            l["maker_info"].get("cost", 0) if isinstance(l.get("maker_info"), dict) else 0)
md.append(f"- API cost logged in results/: final runs ${tot['final']:.2f}, midway runs ${tot['midway']:.2f}, "
          f"total ${tot['final'] + tot['midway']:.2f}. (The OpenRouter key showed $73.41 at the end, which also counts "
          "pilots, discarded runs and retried calls.)")

# ---------- appendix ----------
md += ["", "## Appendix: SGC, steps, worker cost, failure types", "",
       "| key | SGC % | steps | cents/task | finished, wrong | step limit | success |", "|---|---|---|---|---|---|---|"]
for k in RUNS:
    allt = pooled(k)
    ft = Counter(failure_type(l) for l in allt)
    md.append(f"| {k} | {sgc(k):.1f} | {mean([l['n_steps'] for l in allt]):.1f} | "
              f"{100 * mean([l.get('cost', 0) or 0 for l in allt]):.2f} | {ft['finished, wrong result']} | "
              f"{ft['step limit (never finished)']} | {ft['success']} |")

# ---------- instruction similarity (dev vs test against the 40 training tasks) ----------
def tfidf_nearest(train, queries, fit):
    """Cosine similarity of each query to its nearest training text. TF-IDF as in scikit-learn's defaults
    (lowercase, tokens of 2+ word characters, smoothed idf, L2 norm), fitted on `fit`."""
    tok = lambda s: re.findall(r"\b\w\w+\b", s.lower())  # noqa: E731
    docs = [tok(d) for d in fit]
    df = Counter(w for d in docs for w in set(d))
    idf = {w: math.log((1 + len(docs)) / (1 + c)) + 1 for w, c in df.items()}

    def vec(s):
        v = {w: n * idf[w] for w, n in Counter(w for w in tok(s) if w in idf).items()}
        nm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {w: x / nm for w, x in v.items()}

    T = [vec(s) for s in train]
    return [max(sum(x * u.get(w, 0.0) for w, x in vec(q).items()) for u in T) for q in queries]


ins = {l["task_id"]: l["instruction"] for k in ("dev_base", "test_base") for l in L[k][0]}
train40 = [l["instruction"] for l in load("frontiermaker")]
ids = {"dev": sorted(P["dev_base"]), "test": sorted(P["test_base"])}
sim = {}
for sp in ids:
    vals = tfidf_nearest(train40, [ins[t] for t in ids[sp]], train40 + list(ins.values()))
    g = defaultdict(list)
    for t, x in zip(ids[sp], vals):
        g[scen_of(t)].append(x)
    sim[sp] = list(g.values())
flat = lambda gs: [x for g in gs for x in g]  # noqa: E731
rng, bs = random.Random(0), []
for _ in range(B):
    a = flat([sim["dev"][rng.randrange(len(sim["dev"]))] for _ in sim["dev"]])
    b = flat([sim["test"][rng.randrange(len(sim["test"]))] for _ in sim["test"]])
    bs.append(mean(a) - mean(b))
bs.sort()
md += ["", "## Instruction similarity to the 40 training tasks", "",
       f"Mean TF-IDF cosine to the nearest of the 40 training instructions: dev {mean(flat(sim['dev'])):.2f}, "
       f"test {mean(flat(sim['test'])):.2f}, difference {mean(flat(sim['dev'])) - mean(flat(sim['test'])):.2f} "
       f"[{bs[int(0.025 * B)]:.3f}, {bs[int(0.975 * B) - 1]:.3f}] (scenarios resampled within each split)."]

(OUT / "report_numbers.md").write_text("\n".join(md) + "\n")
print("\n".join(md))
