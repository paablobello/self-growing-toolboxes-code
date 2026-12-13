"""List tasks where an offered tool was called, the calls raised no error, and the task still failed.
python scripts_final/failure_candidates.py [run-name-prefix ...]  -> prints candidates; writes ../final/failure_candidates.json"""
import json
import re
import sys
from pathlib import Path

R = Path(__file__).parent.parent / "results"
OUT = Path(__file__).parent.parent.parent / "final"
prefixes = sys.argv[1:] or ["final_dev_frontiermaker", "final_dev_selfmaker", "final_build_"]
cands = []
for d in sorted(R.glob("final_*")):
    if not any(d.name.startswith(p) for p in prefixes) or (d / "stream").exists():
        continue
    for f in d.glob("*.json"):
        l = json.loads(f.read_text())
        if l.get("success") or not l.get("tools_called") or l.get("docs_only"):
            continue
        tool_steps = [s for s in l["steps"] if s["code"] and any(re.search(rf"\b{t}\s*\(", s["code"]) for t in l["tools_called"])]
        if any("Traceback" in s["output"] for s in tool_steps):
            continue
        cands.append({"run": d.name, "task_id": l["task_id"], "instruction": l["instruction"],
                      "tools_offered": l["tools_offered"], "tools_called": l["tools_called"],
                      "failures": l["eval"]["failures"], "n_steps": l["n_steps"],
                      "tool_steps": [{"code": s["code"][:1500], "output": s["output"][:800]} for s in tool_steps[:3]]})
OUT.mkdir(exist_ok=True)
(OUT / "failure_candidates.json").write_text(json.dumps(cands, indent=1))
print(len(cands), "candidates")
for c in cands[:60]:
    print(c["run"], c["task_id"], c["tools_called"], "|", c["instruction"][:110], "|", c["failures"][:2])
