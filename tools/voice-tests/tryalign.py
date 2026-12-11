import os, sys, json, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fastvoice as fv
from evaljam import songs, truth
C = "/tmp/jamcache"

def run(name, key="mtl", floor=None, bdr=0.0, mix=None, window=None):
    z = np.load(f"{C}/{name}.npz")
    E = z[key].astype(np.float32)
    if mix:
        E = np.logaddexp(E, z[mix].astype(np.float32)) - np.log(2)
    if floor:
        E = np.maximum(E, np.float32(np.log(floor)))
    lines, words = truth(name)
    toks, owner = fv.phones_for([x for _, _, x in lines])
    extra = None
    if bdr:
        first, seen = [], set()
        for (li, wi) in owner:
            first.append(li >= 0 and li not in seen)
            if li >= 0:
                seen.add(li)
        b = z["bdr"][:len(E)]
        extra = (first, np.log(np.maximum(b, 1e-6)) * bdr)
    sp = fv.viterbi(E, toks, fv.BLANK, window, extra)
    res = fv.lines_from(sp, owner, lines, fv.STEP)
    return res, lines, words

def table(label, **kw):
    D, per, W = [], [], []
    for name in songs():
        res, lines, words = run(name, **kw)
        d = np.array([abs(r["t"] - t) for r, (t, _, _) in zip(res, lines)])
        D.append(d); per.append(np.mean(d <= 0.4))
        mine = [w[0] for r in res for w in r["words"]]
        if len(mine) == len(words):
            W.append(np.abs(np.array(mine) - np.array(words)))
    D = np.concatenate(D)
    print(f"{label:34s} lines<=0.4: {np.mean(D<=0.4):.3f}  <=1: {np.mean(D<=1):.3f}  med {np.median(D):.3f}  >5s: {np.mean(D>5):.3f}  worst song {min(per):.2f}  songs>=0.85: {sum(p>=0.85 for p in per)}/20"
          f"  | words mean {np.mean([w.mean() for w in W]):.2f} med {np.median(np.concatenate(W)):.3f} <=0.3: {np.mean([np.mean(w<=0.3) for w in W]):.3f}", flush=True)
    return per

if __name__ == "__main__":
    table("MTL, two nets", key="mtl")
    table("MTL, vocals net only", key="mtl1")
    table("Baseline model, two nets", key="base")
    table("MTL + floor 1e-10", key="mtl", floor=1e-10)
    table("MTL + floor 1e-6", key="mtl", floor=1e-6)
    table("MTL + floor 1e-4", key="mtl", floor=1e-4)
    table("MTL + line starts 0.8", key="mtl", bdr=0.8)
    table("MTL + line starts 0.8 + floor 1e-6", key="mtl", bdr=0.8, floor=1e-6)
    table("MTL+Baseline averaged", key="mtl", mix="base")
    table("MTL+Baseline avg + line starts", key="mtl", mix="base", bdr=0.8)
    table("Baseline + line starts 0.8", key="base", bdr=0.8)
