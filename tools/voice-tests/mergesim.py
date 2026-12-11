"""What would actually play: the fast timing put through the word finder's own rules (voice_merge / fast_apply),
starting from rough timings of different quality. Scored against the hand-made line times."""
import json, os, random, sys
import numpy as np
sys.path.insert(0, "/home/claude/bar-ticker/karaoke-pc")
import wordfinder as wf
from evaljam import songs, truth
random.seed(11)
def rough_of(lines, kind):
    if kind == "7 s late, jittery":
        return [t + 7 + random.uniform(-1.5, 1.5) for t, _, _ in lines]
    if kind == "right place, a bit jittery":
        return [t + random.uniform(-0.8, 0.8) for t, _, _ in lines]
    if kind == "4 s early, steady":
        return [max(0, t - 4 + random.uniform(-0.2, 0.2)) for t, _, _ in lines]
    if kind == "drifting 0 to 6 s":
        return [t + 6 * i / len(lines) + random.uniform(-0.3, 0.3) for i, (t, _, _) in enumerate(lines)]
for kind in ("right place, a bit jittery", "4 s early, steady", "7 s late, jittery", "drifting 0 to 6 s"):
    D0, D1, DR, used, grades = [], [], [], 0, []
    for name in songs():
        r = json.load(open(f"/tmp/fv_out/{name}.free.json"))
        lines, _ = truth(name)
        rough = rough_of(lines, kind)
        c = {"lines": [[round(x, 2), l[2]] for x, l in zip(rough, lines)], "status": "ready", "source": "timed", "via": ""}
        did = wf.fast_apply(c, r, False)
        tr = np.array([t for t, _, _ in lines])
        D0.append(np.abs(np.array([x["t"] for x in r["lines"]]) - tr))
        DR.append(np.abs(np.array(rough) - tr))
        if did:
            used += 1
            lead = 0.15
            D1.append(np.abs(np.array([t for t, _ in c["lines"]]) + lead - tr))
            grades.append("A" if c["vcheck"]["kept"] >= 0.85 else "B")
        else:
            D1.append(np.abs(np.array(rough) - tr))           # not used: the rough timing stays
    D0, D1, DR = map(np.concatenate, (D0, D1, DR))
    f = lambda D: f"<=0.4: {np.mean(D<=0.4):.3f} <=1: {np.mean(D<=1):.3f} >5s: {np.mean(D>5):.3f}"
    print(f"{kind:28s} rough: {f(DR)} | fast raw: {f(D0)} | what plays: {f(D1)} | used on {used}/20, grades A {grades.count('A')} B {grades.count('B')}")
