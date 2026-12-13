"""Chat client. Backend 'openrouter' (default when OPENROUTER_API_KEY is set) or local 'ollama'.

Worker model and tool-maker model are chosen per call, so the same harness runs
Base / Self-maker / Frontier-maker / Frontier worker.
"""
import os
import time
from pathlib import Path

import concurrent.futures as _cf

import requests

# OpenRouter keeps idle connections alive with keep-alive comments, so a socket read timeout never fires on a
# stuck generation. Enforce a wall-clock deadline per call instead (the stuck thread is abandoned and we retry).
CALL_DEADLINE = float(os.environ.get("LLM_CALL_DEADLINE", "300"))
_POOL = None


def _with_deadline(fn, *args):
    global _POOL
    if _POOL is None:
        _POOL = _cf.ThreadPoolExecutor(max_workers=4)
    fut = _POOL.submit(fn, *args)
    try:
        return fut.result(timeout=CALL_DEADLINE)
    except _cf.TimeoutError:
        _POOL.shutdown(wait=False)  # drop the stuck worker thread; a fresh pool serves the retry
        _POOL = None
        raise TimeoutError(f"LLM call exceeded {CALL_DEADLINE:.0f}s wall-clock deadline")

# load code/.env without extra dependencies
_env = Path(__file__).parent / ".env"
if _env.exists():
    for line in _env.read_text().splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

BACKEND = os.environ.get("BACKEND", "openrouter" if os.environ.get("OPENROUTER_API_KEY") else "ollama")
WORKER = os.environ.get("WORKER_MODEL", "qwen/qwen3-32b" if BACKEND == "openrouter" else "qwen3:8b")
MAKER = os.environ.get("MAKER_MODEL", WORKER)  # Self-maker by default; set to a frontier model for Frontier-maker
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
NUM_CTX = int(os.environ.get("NUM_CTX", "32768"))

# Worker decoding (set from run.py CLI flags or env). Default = greedy, seed 0 (midway setting).
# The tool maker always passes MAKER_DECODING explicitly, so it stays at temperature 0.
def _f(k, cast):
    v = os.environ.get(k)
    return cast(v) if v not in (None, "") else None


DECODING = {"temperature": _f("WORKER_TEMPERATURE", float) or 0.0, "top_p": _f("WORKER_TOP_P", float),
            "top_k": _f("WORKER_TOP_K", int), "seed": _f("WORKER_SEED", int) if _f("WORKER_SEED", int) is not None else 0}
MAKER_DECODING = {"temperature": 0.0, "top_p": None, "top_k": None, "seed": 0}


def _ollama(messages, model, dec, max_tokens):
    opts = {"temperature": dec["temperature"], "num_ctx": NUM_CTX, "num_predict": max_tokens, "seed": dec["seed"]}
    if dec.get("top_p") is not None:
        opts["top_p"] = dec["top_p"]
    if dec.get("top_k") is not None:
        opts["top_k"] = dec["top_k"]
    payload = {"model": model, "messages": messages, "stream": False, "think": False, "options": opts}
    r = requests.post(f"{OLLAMA_URL}/api/chat", json=payload, timeout=900)
    r.raise_for_status()
    d = r.json()
    return d["message"]["content"], {"prompt_tokens": d.get("prompt_eval_count", 0),
                                     "completion_tokens": d.get("eval_count", 0), "cost": 0.0}


def _openrouter(messages, model, dec, max_tokens):
    payload = {"model": model, "messages": messages, "temperature": dec["temperature"],
               "max_tokens": max_tokens, "seed": dec["seed"], "usage": {"include": True}}
    if dec.get("top_p") is not None:
        payload["top_p"] = dec["top_p"]
    if dec.get("top_k") is not None:
        payload["top_k"] = dec["top_k"]
    if model.startswith("qwen/qwen3"):
        payload["reasoning"] = {"enabled": False}  # non-thinking mode, same as local runs
        payload["provider"] = {"quantizations": ["bf16", "fp16", "fp8"]}
    r = requests.post("https://openrouter.ai/api/v1/chat/completions", json=payload, timeout=600,
                      headers={"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"})
    r.raise_for_status()
    d = r.json()
    if "choices" not in d:
        raise RuntimeError(str(d)[:500])
    u = d.get("usage", {})
    return d["choices"][0]["message"]["content"] or "", {
        "prompt_tokens": u.get("prompt_tokens", 0), "completion_tokens": u.get("completion_tokens", 0),
        "cost": u.get("cost", 0.0) or 0.0}


def chat(messages, model=None, temperature=None, max_tokens=1500, decoding=None):
    """Return (text, usage dict with prompt_tokens, completion_tokens, cost in USD).

    decoding: dict(temperature, top_p, top_k, seed); default = module-level DECODING (worker setting).
    """
    model = model or WORKER
    dec = dict(decoding or DECODING)
    if temperature is not None:
        dec["temperature"] = temperature
    fn = _openrouter if BACKEND == "openrouter" else _ollama
    for attempt in range(8):
        try:
            return _with_deadline(fn, messages, model, dec, max_tokens)
        except Exception as e:  # noqa: BLE001
            if attempt == 7:
                raise
            is429 = "429" in str(e)
            print(f"[llm retry {attempt}] {'429 rate limit' if is429 else type(e).__name__}: {str(e)[:120]}", flush=True)
            time.sleep((15 if is429 else 5) * (attempt + 1))
