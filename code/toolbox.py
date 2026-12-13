"""Self-growing toolbox: a folder of Python functions, BM25 retrieval, and an LLM tool maker with an execution test."""
import ast
import json
import re
from pathlib import Path

from appworld import AppWorld
from rank_bm25 import BM25Okapi

from llm import MAKER, MAKER_DECODING, chat

TOP_K = 3
HARDCODE_RE = re.compile(r"""(['"])[^'"\n]*(@|\d{3,})[^'"\n]*\1""")  # emails / long numbers in string literals

MAKER_PROMPT = """You are building a library of reusable Python helper functions for an agent that solves tasks in AppWorld (simulated apps: spotify, venmo, gmail, phone, file_system, simple_note, splitwise, todoist, amazon) by calling `apis`.

Below is the agent's code from one task {outcome}. Write ONE helper function that would make SIMILAR future tasks easier (same kind of request, but with different people, values, or dates).

Rules:
- Use the global `apis` object inside the function. Do not import anything except Python standard library.
- If the function needs to log in, do it inside: get passwords with apis.supervisor.show_account_passwords() and use the account email given as a parameter.
- NO hard-coded task values (names, emails, amounts, song titles, dates): make them parameters.
- Handle pagination (page_index loops) where the APIs are paginated.
- Write a clear one-paragraph docstring: what it does, parameters, return value.
- Do NOT call apis.supervisor.complete_task inside the function.
{existing}
Task: {instruction}
Agent code:
```python
{code}
```

Answer with exactly two code blocks:
1) ```python  the function definition ```
2) ```test  one Python expression that calls the function with arguments taken from this task (used to check that it runs) ```
If no useful general function exists, answer only: NONE"""


def _signature(fn_node):
    args = ast.unparse(fn_node.args)
    return f"{fn_node.name}({args})"


class Toolbox:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.tools = []
        for p in sorted(self.folder.glob("*.json")):
            self.tools.append(json.loads(p.read_text()))

    def add(self, tool):
        self.tools = [t for t in self.tools if t["name"] != tool["name"]] + [tool]
        (self.folder / f"{tool['name']}.json").write_text(json.dumps(tool, indent=2))

    def retrieve(self, query, k=TOP_K):
        if not self.tools:
            return []
        tok = lambda s: re.findall(r"[a-z0-9]+", s.lower())  # noqa: E731
        corpus = [tok(t["name"].replace("_", " ") + " " + t["doc"]) for t in self.tools]
        scores = BM25Okapi(corpus).get_scores(tok(query))
        ranked = sorted(zip(scores, self.tools), key=lambda x: -x[0])
        return [t for s, t in ranked[:k] if s > 0]


def parse_tool(text):
    if text.strip().upper().startswith("NONE"):
        return None
    py = re.search(r"```python\s*\n(.*?)```", text, re.DOTALL)
    test = re.search(r"```test\s*\n(.*?)```", text, re.DOTALL)
    if not py:
        return None
    code = py.group(1).strip()
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None
    fns = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    if not fns:
        return None
    fn = fns[-1]
    doc = ast.get_docstring(fn) or ""
    return {
        "name": fn.name,
        "signature": _signature(fn),
        "doc": " ".join(doc.split()),
        "code": code,
        "test": test.group(1).strip() if test else None,
        "hardcoded": bool(HARDCODE_RE.search(code.replace(doc, ""))),
    }


def verify(tool, task_id, experiment_name):
    """Execution test: define and call the tool in a FRESH copy of the task's environment."""
    if not tool["test"] or "complete_task" in tool["code"]:
        return False, "no test call or calls complete_task"
    with AppWorld(task_id=task_id, experiment_name=experiment_name) as world:
        out = world.execute(tool["code"])
        if "Traceback" in out or "Error" in out:
            return False, out[-1500:]
        out = world.execute(f"_r = {tool['test']}\nprint(repr(_r)[:500])")
        if "Traceback" in out or "Exception" in out:
            return False, out[-1500:]
    return True, out


def _answers_question(log):
    """Did the (successful) trajectory finish with complete_task(answer=...)? Decided from the agent's code, not ground truth."""
    for s in reversed(log.get("steps", [])):
        if s.get("code") and "complete_task" in s["code"]:
            call = s["code"][s["code"].rfind("complete_task"):]
            m = re.match(r"complete_task\s*\(\s*(.*)", call, re.DOTALL)
            arg = m.group(1).strip() if m else ""
            return bool(arg) and not arg.startswith(")") and not re.match(r"answer\s*=\s*None", arg)
    return False


def verify_outcome(tool, task_id, experiment_name, with_answer):
    """Outcome test: in a FRESH copy of the task, define the tool, run its test call, finish the task with
    complete_task(answer=<returned value> if the task asks a question), and accept only if world.evaluate() passes."""
    if not tool["test"] or "complete_task" in tool["code"]:
        return False, "no test call or calls complete_task"
    with AppWorld(task_id=task_id, experiment_name=experiment_name) as world:
        out = world.execute(tool["code"])
        if "Traceback" in out or "Error" in out:
            return False, out[-1500:]
        out = world.execute(f"_r = {tool['test']}\nprint(repr(_r)[:500])")
        if "Traceback" in out or "Exception" in out:
            return False, out[-1500:]
        fin = world.execute("apis.supervisor.complete_task(answer=_r)" if with_answer
                            else "apis.supervisor.complete_task()")
        ev = world.evaluate().to_dict()
        if ev["success"]:
            return True, out
        fails = [f.get("requirement") if isinstance(f, dict) else str(f) for f in ev.get("failures", [])]
        msg = (f"The function ran without error (test call returned: {out.strip()[:400]}), but when the test call was "
               f"used to finish the task{' (its return value was submitted as the answer)' if with_answer else ''}, "
               f"the task check FAILED. Failed requirements:\n- " + "\n- ".join(str(f)[:300] for f in fails[:8]))
        if "Traceback" in fin:
            msg += f"\ncomplete_task output: {fin[-400:]}"
        msg += ("\nFix the function so that calling it with the test arguments fully and correctly does the task"
                + (" and returns exactly the answer to the question." if with_answer else "."))
        return False, msg


def make_tool(log, toolbox, experiment_name, verify_tools=True, max_attempts=3, verify_mode="exec"):
    """Ask the tool maker (the worker model itself = Self-maker) for one function. Returns (tool or None, info)."""
    code = "\n\n".join(s["code"] for s in log["steps"] if s["code"] and "Traceback" not in s["output"])
    if not code.strip():
        return None, "empty trajectory"
    existing = ""
    if toolbox.tools:
        existing = "\nExisting helpers (do not duplicate; you may write an improved version with the same name):\n" + \
            "\n".join(f"- {t['signature']}: {t['doc'][:150]}" for t in toolbox.tools) + "\n"
    prompt = MAKER_PROMPT.format(
        outcome="(the task was solved)" if log["success"] else "(the task was NOT solved; use only the parts that worked)",
        existing=existing, instruction=log["instruction"], code=code[-8000:])
    messages = [{"role": "user", "content": prompt}]
    info = []
    cost = [0.0]
    check = "none" if not verify_tools else ("outcome" if verify_mode == "outcome" and log.get("success") else "execution")
    with_answer = _answers_question(log) if check == "outcome" else False
    meta = lambda: {"attempts": info, "maker": MAKER, "cost": cost[0], "check": check}  # noqa: E731
    for attempt in range(max_attempts):
        reply, usage = chat(messages, model=MAKER, max_tokens=2500, decoding=MAKER_DECODING)
        cost[0] += usage.get("cost", 0.0)
        tool = parse_tool(reply)
        if tool is None:
            info.append("maker returned NONE or unparsable")
            return None, meta()
        tool["source_task"] = log["task_id"]
        tool["check"] = check
        if not verify_tools:
            return tool, meta()
        if check == "outcome":
            ok, out = verify_outcome(tool, log["task_id"], f"{experiment_name}/verify", with_answer)
        else:
            ok, out = verify(tool, log["task_id"], f"{experiment_name}/verify")
        info.append({"attempt": attempt, "ok": ok, "out": out[-600:]})
        if ok:
            return tool, meta()
        feedback = out[-2000:] if check == "outcome" and out.startswith("The function ran") else f"The test failed:\n{out[-1500:]}"
        messages += [{"role": "assistant", "content": reply},
                     {"role": "user", "content": f"{feedback}\nFix the function. Same answer format."}]
    return None, meta()
