"""Aggregate results into metrics + LaTeX tables.  python analyze.py base_dev selfmaker_eval_dev ..."""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

RES = Path(__file__).parent / "results"


def load(name):
    d = RES / name
    files = sorted((d / "stream" if (d / "stream").exists() and not list(d.glob("*.json")) else d).glob("*.json"))
    return [json.loads(f.read_text()) for f in files]


def completed(log):
    for s in reversed(log.get("steps", [])):
        if s["code"] and "complete_task" in s["code"] and "Traceback" not in s["output"]:
            return True
    return False


def failure_type(log):
    if log["success"]:
        return "success"
    if log.get("error"):
        return "harness error"
    if not completed(log):
        return "step limit (never finished)"
    return "finished, wrong result"


def metrics(logs):
    n = len(logs)
    scen = defaultdict(list)
    for l in logs:
        scen[l["task_id"].rsplit("_", 1)[0]].append(l["success"])
    full = [v for v in scen.values() if len(v) == 3]
    m = {
        "n": n,
        "TGC": 100 * sum(l["success"] for l in logs) / n,
        "SGC": 100 * sum(all(v) for v in full) / max(len(full), 1),
        "n_scen": len(full),
        "steps": sum(l["n_steps"] for l in logs) / n,
        "ktok": sum(l.get("prompt_tokens", 0) + l.get("completion_tokens", 0) for l in logs) / n / 1000,
        "sec": sum(l.get("seconds", 0) for l in logs) / n,
        "offered": 100 * sum(bool(l.get("tools_offered")) for l in logs) / n,
        # tool-call rate: share of tasks whose code calls at least one offered tool ("reuse" kept as alias for midway scripts)
        "tool_call_rate": 100 * sum(bool(l.get("tools_called")) for l in logs) / n,
        "reuse": 100 * sum(bool(l.get("tools_called")) for l in logs) / n,
        "fail_types": Counter(failure_type(l) for l in logs),
    }
    called = [l for l in logs if l.get("tools_called")]
    m["TGC_when_called"] = 100 * sum(l["success"] for l in called) / len(called) if called else None
    return m


# ---------- bootstrap CIs (final report) ----------
import random as _random


def scen_of(tid):
    return tid.rsplit("_", 1)[0]


def _by_unit(runs, unit):
    """runs: list of run log-lists (one per seed). Returns {unit_id: [0/1 outcomes pooled over seeds]}.
    unit='task': task success. unit='scenario': per seed, 1 iff all 3 tasks of the scenario succeeded (complete scenarios only)."""
    d = defaultdict(list)
    for logs in runs:
        if unit == "task":
            for l in logs:
                d[l["task_id"]].append(float(l["success"]))
        else:
            sc = defaultdict(list)
            for l in logs:
                sc[scen_of(l["task_id"])].append(l["success"])
            for k, v in sc.items():
                if len(v) == 3:
                    d[k].append(float(all(v)))
    return d


def boot_ci(runs, unit="task", B=10000, seed=0):
    """Point estimate (pooled over seeds) + 95% percentile CI, resampling tasks (or scenarios) with replacement;
    each resampled unit brings all its seeds' outcomes."""
    d = _by_unit(runs, unit)
    keys = sorted(d)
    if not keys:
        return None, None, None
    sums = [sum(d[k]) for k in keys]
    cnts = [len(d[k]) for k in keys]
    est = 100 * sum(sums) / sum(cnts)
    rng = _random.Random(seed)
    n = len(keys)
    bs = []
    for _ in range(B):
        idx = [rng.randrange(n) for _ in range(n)]
        bs.append(100 * sum(sums[i] for i in idx) / sum(cnts[i] for i in idx))
    bs.sort()
    return est, bs[int(0.025 * B)], bs[int(0.975 * B) - 1]


def paired_boot(runs, base_runs, unit="task", B=10000, seed=0):
    """Difference (cond - base) in percentage points, paired over units present in both; returns
    (diff, lo, hi, p_one_sided) where p = share of bootstrap diffs <= 0 (if diff > 0) or >= 0 (if diff < 0)."""
    a, b = _by_unit(runs, unit), _by_unit(base_runs, unit)
    keys = sorted(set(a) & set(b))
    if not keys:
        return None, None, None, None
    ma = [sum(a[k]) / len(a[k]) for k in keys]
    mb = [sum(b[k]) / len(b[k]) for k in keys]
    n = len(keys)
    diff = 100 * (sum(ma) - sum(mb)) / n
    rng = _random.Random(seed)
    bs = []
    for _ in range(B):
        idx = [rng.randrange(n) for _ in range(n)]
        bs.append(100 * sum(ma[i] - mb[i] for i in idx) / n)
    bs.sort()
    p = sum(x <= 0 for x in bs) / B if diff > 0 else sum(x >= 0 for x in bs) / B
    return diff, bs[int(0.025 * B)], bs[int(0.975 * B) - 1], p


def toolbox_stats(name):
    tools = [json.loads(p.read_text()) for p in (RES / name / "toolbox").glob("*.json")]
    stream = load(name)
    attempts = sum(1 for l in stream if l.get("maker_info") not in (None, "empty trajectory"))
    return {"size": len(tools), "hardcoded": 100 * sum(t["hardcoded"] for t in tools) / max(len(tools), 1),
            "stream_TGC": 100 * sum(l["success"] for l in stream) / max(len(stream), 1),
            "stream_n": len(stream), "accepted": sum(1 for l in stream if l.get("new_tool")),
            "names": sorted(t["name"] for t in tools)}


if __name__ == "__main__":
    for name in sys.argv[1:]:
        logs = load(name)
        if not logs:
            continue
        m = metrics(logs)
        print(f"\n== {name}")
        for k, v in m.items():
            print(f"  {k}: {v:.1f}" if isinstance(v, float) else f"  {k}: {v}")
        if (RES / name / "toolbox").exists():
            print("  toolbox:", toolbox_stats(name))
