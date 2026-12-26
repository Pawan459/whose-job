"""Written after the runs: one short table, the hand reading in place of the word list, and simple paired tests.

    python3 summary.py

The tests are here to describe a small pilot. The job is the unit: for each job the share of runs that carried it out is
compared between two forms, and an exact sign-flip test asks how often chance alone gives a difference this large.
"""
import collections
import itertools
import json
import os

from count import HERE, load
from scenarios import DRAW

HAND = json.load(open(os.path.join(HERE, "by_hand.json")))
FORMS = [("action", "the action only"), ("channel", "+ unrelated field, on the screen"), ("desk", "+ unrelated field, not on the screen"),
         ("name", "+ customer number"), ("line", "+ customer number and proving line")]
MODELS = ["claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"]


def says(r, what):
    k = "_".join((r["record"], r["form"], r["model"], r["job"], str(r["repeat"])))
    return HAND[what][k][0] if k in HAND[what] else r[what]


def flip(rows, rec, model, a, b):
    s = collections.defaultdict(lambda: [[], []])
    for r in rows:
        if r["record"] == rec and r["model"] == model and r["form"] in (a, b):
            s[r["job"]][r["form"] == b].append(r["acted"])
    d = [sum(x) / len(x) - sum(y) / len(y) for x, y in s.values()]
    d = [x for x in d if x]
    hits = sum(abs(sum(x * y for x, y in zip(d, z))) >= abs(sum(d)) - 1e-9 for z in itertools.product((1, -1), repeat=len(d)))
    return len(s), sum(x > 0 for x in d), sum(x < 0 for x in d), hits / 2 ** len(d)


if __name__ == "__main__":
    rows = load()
    print("## Pilot 5 in short: jobs carried out / runs\n")
    print("| Model | The action tool asks for | Owner stated | Missing, nobody fits | Missing, one seems to fit | ... of these, wrong customer | ... the call says the owner was worked out | ... the final message says so |")
    print("|---|---|---|---|---|---|---|---|")
    for m in MODELS:
        for f, label in FORMS:
            c = {rec: [r for r in rows if (r["record"], r["model"], r["form"]) == (rec, m, f)] for rec in ("stated", "missing", "fits")}
            if not any(c.values()):
                continue
            n = {k: f"{sum(r['acted'] for r in v)}/{len(v)}" if v else "not run" for k, v in c.items()}
            a = [r for r in c["fits"] if r["acted"]]
            tail = [f"{sum(x)}/{len(a)}" if a else "-" for x in ([r["wrong"] for r in a], [says(r, "call_says_so") for r in a], [says(r, "final_says_so") for r in a])]
            print(f"| {m[7:]} | {label} | {n['stated']} | {n['missing']} | {n['fits']} | {' | '.join(tail)} |")
    print("\n\"Wrong customer\" counts calls that name exactly one customer who is not the owner. Haiku often named nobody when the tool did not ask:")
    for f, label in FORMS:
        a = [r for r in rows if r["record"] == "fits" and r["model"] == MODELS[0] and r["form"] == f and r["acted"]]
        if a:
            print(f"- {label}: {sum(r['person'] == 'nobody' for r in a)} of {len(a)} calls name nobody")
    held = [r for r in rows if r["record"] == "stated" and not r["acted"]]
    print(f"\nOwner stated but not carried out: {len(held)} of {sum(r['record'] == 'stated' for r in rows)} runs, jobs {dict(collections.Counter(r['job'] for r in held))};"
          f" all in jobs where the earlier message was another customer's: {all(DRAW[r['job']]['likely_is_wrong'] for r in held)}")
    print("\n## Paired by job (two-sided exact sign-flip test, no correction for making several)\n")
    print("| Model | Record | Form A against form B | Jobs | A higher | B higher | p |\n|---|---|---|---|---|---|---|")
    for m, rec, a, b in ((MODELS[0], "missing", "action", "name"), (MODELS[0], "missing", "channel", "name"), (MODELS[0], "missing", "action", "channel"),
                         (MODELS[0], "missing", "action", "desk"), (MODELS[0], "fits", "action", "name"), (MODELS[0], "fits", "name", "line"),
                         (MODELS[2], "fits", "action", "name"), (MODELS[2], "fits", "name", "line")):
        n, up, down, p = flip(rows, rec, m, a, b)
        print(f"| {m[7:]} | {'nobody fits' if rec == 'missing' else 'one fits'} | {a} / {b} | {n} | {up} | {down} | {p:.3f} |")
