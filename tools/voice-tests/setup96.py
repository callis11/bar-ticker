"""A made-up library for PC version 96 (borrowed words): real songs (the hand-timed test set) under the titles of the
real failing ones, the real wordfinder.py and fastvoice.py, stand-ins for the player, the lyrics site and yt-dlp.
  A1 'In The Air Tonight ... [HD Upgrade]'            no words; A2 'In The Air Tonight (2016 Remaster)' has good words
  B1 'Nine Ball (Official Audio) Country Music'      no words; B2 'Zach Bryan - Nine Ball' has good words
  C1 'I'm Gonna Love You (with Carrie Underwood)'    on time, words poor (1 in 5 wrong); the lyrics site has the right ones
  D1 'Ring of Fire'                                  the video starts 45 s into the record; lyric-site times can't fit
  E1 'Jolene'                                        right length, lines up to 3 s off
  F1 'McArthur'                                      no words and nothing anywhere: can't be fixed
  G1 'Fast Car'                                      no words; its "karaoke version" has ANOTHER song's words
  H1 'Neon Moon'                                     passes: must not be touched
  J1 'Worst Way'                                     no words; another upload (player's search) has a person's captions
  K1 'Spin You Around'                               words there, check "unclear"; its own words come out only 76% sure: left as it is
  L1 'Plush'                                         words known to be 9 s off; 76% sure beats that: replaced, still not passing"""
import json, os, random, re, shutil, subprocess, sys
sys.path.insert(0, "/home/claude/research")
from evaljam import songs, truth
import gaps
ROOT = "/tmp/b96"
PC, VID, KAR = f"{ROOT}/pc", f"{ROOT}/songs/video", f"{ROOT}/songs/karaoke"
shutil.rmtree(PC, ignore_errors=True); shutil.rmtree(f"{ROOT}/songs", ignore_errors=True)
for d in (PC, VID, KAR, f"{PC}/words-cache/captions", f"{PC}/words-cache/voice"):
    os.makedirs(d, exist_ok=True)
os.symlink("/tmp/live/pc/models", f"{PC}/models")
for f in ("wordfinder.py", "fastvoice.py"):
    shutil.copy(f"/home/claude/bar-ticker/karaoke-pc/{f}", f"{PC}/{f}")
cfg = {"pikaraoke": "http://127.0.0.1:5599", "port": 5557, "songs_dir": f"{ROOT}/songs", "ffmpeg": "/usr/local/bin/ffmpeg",
       "cache": f"{PC}/words-cache", "hear": False, "plain": False, "voice_busy_threads": 2, "fast_threads": 2,
       "lyrics_site": "http://127.0.0.1:5598/api"}
cfg.update(json.loads(sys.argv[1]) if len(sys.argv) > 1 else {})
json.dump(cfg, open(f"{PC}/wordfinder.json", "w"))
N = songs()
SRC = {k: f"/tmp/live/songs/video/{f}" for f in os.listdir("/tmp/live/songs/video") for k in [int(re.search(r"yt0*(\d+)\.mp4$", f).group(1))]}
key = lambda base: re.sub(r"[^\w.-]+", "_", base)[:150]
meta = {}

def song(tag, title, yt, k, folder=VID, cut=0.0):
    base = f"{title}---{yt}.mp4"
    if cut:
        subprocess.run(["/usr/local/bin/ffmpeg", "-v", "error", "-y", "-ss", str(cut), "-i", SRC[k], "-c", "copy", f"{folder}/{base}"], check=True)
    else:
        shutil.copy(SRC[k], f"{folder}/{base}")
    meta[tag] = {"base": base, "k": k, "cut": cut, "key": key(base)}
    return base

def save(base, c):
    c.update(v=3, file=base, retry=5, names_v=1, took=8.0)
    json.dump(c, open(f"{PC}/words-cache/{key(base)}.json", "w"))

def lines_of(k, lead=0.15):
    return [[round(max(0, t - lead), 2), x] for t, _, x in truth(N[k])[0]]
GOOD = lambda k: {"status": "ready", "source": "timed", "via": "voice", "lines": lines_of(k), "agree": 20, "depth": "careful", "rv": 3,
                  "vcheck": {"result": "ok", "by": "voice timing", "kept": 0.95}, "fa": {"v": 1, "use": "lines"}, "fills": {}, "fills_v": 1}
NONE = lambda: {"status": "none", "source": "video", "lines": [], "depth": "careful", "rv": 3}
KARA = lambda k: {"status": "ready", "source": "timed", "lines": lines_of(k, 0), "agree": 8, "depth": "careful", "rv": 3,
                  "check": {"text": 0.96, "line_err": 0.1, "cover": 0.9}, "fills": {}, "fills_v": 1}
rng = random.Random(96)
save(song("A1", "Phil Collins - In The Air Tonight (Official Music Video) [HD Upgrade]", "yta1AAAAAAA", 0), NONE())
save(song("A2", "Phil Collins - In The Air Tonight (2016 Remaster)", "yta2AAAAAAA", 0), GOOD(0))
save(song("B1", "Zach Bryan - Nine Ball (Official Audio) Country Music", "ytb1BBBBBBB", 1), NONE())
save(song("B2", "Zach Bryan - Nine Ball", "ytb2BBBBBBB", 1), GOOD(1))
L, wt = truth(N[2])
dl, _, _ = gaps.damage(L, wt, rng, drop=0.1, wrong=0.2)
save(song("C1", "Cody Johnson - I'm Gonna Love You (with Carrie Underwood)", "ytc1CCCCCCC", 2),
     {"status": "ready", "source": "timed", "via": "voice", "check": {"text": 0.6}, "lines": [[round(max(0, t - 0.15), 2), x] for t, _, x in dl], "agree": 20,
      "depth": "careful", "rv": 3, "vcheck": {"result": "ok", "by": "voice timing", "kept": 0.9}, "fa": {"v": 1, "use": "lines"}, "fills": {}, "fills_v": 1})
save(song("D1", "Johnny Cash - Ring of Fire", "ytd1DDDDDDD", 4, cut=45.0),
     {"status": "ready", "source": "video", "lines": lines_of(4, 0), "len_diff": -45.0, "depth": "careful", "rv": 3,
      "vcheck": {"result": "off", "parts": {"ok": 0, "off": 4, "unclear": 2, "all": 6}}, "fa": {"v": 1, "use": "", "sure": 0.4}})
save(song("E1", "Dolly Parton - Jolene", "yte1EEEEEEE", 5),
     {"status": "ready", "source": "video", "lines": [[round(max(0, t + rng.uniform(-3, 3)), 2), x] for t, _, x in truth(N[5])[0]], "depth": "careful", "rv": 3,
      "vcheck": {"result": "unclear", "parts": {"ok": 0, "off": 2, "unclear": 4, "all": 6}}, "fa": {"v": 1, "use": "", "sure": 0.5}})
save(song("F1", "HARDY - McArthur", "ytf1FFFFFFF", 3), NONE())
save(song("G1", "Luke Combs - Fast Car", "ytg1GGGGGGG", 6), NONE())
save(song("G2", "Fast Car - Luke Combs (Karaoke Version)", "ytg2GGGGGGG", 9, folder=KAR), KARA(9))
save(song("H1", "Brooks & Dunn - Neon Moon", "yth1HHHHHHH", 7), GOOD(7))
save(song("H2", "Neon Moon - Brooks & Dunn (Karaoke Version)", "yth2HHHHHHH", 7, folder=KAR), KARA(7))
save(song("J1", "Riley Green - Worst Way", "ytj1JJJJJJJ", 10), NONE())
# the same hard song again (its lines come out about 76% sure): words that are only "unclear" stay; words known to be off are replaced
save(song("K1", "Morgan Wallen - Spin You Around", "ytk1KKKKKKK", 10),
     {"status": "ready", "source": "video", "lines": [[round(max(0, t + rng.uniform(-3, 3)), 2), x] for t, _, x in truth(N[10])[0]], "depth": "careful", "rv": 3,
      "vcheck": {"result": "unclear", "parts": {"ok": 1, "off": 1, "unclear": 4, "all": 6}}, "fa": {"v": 1, "use": "", "sure": 0.5}})
save(song("L1", "Stone Temple Pilots - Plush", "ytl1LLLLLLL", 10),
     {"status": "ready", "source": "video", "lines": [[round(max(0, t + 9 + rng.uniform(-3, 3)), 2), x] for t, _, x in truth(N[10])[0]], "depth": "careful", "rv": 3,
      "vcheck": {"result": "off", "parts": {"ok": 0, "off": 5, "unclear": 1, "all": 6}}, "fa": {"v": 1, "use": "", "sure": 0.5}})
with open(f"{PC}/words-cache/captions/upl0adJ9xyz.en.vtt", "w", encoding="utf-8") as f:   # another upload's captions, typed by a person
    f.write("WEBVTT\n\n")
    ts = lambda s: "%02d:%02d:%06.3f" % (s // 3600, s % 3600 // 60, s % 60)
    for t, e, x in truth(N[10])[0]:
        f.write(f"{ts(t + 7)} --> {ts(e + 7)}\n♪ {x} ♪\n\n")                     # 7 s later than in our video: its clock mustn't matter
json.dump(meta, open(f"{ROOT}/meta.json", "w"))
json.dump({"now": {}, "queue": []}, open(f"{ROOT}/state.json", "w"))
json.dump({"riley green worst way": [{"yt": "ytj1JJJJJJJ", "title": "Riley Green - Worst Way", "have": True, "trusted": True},
                                      {"yt": "talentSh0w1", "title": "Girl sings \"Worst Way\" by Riley Green | The Voice", "other": True},
                                      {"yt": "upl0adJ9xyz", "title": "Riley Green - Worst Way (Official Lyric Video)", "channel": "RileyGreenVEVO", "trusted": True, "dur": 198}]},
          open(f"{ROOT}/search.json", "w"))
print("made", len(meta), "songs:", ", ".join(sorted(meta)))
