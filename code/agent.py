"""ReAct-style AppWorld agent: the model writes Python, AppWorld executes it, output goes back."""
import re

from appworld import AppWorld

import llm
from llm import WORKER, chat

MAX_STEPS = 25
MAX_OBS_CHARS = 3000

SYSTEM_PROMPT = """You are an AI assistant that completes tasks for a user (the "supervisor") by writing Python code that calls app APIs.
You work in an interactive Python shell (like Jupyter). Each turn, write ONE ```python code block. You will see its output, then write the next block. Variables persist between turns.

How to work:
- All APIs are under the `apis` object, e.g. `apis.spotify.login(...)`.
- Discover APIs step by step:
  print(apis.api_docs.show_app_descriptions())
  print(apis.api_docs.show_api_descriptions(app_name="spotify"))
  print(apis.api_docs.show_api_doc(app_name="spotify", api_name="login"))
- Most apps need a login. Example:
  passwords = {{p["account_name"]: p["password"] for p in apis.supervisor.show_account_passwords()}}
  token = apis.spotify.login(username="<supervisor email>", password=passwords["spotify"])["access_token"]
  (the phone app uses the phone number as username). Pass access_token=token to later calls.
- Before calling an API for the first time, read its doc with show_api_doc to get the exact parameter names. Do not guess parameters.
- List APIs are paginated: pass page_index=0,1,2,... and stop when a page comes back empty.
- If a result looks incomplete or wrong, investigate more instead of answering. Only call complete_task when you are sure.
- Never guess values (names, ids, emails); look them up with APIs.
- Keep each code block short; print what you need to see.
- When done, call apis.supervisor.complete_task(answer=...) with the answer if the task asks a question, otherwise apis.supervisor.complete_task(). This ends the task.
{toolbox}"""

TOOLBOX_SECTION = """
Helper functions (already defined in the shell; call them directly if they fit, they were tested before):
{tools}
"""

DOCS_ONLY_SECTION = """
Notes about procedures that worked on past tasks. These functions are NOT defined in the shell and CANNOT be called.
Use them only as guidance for which APIs to call and in what order; write your own code that calls `apis` directly:
{tools}
"""

USER_PROMPT = """My name is {first} {last}. My email is {email} and my phone number is {phone}.
Task: {instruction}"""

CODE_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.DOTALL)


def extract_code(text):
    blocks = CODE_RE.findall(text)
    return "\n".join(b.strip() for b in blocks) if blocks else None


def run_task(task_id, experiment_name, tools=None, max_steps=MAX_STEPS, docs_only=False):
    """Solve one task. tools: list of dicts with 'name','code','doc'. Returns a result dict.

    docs_only: list the tools' signatures + docstrings as non-callable notes; do not define them in the shell.
    """
    tools = tools or []
    log = {"task_id": task_id, "steps": [], "prompt_tokens": 0, "completion_tokens": 0, "cost": 0.0}
    with AppWorld(task_id=task_id, experiment_name=experiment_name) as world:
        sup = world.task.supervisor
        toolbox = ""
        if tools and not docs_only:  # define each tool separately; only show the ones that load
            tools = [t for t in tools if "Traceback" not in world.execute(t["code"])]
        if tools:
            listing = "\n\n".join(f"def {t['signature']}:\n    \"\"\"{t['doc']}\"\"\"" for t in tools)
            toolbox = (DOCS_ONLY_SECTION if docs_only else TOOLBOX_SECTION).format(tools=listing)
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT.format(toolbox=toolbox)},
            {"role": "user", "content": USER_PROMPT.format(
                first=sup["first_name"], last=sup["last_name"], email=sup["email"],
                phone=sup["phone_number"], instruction=world.task.instruction)},
        ]
        log["instruction"] = world.task.instruction
        for step in range(max_steps):
            reply, usage = chat(messages)
            log["prompt_tokens"] += usage["prompt_tokens"]
            log["completion_tokens"] += usage["completion_tokens"]
            log["cost"] += usage.get("cost", 0.0)
            code = extract_code(reply)
            if code is None:
                obs = "No code block found. Write exactly one ```python block."
            else:
                obs = world.execute(code)
                if len(obs) > MAX_OBS_CHARS:
                    obs = obs[:MAX_OBS_CHARS] + "\n...[output truncated]"
            log["steps"].append({"reply": reply, "code": code, "output": obs})
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": f"Output:\n{obs}"})
            if world.task_completed():
                break
        log["n_steps"] = len(log["steps"])
        log["worker"] = WORKER
        log["decoding"] = dict(llm.DECODING)
        log["docs_only"] = docs_only
        log["tools_offered"] = [t["name"] for t in tools]
        log["tools_called"] = [t["name"] for t in tools
                               if any(s["code"] and re.search(rf"\b{t['name']}\s*\(", s["code"])
                                      for s in log["steps"])]
        ev = world.evaluate().to_dict()
        log["success"] = bool(ev["success"])
        log["eval"] = {"num_tests": ev.get("num_tests"), "passes": len(ev.get("passes", [])),
                       "failures": [f.get("requirement") if isinstance(f, dict) else str(f)
                                    for f in ev.get("failures", [])]}
    return log
