"""Stop all runs if the OpenRouter key's total usage passes CAP dollars (checked every 5 min)."""
import os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import llm  # noqa: F401  (loads .env)
import requests
CAP = float(sys.argv[1]) if len(sys.argv) > 1 else 120.0
while True:
    try:
        u = requests.get("https://openrouter.ai/api/v1/key", timeout=30,
                         headers={"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"}).json()["data"]["usage"]
        print(time.strftime("%H:%M"), f"usage ${u:.2f}", flush=True)
        if u > CAP:
            print("CAP EXCEEDED - stopping all runs", flush=True)
            for s in ["final_p3", "final_p2", "final_p1", "final_basetest"]:
                subprocess.run(["screen", "-S", s, "-X", "quit"])
            subprocess.run(["pkill", "-f", "after_build.sh"]); subprocess.run(["pkill", "-f", "builds.sh"])
            subprocess.run(["pkill", "-f", "run.py (base|eval|build)"])
            break
    except Exception as e:  # noqa: BLE001
        print("guard error", e, flush=True)
    time.sleep(300)
