"""Run the PC's real program (karaoke-pc/fastvoice.py) on the test songs exactly as the word finder would, and score it."""
import csv, json, os, subprocess, sys, time, random
import numpy as np
from evaljam import songs, truth, JAM
PROG = "/home/claude/bar-ticker/karaoke-pc/fastvoice.py"
MODELS = "/tmp/fv_models"
OUT = "/tmp/fv_out"; os.makedirs(OUT, exist_ok=True)
mode = sys.argv[1] if len(sys.argv) > 1 else "free"          # free | rough7 (rough timing 7 s late and jittery) | roughgood
extra = [a for a in sys.argv[2:] if a.startswith("--")]
pick = [a for a in sys.argv[2:] if not a.startswith("--")]
rows = []
random.seed(3)
for name in songs():
    if pick and not any(p.lower() in name.lower() for p in pick):
        continue
    lines, words = truth(name)
    if mode == "free":
        lyr = [x for _, _, x in lines]
    elif mode == "rough7":
        lyr = [[round(t + 7 + random.uniform(-1.5, 1.5), 2), x] for t, _, x in lines]
    else:
        lyr = [[round(t + random.uniform(-0.8, 0.8), 2), x] for t, _, x in lines]
    lf, of = f"{OUT}/{name}.lyrics", f"{OUT}/{name}.{mode}.json"
    json.dump(lyr, open(lf, "w"))
    t0 = time.time()
    subprocess.run([sys.executable, "-W", "ignore", PROG, os.path.join(JAM, "mp3", name + ".mp3"), lf, of, MODELS] + extra, check=True)
    took = time.time() - t0
    r = json.load(open(of))
    if r.get("error"):
        print(name, "ERROR", r["error"]); continue
    d = np.array([abs(x["t"] - t) for x, (t, _, _) in zip(r["lines"], lines)])
    s = np.array([x["sure"] for x in r["lines"]])
    rows.append((name, took, d, s, r))
    print(f"{name[:34]:34s} took {took:5.1f}s {r['secs']} {r['how']:4s} heard {r['heard']:.2f} sure {r['sure']:.2f}  <=0.4: {np.mean(d<=0.4):.2f} <=1: {np.mean(d<=1):.2f} worst {d.max():.1f}", flush=True)
D = np.concatenate([x[2] for x in rows]); S = np.concatenate([x[3] for x in rows])
print(f"ALL {len(rows)} songs {len(D)} lines: <=0.4 {np.mean(D<=0.4):.3f}  <=1 {np.mean(D<=1):.3f}  med {np.median(D):.3f}  >5s {np.mean(D>5):.3f} | sure lines {S.mean():.2f}: <=0.4 {np.mean(D[S]<=0.4):.3f}; unsure: <=0.4 {np.mean(D[~S]<=0.4):.3f}")
print("seconds a song (whole program, start to finish):", round(float(np.mean([x[1] for x in rows])), 1), "median", round(float(np.median([x[1] for x in rows])), 1))
json.dump({x[0]: {"took": x[1], "err": x[2].tolist(), "sure": x[3].tolist(), "secs": x[4]["secs"], "song_sure": x[4]["sure"], "heard": x[4]["heard"], "how": x[4]["how"]} for x in rows}, open(f"/tmp/fv_{mode}.json", "w"))
