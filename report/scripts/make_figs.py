"""Report figures from final/size_effect_cluster.csv (scenario-cluster bootstrap CIs, written by code/report_numbers.py)."""
import csv, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path
R = Path(__file__).resolve().parent.parent
rows = list(csv.DictReader(open(R.parent / "final/size_effect_cluster.csv")))
def get(split, tb, mode, maker):
    for r in rows:
        if r["split"] == split and r["toolbox"] == tb and r["mode"] == mode and r["maker"] == maker:
            return float(r["TGC"]), float(r["TGC_lo"]), float(r["TGC_hi"])
    return None
FM, DO, SM, UV, FMO = "#2b6cb0", "#2a9d8f", "#e07a2e", "#d64545", "#1d3557"
conds = [("Frontier-maker 40 (27 tools)", "40", "callable", "Frontier-maker", FM, "o"),
         ("Frontier-maker 40, docs-only", "40", "docs-only", "Frontier-maker", DO, "o"),
         ("Frontier-maker 90 (55 tools)", "90", "callable", "Frontier-maker", FM, "s"),
         ("Frontier-maker 90 + outcome check", "90", "callable", "Frontier-maker+outcome", FMO, "D"),
         ("Frontier-maker 90, docs-only", "90", "docs-only", "Frontier-maker", DO, "s"),
         ("Self-maker 40 (14 tools)", "40", "callable", "Self-maker", SM, "o"),
         ("Self-maker 90 (28 tools)", "90", "callable", "Self-maker", SM, "s"),
         ("Unverified 40 (32 tools)", "40", "callable", "Unverified", UV, "o")]
plt.rcParams.update({"font.family": "serif", "font.serif": ["STIXGeneral", "DejaVu Serif"], "mathtext.fontset": "stix", "font.size": 8})
fig, axes = plt.subplots(1, 2, figsize=(6.3, 2.35), sharey=True)
for ax, split, title in [(axes[0], "dev", "dev (57 tasks, 19 scenarios)"), (axes[1], "test", "test-normal (168 tasks, 56 scenarios)")]:
    b = get(split, "", "base", "")
    ax.axvspan(b[1], b[2], color="0.88", zorder=0)
    ax.axvline(b[0], color="0.35", ls="--", lw=0.8, zorder=1)
    ax.text(b[0] + 0.4, len(conds) - 0.35, f"Base {b[0]:.1f}", fontsize=7, color="0.3", va="bottom")
    for i, (lab, tb, mode, mk, c, m) in enumerate(conds):
        y = len(conds) - 1 - i
        v = get(split, tb, mode, mk)
        if v is None:
            ax.text(1, y, "not run", fontsize=7, color="0.5", va="center", style="italic")
            continue
        ax.plot([v[1], v[2]], [y, y], color=c, lw=2.2, alpha=0.45, solid_capstyle="round")
        ax.plot(v[0], y, marker=m, color=c, ms=4.5, zorder=3)
        ax.text(v[2] + 0.6, y, f"{v[0]:.1f}", fontsize=7, va="center", color=c)
    ax.set_title(title, fontsize=8.5)
    ax.set_xlim(0, 42); ax.set_xlabel("Task Goal Completion (%)")
    ax.grid(axis="x", color="0.92", lw=0.6); ax.set_axisbelow(True)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
axes[0].set_yticks(range(len(conds))); axes[0].set_yticklabels([c[0] for c in conds][::-1])
axes[0].set_ylim(-0.6, len(conds) - 0.1)
fig.tight_layout(w_pad=1.0)
fig.savefig(R / "fig_tgc.pdf", bbox_inches="tight")
fig.savefig(R / "fig_tgc.png", dpi=200, bbox_inches="tight")
print("ok")
