"""Toolbox size over the 90-task training stream (3 orders per maker)."""
import json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path
R = Path(__file__).resolve().parent.parent
RES = R.parent / "code/results"
plt.rcParams.update({"font.family": "serif", "font.serif": ["STIXGeneral", "DejaVu Serif"], "font.size": 8})
fig, ax = plt.subplots(figsize=(3.1, 1.9))
for k, lab, c in [("frontiermaker", "Frontier-maker", "#2b6cb0"), ("fmoutcome", "Frontier-maker + outcome check", "#1d3557"), ("selfmaker", "Self-maker", "#e07a2e")]:
    for o in range(3):
        logs = [json.loads(p.read_text()) for p in sorted((RES / f"final_build_{k}_o{o}/stream").glob("*.json"), key=lambda p: p.stat().st_mtime)]
        # order of the stream = the task order used in the build
        sizes = [l["toolbox_size"] for l in logs]
        sizes.sort()  # size is non-decreasing over the stream
        ax.plot(range(1, len(sizes) + 1), sizes, color=c, lw=1.1, alpha=0.85, ls=["-", "--", ":"][o], label=lab if o == 0 else None)
ax.set_xlabel("training tasks seen"); ax.set_ylabel("toolbox size")
for s in ("top", "right"): ax.spines[s].set_visible(False)
ax.legend(frameon=False, fontsize=7, loc="upper left")
fig.tight_layout(); fig.savefig(R / "fig_growth.pdf", bbox_inches="tight"); print("ok")
