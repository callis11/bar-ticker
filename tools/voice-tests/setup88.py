"""A pretend karaoke PC for PC version 88: 12 real test songs as sing-along videos.
 0-2  label captions, the slow way did them before (their timing stays in use)
 5    label captions, nothing done yet
 6-9  rough words (seconds off, jittery): the fast way should fix them
 10,11 words that belong to ANOTHER song: the fast way can't be sure -> failing and not fixed -> the slow way's backup
 12   rough words; the player is holding it from the start
 13   rough words
voicealign.py here is a stand-in that waits a while and hands back a plausible result (the real one's models can't be
fetched in this sandbox)."""
import json, os, random, re, shutil, sys
sys.path.insert(0, "/home/claude/research")
from evaljam import songs, truth
ROOT = "/tmp/l88"
PC, SONGS = f"{ROOT}/pc", f"{ROOT}/songs/video"
shutil.rmtree(PC, ignore_errors=True)
for d in (PC, SONGS, f"{PC}/words-cache/captions", f"{PC}/words-cache/voice"):
    os.makedirs(d, exist_ok=True)
if not os.path.exists(f"{PC}/models"):
    os.symlink("/tmp/live/pc/models", f"{PC}/models")
for f in ("wordfinder.py", "fastvoice.py"):
    shutil.copy(f"/home/claude/bar-ticker/karaoke-pc/{f}", f"{PC}/{f}")
open(f"{PC}/voicealign.py", "w").write('''import json, sys, time
video, lyr, out = sys.argv[1:4]
secs = float(open("/tmp/l88/stub_secs").read()) if __import__("os").path.exists("/tmp/l88/stub_secs") else 6
open("/tmp/l88/stub.log", "a").write(time.strftime("%H:%M:%S ") + "slow stand-in started: " + video.split("/")[-1] + " " + " ".join(sys.argv[5:]) + "\\n")
time.sleep(secs)
lines = json.load(open(lyr))
json.dump({"lines": [{"t": t, "end": t + 2.0, "conf": 0.9, "words": [[t + 0.3 * i, t + 0.3 * i + 0.25] for i, w in enumerate(x.split())]} for t, x in lines],
           "heard": 0.8, "how": "stand-in"}, open(out, "w"))
open("/tmp/l88/stub.log", "a").write(time.strftime("%H:%M:%S ") + "slow stand-in finished: " + video.split("/")[-1] + "\\n")
''')
cfg = {"pikaraoke": "http://127.0.0.1:5599", "port": 5557, "songs_dir": f"{ROOT}/songs", "ffmpeg": "/usr/local/bin/ffmpeg",
       "cache": f"{PC}/words-cache", "hear": False, "voice_busy_threads": 2, "fast_threads": 2}
cfg.update(json.loads(sys.argv[1]) if len(sys.argv) > 1 else {})
json.dump(cfg, open(f"{PC}/wordfinder.json", "w"))
names, meta = songs(), {}
random.seed(5)
for k in (0, 1, 2, 5, 6, 7, 8, 9, 10, 11, 12, 13):
    name = names[k]
    yt = "yt%09d" % k
    base = f"{name.replace('_-_', ' - ').replace('_', ' ')}---{yt}.mp4"
    if not os.path.exists(f"{SONGS}/{base}"):
        shutil.copy(f"/tmp/live/songs/video/{base}", f"{SONGS}/{base}")
    lines, _ = truth(name)
    off = random.choice([-6, -4, 3, 5, 8])
    rough = [[round(max(0.0, t + off + random.uniform(-0.6, 0.6)), 2), x] for t, _, x in lines]
    if k in (10, 11):                                         # another song's words, spread over this song
        other, _ = truth(names[k + 5])
        end = lines[-1][0]
        rough = [[round(8 + i * (end - 8) / len(other), 2), x] for i, (_, _, x) in enumerate(other)]
    c = {"v": 3, "status": "ready", "source": "timed", "via": "", "lines": rough, "file": base, "retry": 5, "took": 8.0, "video": True}
    key = re.sub(r"[^\w.-]+", "_", base)[:150]
    if k < 6:
        with open(f"{PC}/words-cache/captions/{yt}.en.vtt", "w", encoding="utf-8") as f:
            f.write("WEBVTT\n\n")
            for t, e, x in lines:
                ts = lambda s: "%02d:%02d:%06.3f" % (s // 3600, s % 3600 // 60, s % 60)
                f.write(f"{ts(max(0, t - 0.2))} --> {ts(e)}\n♪ {x} ♪\n\n")
    if k < 3:
        c.update(via="captions", lines=[[round(max(0, t - 0.2), 2), x] for t, _, x in lines], vcheck={"result": "ok", "by": "label captions"},
                 va={"v": 1, "at": "12-11 05:00", "took": 320, "heard": 0.6, "use": "fill", "kept": 0.9, "vs_caps": {"n": len(lines), "med": 0.22, "within": 0.77}})
        json.dump({"lines": [{"t": round(t + random.gauss(0.05, 0.25), 2), "end": e, "conf": 0.6, "words": []} for t, e, x in lines], "heard": 0.6},
                  open(f"{PC}/words-cache/voice/{key}.json", "w"))
    json.dump(c, open(f"{PC}/words-cache/{key}.json", "w"))
    meta[base] = {"name": name, "k": k, "key": key}
json.dump(meta, open(f"{ROOT}/meta.json", "w"))
print("set up", len(meta), "songs")
