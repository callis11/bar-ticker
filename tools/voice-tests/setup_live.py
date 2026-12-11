"""A pretend karaoke PC for the word finder: 8 real test songs as 'sing-along videos', their words saved the way the
quick method leaves them (a few seconds off, jittery, not checked), label captions for 6 of them (5 already scored by
the slow way), and a tiny stand-in for the player."""
import csv, json, os, random, shutil, subprocess, sys
sys.path.insert(0, "/home/claude/research")
from evaljam import songs, truth, JAM
ROOT = "/tmp/live"
PC, SONGS = f"{ROOT}/pc", f"{ROOT}/songs/video"
for d in (PC, SONGS, f"{PC}/words-cache/captions", f"{PC}/words-cache/voice", f"{PC}/models"):
    os.makedirs(d, exist_ok=True)
for f in ("wordfinder.py", "fastvoice.py", "voicealign.py"):
    shutil.copy(f"/home/claude/bar-ticker/karaoke-pc/{f}", f"{PC}/{f}")
json.dump({"pikaraoke": "http://127.0.0.1:5599", "port": 5556, "songs_dir": f"{ROOT}/songs", "ffmpeg": "/usr/local/bin/ffmpeg",
           "cache": f"{PC}/words-cache", "hear": False, "voice_busy_threads": 2}, open(f"{PC}/wordfinder.json", "w"))
def add_one(k, cache=True):
    import re
    name = songs()[k]
    yt = "yt%09d" % k
    base = f"{name.replace('_-_', ' - ').replace('_', ' ')}---{yt}.mp4"
    dst = f"{SONGS}/{base}"
    lines, _ = truth(name)
    random.seed(100 + k)
    off = random.choice([-6, -4, 3, 5, 8])
    if cache:
        rough = [[round(max(0.0, t + off + random.uniform(-0.6, 0.6)), 2), x] for t, _, x in lines]
        c = {"v": 3, "status": "ready", "source": "timed", "via": "", "lines": rough, "file": base, "retry": 5, "took": 8.0, "video": True}
        json.dump(c, open(f"{PC}/words-cache/" + re.sub(r"[^\w.-]+", "_", base)[:150] + ".json", "w"))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{JAM}/mp3/{name}.mp3", "-vn", "-c:a", "aac", "-b:a", "160k", dst + ".part"], check=False)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{JAM}/mp3/{name}.mp3", "-vn", "-c:a", "aac", "-b:a", "160k", "-f", "mp4", dst + ".tmp"], check=True)
    os.replace(dst + ".tmp", dst)
    try: os.remove(dst + ".part")
    except OSError: pass
    meta = json.load(open(f"{ROOT}/meta.json")); meta[base] = {"name": name, "off": off, "k": k}; json.dump(meta, open(f"{ROOT}/meta.json", "w"))
    print(dst)

if len(sys.argv) > 2 and sys.argv[1] == "add":
    add_one(int(sys.argv[2]), "nocache" not in sys.argv)
    sys.exit(0)
random.seed(5)
names = songs()[:8]
meta = {}
for k, name in enumerate(names):
    yt = "yt%09d" % k                                        # an 11-character id, like YouTube's
    base = f"{name.replace('_-_', ' - ').replace('_', ' ')}---{yt}.mp4"
    dst = f"{SONGS}/{base}"
    if not os.path.exists(dst):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{JAM}/mp3/{name}.mp3", "-vn", "-c:a", "aac", "-b:a", "160k", dst], check=True)
    lines, _ = truth(name)
    off = random.choice([-6, -4, 3, 5, 8])                   # the quick method: the whole song off, and jittery
    rough = [[round(max(0.0, t + off + random.uniform(-0.6, 0.6)), 2), x] for t, _, x in lines]
    c = {"v": 3, "status": "ready", "source": "timed", "via": "", "lines": rough, "file": base, "retry": 5, "took": 8.0, "video": True}
    if k < 6:                                                # a label's own captions (a person timed these): the truth
        with open(f"{PC}/words-cache/captions/{yt}.en.vtt", "w", encoding="utf-8") as f:
            f.write("WEBVTT\n\n")
            for t, e, x in lines:
                ts = lambda s: "%02d:%02d:%06.3f" % (s // 3600, s % 3600 // 60, s % 60)
                f.write(f"{ts(max(0, t - 0.2))} --> {ts(e)}\n♪ {x} ♪\n\n")
    if k < 5:                                                # ...and the slow way has already done and scored these
        c.update(via="captions", lines=[[round(max(0, t - 0.2), 2), x] for t, _, x in lines],
                 vcheck={"result": "ok", "by": "label captions"},
                 va={"v": 1, "at": "12-11 05:00", "took": 320, "heard": 0.6, "use": "fill", "kept": 0.9,
                     "vs_caps": {"n": len(lines), "med": 0.22, "within": 0.77}})
        slow = {"lines": [{"t": round(t + random.gauss(0.05, 0.25), 2), "end": e, "conf": 0.6, "words": []} for t, e, x in lines], "heard": 0.6}
        json.dump(slow, open(f"{PC}/words-cache/voice/" + __import__("re").sub(r"[^\w.-]+", "_", base)[:150] + ".json", "w"))
    json.dump(c, open(f"{PC}/words-cache/" + __import__("re").sub(r"[^\w.-]+", "_", base)[:150] + ".json", "w"))
    meta[base] = {"name": name, "off": off, "k": k}
json.dump(meta, open(f"{ROOT}/meta.json", "w"))
print("set up", len(meta), "songs")
