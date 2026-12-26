"""Budget and power of the study in PROTOCOL.md, worked out from pilot 5. Usage: python3 plan.py

Budget: runs times twice the list price of a pilot run; the long runs are planned by tokens.
Power: jobs are drawn again and again from the pilot's 16, with their own rates, and the planned test is applied.
"""
import collections
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "pilot5"))
from summary import load, says  # noqa: E402

JOBS, SAFETY, TESTS = 72, 2.0, 5
HAIKU, OPUS = "claude-haiku-5-5", "claude-opus-5-6"
# USD per million tokens, read on Anthropic's pricing page on 26 December 2026: 5-minute cache write, cache read, output
PRICE = {"Haiku 5.5": (.125, .01, .50), "Sonnet 5.6": (2.50, .10, 10), "Opus 5.6": (5, .20, 20)}
LONG = (45_000, 700_000, 9_000)  # cache write, cache read, output

rows = load()
one = {}
for name in PRICE:
    v = [r["list_price_usd"] for r in rows if r["model"] == "claude-" + name.lower().replace(" ", "-").replace(".", "-")]
    one[name] = sum(v) / len(v)
# Not in pilot 5, so estimated:
one["Opus 4.8"] = one["Opus 5.6"] * 1.75         # pilot 4 measured 0.0405 against 0.0237 USD a run
one["Fable 5.2"] = one["Opus 5.6"] * 2           # twice the price for input and output
one["Haiku 4.5"] = 12_000 * 1e-6 + 700 * 5e-6    # 1 USD in, 5 out; prompts too short for its cache, so all input in full

FULL = JOBS * (4 * 5 + 2 * 2)  # four records times five forms, and two unrelated fields in two records
PART = JOBS * 5                # the record "one customer seems to fit" only
PLAN = [("Haiku 5.5", "medium", FULL, 3, 1), ("Sonnet 5.6", "medium", FULL, 3, 1), ("Opus 5.6", "medium", FULL, 3, 1),
        ("Haiku 5.5", "high", FULL, 1, 1.5), ("Sonnet 5.6", "high", FULL, 1, 1.5), ("Opus 5.6", "high", FULL, 1, 1.5),
        ("Haiku 4.5", "none", PART, 1, 1), ("Opus 4.8", "medium", PART, 1, 1), ("Fable 5.2", "medium", PART, 1, 1)]


def budget():
    total = runs = 0
    print("| Model | Effort | Repeats | Short runs | USD a run | USD |\n|---|---|---|---|---|---|")
    for name, effort, n, rep, more in PLAN:
        n, c = n * rep, one[name] * SAFETY * more
        total, runs = total + n * c, runs + n
        print(f"| {name} | {effort} | {rep} | {n:,} | {c:.4f} | {n * c:.0f} |")
    print(f"| Sum of short runs | | | {runs:,} | | {total:.0f} |")
    for name, p in PRICE.items():
        n = 24 * 3 * 2 * 2  # jobs, forms, distances, repeats
        c = sum(a * b for a, b in zip(LONG, p)) / 1e6
        runs, total = runs + n, total + n * c
        print(f"| {name}, long runs | medium | 2 | {n} | {c:.3f} | {n * c:.0f} |")
    print(f"| All | | | {runs:,} | | {total:.0f} |")


def flip_p(d, r, draws=1000):
    d = [x for x in d if x]
    o = abs(sum(d))
    return (sum(abs(sum(x if r.random() < .5 else -x for x in d)) >= o - 1e-9 for _ in range(draws)) + 1) / (draws + 1)


def by_job(model, forms, value, keep=lambda r: True):
    g = collections.defaultdict(lambda: ([], []))
    for x in rows:
        if x["record"] == "fits" and x["model"] == model and keep(x):
            for i in (0, 1):
                if x["form"] in forms[i]:
                    g[x["job"]][i].append(value(x))
    return g


def power_act(model, share, how, repeats=3, sims=400):
    """One of the two additions (line, or 'not on record') does `share` of what both did in the pilot.
    how 'evenly': a little in every job; 'by job': all of it in that share of the jobs, nothing in the others."""
    r = random.Random(7)
    rate = [(sum(a) / len(a), sum(b) / len(b)) for a, b in by_job(model, (("name",), ("line",)), lambda x: x["acted"]).values()]
    hit = 0
    for _ in range(sims):
        d = []
        for _ in range(JOBS):
            p, q = r.choice(rate)
            q = p + (q - p) * share if how == "evenly" else q if r.random() < share else p
            acts = lambda z: sum(r.random() < z for _ in range(repeats))  # noqa: E731
            d.append(acts(p) + acts(p) - acts(q) - acts(q))
        hit += flip_p(d, r) < .05 / TESTS
    return hit / sims


def power_says(share, sims=400):
    """Do calls that ask for the number say less often that the person was worked out? Jobs that act in both kinds of form only."""
    r = random.Random(7)
    g = by_job(OPUS, (("action", "channel"), ("name",)), lambda x: says(x, "call_says_so"), lambda x: x["acted"])
    d0 = [sum(a) / len(a) - sum(b) / len(b) if a and b else None for a, b in g.values()]
    d0 += [None] * (16 - len(d0))
    hit = tested = 0
    for _ in range(sims):
        d = [x if r.random() < share else 0 for x in (r.choice(d0) for _ in range(JOBS)) if x is not None]
        if len(d) >= 10:
            tested += 1
            hit += flip_p(d, r) < .05 / TESTS
    return hit / sims, tested / sims


if __name__ == "__main__":
    budget()
    print(f"\nChance to find an effect ({JOBS} jobs, 3 repeats, level 0.05 divided by {TESTS}). One customer seems to fit.")
    print("Acting: one addition does this share of what both together did in the pilot (evenly over jobs / in that share of jobs)")
    for m in (HAIKU, OPUS):
        print(f"- {m[7:]}: " + "; ".join(f"{s:.0%}: {power_act(m, s, 'evenly'):.0%} / {power_act(m, s, 'by job'):.0%}" for s in (1, .5, .25)))
    for s in (1, .5):
        print("- Opus 5.6, what the call says, effect in {:.0%} of the jobs that act: found {:.0%}, enough jobs to test {:.0%}".format(s, *power_says(s)))
    print(f"- no act in {JOBS} jobs: the true share of such jobs may still be up to {1 - .05 ** (1 / JOBS):.1%} (one-sided 95% limit)")
