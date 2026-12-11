"""Turn five of the pretend PC's songs into songs whose words a machine heard: 1 word in 5 missing, 1 line in 10
missing, 1 word in 10 wrong; times roughly right."""
import json, random, sys
sys.path.insert(0, "/home/claude/research")
from evaljam import songs, truth
import gaps
meta = json.load(open("/tmp/l88/meta.json"))
for base, m in meta.items():
    if m["k"] not in (6, 7, 8, 9, 13):
        continue
    lines, wt = truth(m["name"])
    rng = random.Random(m["k"])
    dl, _, _ = gaps.damage(lines, wt, rng, drop=0.2, lose_lines=0.1, wrong=0.1)
    p = "/tmp/l88/pc/words-cache/%s.json" % m["key"]
    c = json.load(open(p))
    c.update(lines=[[round(max(0, t + rng.uniform(-0.5, 0.5)), 2), x] for t, _, x in dl], words_from="heard", via="voice" if m["k"] == 13 else "auto captions")
    json.dump(c, open(p, "w"))
    print(m["k"], base[:40], len(lines), "lines ->", len(dl), "heard")
