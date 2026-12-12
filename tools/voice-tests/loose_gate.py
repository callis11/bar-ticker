"""With the loose placement: which songs would a gate on "sure" (and on how much was left out) let through, and how
good are the ones it lets through? All the scenarios together."""
import sys, json
import numpy as np
from loose_eval import table
LV, OT = 6.0, 0.3
rows = table((LV, OT), quiet=True)
allr = [(lab, x) for lab, v in rows.items() for x in v]
real = [(lab, x) for lab, x in allr if lab != "another song's words"]
wrong = [x for lab, x in allr if lab == "another song's words"]
print(f"loose {LV}/{OT}. Another song's words: sure highest {max(x['sure'] for x in wrong):.2f}, left out share lowest {min(x['left'] for x in wrong):.2f} middle {np.median([x['left'] for x in wrong]):.2f}")
print("same song (7 kinds of text x 20 songs = 140 results), by how sure:")
for lo, hi in ((0, 0.5), (0.5, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.85), (0.85, 0.9), (0.9, 1.01)):
    g = [x for _, x in real if lo <= x["sure"] < hi]
    if g:
        print(f"  sure {lo:.2f}-{min(hi,1):.2f}: {len(g):3d} results | sung lines on time {100*np.nanmean([x['on'] for x in g]):5.1f}% (worst {100*np.nanmin([x['on'] for x in g]):5.1f}%, 1 in 10 are below {100*np.nanpercentile([x['on'] for x in g], 10):5.1f}%) | >5 s out {100*np.nanmean([x['far'] for x in g]):4.1f}% | left out {100*np.mean([x['left'] for x in g]):4.1f}% of the text")
for cut in (0.6, 0.7, 0.75, 0.8, 0.85):
    g = [x for _, x in real if x["sure"] >= cut]
    w = [x for x in wrong if x["sure"] >= cut]
    print(f"gate sure >= {cut}: lets through {len(g)}/140 of the same-song results ({100*np.nanmean([x['on'] for x in g]):.1f}% of their lines on time, worst {100*np.nanmin([x['on'] for x in g]):.1f}%, {sum(1 for x in g if x['on'] < 0.8)} below 80%) and {len(w)}/20 wrong songs")
json.dump([[lab, {k: (float(v) if not isinstance(v, str) else v) for k, v in x.items()}] for lab, x in allr], open("/tmp/loose_gate.json", "w"))
