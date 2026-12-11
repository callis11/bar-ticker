"""What missing or misheard words do to the fast voice timing. The 20 hand-timed test songs, the production
settings (Baseline model + line starts 0.8), the listening already saved. The words are damaged the way a
computer's hearing damages them, and what is left is timed and scored against the hand-made times."""
import os, sys, random
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fastvoice as fv
from evaljam import songs, truth
C = "/tmp/jamcache"
VOCAB = sorted({w for n in songs() for _, _, x in truth(n)[0] for w in x.split()})

def damage(lines, wt, rng, drop=0.0, lose_lines=0.0, wrong=0.0, run=0):
    """-> (lines for the aligner, true time of each kept word, per kept line: index of its first kept word)"""
    gone = set()
    if run:                                                   # one stretch of `run` lines in a row not made out at all
        a = rng.randrange(2, max(3, len(lines) - run - 2))
        gone = set(range(a, a + run))
    out, tw, first, i = [], [], [], 0
    for k, (t, e, x) in enumerate(lines):
        ws = x.split()
        tt = wt[i:i + len(ws)]; i += len(ws)
        if k in gone or rng.random() < lose_lines:
            continue
        keep = [(w, a) for w, a in zip(ws, tt) if rng.random() >= drop]
        if not keep:
            continue
        keep = [((rng.choice(VOCAB) if rng.random() < wrong else w), a) for w, a in keep]
        first.append(len(tw))
        tw += [a for _, a in keep]
        out.append((keep[0][1], e, " ".join(w for w, _ in keep)))
    return out, tw, first

def score(label, seeds=(1, 2, 3), **kw):
    L, W, n_lines, n_all = [], [], 0, 0
    for seed in seeds:
        for name in songs():
            z = np.load(f"{C}/{name}.npz")
            E = z["base"].astype(np.float32)
            lines, wt = truth(name)
            rng = random.Random(seed * 1000 + len(name))
            dl, tw, first = damage(lines, wt, rng, **kw)
            toks, owner = fv.phones_for([x for _, _, x in dl])
            starts, seen = [], set()
            for (li, wi) in owner:
                starts.append(li >= 0 and li not in seen)
                if li >= 0:
                    seen.add(li)
            extra = (starts, np.log(np.maximum(z["bdr"][:len(E)], 1e-6)) * 0.8)
            sp = fv.viterbi(E, toks, fv.BLANK, None, extra)
            res = fv.lines_from(sp, owner, dl, fv.STEP)
            mine = [w[0] for r in res for w in r["words"]]
            n_all += len(lines); n_lines += len(dl)
            L.append(np.array([abs(r["t"] - t) for r, (t, _, _) in zip(res, dl) if r["t"] is not None]))
            if len(mine) == len(tw):
                W.append(np.abs(np.array(mine) - np.array(tw)))
        if not kw:
            break
    L, W = np.concatenate(L), np.concatenate(W)
    print(f"{label:58s} lines on time (0.4 s): {100 * np.mean(L <= 0.4):5.1f}%   within 1 s: {100 * np.mean(L <= 1):5.1f}%   more than 5 s out: {100 * np.mean(L > 5):4.1f}%"
          f"   words within 0.3 s: {100 * np.mean(W <= 0.3):5.1f}%   lines kept: {100 * n_lines / n_all:3.0f}%", flush=True)

if __name__ == "__main__":
    score("all the words (what the lyrics site would give)")
    score("1 word in 10 missing", drop=0.10)
    score("1 word in 5 missing", drop=0.20)
    score("1 word in 5 missing + 1 line in 10 missing", drop=0.20, lose_lines=0.10)
    score("1 word in 5 heard wrong", wrong=0.20)
    score("1 in 5 missing, 1 in 5 wrong, 1 line in 10 missing", drop=0.20, wrong=0.20, lose_lines=0.10)
    score("a stretch of 4 lines not made out (rest complete)", run=4)
    score("a stretch of 8 lines not made out (rest complete)", run=8)
