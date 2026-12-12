"""Per line: does "how much of it was heard" (conf) + "both models agree" (sure) tell a line that isn't sung in this
video from one that is? And does dropping the unheard lines and placing the rest again repair the result?"""
import os, sys, random
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fastvoice as fv
from evaljam import songs, truth
from borrow_sure import variants, N, C

def place2(name, texts):
    z = np.load(f"{C}/{name}.npz")
    E, E2 = z["base"].astype(np.float32), z["mtl"].astype(np.float32)
    toks, owner = fv.phones_for(texts)
    starts, seen = [], set()
    for (li, wi) in owner:
        starts.append(li >= 0 and li not in seen)
        if li >= 0:
            seen.add(li)
    T = min(len(E), len(E2), len(z["bdr"]))
    extra = (starts, np.log(np.maximum(z["bdr"][:T], 1e-6)) * 0.8)
    fake = [(0, 0, x) for x in texts]
    a = fv.lines_from(fv.viterbi(E[:T], toks, fv.BLANK, None, extra), owner, fake, fv.STEP)
    b = fv.lines_from(fv.viterbi(E2[:T], toks, fv.BLANK, None, extra), owner, fake, fv.STEP)
    return [dict(t=ra["t"], conf=ra["conf"], conf2=rb["conf"], sure=ra["t"] is not None and rb["t"] is not None and abs(ra["t"] - rb["t"]) <= 0.3) for ra, rb in zip(a, b)]

def stats(res, lines):
    real = [abs(r["t"] - tt) for r, (tt, _) in zip(res, lines) if tt is not None and r["t"] is not None]
    return (100 * np.mean([d <= 0.4 for d in real]) if real else float("nan"), 100 * np.mean([d > 5 for d in real]) if real else float("nan"),
            sum(1 for r in res if r["sure"]) / max(1, sum(1 for r in res if r["t"] is not None)))

if __name__ == "__main__":
    cut = float(sys.argv[1]) if len(sys.argv) > 1 else 0.4
    bins = {}
    out = {}
    for name in N:
        rng = random.Random(len(name) * 7 + 1)
        for label, lines in variants(name, rng):
            res = place2(name, [x for _, x in lines])
            for r, (tt, _) in zip(res, lines):
                kind = "not sung here" if tt is None else "sung, placed right" if r["t"] is not None and abs(r["t"] - tt) <= 0.4 else "sung, placed wrong"
                bins.setdefault((label, kind), []).append((r["conf"], r["sure"]))
            before = stats(res, lines)
            # repair: drop lines barely heard (and not agreed on), place the rest again; twice
            cur, cur_res = lines, res
            for _ in range(2):
                keep = [i for i, r in enumerate(cur_res) if r["t"] is None or r["conf"] >= cut or (r["sure"] and r["conf"] >= cut * 0.6)]
                if len(keep) == len(cur) or len(keep) < 6:
                    break
                cur = [cur[i] for i in keep]
                cur_res = place2(name, [x for _, x in cur])
            after = stats(cur_res, cur)
            real_all = sum(1 for tt, _ in lines if tt is not None)
            real_kept = sum(1 for tt, _ in cur if tt is not None)
            fake_all, fake_kept = len(lines) - real_all, len(cur) - real_kept
            med = float(np.median([r["conf"] for r in cur_res if r["t"] is not None]))
            out.setdefault(label, []).append((before, after, real_all, real_kept, fake_all, fake_kept, med, len(cur) / len(lines)))
    print(f"line by line (cut {cut}): share of lines with conf below the cut, and share 'sure'")
    for (label, kind), v in sorted(bins.items()):
        c = np.array([x[0] for x in v]); s = np.array([x[1] for x in v])
        print(f"  {label:42s} {kind:19s} n={len(v):4d}  conf<{cut}: {100*np.mean(c < cut):5.1f}%  conf<0.25: {100*np.mean(c < 0.25):5.1f}%  sure: {100*np.mean(s):5.1f}%  middle conf {np.median(c):.2f}")
    print("\nrepair = drop barely-heard lines, place again")
    for label, v in out.items():
        b04 = np.nanmean([x[0][0] for x in v]); a04 = np.nanmean([x[1][0] for x in v]); b5 = np.nanmean([x[0][1] for x in v]); a5 = np.nanmean([x[1][1] for x in v])
        worst_b = np.nanmin([x[0][0] for x in v]); worst_a = np.nanmin([x[1][0] for x in v])
        rk = sum(x[3] for x in v) / max(1, sum(x[2] for x in v)); fk = sum(x[5] for x in v) / max(1, sum(x[4] for x in v)) if sum(x[4] for x in v) else float("nan")
        print(f"  {label:42s} on time {b04:5.1f}% -> {a04:5.1f}% (worst song {worst_b:5.1f}% -> {worst_a:5.1f}%) | >5 s out {b5:4.1f}% -> {a5:4.1f}% | sung lines kept {100*rk:5.1f}% | unsung lines kept {100*fk:5.1f}% | sure after: lowest {min(x[1][2] for x in v):.2f} middle {np.median([x[1][2] for x in v]):.2f} | middle conf after: lowest {min(x[6] for x in v):.2f}")
    import json
    json.dump({k: [[list(map(float, x[0])), list(map(float, x[1])), x[2], x[3], x[4], x[5], x[6], x[7]] for x in v] for k, v in out.items()}, open("/tmp/borrow_conf.json", "w"))
