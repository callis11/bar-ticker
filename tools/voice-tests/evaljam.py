"""Score the fast voice timing on JamendoLyrics (English): real songs, hand-made word and line times."""
import csv, json, os, sys, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fastvoice as fv

JAM = "/home/claude/research/jam"

def songs(lang="English"):
    return [r["Filepath"][:-4] for r in csv.DictReader(open(os.path.join(JAM, "JamendoLyrics.csv"))) if r["Language"] == lang]

def truth(name):
    lines = [(float(r["start_time"]), float(r["end_time"]), r["lyrics_line"]) for r in csv.DictReader(open(os.path.join(JAM, "annotations/lines", name + ".csv")))]
    words = [float(r["word_start"]) for r in csv.DictReader(open(os.path.join(JAM, "annotations/words", name + ".csv")))]
    return lines, words

def score(res, lines, words):
    d = [abs(r["t"] - t) for r, (t, _, _) in zip(res, lines) if r["t"] is not None]
    mine = [w[0] for r in res for w in r["words"]]
    wd = [abs(a - b) for a, b in zip(mine, words)] if len(mine) == len(words) else None
    return d, wd

if __name__ == "__main__":
    out = sys.argv[1]
    both = "--one" not in sys.argv
    pick = [a for a in sys.argv[2:] if not a.startswith("--")]
    torch_threads = next((int(a.split("=")[1]) for a in sys.argv if a.startswith("--threads=")), None)
    import torch
    if torch_threads:
        torch.set_num_threads(torch_threads)
    f = fv.Fast("/home/claude/research/dl/spleeter/model", "/home/claude/research/mtl/checkpoints/checkpoint_MTL", both=both)
    print("models loaded in", round(f.load_secs, 1), "s; threads", torch.get_num_threads(), flush=True)
    allr = {}
    for name in songs():
        if pick and not any(p.lower() in name.lower() for p in pick):
            continue
        lines, words = truth(name)
        t = time.time()
        r = f.run(os.path.join(JAM, "mp3", name + ".mp3"), [x for _, _, x in lines])
        took = time.time() - t
        if r.get("error"):
            print(name, r["error"], flush=True)
            continue
        d, wd = score(r["lines"], lines, words)
        allr[name] = {"secs": r["secs"], "dur": r["dur"], "took": round(took, 1), "line_err": d, "word_err": wd,
                      "conf": [x["conf"] for x in r["lines"]], "t": [x["t"] for x in r["lines"]], "truth": [t for t, _, _ in lines]}
        d2 = np.array(d)
        print(f"{name[:38]:38s} {r['dur']:5.0f}s  took {took:5.1f}s {r['secs']}  lines {len(d):3d}  <=0.4: {np.mean(d2<=0.4):.2f}  <=1: {np.mean(d2<=1):.2f}  med {np.median(d2):.2f}  worst {d2.max():.1f}"
              + (f"  | words {len(wd)} mean {np.mean(wd):.2f} med {np.median(wd):.2f} <=0.3: {np.mean(np.array(wd)<=0.3):.2f}" if wd else "  | words n/a"), flush=True)
        json.dump(allr, open(out, "w"))
    D = np.concatenate([np.array(v["line_err"]) for v in allr.values()])
    print(f"ALL {len(allr)} songs, {len(D)} lines: <=0.4 s {np.mean(D<=0.4):.3f}  <=1 s {np.mean(D<=1):.3f}  median {np.median(D):.3f}  mean {D.mean():.2f}")
    W = [np.array(v["word_err"]) for v in allr.values() if v["word_err"]]
    if W:
        print(f"words ({len(W)} songs): mean of song means {np.mean([w.mean() for w in W]):.3f}  median {np.median(np.concatenate(W)):.3f}  <=0.3 s {np.mean([np.mean(w<=0.3) for w in W]):.3f}")
    print("seconds a song:", round(np.mean([v['took'] for v in allr.values()]), 1), " audio:", round(np.mean([v['dur'] for v in allr.values()]), 1))
