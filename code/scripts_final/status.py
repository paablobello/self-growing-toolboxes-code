"""Progress + cost of all final_* runs.  python scripts_final/status.py"""
import glob, json, os, re, sys
from pathlib import Path
R = Path(__file__).parent.parent / "results"
tot_w = tot_m = 0.0
rows = []
for d in sorted(R.glob("final_*")):
    files = list(d.glob("*.json")) or list((d / "stream").glob("*.json"))
    logs = [json.loads(f.read_text()) for f in files]
    if not logs:
        rows.append((d.name, 0, None, 0, 0)); continue
    w = sum(l.get("cost", 0) or 0 for l in logs)
    m = sum((l.get("maker_info") or {}).get("cost", 0) if isinstance(l.get("maker_info"), dict) else 0 for l in logs)
    tot_w += w; tot_m += m
    tg = 100 * sum(l["success"] for l in logs) / len(logs)
    errs = sum(1 for l in logs if l.get("error"))
    extra = ""
    if (d / "toolbox").exists():
        extra = f" |L|={len(list((d/'toolbox').glob('*.json')))}"
    rows.append((d.name, len(logs), tg, w + m, errs, extra))
for r in rows:
    if r[2] is None: print(f"{r[0]:42s} 0"); continue
    print(f"{r[0]:42s} n={r[1]:3d} TGC={r[2]:5.1f} ${r[3]:.3f} err={r[4]}{r[5]}")
print(f"TOTAL worker ${tot_w:.2f} maker ${tot_m:.2f} = ${tot_w+tot_m:.2f}")
logs = glob.glob(str(R.parent / "logs" / "final_*.log"))
n429 = sum(open(f, errors="ignore").read().count("429 rate limit") for f in logs)
nret = sum(open(f, errors="ignore").read().count("[llm retry") for f in logs)
print(f"llm retries: {nret} (429: {n429})")
