"""Run one condition.

  python run.py base  --split dev                       # Base: no toolbox
  python run.py build --split train --n 40 --name sm    # Self-maker: grow toolbox on a train stream
  python run.py eval  --split dev --toolbox sm          # evaluate with the frozen toolbox

Results go to results/<name>/<task_id>.json (resumable).
"""
import argparse
import json
import random
import time
from pathlib import Path

from appworld import load_task_ids

import llm
from agent import run_task
from toolbox import Toolbox, make_tool

ROOT = Path(__file__).parent
RES = ROOT / "results"


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1))


def task_list(split, n, seed):
    ids = load_task_ids(split)
    if seed is not None:
        random.Random(seed).shuffle(ids)
    return ids[:n] if n else ids


def run_parallel(ids, name, tb=None, workers=2, docs_only=False):
    out = RES / name

    def one(tid):
        f = out / f"{tid}.json"
        if f.exists():
            return
        t0 = time.time()
        tools = tb.retrieve_for(tid) if tb else None
        try:
            log = run_task(tid, f"{name}", tools=tools, docs_only=docs_only)
        except Exception as e:  # noqa: BLE001
            msg = repr(e)
            if any(k in msg for k in ("Client Error", "Server Error", "exceeded", "TimeoutError", "RuntimeError({'id'")):
                # API / quota failure, not the agent's fault: leave no record so a rerun retries the task
                print(f"[{name}] {tid} API failure, not saved: {msg[:150]}", flush=True)
                return
            log = {"task_id": tid, "success": False, "error": msg, "n_steps": 0}
        log["seconds"] = round(time.time() - t0, 1)
        save(f, log)
        print(f"[{name}] {tid} success={log['success']} steps={log['n_steps']} {log['seconds']}s", flush=True)

    if workers <= 1:
        for tid in ids:
            one(tid)
    else:  # separate processes: one AppWorld per process
        import multiprocessing as mp
        global _ONE
        _ONE = one
        with mp.get_context("fork").Pool(workers) as pool:
            pool.map(_call_one, ids, chunksize=1)


_ONE = None


def _call_one(tid):
    return _ONE(tid)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["base", "build", "eval"])
    ap.add_argument("--split", default="dev")
    ap.add_argument("--n", type=int, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--name", default=None)
    ap.add_argument("--toolbox", default=None)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--shard", type=int, default=0, help="run tasks i where i %% nshards == shard")
    ap.add_argument("--nshards", type=int, default=1)
    ap.add_argument("--no-verify", action="store_true")
    ap.add_argument("--verify", choices=["exec", "outcome"], default="exec",
                    help="build: exec = tool defines + test call runs; outcome = also complete the source task and pass "
                         "world.evaluate() (only when the source task was solved, else exec)")
    ap.add_argument("--docs-only", action="store_true",
                    help="eval: show retrieved tools as non-callable notes, do not define them")
    # worker decoding (tool maker always stays at temperature 0)
    ap.add_argument("--temperature", type=float, default=None)
    ap.add_argument("--top-p", type=float, default=None)
    ap.add_argument("--top-k", type=int, default=None)
    ap.add_argument("--decode-seed", type=int, default=None, help="sampling seed sent to the API (default 0)")
    ap.add_argument("--nucleus", action="store_true", help="shortcut: temperature 0.7, top_p 0.8, top_k 20")
    a = ap.parse_args()
    if a.nucleus:
        llm.DECODING.update(temperature=0.7, top_p=0.8, top_k=20)
    for k, v in [("temperature", a.temperature), ("top_p", a.top_p), ("top_k", a.top_k), ("seed", a.decode_seed)]:
        if v is not None:
            llm.DECODING[k] = v
    print("worker decoding:", llm.DECODING, "| maker:", llm.MAKER, flush=True)
    ids = task_list(a.split, a.n, a.seed)
    if a.mode != "build":
        ids = ids[a.shard::a.nshards]

    if a.mode == "base":
        run_parallel(ids, a.name or f"base_{a.split}", workers=a.workers)

    elif a.mode == "build":  # sequential: toolbox L_t grows after every task (trigger = every task)
        name = a.name or "selfmaker"
        tb = Toolbox(RES / name / "toolbox")
        for tid in ids:
            f = RES / name / "stream" / f"{tid}.json"
            if f.exists():
                continue
            t0 = time.time()
            tools = tb.retrieve(_instruction(tid))
            log = run_task(tid, f"{name}_stream", tools=tools)
            tool, info = make_tool(log, tb, f"{name}_stream", verify_tools=not a.no_verify, verify_mode=a.verify)
            if tool:
                tb.add(tool)
            log["new_tool"] = tool["name"] if tool else None
            log["maker_info"] = info
            log["toolbox_size"] = len(tb.tools)
            log["seconds"] = round(time.time() - t0, 1)
            save(f, log)
            print(f"[build {name}] {tid} success={log['success']} new_tool={log['new_tool']} "
                  f"|L|={len(tb.tools)} {log['seconds']}s", flush=True)

    elif a.mode == "eval":
        tb = Toolbox(RES / a.toolbox / "toolbox")
        tb.retrieve_for = lambda tid: tb.retrieve(_instruction(tid))
        run_parallel(ids, a.name or f"{a.toolbox}_eval_{a.split}", tb=tb, workers=a.workers, docs_only=a.docs_only)


def _instruction(tid):
    from appworld.task import Task
    return Task.load(task_id=tid).instruction


if __name__ == "__main__":
    main()
