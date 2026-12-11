import os, sys, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tryalign import run
from evaljam import songs
C, D, A, per = [], [], [], []
for name in songs():
    res, lines, words = run(name, key="base", bdr=0.8)
    res2, _, _ = run(name, key="mtl", bdr=0.8)
    d = np.array([abs(r["t"] - t) for r, (t, _, _) in zip(res, lines)])
    c = np.array([r["conf"] for r in res])
    a = np.array([abs(r["t"] - r2["t"]) for r, r2 in zip(res, res2)])
    C.append(c); D.append(d); A.append(a)
    per.append((name[:30], len(d), np.mean(d <= 0.4), np.median(c), np.mean(c >= 0.3), np.mean(a <= 0.3)))
print("song                            lines  <=0.4  med conf  conf>=0.3  two models agree")
for p in sorted(per, key=lambda x: x[2]):
    print(f"{p[0]:30s} {p[1]:5d}  {p[2]:.2f}   {p[3]:.2f}      {p[4]:.2f}       {p[5]:.2f}")
C, D, A = map(np.concatenate, (C, D, A))
for lo, hi in [(0, .15), (.15, .3), (.3, .5), (.5, .7), (.7, 1.01)]:
    m = (C >= lo) & (C < hi)
    print(f"conf {lo}-{hi}: {m.sum():4d} lines ({m.mean():.2f}), within 0.4 s: {np.mean(D[m] <= 0.4):.3f}, within 1 s {np.mean(D[m] <= 1):.3f}")
for lab, m in [("two models agree within 0.3 s", A <= 0.3), ("they disagree", A > 0.3), ("agree AND conf>=0.3", (A <= 0.3) & (C >= 0.3)), ("agree OR conf>=0.3", (A <= 0.3) | (C >= 0.3)), ("neither", (A > 0.3) & (C < 0.3))]:
    print(f"{lab:32s}: {m.sum():4d} lines ({m.mean():.2f}), within 0.4 s: {np.mean(D[m] <= 0.4):.3f}, within 1 s {np.mean(D[m] <= 1):.3f}")
