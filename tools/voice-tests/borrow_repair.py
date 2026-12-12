"""Repair rule 2: only RUNS of lines that were barely heard and not agreed on are dropped (a verse this video doesn't
have), then the rest is placed again. Then: how good is "sure" as a per-line stamp of approval?"""
import os, sys, random, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from evaljam import songs, truth
from borrow_sure import variants, N
from borrow_conf import place2, stats

def runs(flags, least):
    out, i = set(), 0
    while i < len(flags):
        if flags[i]:
            j = i
            while j < len(flags) and flags[j]:
                j += 1
            if j - i >= least:
                out.update(range(i, j))
            i = j
        else:
            i += 1
    return out

def repair(name, lines, low=0.25, least=3, rounds=2):
    cur, res = lines, place2(name, [x for _, x in lines])
    first = res
    for _ in range(rounds):
        bad = runs([r["t"] is not None and r["conf"] < low and not r["sure"] for r in res], least)
        if not bad or len(cur) - len(bad) < 6:
            break
        cur = [ln for i, ln in enumerate(cur) if i not in bad]
        res = place2(name, [x for _, x in cur])
    return first, cur, res

if __name__ == "__main__":
    low, least = float(sys.argv[1]) if len(sys.argv) > 1 else 0.25, int(sys.argv[2]) if len(sys.argv) > 2 else 3
    out, stamp = {}, {}
    for name in N:
        rng = random.Random(len(name) * 7 + 1)
        for label, lines in variants(name, rng):
            first, cur, res = repair(name, lines, low, least)
            b, a = stats(first, lines), stats(res, cur)
            ra, rk = sum(1 for tt, _ in lines if tt is not None), sum(1 for tt, _ in cur if tt is not None)
            out.setdefault(label, []).append((b, a, ra, rk, len(lines) - ra, len(cur) - rk))
            for r, (tt, _) in zip(res, cur):
                if r["t"] is None:
                    continue
                good = tt is not None and abs(r["t"] - tt) <= 0.4
                near = tt is not None and abs(r["t"] - tt) <= 1.0
                stamp.setdefault(label, []).append((r["sure"], good, near, tt is None, r["conf"]))
    print(f"repair: drop runs of {least}+ lines with conf < {low} and not sure; place again")
    for label, v in out.items():
        g = lambda k, i: np.nanmean([x[k][i] for x in v])
        w = lambda k: np.nanmin([x[k][0] for x in v])
        rk = sum(x[3] for x in v) / max(1, sum(x[2] for x in v)); fa = sum(x[4] for x in v); fk = sum(x[5] for x in v)
        print(f"  {label:42s} on time {g(0,0):5.1f}% -> {g(1,0):5.1f}% (worst song {w(0):5.1f}% -> {w(1):5.1f}%) | >5 s out {g(0,1):4.1f}% -> {g(1,1):4.1f}% | sung lines kept {100*rk:5.1f}% | unsung kept {fk}/{fa} | sure after: lowest {min(x[1][2] for x in v):.2f}, middle {np.median([x[1][2] for x in v]):.2f}")
    print("\nafter repair, line by line: lines stamped 'sure' vs not")
    for label, v in stamp.items():
        s = [x for x in v if x[0]]; u = [x for x in v if not x[0]]
        pr = lambda g, k: 100 * np.mean([x[k] for x in g]) if g else float("nan")
        print(f"  {label:42s} sure: {100*len(s)/len(v):5.1f}% of lines, of those {pr(s,1):5.1f}% on time ({pr(s,2):5.1f}% within 1 s, {pr(s,3):4.1f}% not sung here) | not sure: {pr(u,1):5.1f}% on time, {pr(u,2):5.1f}% within 1 s")
    json.dump({k: [[list(map(float, x[0])), list(map(float, x[1])), x[2], x[3], x[4], x[5]] for x in v] for k, v in out.items()}, open("/tmp/borrow_repair.json", "w"))
