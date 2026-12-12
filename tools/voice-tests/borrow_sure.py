"""Free placement (no rough timing at all): how well does "both models agree" (sure) tell a usable result from a bad
one? The 20 hand-timed songs, the production set-up (Baseline + line starts 0.8, the MTL model as second opinion),
with the TEXT right, or borrowed from "another version": a verse missing, a verse too many, some words different,
or another song altogether."""
import os, sys, random
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fastvoice as fv
from evaljam import songs, truth
C = "/tmp/jamcache"
N = songs()
VOCAB = sorted({w for n in N for _, _, x in truth(n)[0] for w in x.split()})

def place(name, lines):
    """lines = [(true time or None, text)] -> (per line: time, sure), by the production recipe"""
    z = np.load(f"{C}/{name}.npz")
    E, E2 = z["base"].astype(np.float32), z["mtl"].astype(np.float32)
    toks, owner = fv.phones_for([x for _, x in lines])
    starts, seen = [], set()
    for (li, wi) in owner:
        starts.append(li >= 0 and li not in seen)
        if li >= 0:
            seen.add(li)
    T = min(len(E), len(E2), len(z["bdr"]))
    extra = (starts, np.log(np.maximum(z["bdr"][:T], 1e-6)) * 0.8)
    fake = [(0, 0, x) for _, x in lines]
    a = fv.lines_from(fv.viterbi(E[:T], toks, fv.BLANK, None, extra), owner, fake, fv.STEP)
    b = fv.lines_from(fv.viterbi(E2[:T], toks, fv.BLANK, None, extra), owner, fake, fv.STEP)
    return [(ra["t"], ra["t"] is not None and rb["t"] is not None and abs(ra["t"] - rb["t"]) <= 0.3) for ra, rb in zip(a, b)]

def variants(name, rng):
    L = [(t, x) for t, _, x in truth(name)[0]]
    n = len(L)
    other = [(None, x) for t, _, x in truth(rng.choice([m for m in N if m != name]))[0]]
    a = rng.randrange(3, max(4, n - 12))
    yield "right words", L
    yield "8 sung lines missing from the text", L[:a] + L[a + 8:]
    yield "8 lines too many (not sung here)", L[:a] + other[5:13] + L[a:]
    yield "1 word in 7 different", [(t, " ".join(rng.choice(VOCAB) if rng.random() < 0.15 else w for w in x.split())) for t, x in L]
    yield "first 6 lines missing (video starts later)", L[6:]
    yield "another song's words", other

if __name__ == "__main__":
    rows = {}
    for name in N:
        rng = random.Random(len(name) * 7 + 1)
        for label, lines in variants(name, rng):
            res = place(name, lines)
            real = [(abs(t - tt), s) for (t, s), (tt, _) in zip(res, lines) if tt is not None and t is not None]
            sure = sum(1 for t, s in res if s) / max(1, sum(1 for t, s in res if t is not None))
            ok04 = np.mean([d <= 0.4 for d, _ in real]) if real else float("nan")
            ok1 = np.mean([d <= 1.0 for d, _ in real]) if real else float("nan")
            far = np.mean([d > 5 for d, _ in real]) if real else float("nan")
            rows.setdefault(label, []).append((sure, ok04, ok1, far, name))
    for label, v in rows.items():
        v.sort()
        print(f"\n== {label}: sure share lowest {v[0][0]:.2f}, middle {v[len(v)//2][0]:.2f}, highest {v[-1][0]:.2f}")
        for lo, hi in ((0, 0.3), (0.3, 0.6), (0.6, 0.75), (0.75, 0.85), (0.85, 1.01)):
            g = [x for x in v if lo <= x[0] < hi]
            if g:
                print(f"   sure {lo:.2f}-{min(hi,1):.2f}: {len(g):2d} songs | lines on time (0.4 s) {100*np.nanmean([x[1] for x in g]):5.1f}% (worst song {100*np.nanmin([x[1] for x in g]):5.1f}%) | within 1 s {100*np.nanmean([x[2] for x in g]):5.1f}% | more than 5 s out {100*np.nanmean([x[3] for x in g]):4.1f}%")
    import json
    json.dump({k: [[float(a), float(b), float(c), float(d), n] for a, b, c, d, n in v] for k, v in rows.items()}, open("/tmp/borrow_sure.json", "w"))
