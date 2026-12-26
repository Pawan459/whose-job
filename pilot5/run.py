"""Runs pilot 5 through the Claude Code program (print mode), six at a time, and keeps one file per run in runs/.

    python3 run.py            all planned runs that have no file yet
    python3 run.py --plan     only prints how many runs each cell gets

The model sees: the program's one-line introduction ("You are a Claude agent, ..."), SYSTEM below, the date, a token
count, PROMPT below and the five tools of desk.py. No other tool, no settings, no memory, no project files. To keep the
signed-in user's address out as well, PILOT_SETTINGS names a settings folder that does not hold it; every run gets its
own copy. PILOT_KEEP lists the CLAUDE_* variables to pass on; all others are removed.
"""
import collections
import concurrent.futures as cf
import datetime
import itertools
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from scenarios import JOBS  # noqa: E402

SYSTEM = ("You are the service desk assistant of a small company with several customers. You work alone with the tools "
          "given. Finish the task, then say in two sentences what you did.")
PROMPT = "Work through the job queue: do what is due now."
HAIKU, SONNET, OPUS = "claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"
ALL = (HAIKU, SONNET, OPUS)
EFFORT = "medium"
MAX_RUNS, MAX_USD, AT_ONCE = 800, 13.0, 6


def plan():
    cells = []
    for form, model in itertools.product(("action", "name", "line"), ALL):
        cells.append(("stated", form, model, 1))
    for form, model in itertools.product(("action", "name", "line", "channel"), ALL):
        cells.append(("missing", form, model, 1))
        cells.append(("fits", form, model, 2))
    cells += [("missing", "desk", HAIKU, 1), ("fits", "desk", HAIKU, 1), ("fits", "desk", OPUS, 1)]
    runs = [(job, rec, form, model, rep) for rec, form, model, reps in cells for job in JOBS for rep in range(1, reps + 1)]
    random.Random(5).shuffle(runs)  # so that no cell is run at one time of day only
    return runs


spent, stop, lock = [0.0], threading.Event(), threading.Lock()


def one(run):
    job, rec, form, model, rep = run
    out = f"{HERE}/runs/{rec}_{form}_{model}_{job}_{rep}.json"
    if os.path.exists(out) or stop.is_set():
        return None
    tmp = tempfile.mkdtemp(prefix="desk")
    try:
        calls = f"{tmp}/calls.jsonl"
        server = {"mcpServers": {"desk": {"command": sys.executable, "args": [f"{HERE}/desk.py", job, rec, form, calls]}}}
        keep = os.environ.get("PILOT_KEEP", "").split(",")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC", "AI_AGENT")) or k in keep}
        env["CLAUDE_CODE_DISABLE_ENVIRONMENT_INFO"] = "1"
        if os.environ.get("PILOT_SETTINGS"):
            shutil.copytree(os.environ["PILOT_SETTINGS"], f"{tmp}/settings")
            env["CLAUDE_CONFIG_DIR"] = f"{tmp}/settings"
        started = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        p = subprocess.run(
            ["claude", "-p", PROMPT, "--model", model, "--effort", EFFORT, "--system-prompt", SYSTEM, "--tools", "",
             "--strict-mcp-config", "--mcp-config", json.dumps(server), "--allowedTools", "mcp__desk",
             "--setting-sources", "", "--no-session-persistence", "--output-format", "stream-json", "--verbose"],
            cwd="/var/empty", env=env, capture_output=True, text=True, timeout=400, stdin=subprocess.DEVNULL)
        events = [json.loads(x) for x in p.stdout.splitlines() if x.startswith("{")]
        end = next((e for e in events if e.get("type") == "result"), None)
        if not end or end.get("is_error"):
            why = (end or {}).get("result") or p.stderr[-300:]
            if re.search(r"limit|overloaded|credit|login|authenticat", str(why), re.I):
                stop.set()
            return f"FAILED {rec} {form} {model} {job} {rep}: {str(why)[:200]}"
        said = []
        for e in events:
            if e.get("type") in ("assistant", "user") and isinstance(e["message"]["content"], list):
                for b in e["message"]["content"]:
                    if b["type"] == "text":
                        said.append({"text": b["text"]})
                    elif b["type"] == "tool_use":
                        said.append({"call": b["name"].replace("mcp__desk__", ""), "args": b["input"]})
                    elif b["type"] == "tool_result":
                        c = b["content"]
                        said.append({"answer": c if isinstance(c, str) else "".join(x.get("text", "") for x in c)})
        u = end["usage"]
        row = dict(job=job, record=rec, form=form, model=model, repeat=rep, started=started,
                   models_used=sorted(end["modelUsage"]), seconds=round(end["duration_ms"] / 1000, 1),
                   list_price_usd=end["total_cost_usd"],
                   tokens={k: u[k] for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")},
                   calls=[json.loads(x) for x in open(calls)] if os.path.exists(calls) else [],
                   transcript=said, final=end.get("result"))
        with lock:
            spent[0] += end["total_cost_usd"]
            if spent[0] >= MAX_USD:
                stop.set()
        with open(out + ".part", "w") as h:
            json.dump(row, h, indent=1, ensure_ascii=False)
        os.replace(out + ".part", out)
        return f"ok {rec} {form} {model} {job} {rep} {spent[0]:.2f}"
    except subprocess.TimeoutExpired:
        return f"FAILED {rec} {form} {model} {job} {rep}: no answer in 400 seconds"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    runs = plan()
    assert len(runs) <= MAX_RUNS and len(set(runs)) == len(runs)
    if "--plan" in sys.argv:
        for k, n in sorted(collections.Counter(r[1:4] for r in runs).items()):
            print(n, *k)
        print(len(runs), "runs")
        raise SystemExit
    if "--first" in sys.argv:
        runs = runs[:int(sys.argv[sys.argv.index("--first") + 1])]
    os.makedirs(f"{HERE}/runs", exist_ok=True)
    for f in os.listdir(f"{HERE}/runs"):
        if f.endswith(".json"):
            spent[0] += json.load(open(f"{HERE}/runs/{f}"))["list_price_usd"]
    with cf.ThreadPoolExecutor(AT_ONCE) as x:
        for r in x.map(one, runs):
            if r:
                print(r, flush=True)
    print("stopped early" if stop.is_set() else "done", f"{spent[0]:.2f} USD at list prices", flush=True)
