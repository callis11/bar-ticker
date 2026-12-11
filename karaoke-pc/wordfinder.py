#!/usr/bin/env python3
"""Karaoke PC word finder: the karaoke PC does all the word work, the ticker only shows the result.

For every karaoke video PiKaraoke has downloaded it:
  1. reads the lyric lines off the video (ffmpeg pulls 2 frames a second, Tesseract reads the text) and notes when
     each line is on the screen,
  2. looks up the song's timed words (LRCLIB), trying a few matches, and keeps the one that fits the screen best,
  3. works out how far the karaoke video is shifted from those timed words, from when the lines come and go on the
     screen (a karaoke video's intro is usually longer or shorter than the album's), and
  4. stores the finished words, timed to the video itself.
If no timed words exist for a song, the lines read off the video are used instead.

The ticker asks  http://<this pc>:5556/words?title=<what PiKaraoke says is playing>  and gets the finished lines.

Needs ffmpeg and Tesseract. Settings (optional) in wordfinder.json next to this file, e.g.
  {"tesseract": "C:/Program Files/Tesseract-OCR/tesseract.exe", "ffmpeg": "C:/ProgramData/karaoke/ffmpeg/bin/ffmpeg.exe"}
Try one video by hand:  python wordfinder.py --song "C:/path/Artist - Song---abc123.mp4"
"""
import difflib
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = {
    "pikaraoke": "http://127.0.0.1:5555",   # PiKaraoke on this PC
    "port": 5556,                           # where the ticker asks
    "fps": 2,                               # frames read per second of video
    "align_secs": 100,                      # at most this much of the song is read to line it up
    "enough": 6,                            # stop reading once this many lines agree
    "width": 720,                           # frames are shrunk to this width before reading
    "ffmpeg": "",
    "tesseract": "",
    "songs_dir": "",                        # PiKaraoke's download folder (found from its queue if blank)
    "cache": os.path.join(HERE, "words-cache"),
}
try:
    with open(os.path.join(HERE, "wordfinder.json"), encoding="utf-8") as f:
        CFG.update(json.load(f))
except Exception:
    pass

VIDEO = (".mp4", ".webm", ".mkv", ".mov", ".avi", ".m4v")
PARTIAL = re.compile(r"\.(temp|part|ytdl|f\d+)\.\w+$|\.part$", re.I)    # a download still in progress: not a song yet
# stay out of the way of the video that's playing: lowest priority, and Tesseract on 2 threads, not every core
LOW = 0x08000040 if os.name == "nt" else 0                               # IDLE_PRIORITY_CLASS + no window
os.environ["OMP_THREAD_LIMIT"] = "2"
if os.name == "nt":
    try:
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), LOW)
    except Exception:
        pass
else:
    try:
        os.nice(10)
    except Exception:
        pass


def kill_tree(p):
    """Stop a program and everything it started (yt-dlp starts deno, which can keep the output pipe open)."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, timeout=20)
        else:
            p.kill()
    except Exception:
        pass


def run(cmd, timeout=600, check=False, capture_output=False, text=False, encoding=None, errors=None, **kw):
    """subprocess.run at the lowest priority (Windows) so the karaoke video never stutters -- and never stuck:
    after `timeout` seconds the program and anything it started are stopped."""
    if os.name == "nt":
        kw["creationflags"] = LOW
    if capture_output:
        kw["stdout"] = kw["stderr"] = subprocess.PIPE
    else:
        kw.setdefault("stdout", subprocess.DEVNULL)
        kw.setdefault("stderr", subprocess.DEVNULL)
    p = subprocess.Popen(cmd, text=text or bool(encoding), encoding=encoding, errors=errors, **kw)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_tree(p)
        for f in (p.stdout, p.stderr):
            try:
                f and f.close()
            except Exception:
                pass
        try:
            p.wait(10)
        except Exception:
            pass
        log(f"stopped after {timeout} s: {os.path.basename(str(cmd[0]))}")
        raise
    if check and p.returncode:
        raise subprocess.CalledProcessError(p.returncode, cmd, out, err)
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)
LRCLIB = "https://lrclib.net/api"
BIN = r"C:\ProgramData\karaoke\bin"
YTDLP = os.path.join(BIN, "yt-dlp.exe") if os.path.exists(os.path.join(BIN, "yt-dlp.exe")) else (shutil.which("yt-dlp") or "")
if os.path.isdir(BIN):
    os.environ["PATH"] = BIN + os.pathsep + os.environ.get("PATH", "")      # yt-dlp needs deno from here
RETRY = 4                                    # bump to redo only the weak songs (read off the screen / not lined up)
VERSION = 3                                  # bump to redo every cached song when the method changes


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, file=sys.stderr, flush=True)


def tool(name, extra=()):
    if CFG.get(name):
        return CFG[name]
    p = shutil.which(name)
    if p:
        return p
    for c in extra:
        for hit in glob.glob(os.path.expandvars(c), recursive=True):
            if os.path.exists(hit):
                return hit
    return name


FFMPEG = tool("ffmpeg", [r"C:\ProgramData\karaoke\ffmpeg\*\bin\ffmpeg.exe", r"%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe"])
TESSDATA = r"C:\ProgramData\karaoke\tessdata" if os.path.exists(r"C:\ProgramData\karaoke\tessdata\eng.traineddata") else ""
TESS = tool("tesseract", [r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"])


def norm(s):
    s = re.sub(r"[^a-z0-9' ]+", " ", (s or "").lower())
    return re.sub(r"\s+", " ", s).strip()


def similar(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio()


# ---------- 1. read the words off the video ----------
def sweep_start(frames, ka, kb, box, step):
    """When the color sweep across this line starts (the moment it's sung), from how much the line's box changes
    compared with the first frame it was on screen. None if no sweep is seen."""
    try:
        from PIL import Image, ImageChops, ImageStat
    except ImportError:
        return None
    l, t, r, btm = box
    crops = []
    for k in range(ka, min(kb, len(frames))):
        with Image.open(frames[k]) as im:
            crops.append(im.convert("RGB").crop((max(0, l - 4), max(0, t - 4), r + 4, btm + 4)))
    if len(crops) < 3:
        return None
    ref = crops[1] if len(crops) > 3 else crops[0]               # skip a fade-in frame
    D = [sum(ImageStat.Stat(ImageChops.difference(c, ref)).mean) / 3 for c in crops]
    dmax = max(D)
    if dmax < 3.0:
        return None                                              # nothing changes: no sweep in this video
    pts = [((ka + i) * step, v) for i, v in enumerate(D) if 0.1 * dmax < v < 0.9 * dmax]
    if len(pts) >= 2:
        n = len(pts)
        mt, mv = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
        var = sum((p[0] - mt) ** 2 for p in pts)
        if var > 0:
            m = sum((p[0] - mt) * (p[1] - mv) for p in pts) / var
            if m > 0:
                quiet = sorted(v for j, v in enumerate(D) if v < 0.1 * dmax and crops[j] is not ref)
                base = quiet[len(quiet) // 2] if quiet else 0.0  # picture noise between frames, before the sweep
                return round(mt - (mv - base) / m, 2)            # where the rising line leaves the noise
    first = next((i for i, v in enumerate(D) if v > 0.1 * dmax), None)
    return None if first is None else round((ka + first) * step - step / 2, 2)


def _img_height(p):
    with open(p, "rb") as f:
        data = f.read(65536)
    i = 2
    while i < len(data):                                      # JPEG: find the frame header for the height
        if data[i] != 0xFF:
            i += 1
            continue
        m = data[i + 1]
        if m in (0xC0, 0xC1, 0xC2):
            return int.from_bytes(data[i + 5:i + 7], "big")
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return 0


def tess_read(frames, idx, td):
    """Tesseract on the given frames, one core per job: all 4 cores while nothing plays, 2 during a song."""
    jobs = max(1, min(ocr_jobs(), len(idx)))
    parts = [idx[i::jobs] for i in range(jobs)]
    env = dict(os.environ, OMP_THREAD_LIMIT="1")
    procs = []
    for n, part in enumerate(parts):
        lst = os.path.join(td, f"list{n}.txt")
        with open(lst, "w", encoding="utf-8") as f:
            f.write("\n".join(frames[k] for k in part) + "\n")
        cmd = [TESS, lst, "stdout", "--psm", "6"] + (["--oem", "1", "--tessdata-dir", TESSDATA] if TESSDATA else []) + ["-c", "tessedit_create_tsv=1"]
        kw = {"creationflags": LOW} if os.name == "nt" else {}
        procs.append((part, subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
                                             text=True, encoding="utf-8", errors="replace", **kw)))
    rows = []
    for part, pr in procs:
        try:
            out, _ = pr.communicate(timeout=600)
        except subprocess.TimeoutExpired:
            kill_tree(pr)
            out = ""
        for row in out.splitlines()[1:]:
            rows.append((part, row))
    per = {}                                                 # frame -> {(block, par, line): [words, box]}
    for part, row in rows:
        c = row.split("\t")
        if len(c) < 12 or c[0] != "5" or not c[11].strip():
            continue
        try:
            k = part[int(c[1]) - 1]
            key = (c[2], c[3], c[4])
            l, tp, w, h = int(c[6]), int(c[7]), int(c[8]), int(c[9])
        except ValueError:
            continue
        ent = per.setdefault(k, {}).setdefault(key, [[], [l, tp, l + w, tp + h]])
        ent[0].append(c[11])
        bx = ent[1]
        bx[0], bx[1], bx[2], bx[3] = min(bx[0], l), min(bx[1], tp), max(bx[2], l + w), max(bx[3], tp + h)
    return per


# ---------- Windows' own OCR (faster than Tesseract); used once a side-by-side test shows it's as good ----------
try:
    import asyncio
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.globalization import Language
    from winrt.windows.storage import StorageFile, FileAccessMode
    from winrt.windows.graphics.imaging import BitmapDecoder
    WINOCR = True
except Exception:
    WINOCR = False
OCR_PICK = {"engine": "tesseract", "why": "not tested yet"}
import platform
PC_ID = f"{platform.node()}|{os.cpu_count()}|{platform.processor()}"   # tests and timings belong to this PC


def ocr_jobs():
    """How many words-reading jobs at once: every core but one while nothing plays, half of them during a song."""
    n = os.cpu_count() or 4
    return int(CFG.get("ocr_jobs_idle") or max(2, n - 1)) if not STATE.get("playing") else int(CFG.get("ocr_jobs_busy") or max(1, n // 2))


async def _win_read(paths):
    eng = OcrEngine.try_create_from_language(Language("en-US")) or OcrEngine.try_create_from_user_profile_languages()
    if eng is None:
        raise RuntimeError("no English OCR on this PC")
    out = []
    for p in paths:
        f = await StorageFile.get_file_from_path_async(os.path.abspath(p))
        stream = await f.open_async(FileAccessMode.READ)
        bmp = await (await BitmapDecoder.create_async(stream)).get_software_bitmap_async()
        res = await eng.recognize_async(bmp)
        lines = []
        for ln in res.lines:
            rs = [w.bounding_rect for w in ln.words]
            if rs:
                lines.append((ln.text, [int(min(r.x for r in rs)), int(min(r.y for r in rs)),
                                        int(max(r.x + r.width for r in rs)), int(max(r.y + r.height for r in rs))]))
        out.append(lines)
    return out


def win_read(paths):
    """[[(line text, [l, t, r, b]), ...] per frame] from Windows' OCR, several frames at once (one engine per thread)."""
    jobs = max(1, min(ocr_jobs(), len(paths)))
    if jobs == 1:
        return asyncio.run(_win_read(paths))
    from concurrent.futures import ThreadPoolExecutor
    parts = [paths[i::jobs] for i in range(jobs)]
    with ThreadPoolExecutor(jobs) as ex:
        res = list(ex.map(lambda ps: asyncio.run(_win_read(ps)), parts))
    out = [None] * len(paths)
    for i, r in enumerate(res):
        for j, lines in enumerate(r):
            out[i + j * jobs] = lines
    return out


def scan(path, secs, start=0.0, engine=None, band=None, fps=None):
    """Each line of text on the screen: [{"t": text, "a": first seen, "b": gone, "s": sweep starts (sung)}, ...].
    Reads `secs` seconds of the video from `start` (0 secs = to the end)."""
    fps, t0 = float(fps or CFG["fps"]), time.time()
    step = 1.0 / fps
    with tempfile.TemporaryDirectory() as td:
        crop = f",crop=iw:ih*{band[1] - band[0]:.3f}:0:ih*{band[0]:.3f}" if band else ""   # only the lyric band
        cmd = [FFMPEG, "-v", "error"] + (["-ss", "%.2f" % start] if start else []) + (["-t", str(secs)] if secs else []) + [
            "-i", path, "-vf", f"fps={fps}:round=up{crop},scale={int(CFG['width'])}:-2", "-q:v", "2", os.path.join(td, "f%05d.jpg")]
        run(cmd, check=True, capture_output=True)
        frames = sorted(glob.glob(os.path.join(td, "f*.jpg")))
        if not frames:
            return []
        # read the words on every other frame (lines stay up for seconds); the sweep still uses every frame.
        # Several Tesseract runs side by side, one core each: all 4 cores while nothing plays, 2 during a song.
        every = int(CFG.get("ocr_every", 2)) if fps >= 2 else 1
        idx = list(range(0, len(frames), every))
        engine = engine or OCR_PICK["engine"]
        try:
            hgt = _img_height(frames[0])
        except Exception:
            hgt = 0
        per = {}                                                 # frame -> {(line no.): [words, box]}
        if engine == "windows" and WINOCR:
            try:
                for k, lines in zip(idx, win_read([frames[k] for k in idx])):
                    for n, (txt, box) in enumerate(lines):
                        per.setdefault(k, {})[("w", "0", str(n))] = [txt.split(), box]
            except Exception as e:
                log(f"Windows OCR failed ({e}); using Tesseract")
                per, engine = {}, "tesseract"
        if engine != "windows" or not WINOCR:
            per = tess_read(frames, idx, td)
        open_, done = {}, []

        def close(key):
            txt, ka, last, box = open_.pop(key)
            sw = sweep_start(frames, ka, last + 1, box, step)
            ent = {"t": txt, "a": round(start + ka * step, 2), "b": round(start + (last + 1) * step, 2),
                   "s": None if sw is None else round(start + sw, 2)}
            if hgt:                                              # where on the screen (0 top .. 1 bottom), for the band
                lo, hi = band or (0.0, 1.0)
                ent["y0"], ent["y1"] = round(lo + (hi - lo) * box[1] / hgt, 3), round(lo + (hi - lo) * box[3] / hgt, 3)
            done.append(ent)
        for k in idx:
            seen = set()
            for words, box in per.get(k, {}).values():
                ln = norm(" ".join(words))
                if len(ln.split()) < 2 or len(ln) < 6:
                    continue
                best = max(open_, key=lambda key: similar(key, ln), default=None)
                if best is not None and best not in seen and similar(best, ln) >= 0.8:
                    open_[best][2] = k
                    seen.add(best)
                else:
                    if ln in open_:
                        close(ln)
                    open_[ln] = [ln, k, k, box]
                    seen.add(ln)
            for key in list(open_):
                if key not in seen and k - open_[key][2] > every:  # allow one missed read
                    close(key)
        for key in list(open_):
            close(key)
    done.sort(key=lambda x: x["a"])
    swept = sum(1 for x in done if x["s"] is not None)
    log(f"read {os.path.basename(path)}: {len(frames)} frames ({len(idx)} read, {engine}{', band %.2f-%.2f' % band if band else ''}), {len(done)} screen lines ({swept} with a sweep), {time.time() - t0:.0f} s")
    return done


# ---------- 2. timed words ----------
PK_NOISE = re.compile(r"[\(\[][^)\]]*(karaoke|instrumental|lyrics|backing|sing[- ]?along|in the style|originally|official)[^)\]]*[\)\]]", re.I)
PK_TRAIL = re.compile(r"\s*[-|:]?\s*(karaoke|instrumental)( version| track)?\s*$", re.I)
LRC_LINE = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")


TAGS = re.compile(r"\b(karaoke[- ]?version|karaoke|karafun|sing king|instrumental|backing track|lyrics?|official (music )?video)\b", re.I)
FAMOUS = re.compile(r"^(.*?)\s+as made famous by\s+(.+)$", re.I)


def split_title(name):
    s = PK_NOISE.sub("", name or "")
    s = re.sub(r"[\(\[]\s*[\)\]]", "", TAGS.sub("", s))           # 'Golden - KPop Demon Hunters | Karaoke Version | KaraFun'
    m = FAMOUS.match(re.sub(r"\s+", " ", s).strip(" -|"))
    if m:                                                    # 'Hero As Made Famous By Papaya'
        s = m.group(2) + " - " + m.group(1)
    s = re.sub(r"\s+", " ", PK_TRAIL.sub("", s)).strip(" -|")
    parts = [x.strip() for x in re.split(r"\s+[-–—]\s+", s, maxsplit=1)]
    if len(parts) == 2 and all(parts):
        return parts[1], parts[0], s
    return s, "", s


LRC_STATS = {"ok": 0, "failed": 0, "last_error": "", "at": ""}   # shown on /status: is the timed-words site reachable?


def lrclib(path):
    req = urllib.request.Request(LRCLIB + path, headers={"User-Agent": "bar-ticker karaoke pc (github.com/callis11/bar-ticker)"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            out = json.loads(r.read())
        LRC_STATS["ok"] += 1
        return out
    except Exception as e:
        LRC_STATS["failed"] += 1
        LRC_STATS["last_error"], LRC_STATS["at"] = f"{type(e).__name__}: {e}"[:200], time.strftime("%m-%d %H:%M")
        log("LRCLIB:", LRC_STATS["last_error"])
        raise


def parse_lrc(text):
    out = []
    for raw in (text or "").splitlines():
        stamps = LRC_LINE.findall(raw)
        words = LRC_LINE.sub("", raw).strip()
        for m, s in stamps:
            out.append((int(m) * 60 + float(s), words))
    return sorted(out)


def candidates(title):
    """A few possible timed-word records for this song (both 'Artist - Song' and 'Song - Artist', then a search)."""
    track, artist, whole = split_title(title)
    found, ids = [], set()

    def add(rows):
        for r in rows or []:
            if isinstance(r, dict) and r.get("syncedLyrics") and r.get("id") not in ids:
                ids.add(r.get("id"))
                found.append(r)
    for t, a in ([(track, artist), (artist, track)] if artist else []):
        try:
            add(lrclib("/search?" + urllib.parse.urlencode({"track_name": t, "artist_name": a}))[:4])
        except Exception:
            pass
    try:
        add(lrclib("/search?q=" + urllib.parse.quote(whole))[:6])
    except Exception:
        pass
    return found[:8], track, artist


# ---------- 3. line the timed words up with the screen ----------
def align(lrc, shown, min_support=4):
    """How far the video is shifted from the timed words (video time = word time + d). Each line read off the screen
    must be on the screen when it's sung, so every matched line gives a range of possible shifts; the shift the most
    lines agree on wins (the middle of that range). Returns (d, how many lines agree) or (None, n)."""
    L = [(t, norm(x)) for t, x in lrc if len(norm(x).split()) >= 3]
    S = [(float(s["a"]), float(s["b"]), norm(s["t"]), s.get("s")) for s in shown if float(s["b"]) - float(s["a"]) >= 0.9]
    if len(L) < 3 or not S:
        return None, 0
    # best: the color sweep says exactly when each line is sung
    deltas = []
    for i, (t, x) in enumerate(L):
        scored = [(similar(x, s[2]), s) for s in S]
        top = max(v for v, _ in scored)
        if top >= 0.7:
            deltas += [(s[3] - t, i) for v, s in scored if v >= top - 0.05 and s[3] is not None]
    if deltas:
        deltas.sort()
        best = max((([x for x in deltas if 0 <= x[0] - d0 <= 0.6]) for d0, _ in deltas), key=lambda w: len({i for _, i in w}))
        if len({i for _, i in best}) >= min_support:
            vals = sorted(v for v, _ in best)
            return round(vals[len(vals) // 2], 2), len({i for _, i in best})
    spans = []
    for i, (t, x) in enumerate(L):
        scored = [(similar(x, s[2]), s) for s in S]
        top = max(v for v, _ in scored)
        if top < 0.7:
            continue
        for v, (a, b, _, _) in scored:                       # a chorus line is on screen several times: each is a guess
            if v >= top - 0.05:
                spans.append((a - t - 0.3, b - t + 0.3, i))
    if not spans:
        return None, 0
    edges = sorted({e for lo, hi, _ in spans for e in (lo, hi)})
    best, best_n = None, 0
    for k in range(len(edges) - 1):
        mid = (edges[k] + edges[k + 1]) / 2
        n = len({i for lo, hi, i in spans if lo <= mid <= hi})
        if n > best_n:
            best_n, best = n, [edges[k], edges[k + 1]]
        elif n == best_n and best and abs(edges[k] - best[1]) < 1e-9:
            best[1] = edges[k + 1]                         # same count, touching: widen the winning range
    if best_n < min_support:
        return None, best_n
    return round((best[0] + best[1]) / 2, 2), best_n


def text_score(lrc, shown):
    """How much of these timed words can be seen on the screen (0 to 1): picks the right song/version."""
    L = [norm(x) for _, x in lrc if len(norm(x).split()) >= 3]
    S = [norm(s["t"]) for s in shown]
    if not L or not S:
        return 0.0
    hits = sum(1 for x in L[:30] if max(similar(x, s) for s in S) >= 0.7)
    return hits / min(len(L), 30)


# ---------- 3b. music videos: borrow the karaoke version's timing ----------
NOISE = re.compile(r"[\(\[][^)\]]*(karaoke|instrumental|lyrics?|official|video|audio|hd|4k|remaster\w*|version|with vocals|sing ?along|backing track|in the style of)[^)\]]*[\)\]]", re.I)


def song_key(title):
    t = NOISE.sub("", title or "")
    t = re.split(r"\s+[|│]\s+", t)[0]
    t = re.sub(r"\b(karaoke|official music video|official video|lyric video|lyrics)\b", "", t, flags=re.I)
    return norm(t)


def med(v, default):
    v = sorted(x for x in v if x and x > 3)
    return v[len(v) // 2] if v else default


def is_video_name(base):
    p = STATE["paths"].get(base, "")
    if p:
        return is_video(p)
    return bool((STATE["took"].get(base) or {}).get("video"))


def is_video(path):
    return os.sep + "video" + os.sep in path or "/video/" in path.replace("\\", "/")


def karaoke_twin(path):
    """The karaoke version of this music video, if the player has it (it fetches it in the background)."""
    want = song_key(title_of(os.path.basename(path)))
    tr, ar, _ = split_title(title_of(os.path.basename(path)))
    if ar:                                                    # 'Neil Diamond - Sweet Caroline' -> look for the song
        want = norm(tr) if len(norm(tr)) >= 4 else want
    folder = os.path.join(os.path.dirname(os.path.dirname(path)), "karaoke")
    best, score = None, 0.0
    artist_words = {w for w in norm(ar).split() if len(w) > 2} if ar else set()
    for f in os.listdir(folder) if os.path.isdir(folder) else []:
        if f.lower().endswith(VIDEO):
            if artist_words and not artist_words & set(norm(title_of(f)).split()):
                continue                                      # same-sounding song by someone else ('Burn It Down')
            tr, ar, _ = split_title(title_of(f))
            sc = max(similar(want, song_key(title_of(f))), similar(want, norm(tr)), similar(want, norm(ar)))
            if sc > score:
                best, score = os.path.join(folder, f), sc
    return best if score >= 0.8 else None


def envelope(path, rate=50):
    """How 'busy' the sound is, 50 times a second (drum hits and notes starting): for lining two recordings up."""
    raw = run([FFMPEG, "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    import array
    a = array.array("h")
    a.frombytes(raw[: len(raw) // 2 * 2])
    n = 8000 // rate
    env, prev = [], 0.0
    for i in range(0, len(a) - n, n):
        seg = a[i:i + n]
        e = sum(abs(seg[k] - seg[k - 1]) for k in range(1, n, 2)) / n       # bright, quick sounds
        v = (e + 1.0) ** 0.5
        env.append(max(0.0, v - prev))
        prev = v
    m = sum(env) / max(1, len(env))
    sd = (sum((x - m) ** 2 for x in env) / max(1, len(env))) ** 0.5 or 1.0
    return [(x - m) / sd for x in env]


def best_lag(a, b, lags, step=1, start=0, stop=None):
    """The shift (in samples) that makes b line up with a: b[i + lag] ~ a[i]."""
    stop = len(a) if stop is None else min(stop, len(a))
    best, top, tot, cnt = 0, -1e18, 0.0, 0
    for lag in lags:
        s_ = 0.0
        for i in range(start, stop, step):
            j = i + lag
            if 0 <= j < len(b):
                s_ += a[i] * b[j]
        tot += s_
        cnt += 1
        if s_ > top:
            best, top = lag, s_
    mean = tot / max(1, cnt)
    return best, top, mean


def video_from_karaoke(path, careful=False):
    """Music video words = the karaoke version's lined-up words, moved to where the music video plays the same music.
    The two recordings are matched by their sound (beats and notes), in pieces along the song, so a longer intro or a
    slightly different speed is handled."""
    twin = karaoke_twin(path)
    if not twin:
        return None
    k = cached(os.path.basename(twin))
    if k is None:
        k = words_for_file(twin)
        k["file"] = os.path.basename(twin)
        with open(cache_path(os.path.basename(twin)), "w", encoding="utf-8") as f:
            json.dump(k, f)
    if not k.get("lines") or k.get("source") != "timed":
        return None
    t0 = time.time()
    ea, eb = envelope(twin), envelope(path)
    # rough first (10 a second, up to a minute either way), then exact (50 a second)
    A = [sum(ea[i:i + 5]) for i in range(0, len(ea) - 5, 5)]
    Bv = [sum(eb[i:i + 5]) for i in range(0, len(eb) - 5, 5)]
    lag10, top, mean = best_lag(A, Bv, range(-600, 601), stop=min(len(A), 1800))
    if top <= mean * 1.5 + 1:
        log(f"{os.path.basename(path)}: couldn't match it to the karaoke version")
        return None
    glob_lag = lag10 * 5
    pts = []                                                  # (karaoke time, shift) along the song
    step = 500 if careful else 1500                           # careful: a piece every 10 s instead of every 30 s
    for c in range(750, len(ea) - 750, step):                 # 30 s pieces
        lag, tp, mn = best_lag(ea, eb, range(glob_lag - 100, glob_lag + 101), start=c - 750, stop=c + 750)
        if tp > 4 * abs(mn) + 30:
            pts.append((c / 50.0, lag / 50.0))
    if not pts:
        pts = [(0.0, glob_lag / 50.0)]
    pts.sort()
    if len(pts) >= 3:                                         # throw out pieces that disagree with their neighbors
        good = [pts[0]] + [p for i, p in enumerate(pts[1:-1], 1)
                           if abs(p[1] - sorted([pts[i - 1][1], p[1], pts[i + 1][1]])[1]) < 0.4] + [pts[-1]]
        pts = good or pts

    fit = None
    if len(pts) >= 2:                                         # a steady speed difference: a straight line fits
        n = len(pts)
        mt, ms = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
        var = sum((p[0] - mt) ** 2 for p in pts)
        if var > 0:
            b = sum((p[0] - mt) * (p[1] - ms) for p in pts) / var
            a = ms - b * mt
            if max(abs(p[1] - (a + b * p[0])) for p in pts) < 0.3 and abs(b) < 0.05:
                fit = (a, b)

    def shift_at(t):
        if fit:
            return fit[0] + fit[1] * t
        if t <= pts[0][0]:
            return pts[0][1]
        for (ta, sa), (tb, sb) in zip(pts, pts[1:]):
            if ta <= t <= tb:
                return sa + (sb - sa) * (t - ta) / (tb - ta)
        return pts[-1][1]
    lines = [[round(t + shift_at(t), 2), x] for t, x in k["lines"]]
    if len(pts) < 3 or (lines and lines[0][0] < 0):          # too few pieces agree, or words before the video starts
        log(f"{os.path.basename(path)}: match to the karaoke version too weak ({len(pts)} pieces), not used")
        return None
    log(f"{os.path.basename(path)}: words from the karaoke version, shifted {pts[0][1]:+.2f} s ({len(pts)} pieces), {time.time() - t0:.0f} s")
    res = {"v": VERSION, "status": "ready", "source": "timed", "via": "karaoke version", "title": k.get("title"),
           "depth": "careful" if careful else "quick",
           "artist": k.get("artist"), "shift": pts[0][1], "agree": len(pts), "lines": lines}
    if k.get("check"):
        res["check"] = dict(k["check"])
    if k.get("fills_v") == FILL_V:                            # the blue fill follows the karaoke version's wipe
        res["fills"], res["fills_v"] = dict(k.get("fills") or {}), FILL_V
    return res


def merge(shown):
    """Join a line that was cut in two where one piece of reading ended and the next began."""
    out = []
    for x in sorted(shown, key=lambda x: x["a"]):
        prev = next((o for o in reversed(out[-6:]) if similar(o["t"], x["t"]) >= 0.8 and x["a"] - o["b"] <= 1.0), None)
        if prev:
            prev["b"] = max(prev["b"], x["b"])
            if prev.get("s") is None:
                prev["s"] = x.get("s")
        else:
            out.append(dict(x))
    return out


# ---------- 3b. YouTube's closed captions for a music video ----------
CAP_JUNK = re.compile(r"[♪♫♬]|\[[^\]]*\]|\((music|applause|instrumental|laughs?)\)", re.I)


def captions(path):
    """Download the video's English captions (the label's own, or YouTube's automatic ones) and return
    (kind, cues, words): cues = [(start, text)] per caption, words = [(time, word)] for automatic captions."""
    m = re.search(r"---([\w-]{6,})\.\w+$", os.path.basename(path))
    if not m:
        return None
    yt, folder = m.group(1), os.path.join(CFG["cache"], "captions")
    os.makedirs(folder, exist_ok=True)
    have = glob.glob(os.path.join(folder, yt + ".*.json3"))
    if not have and YTDLP and not os.path.exists(os.path.join(folder, yt + ".none")):
        try:
            run([YTDLP, "--skip-download", "--no-warnings", "--write-subs", "--write-auto-subs",
                 "--sub-langs", "en,en-US,en-GB,en-orig", "--sub-format", "json3",
                 "-o", os.path.join(folder, yt + ".%(ext)s"), "https://www.youtube.com/watch?v=" + yt],
                timeout=90)
        except Exception as e:
            log(f"captions {yt}: {e}")
        have = glob.glob(os.path.join(folder, yt + ".*.json3"))
        if not have:
            open(os.path.join(folder, yt + ".none"), "w").close()  # none on YouTube: don't ask again
    best = None
    for f in sorted(have, key=lambda f: ("orig" in f, len(f))):   # plain 'en' first
        try:
            with open(f, encoding="utf-8") as fh:
                ev = json.load(fh).get("events") or []
        except Exception:
            continue
        cues, words, timed = [], [], 0
        for e in ev:
            segs = e.get("segs") or []
            t0 = e.get("tStartMs", 0) / 1000.0
            text = re.sub(r"\s+", " ", CAP_JUNK.sub(" ", "".join(x.get("utf8", "") for x in segs))).strip()
            if not text:
                continue
            cues.append((round(t0, 2), text))
            if sum(1 for x in segs if "tOffsetMs" in x) >= 1 or any("acAsrConf" in x for x in segs):
                timed += 1
            for x in segs:
                for w in norm(CAP_JUNK.sub(" ", x.get("utf8", ""))).split():
                    words.append((t0 + x.get("tOffsetMs", 0) / 1000.0, w))
        if len(cues) < 4:
            continue
        kind = "auto" if timed > 0.3 * len(cues) else "manual"
        if best is None or (kind == "manual" and best[0] == "auto"):
            best = (kind, cues, words)
    return best


def shift_from_words(lrc, words):
    """Line the timed lyrics up with automatic-caption words: each lyric line's first words are found in the captions,
    and the shift most lines agree on (within 1 s) wins. Returns (shift, lines that agree)."""
    W = [w for _, w in words]
    deltas = []
    for i, (t, x) in enumerate(lrc):
        toks = norm(x).split()[:4]
        if len(toks) < 3:
            continue
        for j in range(len(W) - len(toks) + 1):
            if W[j] == toks[0] and sum(1 for k, w in enumerate(toks) if W[j + k] == w) >= len(toks) - 1:
                deltas.append((words[j][0] - t, i))
    if not deltas:
        return None, 0
    deltas.sort()
    win = max((([x for x in deltas if 0 <= x[0] - d0 <= 1.0]) for d0, _ in deltas), key=lambda w: len({i for _, i in w}))
    ds = sorted(d for d, _ in win)
    return round(ds[len(ds) // 2], 2), len({i for _, i in win})


def from_captions(path, recs):
    """Music video words from its captions: the label's captions as they are (when they match the song's lyrics),
    or the real lyrics moved to where YouTube's automatic captions hear them."""
    try:
        cap = captions(path)
    except Exception as e:
        log(f"captions failed: {e}")
        cap = None
    if not cap:
        return None
    kind, cues, words = cap
    lrc = parse_lrc(recs[0].get("syncedLyrics")) if recs else []
    if kind == "manual":
        L = [norm(x) for _, x in lrc if len(norm(x).split()) >= 2]
        hits = sum(1 for _, c in cues if L and max(similar(norm(c), x) for x in L) >= 0.6)
        if (L and hits >= max(4, 0.4 * len(cues))) or (not L and len(cues) >= 10):
            return {"v": VERSION, "status": "ready", "source": "timed", "via": "captions", "agree": hits,
                    "shift": 0, "lines": [[t, x] for t, x in cues]}
    if lrc and words:
        d, n = shift_from_words(lrc, words)
        if d is not None and n >= 4:
            return {"v": VERSION, "status": "ready", "source": "timed", "via": "auto captions", "agree": n,
                    "shift": d, "lines": [[round(t + d, 2), x] for t, x in lrc]}
    return None


def lyric_band(shown):
    """The strip of the screen the lyrics use (from the lines read so far), with room to spare; None = whole screen.
    Reading only that strip is quicker, and titles/logos elsewhere can't get in the way."""
    ys = [(x["y0"], x["y1"]) for x in shown if "y0" in x and x.get("s") is not None and len(x["t"].split()) >= 3]
    if len(ys) < 3:
        return None
    lo, hi = max(0.0, min(a for a, _ in ys) - 0.08), min(1.0, max(b for _, b in ys) + 0.08)
    return (round(lo, 3), round(hi, 3)) if hi - lo < 0.85 else None


# ---------- 4. the finished words for one video ----------
class Busy(Exception):
    """A guest's song needs the word finder: drop the careful overnight work and come back to it later."""


def idle():
    """Nothing playing and nobody in line: time for careful work."""
    return not STATE.get("playing") and not STATE.get("line")


def vocal_track(path, rate=10):
    """How much singing there is, 10 times a second: the middle of the stereo mix (where the voice sits) in the voice's
    range, minus the sides (guitars, keys and room spread out there). Mono songs just use the voice range."""
    import array
    def band(pan):
        raw = run([FFMPEG, "-v", "error", "-i", path, "-vn", "-af", f"pan=mono|c0={pan},highpass=f=300,lowpass=f=3400",
                   "-ar", "8000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
        a = array.array("h"); a.frombytes(raw[: len(raw) // 2 * 2])
        n = 8000 // rate
        return [(sum(x * x for x in a[i:i + n:4]) / (n / 4)) ** 0.5 for i in range(0, len(a) - n, n)]
    mid, side = band("0.5*c0+0.5*c1"), band("0.5*c0-0.5*c1")
    v = [max(0.0, m - 0.8 * sd) for m, sd in zip(mid, side)]
    if sum(side) < 0.02 * sum(mid):                           # a mono mix: no sides to take away
        v = mid
    import math
    v = [math.log1p(x / 50.0) for x in v]
    mean = sum(v) / max(1, len(v))
    return [x - mean for x in v]


def vocal_check(path, res, rate=10):
    """Do the words sit where the singing is, in THIS video? Slides the words up to 20 s each way against the singing
    and keeps the best fit. Close to zero = checked and on time. Clearly somewhere else = the words are moved there.
    No clear answer = marked "not checked" (never graded as on time)."""
    lines = res.get("lines") or []
    if len(lines) < 6:
        return res
    try:
        v = vocal_track(path, rate)
    except Exception as ex:
        log(f"{os.path.basename(path)}: singing check failed: {ex}")
        return res
    n = len(v)
    mask = [0.0] * n                                          # 1 where a line of words is up
    for i, (t, x) in enumerate(lines):
        if not str(x).strip():
            continue
        end = lines[i + 1][0] if i + 1 < len(lines) else t + 4
        end = min(end, t + max(2.0, 0.33 * len(str(x).split())) + 1.0)
        for k in range(max(0, int(t * rate)), min(n, int(end * rate))):
            mask[k] = 1.0
    mm = sum(mask) / max(1, n)
    mask = [m - mm for m in mask]
    vv = sum(x * x for x in v) or 1.0
    msq = sum(m * m for m in mask) or 1.0
    def score(lag):                                           # how well the words match the singing, moved by lag (-1..1)
        tot = 0.0
        for k in range(max(0, -lag), min(n, n - lag)):
            tot += mask[k] * v[k + lag]
        return tot / (vv * msq) ** 0.5
    R = 20 * rate
    sc = {lag: score(lag) for lag in range(-R, R + 1, 2)}
    best = max(sc, key=sc.get)
    for lag in (best - 1, best + 1):
        if -R <= lag <= R:
            sc[lag] = score(lag)
    best = max(sc, key=sc.get)
    r_best, r0 = sc[best], sc.get(0, score(0))
    away = [x for lag, x in sc.items() if abs(lag - best) > 2 * rate]   # the best spot more than 2 s from it
    margin = r_best - (max(away) if away else 0.0)
    shift = best / rate
    chk = {"shift": round(shift, 1), "r": round(r_best, 2), "r0": round(r0, 2), "margin": round(margin, 2)}
    if r_best < 0.12 or margin < 0.03:                        # the singing doesn't clearly point anywhere
        chk["result"] = "unclear"
    elif abs(shift) <= 0.6:
        chk["result"] = "ok"
    elif r_best - r0 > 0.06:                                  # clearly better somewhere else: move the words there
        res["lines"] = [[round(t + shift, 2), x] for t, x in lines]
        chk["result"] = "moved"
        log(f"{os.path.basename(path)}: words were {shift:+.1f} s off from the singing in this video, moved (match {r0:.2f} -> {r_best:.2f})")
    else:
        chk["result"] = "unclear"
    res["vcheck"] = chk
    return res


def words_for_file(path, deep=False):
    if is_video(path):                                        # a music video: check the words against its own singing
        res = _words_for_file(path, deep)
        if res.get("status") == "ready" and res.get("lines"):
            res = vocal_check(path, res)
        return res
    return _words_for_file(path, deep)


def _words_for_file(path, deep=False):
    base = os.path.basename(path)
    title = title_of(base)
    if is_video(path):                                        # a music video: no words on screen to read
        recs, track, artist = candidates(title)
        res = from_captions(path, recs)                       # first choice: this exact video's own captions
        if not res:
            res = video_from_karaoke(path)                    # no usable captions: timing from its karaoke version
            if res:
                return res
        if res:
            res.update(title=(recs[0].get("trackName") if recs else None) or track,
                       artist=(recs[0].get("artistName") if recs else None) or artist)
            log(f"{base}: words from the video's {res['via']} ({res['agree']} lines agree, shift {res['shift']:+.2f} s)")
            return res
        if recs:                                              # last resort: the timed words as they are
            r = recs[0]
            return {"v": VERSION, "status": "ready", "source": "video", "title": r.get("trackName") or track,
                    "artist": r.get("artistName") or artist, "shift": 0, "agree": 0,
                    "lines": [[t, x] for t, x in parse_lrc(r.get("syncedLyrics"))]}
        return {"v": VERSION, "status": "none", "source": "video", "lines": []}
    recs, track, artist = candidates(title)
    lrcs = [(r, parse_lrc(r.get("syncedLyrics"))) for r in recs]
    lrcs = [(r, l) for r, l in lrcs if l and l[0][0] <= float(CFG["align_secs"]) - 20]
    # read the video a piece at a time and stop as soon as enough lines agree (most songs: 30 to 45 s in)
    # quick (a guest is waiting): read until enough lines agree. Careful (overnight, nothing playing): read the whole song
    # at twice the frames, check every line, and stop for any guest's song.
    end = float(CFG.get("deep_secs", 420)) if deep else float(CFG["align_secs"])
    enough = 10 ** 6 if deep else int(CFG.get("enough", 6))
    sfps = float(CFG.get("deep_fps", 4)) if deep else None
    pieces, at, best = [], 0.0, None
    while at < end and lrcs:
        if deep and not idle():
            raise Busy()
        ln = 40.0 if at == 0 else 30.0
        got = scan(path, ln + 4, at, band=lyric_band(pieces), fps=sfps)   # a little overlap so no line is lost at the seam
        if deep and not got and at > 60:
            break                                             # past the end of the video
        pieces += got
        at += ln
        shown = merge(pieces)
        best = None
        for r, lrc in lrcs:
            d, n = align(lrc, shown)
            if d is not None:
                sc = text_score([x for x in lrc if x[0] < at], shown)
                if best is None or (n, sc) > (best[1], best[2]):
                    best = (d, n, sc, r, lrc)
        if best and best[1] >= enough:
            log(f"{base}: enough lines agree after {at:.0f} s, stopping early")
            break
    if best:
        d, n, sc, r, lrc = best
        lines = [[round(t + d, 2), x] for t, x in lrc]
        errs = []                                             # each line vs the moment its wipe starts on the video
        for t, x in lines:
            nx = norm(x)
            if len(nx.split()) < 3:
                continue
            m = [s_ for s_ in shown if s_.get("s") is not None and similar(nx, s_["t"]) >= 0.7 and abs(s_["s"] - t) < 4]
            if m:
                errs.append(min(abs(s_["s"] - t) for s_ in m))
        errs.sort()
        check = {"text": round(sc, 2), "line_err": round(errs[len(errs) // 2], 2) if errs else None, "lines_checked": len(errs)}
        log(f"{base}: timed words from LRCLIB, video is {d:+.2f} s from them ({n} lines agree)")
        return {"v": VERSION, "status": "ready", "source": "timed", "title": r.get("trackName") or track,
                "artist": r.get("artistName") or artist, "shift": d, "agree": n, "lines": lines, "check": check,
                "depth": "careful" if deep else "quick"}
    # no timed words that fit: use what's on the screen, whole song -- unless the first part had hardly any words
    if pieces and len(merge(pieces)) < 4:
        log(f"{base}: hardly any words on the screen, giving up")
        return {"v": VERSION, "status": "none", "source": "screen", "title": track, "artist": artist, "shift": 0, "agree": 0, "lines": []}
    if deep and not idle():
        raise Busy()
    shown = scan(path, 0, fps=sfps)
    lines, last = [], None
    for s in shown:
        if float(s["b"]) - float(s["a"]) < 1.5 or len(s["t"].split()) < 3:
            continue                                        # flicker and half-read lines
        if last and similar(last, s["t"]) >= 0.8:
            continue
        lines.append([round(float(s["s"] if s.get("s") is not None else s["a"]), 2), s["t"].capitalize()])   # sung, not shown
        last = s["t"]
    lines.sort(key=lambda x: x[0])
    log(f"{base}: no timed words fit, using {len(lines)} lines read off the screen")
    return {"v": VERSION, "status": "ready" if lines else "none", "source": "screen", "title": track, "artist": artist,
            "shift": 0, "agree": 0, "lines": lines}



# ---------- 3c. how each line's color wipe moves (so the TV's blue fill follows the singer, word by word) ----------
FILL_V = 1                                    # bump to redo every song's fill timing
FW, FH, FFPS = 256, 144, 8                    # small gray frames are plenty to see the wipe


def fill_curves(path, lines, fps=None, careful=False):
    """For each line of a karaoke version, how far its color wipe has got over time: {line no.: [[secs after the line
    starts, 0..1], ...]}. Lines where no clear wipe is seen are left out (the TV then estimates)."""
    from PIL import Image, ImageChops
    starts = [float(t) for t, *_ in lines]
    if not starts:
        return {}
    spans = []
    for i, s0 in enumerate(starts):
        e = starts[i + 1] if i + 1 < len(starts) else s0 + 6
        spans.append((s0 - 0.25, min(e, s0 + 10)))
    rate = fps or FFPS
    cmd = [FFMPEG, "-v", "error", "-i", path, "-an", "-vf", f"fps={rate},scale={FW}:{FH},format=gray", "-f", "rawvideo", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         **({"creationflags": LOW} if os.name == "nt" else {}))
    size, k, out = FW * FH, 0, {}
    act = {}                                                  # line no. -> [ref frame, [(t, frame)]]
    thr = lambda im: im.point(lambda v: 255 if v > 40 else 0)
    try:
        nxt = 0
        while True:
            buf = p.stdout.read(size)
            if len(buf) < size:
                break
            t = k / rate
            if careful and k % 200 == 0 and not idle():
                raise Busy()
            k += 1
            while nxt < len(spans) and spans[nxt][0] <= t:  # a line starts: this frame is its "before the wipe" look
                act[nxt] = [Image.frombytes("L", (FW, FH), buf), []]
                nxt += 1
            if not act:
                continue
            im = None
            for i in list(act):
                a, b = spans[i]
                if t <= b:
                    if im is None:
                        im = Image.frombytes("L", (FW, FH), buf)
                    act[i][1].append((t, im))
                else:
                    ref, fr = act.pop(i)
                    c = _wipe(ref, fr, starts[i], thr, ImageChops)
                    if c:
                        out[str(i)] = c
        for i, (ref, fr) in act.items():
            c = _wipe(ref, fr, starts[i], thr, ImageChops)
            if c:
                out[str(i)] = c
    finally:
        try:
            p.kill()
        except Exception:
            pass
    return out


def _wipe(ref, frames, s0, thr, ImageChops):
    """The wipe of one line: which band of rows changes gradually from left to right around when the line starts.
    Lines that vanish or a new page that appears change all at once, so they're told apart from the wipe."""
    if len(frames) < 4:
        return None
    masks = [(t, thr(ImageChops.difference(im, ref))) for t, im in frames]
    union = masks[0][1]
    for _, m in masks[1:]:
        union = ImageChops.lighter(union, m)
    rows = list(union.resize((1, FH), 4).getdata())          # share of changed pixels in each row (0..255)
    blocks, r = [], 0
    while r < FH:
        if rows[r] > 12:
            r0 = r
            while r + 1 < FH and rows[r + 1] > 12:
                r += 1
            if 2 <= r - r0 <= FH * 0.4:
                blocks.append((r0, r))
        r += 1
    best = None
    for r0, r1 in blocks:
        cols = list(union.crop((0, r0, FW, r1 + 1)).resize((FW, 1), 4).getdata())
        hit = [x for x, v in enumerate(cols) if v > 20]
        if len(hit) < 15:
            continue
        left, right = hit[0], hit[-1]
        width = right - left + 1
        pts, prev = [], 0.0
        for t, m in masks:
            on = [v > 20 for v in m.crop((left, r0, right + 1, r1 + 1)).resize((width, 1), 4).getdata()]
            share = sum(on) / width
            if share - prev > 0.35:
                break                                         # much of the line changed at once: the page turned
            prev = max(prev, share)
            # how far the wipe has got: the rightmost changed column that has changed neighbors (not a speck)
            front = next((x for x in range(width - 1, -1, -1) if on[x] and sum(on[max(0, x - 6):x]) >= 2), None)
            pts.append((t, 0.0 if front is None else (front + 1) / width))
        if not pts:
            continue
        final = max(f for _, f in pts)
        if final < 0.3:
            continue
        top, curve = 0.0, []
        for t, f in pts:                                      # the wipe only moves forward
            top = max(top, f / final)
            curve.append((t, min(1.0, top)))
        t10 = next((t for t, f in curve if f >= 0.1), None)
        t90 = next((t for t, f in curve if f >= 0.9), None)
        if t10 is None or t90 is None or t90 - t10 < 0.35 or not (s0 - 0.6 <= t10 <= s0 + 3):
            continue                                          # not a wipe, or not this line's
        if best is None or abs(t10 - s0) < abs(best[0] - s0):
            best = (t10, curve)
    if not best:
        return None
    keep, last = [], -1.0
    for t, f in best[1]:
        if not keep or f - last >= 0.04 or (f >= 0.999 and last < 0.999):
            keep.append([round(t - s0, 2), round(f, 2)])
            last = f
    return keep


def fill_one():
    """Adds fill timing to one finished song (karaoke versions first, then the sing-along videos that borrow their
    words). Returns True if it did something."""
    with LOCK:
        bases = [b for b, st in STATE["files"].items() if st == "ready"]
        paths = dict(STATE["paths"])
    vids = []
    for base in bases:
        if base in FILL_SEEN:
            continue
        c = cached(base)
        if not c or c.get("fills_v") == FILL_V or not c.get("lines"):
            FILL_SEEN.add(base)                               # nothing to do for this one (until it's redone)
            continue
        path = paths.get(base)
        if not path or not os.path.exists(path):
            continue
        if is_video(path):
            vids.append((base, path, c))
            continue
        if c.get("source") not in ("timed", "screen"):
            c["fills"], c["fills_v"] = {}, FILL_V
        else:
            t0 = time.time()
            try:
                calm = idle()                                 # nothing playing: finer frames (stops for a guest)
                c["fills"] = fill_curves(path, c["lines"], fps=12 if calm else None, careful=calm)
            except Exception as e:
                log("fill timing failed:", base, e)
                c["fills"] = {}
            c["fills_v"] = FILL_V
            log(f"{base}: fill timing for {len(c['fills'])} of {len(c['lines'])} lines, {time.time() - t0:.0f} s")
            FILL_STATS["done"] += 1
            FILL_STATS["lines"] += len(c["lines"])
            FILL_STATS["filled"] += len(c["fills"])
        with open(cache_path(base), "w", encoding="utf-8") as f:
            json.dump(c, f)
        return True
    for base, path, c in vids:                                # karaoke versions are done: copy to the videos
        if c.get("via") not in ("karaoke version", "captions", "auto captions"):   # captions are this video's own timing: keep them
            tw = karaoke_twin(path)
            tc = cached(os.path.basename(tw)) if tw else None
            if tc and tc.get("source") == "timed" and base not in TWIN_REDONE:
                TWIN_REDONE.add(base)                         # once per run, so a weak match doesn't loop
                try:
                    os.remove(cache_path(base))               # redo it (the new result replaces this one)
                except Exception:
                    pass
                with LOCK:
                    STATE["files"].pop(base, None)
                    STATE["files"] = {**STATE["files"], base: "queued"}
                log(f"{base}: its karaoke version is here now, lining it up again")
                return True
        twin = karaoke_twin(path) if c.get("via") == "karaoke version" else None
        k = cached(os.path.basename(twin)) if twin else None
        if twin and (not k or k.get("fills_v") != FILL_V):
            continue                                          # its karaoke version isn't done yet
        c["fills"] = dict(k.get("fills") or {}) if k and len(k.get("lines") or []) == len(c["lines"]) else {}
        c["fills_v"] = FILL_V
        with open(cache_path(base), "w", encoding="utf-8") as f:
            json.dump(c, f)
        return True
    return False


# ---------- 3d. each song's report card: speed, right words, on time ----------
def _lib():
    try:
        d = CFG.get("songs_dir")
        with open(os.path.join(d, "library.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def grade(c, base, lib=None):
    """{"speed", "words", "on_time", "fill", "overall"} as letters, plus the numbers behind them."""
    def L(v, cuts):                                           # cuts: (A if <=, B if <=, C if <=) else D
        if v is None:
            return None
        return "A" if v <= cuts[0] else "B" if v <= cuts[1] else "C" if v <= cuts[2] else "D"
    src, via, chk = c.get("source"), c.get("via"), c.get("check") or {}
    lines = c.get("lines") or []
    g = {}
    if c.get("status") != "ready" or not lines:
        g.update(words="F", on_time="F")
    elif src == "timed" and chk.get("text") is not None:
        t = chk["text"]
        g["words"] = "A" if t >= 0.95 else "B" if t >= 0.9 else "C" if t >= 0.75 else "D"
        if via == "karaoke version":
            ag = c.get("agree", 0)
            g["on_time"] = "A" if ag >= 5 else "B" if ag >= 3 else "C"
        else:
            g["on_time"] = L(chk.get("line_err"), (0.15, 0.3, 0.6)) or "B"
    elif src == "timed":                                      # matched by sound / older result without the check
        g["words"], g["on_time"] = "B", ("A" if c.get("agree", 0) >= 5 else "B")
    elif src == "screen":
        g["words"], g["on_time"] = "B", "B"                   # read off the video: reading mistakes possible
    elif via:                                                 # YouTube captions
        g["words"], g["on_time"] = "B", "B"
    else:                                                     # the lyrics site's timing as it is: not checked
        g["words"], g["on_time"] = "B", "C"
    if lines and c.get("status") == "ready" and is_video_name(base):   # a music video: only its own singing proves the timing
        vc = c.get("vcheck") or {}
        if vc.get("result") == "ok":
            g["on_time"] = g.get("on_time") if g.get("on_time") in ("A", "B") else "B"
        elif vc.get("result") == "moved":
            g["on_time"] = "B"                                # was off, moved to the singing
        else:
            g["on_time"] = "C"                                # not checked against this video: never shown as on time
        g["vcheck"] = vc.get("result") or "not checked"
    f = c.get("fills")
    if c.get("fills_v") == FILL_V and lines:
        share = len(f or {}) / len(lines)
        g["fill"] = "A" if share >= 0.9 else "B" if share >= 0.8 else "C" if share >= 0.5 else "D"
        g["fill_share"] = round(share, 2)
    yt = re.search(r"---([\w-]{6,})\.\w+$", base)
    dl = ((lib or {}).get(yt.group(1)) or {}).get("dl_secs") if yt else None
    took = c.get("took")
    if took is not None:
        total = (dl or 0) + took
        g["speed"] = L(total, (30, 60, 120))
        g["secs"] = {"download": dl, "words": took, "total": round(total, 1)}
    g["checked"] = "careful" if c.get("depth") == "careful" else "quick"
    g["text"], g["line_err"] = chk.get("text"), chk.get("line_err")
    rank = "ABCDF"
    g["overall"] = max((g.get(k) for k in ("words", "on_time") if g.get(k)), key=rank.index, default=None)
    return g


GRADES = {"at": 0, "summary": {}}


def grade_summary():
    """How the whole library grades (counted again at most once a minute)."""
    if time.time() - GRADES["at"] < 60:
        return GRADES["summary"]
    lib, counts, rows, careful = _lib(), {}, [], 0
    with LOCK:
        bases = [b for b, st in STATE["files"].items() if st == "ready"]
    good = 0
    for b in bases:
        c = cached(b)
        p = STATE["paths"].get(b)
        if not c or not p or not os.path.exists(p):
            continue
        g = grade(c, b, lib)
        careful += g.get("checked") == "careful"
        good += acceptable(g, is_video(p))
        o = g.get("overall") or "?"
        counts[o] = counts.get(o, 0) + 1
        rows.append({"file": b, "title": title_of(b)[:70], **{k: g.get(k) for k in ("overall", "words", "on_time", "fill", "speed")}})
    rows.sort(key=lambda r: ("ABCDF?".index(r["overall"] or "?"), "ABCD?".index(r["fill"] or "?")), reverse=True)
    GRADES.update(at=time.time(), summary={"songs": len(rows), "overall": counts, "worst": rows[:12], "careful": careful, "acceptable": good,
                                           "fill_lines": round(FILL_STATS["filled"] / FILL_STATS["lines"], 2) if FILL_STATS["lines"] else None})
    return GRADES["summary"]


# ---------- 3e. keep at it until each song is acceptable ----------
# People spot sound and picture out of step at about 0.1 s (lip sync); words to sing along to are more forgiving because
# you read slightly ahead, so a quarter to a third of a second is the line. The fill is measured 8-12 times a second.
ACCEPT = {"line_err": 0.3,      # each line starts within 0.3 s of the karaoke video's own wipe (median of all lines)
          "text": 0.9,          # 90% of the lines match the words printed in the karaoke video
          "fill": 0.8}          # 80% of lines have a measured word-by-word fill (those land within ~0.1-0.2 s)


def acceptable(g, video=False):
    """Good enough to leave alone: words right, lines on time and the color fill measured (numbers in ACCEPT)."""
    if g.get("words") == "F":
        return False
    if g.get("text") is not None and g["text"] < ACCEPT["text"]:
        return False
    if g.get("line_err") is not None and g["line_err"] > ACCEPT["line_err"]:
        return False
    if g.get("on_time") in ("C", "D", "F"):                   # timing nobody checked (lyrics site as is) or a weak match
        return False
    return g.get("fill_share") is not None and g["fill_share"] >= ACCEPT["fill"]


def g_rank(g):
    r = lambda v: "ABCDF".index(v) if v in "ABCDF" and v else 5
    return (r(g.get("overall")), r(g.get("on_time")), r(g.get("fill")))


def same_song(a, b):
    ta, aa, _ = split_title(title_of(a))
    tb, ab, _ = split_title(title_of(b))
    if aa and ab and not ({w for w in norm(aa).split() if len(w) > 2} & set(norm(title_of(b)).split())):
        return False
    ka, kb = set(song_key(title_of(a)).split()), set(song_key(title_of(b)).split())
    jac = len(ka & kb) / max(1, len(ka | kb))                 # same words, either order ('Song - Artist' / 'Artist - Song')
    return jac >= 0.85 or max(similar(norm(ta), norm(tb)), similar(norm(ta), norm(ab)), similar(norm(aa), norm(tb))) >= 0.92


def settle_versions(base):
    """Two karaoke uploads of the same song: keep the better-graded one, retire the other (only once both are graded)."""
    path = STATE["paths"].get(base)
    if not path or is_video(path):
        return
    lib = _lib()
    me = cached(base)
    if not me:
        return
    gme = grade(me, base, lib)
    with LOCK:
        others = [b for b, st in STATE["files"].items() if b != base and st == "ready"
                  and STATE["paths"].get(b) and not is_video(STATE["paths"][b]) and os.path.exists(STATE["paths"][b])]
    for b in others:
        if not same_song(base, b):
            continue
        c = cached(b)
        if not c:
            continue
        g = grade(c, b, lib)
        worse = b if g_rank(gme) < g_rank(g) else base if g_rank(g) < g_rank(gme) else None
        if worse:
            try:
                if (pk_get("/api/retire?file=" + urllib.parse.quote(worse)) or {}).get("ok"):
                    log(f"kept the better version: retired {worse}")
                    with LOCK:
                        STATE["files"].pop(worse, None)
                    GRADES["at"] = 0
            except Exception as e:
                log("retire:", e)
        if worse == base:
            return


def push_until_ok(base, c):
    """After a careful look, a karaoke version that still isn't acceptable: ask the player for another upload of the
    song (up to 3), which gets graded and the better one kept. Saves how many tries so far."""
    path = STATE["paths"].get(base)
    if not path or is_video(path):
        return
    g = grade(c, base, _lib())
    if acceptable(g) or c.get("better_tries", 0) >= int(CFG.get("better_tries", 3)) or c.get("best_we_can"):
        return
    try:
        r = pk_get("/api/better?kind=karaoke&file=" + urllib.parse.quote(base)) or {}
    except Exception as e:
        log("better:", e)
        return
    c["better_tries"] = c.get("better_tries", 0) + 1
    if not r.get("yt"):
        c["best_we_can"] = True                               # no other upload of this song: this is as good as it gets
    with open(cache_path(base), "w", encoding="utf-8") as f:
        json.dump(c, f)
    log(f"{base}: grades {g.get('overall')}/{g.get('on_time')}/{g.get('fill')}, " +
        (f"trying another upload ({c['better_tries']})" if r.get("yt") else "no other upload, keeping it"))

# ---------- background service ----------
FILL_STATS = {"done": 0, "lines": 0, "filled": 0}
FILL_SEEN = set()
FLAGGED = set()
TWIN_REDONE = set()                                                # songs someone said were off (redone first)
STATE = {"files": {}, "paths": {}, "titles": {}, "busy": None, "took": {}}     # base -> status; base -> path; norm title -> base
LOCK = threading.Lock()


def cache_path(base):
    os.makedirs(CFG["cache"], exist_ok=True)
    return os.path.join(CFG["cache"], re.sub(r"[^\w.-]+", "_", base)[:150] + ".json")


def cached(base):
    try:
        with open(cache_path(base), encoding="utf-8") as f:
            c = json.load(f)
        if c.get("v") != VERSION:
            return None
        weak = c.get("source") in ("screen", "video") or c.get("status") == "none" or (c.get("via") and c.get("agree", 0) < 3)
        if c.get("via") == "karaoke version" and c.get("retry", 0) < 3:
            weak = True                                       # recheck the pairing (artist must match now)
        return None if weak and c.get("retry", 0) < RETRY else c
    except Exception:
        return None


def title_of(base):
    t = os.path.splitext(base)[0]
    return re.sub(r"---[\w-]{6,}$", "", t).strip()          # PiKaraoke names files "Title---youtubeid.mp4"


def remember(path, first=False):
    base = os.path.basename(path)
    if PARTIAL.search(base):
        return
    with LOCK:
        STATE["paths"][base] = path
        STATE["titles"][norm(title_of(base))] = base
        if base not in STATE["files"]:
            STATE["files"][base] = "ready" if cached(base) is not None else "queued"
        if first and STATE["files"][base] == "queued":       # songs in PiKaraoke's line go first
            STATE["files"] = {base: "queued", **STATE["files"]}
    if not CFG.get("songs_dir"):
        d = os.path.dirname(path)
        CFG["songs_dir"] = os.path.dirname(d) if os.path.basename(d).lower() in ("karaoke", "video") else d


def pk_get(p):
    with urllib.request.urlopen(CFG["pikaraoke"].rstrip("/") + p, timeout=4) as r:
        return json.loads(r.read() or b"null")


def watcher():
    while True:
        try:
            n = pk_get("/now_playing") or {}
            STATE["playing"] = bool(isinstance(n, dict) and n.get("now_playing") and not n.get("is_paused"))
            if isinstance(n, dict) and n.get("file") and os.path.exists(n["file"]):
                remember(n["file"], first=True)               # our player says which file is on
            q = pk_get("/get_queue") or []
            line = set()
            for it in (q if isinstance(q, list) else []):
                f = it.get("file") if isinstance(it, dict) else None
                if f and os.path.exists(f):
                    remember(f, first=True)
                    line.add(os.path.basename(f))
            if isinstance(q, list) and q:
                line.add("(line)")                            # someone's waiting even if their song isn't here yet
            STATE["line"] = line
        except Exception:
            pass
        if not CFG.get("songs_dir"):                          # find the player's song folder without waiting for a song
            try:
                CFG["songs_dir"] = (pk_get("/api/info") or {}).get("songs_dir") or ""
            except Exception:
                pass
            if not CFG["songs_dir"]:
                found = glob.glob(r"C:\Users\*\karaoke-songs")
                CFG["songs_dir"] = found[0] if found else ""
        d = CFG.get("songs_dir")
        if d and os.path.isdir(d):
            folders = [d] + [os.path.join(d, x) for x in ("karaoke", "video") if os.path.isdir(os.path.join(d, x))]
            files = [os.path.join(fd, f) for fd in folders for f in os.listdir(fd) if f.lower().endswith(VIDEO)]
            for f in sorted(files, key=lambda f: -os.path.getmtime(f)):
                remember(f)
        time.sleep(5)


def ocr_bench():
    """Race Windows' OCR against Tesseract on 3 songs we already lined up (first 60 s each), and keep Windows' only
    if it's quicker and lands on the same timing. The result shows on /status under "ocr"."""
    pick_file = os.path.join(CFG["cache"], "ocr_pick.json")
    try:
        with open(pick_file, encoding="utf-8") as f:
            saved = json.load(f)
        if saved.get("v") == 2 and saved.get("pc") == PC_ID:
            OCR_PICK.update(saved)
            return
    except Exception:
        pass
    if not WINOCR:
        OCR_PICK.update(engine="tesseract", why="Windows OCR isn't installed")
        return
    songs = []
    for f in sorted(glob.glob(os.path.join(CFG["cache"], "*.json"))):
        try:
            with open(f, encoding="utf-8") as fh:
                c = json.load(fh)
        except Exception:
            continue
        p = STATE["paths"].get(c.get("file") or "")
        if c.get("source") == "timed" and not c.get("via") and c.get("agree", 0) >= 6 and p and os.path.exists(p):
            songs.append((p, c))
        if len(songs) >= 3:
            break
    if not songs:
        OCR_PICK.update(engine="tesseract", why="no songs to test on yet")
        return
    rows, wins = [], 0
    for p, c in songs:
        lrc = [(t - float(c["shift"]), x) for t, x in c["lines"]]
        row = {"song": title_of(os.path.basename(p))[:50], "want": c["shift"]}
        for eng in ("tesseract", "windows"):
            t0 = time.time()
            try:
                shown = scan(p, 60, 0, engine=eng)
                d, n = align(lrc, shown)
            except Exception as e:
                d, n = None, 0
                row[eng + "_err"] = str(e)[:80]
            row[eng] = {"secs": round(time.time() - t0, 1), "lines": n,
                        "off": None if d is None else round(d - float(c["shift"]), 2)}
        w, t = row["windows"], row["tesseract"]
        if w["off"] is not None and abs(w["off"]) <= 0.3 and w["lines"] >= 4 and w["secs"] < 0.8 * t["secs"]:
            wins += 1
        rows.append(row)
        log(f"OCR test {row['song']}: tesseract {t}, windows {w}")
    eng = "windows" if wins >= max(2, len(rows) - 1) else "tesseract"
    OCR_PICK.update(v=2, pc=PC_ID, engine=eng, why=f"Windows OCR passed {wins} of {len(rows)} songs", tests=rows)
    with open(pick_file, "w", encoding="utf-8") as f:
        json.dump(OCR_PICK, f)
    log(f"OCR: using {eng} ({OCR_PICK['why']})")


def limited(fn, arg, secs):
    """Run one song's work with a time limit, so one bad video can never hold up the rest."""
    box = {}
    th = threading.Thread(target=lambda: box.update(r=fn(arg)), daemon=True)
    th.start()
    th.join(secs)
    if th.is_alive() or "r" not in box:
        log(f"{os.path.basename(arg)}: gave up after {secs} s" if th.is_alive() else f"{os.path.basename(arg)}: failed")
        return {"v": VERSION, "status": "none", "source": "timeout" if th.is_alive() else "error", "lines": []}
    return box["r"]


def careful_words(path):
    """Overnight work: careful first; a guest's song turns it back into the quick way so they never wait."""
    try:
        return words_for_file(path, deep=True)
    except Busy:
        log(f"{os.path.basename(path)}: a guest needs the word finder, finishing the quick way")
        return words_for_file(path)


CAREFUL_SKIP = set()


def careful_one():
    """While nothing's playing: go back over a song that was done the quick way and do it carefully (the whole song,
    twice the frames, every line checked). The old words stay in use until the careful ones are better or as good."""
    if not idle():
        return False
    with LOCK:
        bases = [b for b, st in STATE["files"].items() if st == "ready"]
        paths = dict(STATE["paths"])
    for base in bases:
        path = paths.get(base)
        if base in CAREFUL_SKIP or not path or not os.path.exists(path):
            continue
        c = cached(base)
        vid = is_video(path)
        if not c or c.get("depth") == "careful" or (not vid and c.get("source") not in ("timed", "screen")):
            CAREFUL_SKIP.add(base)
            continue
        if acceptable(grade(c, base, _lib()), vid):          # already good enough: leave it alone
            CAREFUL_SKIP.add(base)
            continue
        if vid:                                               # sing alongs: after their karaoke version is careful
            tw = karaoke_twin(path)
            tc = cached(os.path.basename(tw)) if tw else None
            if tc and tc.get("depth") != "careful" and os.path.basename(tw) not in CAREFUL_SKIP:
                continue
        CAREFUL_SKIP.add(base)
        t0 = time.time()
        try:
            if vid:
                new = video_from_karaoke(path, careful=True)
                new = vocal_check(path, new) if new else words_for_file(path)
            else:
                new = words_for_file(path, deep=True)
        except Busy:
            CAREFUL_SKIP.discard(base)                        # try again later
            return False
        except Exception as e:
            log("careful:", base, e)
            return True
        new["depth"] = "careful"
        better = new.get("status") == "ready" and new.get("lines") and (new.get("source") == "timed" or c.get("source") != "timed")
        if better:
            for k in ("file", "took", "retry", "pc"):         # speed is about the first, quick time
                if k in c:
                    new[k] = c[k]
            new["careful_took"] = round(time.time() - t0, 1)
            if new.get("lines") == c.get("lines") and c.get("fills_v") == FILL_V:
                new["fills"], new["fills_v"] = c.get("fills"), FILL_V
        else:
            new = dict(c, depth="careful", careful_took=round(time.time() - t0, 1))   # nothing better: keep what we had
        with open(cache_path(base), "w", encoding="utf-8") as f:
            json.dump(new, f)
        FILL_SEEN.discard(base)
        GRADES["at"] = 0
        log(f"{base}: careful pass {'improved it' if better else 'kept the quick result'} ({new['careful_took']:.0f} s)")
        if not vid:
            push_until_ok(base, new)
        return True
    return False


def worker():
    time.sleep(20)                                            # let the watcher find the songs first
    try:
        ocr_bench()
    except Exception as e:
        log("OCR test failed:", e)
    while True:
        job = None
        with LOCK:
            todo = [b for b, s in STATE["files"].items() if s == "queued"]
            if todo:
                job = STATE["paths"].get(todo[0])
                STATE["files"][todo[0]] = "working" if job else "missing"
                STATE["busy"], STATE["busy_at"] = todo[0], time.time()
        if not job:
            try:
                if fill_one():
                    continue
            except Exception as e:
                log("fill timing:", e)
            try:
                if careful_one():
                    continue
            except Exception as e:
                log("careful pass:", e)
            time.sleep(2)
            continue
        base = os.path.basename(job)
        try:
            size = -1
            while size != os.path.getsize(job):               # a download still being written: wait for it to finish
                size = os.path.getsize(job)
                time.sleep(3)
            t0 = time.time()
            calm = idle() and base not in STATE.get("line", set())   # nobody's waiting for it: the careful way
            res = limited(careful_words if calm else words_for_file, job, int(CFG.get("song_limit", 900)))
            res["file"] = base
            res["took"] = round(time.time() - t0, 1)
            res["retry"] = RETRY
            res["pc"] = PC_ID             # seconds this PC needed (shown on /status)
            with LOCK:
                STATE["took"][base] = {"secs": res["took"], "source": res.get("source"), "at": time.strftime("%m-%d %H:%M")}
            with open(cache_path(base), "w", encoding="utf-8") as f:
                json.dump(res, f)
            st = "ready"
        except Exception as e:
            log("failed:", base, e)
            st = "failed"
        with LOCK:
            STATE["files"][base] = st
            FILL_SEEN.discard(base)
            STATE["busy"] = None
        if st == "ready":
            try:
                settle_versions(base)
            except Exception as e:
                log("settle:", e)


def lookup(title):
    want = norm(title)
    with LOCK:
        base = STATE["titles"].get(want)
        if not base:
            best = max(STATE["titles"], key=lambda k: similar(k, want), default=None)
            if best and similar(best, want) >= 0.85:
                base = STATE["titles"][best]
        if not base:
            return {"status": "unknown"}
        st = STATE["files"].get(base, "queued")
        if st == "queued":                                    # the song playing now jumps the line
            STATE["files"] = {base: st, **STATE["files"]}
    c = cached(base)
    if c is not None:
        c = dict(c)
        c["grade"] = grade(c, base, _lib())
        c["file"] = base
        return c
    return {"status": st, "file": base}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path == "/words":
            body = lookup(q.get("title", [""])[0])
        elif u.path == "/status":
            with LOCK:
                secs = sorted(x["secs"] for x in STATE["took"].values() if x.get("secs", 0) > 3)
                body = {"busy": STATE["busy"], "files": dict(STATE["files"]), "ffmpeg": FFMPEG, "tesseract": TESS,
                        "avg": secs[len(secs) // 2] if secs else 90,                      # a typical song on this PC
                        "avg_karaoke": med([x["secs"] for b, x in STATE["took"].items() if not is_video_name(b)], 120),
                        "avg_video": med([x["secs"] for b, x in STATE["took"].items() if is_video_name(b)], 30),
                        "busy_for": round(time.time() - STATE.get("busy_at", time.time())) if STATE["busy"] else 0,
                        "order": [b for b, st in STATE["files"].items() if st == "queued"],
                        "songs_dir": CFG.get("songs_dir"), "took": dict(STATE["took"]), "ocr": OCR_PICK,
                        "fills": dict(FILL_STATS), "lrclib": dict(LRC_STATS)}
            if q.get("grades"):
                body["grades"] = grade_summary()
        elif u.path == "/redo":                                # "words were off": do this song again, first in line
            base = q.get("file", [""])[0]
            with LOCK:
                ok = base in STATE["files"]
                if ok:
                    STATE["files"].pop(base)
                    STATE["files"] = {base: "queued", **STATE["files"]}
                    FLAGGED.add(base)
            if ok:
                try:
                    os.remove(cache_path(base))
                except Exception:
                    pass
                FILL_SEEN.discard(base)
                GRADES["at"] = 0
            body = {"ok": ok}
        else:
            self.send_response(404)
            self.end_headers()
            return
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.send_header("access-control-allow-origin", "*")         # the TV screen asks for music videos' words
        self.end_headers()
        self.wfile.write(data)


def load_timings():
    """Each song's saved result says how long it took: reload them so the countdowns know this PC's speed."""
    for f in glob.glob(os.path.join(CFG["cache"], "*.json")):
        try:
            with open(f, encoding="utf-8") as fh:
                c = json.load(fh)
            if c.get("file") and c.get("took") and c.get("pc") == PC_ID:   # only this PC's own speed
                STATE["took"].setdefault(c["file"], {"secs": c["took"], "source": c.get("source"), "at": "",
                                                     "video": bool(c.get("via")) or c.get("source") == "video"})
        except Exception:
            pass


def main():
    load_timings()
    if len(sys.argv) > 2 and sys.argv[1] == "--song":
        print(json.dumps(words_for_file(sys.argv[2]), indent=1))
        return
    if len(sys.argv) > 2 and sys.argv[1] == "--scan":
        print(json.dumps(scan(sys.argv[2], float(CFG["align_secs"])), indent=1))
        return
    threading.Thread(target=watcher, daemon=True).start()
    threading.Thread(target=worker, daemon=True).start()
    log(f"word finder on port {CFG['port']} (ffmpeg: {FFMPEG}, tesseract: {TESS})")
    ThreadingHTTPServer(("0.0.0.0", int(CFG["port"])), H).serve_forever()


if __name__ == "__main__":
    main()
