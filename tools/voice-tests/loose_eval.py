"""The production fastvoice.py's loose placement (lines may be left out, unknown singing between lines) against the
plain one, on the 20 hand-timed songs with words borrowed from 'another version'. Uses the saved listening."""
import os, sys, random, json, time
import numpy as np
sys.path.insert(0, "/home/claude/bar-ticker/karaoke-pc")
import fastvoice as pv                                     # the real one
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from evaljam import songs, truth
C = "/tmp/jamcache"
N = songs()
VOCAB = sorted({w for n in N for _, _, x in truth(n)[0] for w in x.split()})

def variants(name, rng):
    L = [(t, x) for t, _, x in truth(name)[0]]
    n = len(L)
    other = [(None, x) for t, _, x in truth(rng.choice([m for m in N if m != name]))[0]]
    a = rng.randrange(3, max(4, n - 12))
    yield "right words", L
    yield "8 sung lines missing from the text", L[:a] + L[a + 8:]
    yield "8 lines too many (not sung here)", L[:a] + other[5:13] + L[a:]
    yield "8 too many at the end", L + other[5:13]
    yield "1 word in 7 different", [(t, " ".join(rng.choice(VOCAB) if rng.random() < 0.15 else w for w in x.split())) for t, x in L]
    yield "first 6 lines missing (video starts later)", L[6:]
    yield "6 too many at the start", other[20:26] + L
    yield "another song's words", other

_Z = {}
def arrays(name):
    if name not in _Z:
        z = np.load(f"{C}/{name}.npz")
        T = min(len(z["base"]), len(z["mtl"]), len(z["bdr"]))
        _Z.clear()
        _Z[name] = (z["base"][:T].astype(np.float32), z["mtl"][:T, :41].astype(np.float32) if z["mtl"].shape[1] > 41 else z["mtl"][:T].astype(np.float32), z["bdr"][:T])
    return _Z[name]

def place(name, texts, loose=None):
    """-> per line {"t", "conf", "sure"}; loose = (leave, other) or None for the plain way"""
    E, E2, starts = arrays(name)
    toks, owner = pv.tokens_for(texts)
    first, seen = [], set()
    for li, _ in owner:
        first.append(li >= 0 and li not in seen)
        seen.add(li)
    extra = (first, np.log(np.maximum(starts, 1e-6)) * 0.8)
    if loose is None:
        a, b = pv.viterbi(E, toks, pv.BLANK, None, extra), pv.viterbi(E2, toks, pv.BLANK, None, extra)
    else:
        a = pv.viterbi_loose(E, toks, owner, pv.BLANK, extra, leave=loose[0], other=loose[1])
        b = pv.viterbi_loose(E2, toks, owner, pv.BLANK, extra, leave=loose[0], other=loose[1])
    ra, rb = pv.lines_from(a, owner, texts), pv.lines_from(b, owner, texts)
    return [dict(t=x["t"], conf=x["conf"], sure=x["t"] is not None and y["t"] is not None and abs(x["t"] - y["t"]) <= 0.3, t2=y["t"]) for x, y in zip(ra, rb)]

def table(loose, only=None, quiet=False):
    rows = {}
    t0 = time.time()
    for name in N:
        rng = random.Random(len(name) * 7 + 1)
        for label, lines in variants(name, rng):
            if only and label not in only:
                continue
            res = place(name, [x for _, x in lines], loose)
            real = [(r, tt) for r, (tt, _) in zip(res, lines) if tt is not None]
            fake = [r for r, (tt, _) in zip(res, lines) if tt is None]
            placed = [abs(r["t"] - tt) for r, tt in real if r["t"] is not None]
            kept = [r for r in res if r["t"] is not None]
            rows.setdefault(label, []).append(dict(
                on=np.mean([d <= 0.4 for d in placed]) if placed else np.nan, far=np.mean([d > 5 for d in placed]) if placed else np.nan,
                real=len(real), real_out=sum(1 for r, _ in real if r["t"] is None), fake=len(fake), fake_out=sum(1 for r in fake if r["t"] is None),
                sure=sum(1 for r in kept if r["sure"]) / max(1, len(kept)), left=1 - len(kept) / max(1, len(res)),
                sure_ok=np.mean([abs(r["t"] - tt) <= 0.4 for r, tt in real if r["t"] is not None and r["sure"]] or [np.nan]), name=name))
    if not quiet:
        print(f"\n===== {'plain' if loose is None else 'loose: leave %.1f a sound, other singing %.1f a frame' % loose}  ({time.time() - t0:.0f} s)")
        for label, v in rows.items():
            f = lambda k: np.nanmean([x[k] for x in v])
            ro, ra, fo, fa = sum(x["real_out"] for x in v), sum(x["real"] for x in v), sum(x["fake_out"] for x in v), sum(x["fake"] for x in v)
            print(f"  {label:42s} sung lines on time {100*f('on'):5.1f}% (worst song {100*np.nanmin([x['on'] for x in v]):5.1f}%) >5 s out {100*f('far'):4.1f}% | sung lines left out {ro}/{ra} | unsung left out {fo}/{fa} | sure: lowest {min(x['sure'] for x in v):.2f} middle {np.median([x['sure'] for x in v]):.2f} | sure lines right {100*f('sure_ok'):5.1f}%")
    return rows

if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        table(None)
    for a in args:
        lv, ot = a.split(",")
        table((float(lv), float(ot)))
