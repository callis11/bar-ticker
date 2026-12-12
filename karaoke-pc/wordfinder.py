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
LRCLIB = CFG.get("lyrics_site") or "https://lrclib.net/api"
BIN = r"C:\ProgramData\karaoke\bin"
YTDLP = os.path.join(BIN, "yt-dlp.exe") if os.path.exists(os.path.join(BIN, "yt-dlp.exe")) else (shutil.which("yt-dlp") or "")
if os.path.isdir(BIN):
    os.environ["PATH"] = BIN + os.pathsep + os.environ.get("PATH", "")      # yt-dlp needs deno from here
RETRY = 5                                    # bump to redo only the weak songs (read off the screen / not lined up)
VERSION = 3                                  # bump to redo every cached song when the method changes
REVIEW_V = 3                                 # bump to have the overnight review look at every song again, start to finish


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
        r = run(cmd, capture_output=True)                         # reading past the end of the video is an error to ffmpeg:
        frames = sorted(glob.glob(os.path.join(td, "f*.jpg")))    # that's just "nothing there", never a reason to fail the song
        if not frames:
            if r.returncode and start < 1:
                raise RuntimeError("ffmpeg couldn't read this video: " + (r.stderr or b"")[-200:].decode("utf-8", "replace"))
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
            if start > 0 and ka == 0:
                sw = None                                        # already up (maybe half sung) when this piece began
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


# YouTube titles carry things a lyrics site doesn't list a song under. Seen Dec 11: 'Zach Bryan - I Remember Everything
# (feat. Kacey Musgraves) Official Audio' was asked for as a track called 'I Remember Everything (feat. Kacey Musgraves)
# Official Audio', the site found nothing, and the song played with "Words: none". Asked for as 'I Remember
# Everything' by 'Zach Bryan' the site has timed words at exactly the video's length.
NAMES_V = 1                                   # a song that found NO words under its YouTube title gets one more look (cached())
FEAT = re.compile(r"\s*[\(\[]\s*(?:feat\.?|ft\.?|featuring)\s+[^)\]]*[\)\]]", re.I)             # (feat. Kacey Musgraves)
FEAT_TAIL = re.compile(r"\s+(?:feat\.?|ft\.?|featuring)\s+.*$", re.I)                              # ... ft Snoop Dogg
OFFICIAL = re.compile(r"\bofficial\s+(?:music\s+|lyric\s+|hd\s+|4k\s+)?(?:audio|video|visuali[sz]er)\b", re.I)
EXTRA_IN = re.compile(r"[\(\[]\s*(?:audio|visuali[sz]er|lyric\s+video|(?:music\s+)?video|hd|hq|4k|(?:\d{4}\s+)?remaster(?:ed)?(?:\s+version)?(?:\s+\d{4})?)\s*[\)\]]", re.I)
EXTRA_END = re.compile(r"\s+[-|]?\s*(?:audio|visuali[sz]er|hd|hq|4k)\s*$", re.I)


def clean_names(track, artist):
    """(song, artist) the way a lyrics site lists them: without '(feat. ...)', 'ft ...', 'Official Audio', '(Visualizer)',
    '(Remastered 2011)' and the like."""
    t = OFFICIAL.sub(" ", EXTRA_IN.sub(" ", FEAT.sub(" ", track or "")))
    t = EXTRA_END.sub("", FEAT_TAIL.sub("", re.sub(r"\s+", " ", t).strip()))
    t = re.sub(r"\s+", " ", re.sub(r"[\(\[]\s*[\)\]]", " ", t)).strip(" -|:")
    a = FEAT_TAIL.sub("", FEAT.sub(" ", artist or ""))
    a = re.sub(r"\s+", " ", a).strip(" -|:,&")
    return (t or track or ""), (a if t else artist or "")


def names_differ(base):
    """True when this song's YouTube title carries extras the lyrics site was asked with before version 92."""
    track, artist, _ = split_title(title_of(base))
    return clean_names(track, artist) != (track, artist)


def candidates(title):
    """A few possible timed-word records for this song (both 'Artist - Song' and 'Song - Artist', then a search). The
    names as a lyrics site lists them go first when the YouTube title carries extras (clean_names)."""
    track, artist, whole = split_title(title)
    t2, a2 = clean_names(track, artist)
    found, ids = [], set()

    def add(rows):
        for r in rows or []:
            if isinstance(r, dict) and r.get("syncedLyrics") and r.get("id") not in ids:
                ids.add(r.get("id"))
                found.append(r)
    pairs = [(track, artist), (artist, track)] if artist else []
    wholes = [whole]
    if (t2, a2) != (track, artist):
        pairs = ([(t2, a2), (a2, t2)] if a2 else []) + pairs
        wholes.insert(0, f"{a2} {t2}".strip())
    for t, a in pairs:
        try:
            add(lrclib("/search?" + urllib.parse.urlencode({"track_name": t, "artist_name": a}))[:4])
        except Exception:
            pass
    for w in wholes:
        try:
            add(lrclib("/search?q=" + urllib.parse.quote(w))[:6])
        except Exception:
            pass
    return found[:8], track, artist


# ---------- 3. line the timed words up with the screen ----------
MAX_SHIFT = 60.0                              # a karaoke video is never this far from the record's timing


def duration(path):
    """How long a video is, in seconds (0 if it can't be told)."""
    try:
        err = run([FFMPEG, "-hide_banner", "-i", path], capture_output=True, encoding="utf-8", errors="replace", timeout=30).stderr or ""
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0
    except Exception:
        return 0.0


def _median(v):
    v = sorted(v)
    return v[len(v) // 2] if v else None


def shift_map(pairs, d, bucket=20.0, tol=0.25):
    """pairs = [(lyric time, the shift measured at that line)]. One shift for the whole song is only right when the
    video plays the song exactly like the record. A karaoke re-recording can run a touch faster or slower (the words
    drift), and a music video can add a scene or cut a verse (the words jump). Returns [(lyric time, shift)] along the
    song when the shift changes by more than `tol`, or None when one shift fits everywhere."""
    pairs = sorted(pairs)
    segs, cur = [], []
    for k, (t, sft) in enumerate(pairs):                      # a jump: two lines in a row sitting somewhere new
        if cur and abs(sft - _median([x for _, x in cur[-5:]])) > 1.5:
            nxt = pairs[k + 1][1] if k + 1 < len(pairs) else None
            if nxt is not None and abs(nxt - sft) <= 1.0:
                segs.append(cur)
                cur = []
            else:
                continue                                      # one stray line: a misread
        cur.append((t, sft))
    if cur:
        segs.append(cur)
    if len(segs) > 3:
        return None                                           # "jumps" all over the song are misreads, not a real change
    out, moving = [], False
    for sn, seg in enumerate(segs):
        if len(seg) < 2:
            continue
        t0, t1 = seg[0][0], seg[-1][0]
        m, b = _median([x for _, x in seg]), 0.0
        if len(seg) >= 6 and t1 - t0 >= 45:                   # a steady drift is a straight line: fit one (ignores stray lines)
            slopes = [(x2 - x1) / (ta - tb) for k, (tb, x1) in enumerate(seg) for ta, x2 in seg[k + 1:] if ta - tb >= 15]
            b = _median(slopes) or 0.0
            if abs(b) * (t1 - t0) > 1.4 * tol:                # more than measuring noise over the stretch
                a = _median([x - b * t for t, x in seg])
                out += [(t0, a + b * t0, sn), (t1, a + b * t1, sn)]
                moving = True
                continue
        out += [(t0, m, sn), (t1, m, sn)]
    if len({q[2] for q in out}) > 1:
        moving = True
    if not moving or len(out) < 2:
        return None
    return [(round(t, 2), round(x, 2), sn) for t, x, sn in out]


def apply_shift(lrc, pts, d):
    """The timed words moved onto the video: [[video time, words]]. With a shift map the move follows it (gliding
    for a drift; for a jump, switching between the last line before it and the first line after)."""
    if not pts:
        return [[round(t + d, 2), x] for t, x in lrc]

    def at(t):
        if t <= pts[0][0]:
            return pts[0][1]
        for pa, pb in zip(pts, pts[1:]):
            (ta, sa), (tb, sb) = pa[:2], pb[:2]
            if ta <= t <= tb:
                if (pa[2] != pb[2]) if len(pa) > 2 else abs(sb - sa) > 1.5:   # a jump, not a glide
                    return sa if t < (ta + tb) / 2 else sb
                return sa + (sb - sa) * (t - ta) / ((tb - ta) or 1)
        return pts[-1][1]
    out, last = [], -1e9
    for t, x in lrc:
        v = max(round(t + at(t), 2), last)                    # never out of order
        out.append([v, x])
        last = v
    return out


def stretches(cands, lrc, d, near=1.0, tol=1.0):
    """cands = {line no.: [possible shifts]}. Each line takes the shift closest to the song's own (within `near`).
    Lines left over that agree with each other somewhere else, 3 or more in a row and still in order, are a stretch
    of the song the video moved (a scene added, a verse cut): they're placed there. Returns {line no.: shift}."""
    got = {}
    for i, c in cands.items():
        b = min(c, key=lambda v: abs(v - d))
        if abs(b - d) <= near:
            got[i] = b
    cands = {i: list(c) for i, c in cands.items()}
    for _ in range(4):
        left = sorted((dl, i) for i, c in cands.items() if i not in got for dl in c if abs(dl - d) <= MAX_SHIFT)
        if not left:
            break
        seg = max((([x for x in left if 0 <= x[0] - d0 <= tol]) for d0, _ in left), key=lambda w: len({i for _, i in w}))
        ids = sorted({i for _, i in seg})
        sd = _median([dl for dl, _ in seg])
        before = max((lrc[g][0] + got[g] for g in got if g < ids[0]), default=-1e9)
        after = min((lrc[g][0] + got[g] for g in got if g > ids[-1]), default=1e9)
        ok = (len(ids) >= 3 and not any(ids[0] < g < ids[-1] for g in got)
              and before <= lrc[ids[0]][0] + sd and lrc[ids[-1]][0] + sd <= after)   # stays in order (not the next chorus)
        for i in ids:
            if ok:
                got[i] = min(cands[i], key=lambda v: abs(v - sd))
            else:
                cands[i] = [v for v in cands[i] if abs(v - sd) > tol]               # not a real stretch: don't look again
        if not ok and len(ids) < 3:
            break
    return got


def sweep_pairs(lrc, shown, d, near=3.0):
    """(lyric time, shift measured there) for every line whose color wipe was seen: the video's own proof of when that
    line is sung. Lines near where the song's overall shift puts them, plus any stretch the video moved."""
    S = [(float(x["s"]), x["t"]) for x in shown if x.get("s") is not None]
    L = [(i, t, norm(x)) for i, (t, x) in enumerate(lrc) if len(norm(x).split()) >= 3]
    cands = {}
    for sw, txt in S:                                         # each line seen on screen belongs to the lyric line it reads most like
        sc = [(similar(nx, txt), i, t) for i, t, nx in L if abs(sw - t - d) < MAX_SHIFT / 2]
        top = max((v for v, _, _ in sc), default=0)
        if top < 0.7:
            continue
        for v, i, t in sc:
            if v >= top - 0.03:                               # a chorus line: every time it comes round is a guess
                cands.setdefault(i, []).append(sw - t)
    got = stretches(cands, lrc, d, near=near, tol=0.8)
    return sorted((lrc[i][0], dl) for i, dl in got.items())


def coverage(lrc, pairs, part=30.0):
    """How much of the song was really checked: the share of its 30-second parts (the ones with words) where at least
    one line was measured. Returns (share 0..1, parts checked, parts with words)."""
    have = {int(t // part) for t, x in lrc if len(norm(x).split()) >= 3}
    got = {int(t // part) for t, _ in pairs} & have
    return (round(len(got) / len(have), 2) if have else 0.0), len(got), len(have)


def spot_checks(path, lrc, d, read_to, band, n=3, secs=14.0):
    """A guest is waiting, so there's no time to read the whole video: instead of trusting the first minute, read a
    few short pieces spread over the rest of the song and see whether the words still land where they should."""
    L = [t for t, x in lrc if len(norm(x).split()) >= 3 and t + d > read_to + 8]
    if len(L) < 4 or n <= 0:
        return []
    got, used = [], []
    for k in range(n):
        t = L[min(len(L) - 1, int((k + 0.5) * len(L) / n))]
        at = max(0.0, t + d - 3.0)                            # the line is on screen a little before it's sung
        if any(abs(at - u) < secs for u in used):
            continue
        used.append(at)
        try:
            got += scan(path, secs, at, band=band)
        except Exception as e:
            log(f"spot check at {at:.0f} s failed: {e}")
    return got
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
        deltas = [x for x in deltas if abs(x[0]) <= MAX_SHIFT] or deltas
        best = max((([x for x in deltas if 0 <= x[0] - d0 <= 0.6]) for d0, _ in deltas),
                   key=lambda w: (len({i for _, i in w}), -abs(w[0][0])))   # a chorus repeats: same count, the smaller move wins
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


VTT_TIME = re.compile(r"^(?:(\d+):)?(\d+):(\d+\.\d+)\s+-->")


def vtt_cues(path):
    """A label's own captions often come as a .vtt file: [(start, text)] for the sung lines. Labels mark lyrics with
    music notes and also caption the video's talking and sound effects ([SPLASH], - THERE HE IS): when most cues have
    notes, only those are kept. None if the file is YouTube's automatic kind (word times inside the text)."""
    with open(path, encoding="utf-8", errors="replace") as f:
        raw = f.read()
    if re.search(r"<\d+:\d+:\d+\.\d+>", raw):
        return None
    cues = []
    for block in re.split(r"\n\s*\n", raw):
        lines = [x.strip() for x in block.strip().splitlines() if x.strip()]
        k = next((i for i, x in enumerate(lines) if VTT_TIME.match(x)), None)
        if k is None:
            continue
        h, m, sec = VTT_TIME.match(lines[k]).groups()
        text = re.sub(r"<[^>]+>", "", " ".join(lines[k + 1:]))
        cues.append((int(h or 0) * 3600 + int(m) * 60 + float(sec), text))
    noted = [c for c in cues if re.search(r"[♪♫♬]", c[1])]
    if len(noted) >= max(4, 0.4 * len(cues)):
        cues = noted
    out = []
    for t, text in cues:
        text = re.sub(r"\s+", " ", CAP_JUNK.sub(" ", text)).strip(" -")
        if not text or re.match(r"^-", text.strip()):
            continue
        if text.isupper():
            text = re.sub(r"\b[iI](?=\b|['’])", "I", text.capitalize())
        out.append((round(t, 2), text))
    return out


def captions(path):
    """Download the video's English captions (the label's own, or YouTube's automatic ones) and return
    (kind, cues, words): cues = [(start, text)] per caption, words = [(time, word)] for automatic captions."""
    m = re.search(r"---([\w-]{6,})\.\w+$", os.path.basename(path))
    if not m:
        return None
    yt, folder = m.group(1), os.path.join(CFG["cache"], "captions")
    os.makedirs(folder, exist_ok=True)
    have = glob.glob(os.path.join(folder, yt + ".*.json3"))
    vtts = glob.glob(os.path.join(folder, yt + ".*.vtt"))
    if not have and not vtts and YTDLP and not os.path.exists(os.path.join(folder, yt + ".none")):
        try:
            run([YTDLP, "--skip-download", "--no-warnings", "--write-subs", "--write-auto-subs",
                 "--sub-langs", "en,en-US,en-GB,en-orig", "--sub-format", "json3",
                 "-o", os.path.join(folder, yt + ".%(ext)s"), "https://www.youtube.com/watch?v=" + yt],
                timeout=90)
        except Exception as e:
            log(f"captions {yt}: {e}")
        have = glob.glob(os.path.join(folder, yt + ".*.json3"))
        vtts = glob.glob(os.path.join(folder, yt + ".*.vtt"))
        if not have and not vtts:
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
    if best is None or best[0] == "auto":                      # the label's own captions, as a .vtt (these used to be thrown away)
        for f in sorted(vtts, key=len):
            try:
                cues = vtt_cues(f)
            except Exception as e:
                log(f"captions {yt}: {e}")
                continue
            if cues and len(cues) >= 4:
                best = ("manual", cues, [])
                break
    return best


def word_shifts(lrc, words):
    """Line the timed lyrics up with words heard at known times (YouTube's automatic captions, or our own listening):
    each lyric line's first words are found in what was heard. Returns (shift most lines agree on, how many lines,
    [(lyric time, shift at that line)]). Stretches of the song that sit somewhere else (the video adds a scene or cuts
    a verse) are followed too, when 3 or more lines in a row agree and stay in order."""
    W = [w for _, w in words]
    where = {}
    for j, w in enumerate(W):
        where.setdefault(w, []).append(j)
    cands = {}
    for i, (t, x) in enumerate(lrc):
        toks = norm(x).split()[:4]
        if len(toks) < 3:
            continue
        for j in where.get(toks[0], []):
            if j + len(toks) <= len(W) and sum(1 for k, w in enumerate(toks) if W[j + k] == w) >= len(toks) - 1:
                cands.setdefault(i, []).append(words[j][0] - t)
    # a listener misses words when they're sung: also take a line when most of its words turn up, in order, within a
    # few seconds (the line's start is worked back from the first word that was heard)
    for i, (t, x) in enumerate(lrc):
        toks = norm(x).split()
        if len(toks) < 4:
            continue
        gap = (lrc[i + 1][0] - t) if i + 1 < len(lrc) else 4.0
        per = min(0.5, max(0.2, gap / len(toks)))
        for k0 in (0, 1):
            for j in where.get(toks[k0], []):
                hit, k = 1, k0 + 1
                for jj in range(j + 1, min(len(W), j + 2 * len(toks))):
                    if words[jj][0] - words[j][0] > max(6.0, gap + 1) or k >= len(toks):
                        break
                    if W[jj] in toks[k:k + 3]:
                        k = toks.index(W[jj], k) + 1
                        hit += 1
                if hit >= max(3, 0.6 * len(toks)):
                    dl = words[j][0] - k0 * per - t
                    if not any(abs(dl - v) < 0.3 for v in cands.get(i, [])):
                        cands.setdefault(i, []).append(dl)
    deltas = sorted((dl, i) for i, c in cands.items() for dl in c)
    if not deltas:
        return None, 0, []
    win = max((([x for x in deltas if 0 <= x[0] - d0 <= 1.0]) for d0, _ in deltas),
              key=lambda w: (len({i for _, i in w}), -abs(w[0][0])))
    d = _median([dl for dl, _ in win])
    n = len({i for _, i in win})
    got = stretches(cands, lrc, d)
    return round(d, 2), n, sorted((lrc[i][0], dl) for i, dl in got.items())


def shift_from_words(lrc, words):
    d, n, _ = word_shifts(lrc, words)
    return d, n


def timed_from_words(lrc, words, via):
    """The real lyrics placed where each line is heard in this video (from caption or listening word times)."""
    d, n, pairs = word_shifts(lrc, words)
    if d is None or n < 4:
        return None
    pts = shift_map(pairs, d, tol=0.35)
    cov, got_parts, all_parts = coverage(lrc, pairs)
    res = {"v": VERSION, "status": "ready", "source": "timed", "via": via, "agree": n, "shift": d,
           "lines": apply_shift(lrc, pts, d), "check": {"cover": cov, "parts": [got_parts, all_parts], "lines_checked": len(pairs)}}
    if pts:
        res["check"]["drift"] = round(max(q[1] for q in pts) - min(q[1] for q in pts), 2)
    return res


def from_captions(path, recs, cap=None):
    """Music video words from its captions: the label's captions as they are (when they match the song's lyrics),
    or the real lyrics moved to where YouTube's automatic captions hear each line."""
    if cap is None:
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
        return timed_from_words(lrc, words, "auto captions")
    if not lrc and kind == "auto":                            # no lyrics anywhere: what YouTube heard IS the words
        lines = heard_lines(cues, words)
        if lines:
            return {"v": VERSION, "status": "ready", "source": "timed", "via": "auto captions", "agree": len(lines),
                    "shift": 0, "lines": lines, "words_from": "heard"}
    return None


def heard_lines(cues, words, most=9):
    """Lines to sing from YouTube's automatic captions, for a song no lyrics site has. Each caption becomes a line
    (long ones cut in two); a few scattered words over a whole song isn't lyrics, so that's refused."""
    out = []
    for i, (t, x) in enumerate(cues):
        w = x.split()
        if not w:
            continue
        nxt = cues[i + 1][0] if i + 1 < len(cues) else t + 4
        parts = [w] if len(w) <= most else [w[:len(w) // 2], w[len(w) // 2:]]
        for k, part in enumerate(parts):
            txt = " ".join(part)
            out.append([round(t + k * min(nxt - t, 8) / len(parts), 2), txt[:1].upper() + txt[1:]])
    out = [ln for i, ln in enumerate(out) if i == 0 or norm(ln[1]) != norm(out[i - 1][1]) or ln[0] - out[i - 1][0] > 2]
    said = sum(len(x.split()) for _, x in out)
    span = out[-1][0] - out[0][0] if out else 0
    if len(out) < 10 or said < 60 or span < 60 or said / max(1, span) < 0.5:   # under a word every two seconds: mostly "[Music]"
        return None
    return out


# ---------- 3b2. our own listening (overnight only): hear the singer, find each line ----------
VOSK_URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"


def vosk_model_dir():
    """The small English listening model (about 40 MB), downloaded once."""
    d = CFG.get("vosk_model") or os.path.join(os.path.dirname(os.path.abspath(CFG["cache"])), "vosk-model")
    if os.path.isdir(d):
        return d
    import zipfile
    tmp = d + ".zip"
    log("listening: getting the model (one time, about 40 MB)")
    urllib.request.urlretrieve(VOSK_URL, tmp)
    with zipfile.ZipFile(tmp) as z:
        top = z.namelist()[0].split("/")[0]
        z.extractall(os.path.dirname(d))
    os.replace(os.path.join(os.path.dirname(d), top), d)
    os.remove(tmp)
    return d


def listen(path, vocab):
    """[(time, word)] the listener hears in the singing: the middle of the stereo mix (where the voice sits), voice
    range only, and only words that are in this song's lyrics. Slow (about the length of the song)."""
    import vosk
    vosk.SetLogLevel(-1)
    rec = vosk.KaldiRecognizer(vosk.Model(vosk_model_dir()), 16000, json.dumps(sorted(set(vocab)) + ["[unk]"]))
    rec.SetWords(True)
    p = subprocess.Popen([FFMPEG, "-v", "error", "-i", path, "-vn", "-af", "pan=mono|c0=0.5*c0+0.5*c1,highpass=f=180,lowpass=f=3800",
                          "-ar", "16000", "-f", "s16le", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         **({"creationflags": LOW} if os.name == "nt" else {}))
    out = []

    def take(js):
        for w in (json.loads(js).get("result") or []):
            if w.get("word") and w["word"] != "[unk]" and w.get("conf", 1) >= 0.5:
                out.append((round(float(w["start"]), 2), w["word"]))
    try:
        while True:
            buf = p.stdout.read(8000)
            if not buf:
                break
            if rec.AcceptWaveform(buf):
                take(rec.Result())
        take(rec.FinalResult())
    finally:
        try:
            p.kill()
        except Exception:
            pass
    return out


def from_listening(path, recs):
    """Overnight, for a sing-along nothing else could place: listen to the singer and put each line where it's heard.
    Runs as its own program so a problem in the listener can never take the word finder down."""
    lrc = parse_lrc(recs[0].get("syncedLyrics")) if recs else []
    if len(lrc) < 6 or not CFG.get("listen", True):
        return None
    with tempfile.TemporaryDirectory() as td:
        lf = os.path.join(td, "lyrics.json")
        with open(lf, "w", encoding="utf-8") as f:
            json.dump(lrc, f)
        try:
            r = run([sys.executable, os.path.abspath(__file__), "--listen", path, lf], timeout=int(CFG.get("listen_limit", 900)),
                    capture_output=True, encoding="utf-8", errors="replace")
            words = [(float(t), str(w)) for t, w in json.loads((r.stdout or "").strip().splitlines()[-1])]
        except Exception as e:
            log(f"{os.path.basename(path)}: listening didn't work ({type(e).__name__}: {e})")
            return None
    res = timed_from_words(lrc, words, "listening")
    log(f"{os.path.basename(path)}: listening heard {len(words)} words, " + (f"{res['agree']} lines placed" if res else "not enough to place the lines"))
    return res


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


def word_mask(lines, n, rate):
    """1 while a line is being sung (a guess from its length), 0 in the breaths and breaks between lines."""
    mask = [0.0] * n
    for i, (t, x) in enumerate(lines):
        if not str(x).strip():
            continue
        end = lines[i + 1][0] - 0.3 if i + 1 < len(lines) else t + 4
        end = min(end, t + max(1.5, 0.33 * len(str(x).split())) + 0.8)
        for k in range(max(0, int(t * rate)), min(n, int(end * rate))):
            mask[k] = 1.0
    return mask


def _fit(mask, v, a, b, lags):
    """How well the words between samples a..b match the singing when moved by each lag: {lag: -1..1}."""
    seg = mask[a:b]
    mm = sum(seg) / max(1, len(seg))
    seg = [m - mm for m in seg]
    msq = sum(m * m for m in seg) or 1.0
    out = {}
    for lag in lags:
        lo, hi = max(a, -lag), min(b, len(v) - lag)
        if hi - lo < 0.6 * (b - a):
            continue
        w = v[lo + lag:hi + lag]
        wm = sum(w) / len(w)
        vv = sum((x - wm) ** 2 for x in w) or 1.0
        out[lag] = sum(seg[k - a] * (v[k + lag] - wm) for k in range(lo, hi)) / (vv * msq) ** 0.5
    return out


def vocal_parts(v, lines, rate=10, part=30.0, reach=10.0):
    """The same check, a 30-second part at a time, all the way through the song: for every part with words, how far
    they'd have to move to sit on the singing. One number for the whole song can't see words that start right and
    drift, or a video that adds a scene halfway. Returns [{"at", "off", "r", "clear"}]."""
    n, out = len(v), []
    mask = word_mask(lines, n, rate)
    P, R = int(part * rate), int(reach * rate)
    for a in range(0, n, P):
        b = min(n, a + P)
        seg = mask[a:b]
        on = sum(seg) / max(1, len(seg))
        if b - a < P // 2 or not (0.12 <= on <= 0.92):       # no words here, or wall-to-wall words: nothing to line up on
            continue
        sc = _fit(mask, v, a, b, range(-R, R + 1, 2))
        if not sc:
            continue
        best = max(sc, key=sc.get)
        sc.update(_fit(mask, v, a, b, [best - 1, best + 1]))
        best = max(sc, key=sc.get)
        r0 = sc.get(0, 0.0)
        away = [x for lag, x in sc.items() if abs(lag - best) > 1.5 * rate]
        clear = sc[best] >= 0.2 and sc[best] - (max(away) if away else 0.0) >= 0.04
        if abs(best) <= 4 and sc[best] - r0 < 0.05:           # no better than where they are: call it on time
            best = 0
        out.append({"at": round((a + b) / 2 / rate), "off": round(best / rate, 1), "r": round(sc[best], 2), "clear": bool(clear),
                    "gain": round(sc[best] - r0, 2)})
    return out


def line_ends(v, lines, rate=10):
    """How long each line is sung for, from the singing itself (so the blue fill finishes when the singer does):
    seconds after the line starts, or None where it can't be told."""
    if not v or not lines:
        return []
    srt = sorted(v)
    quiet, loud = srt[len(srt) // 10], srt[int(len(srt) * 0.75)]
    if loud - quiet < 0.2:
        return [None] * len(lines)
    thr = quiet + 0.4 * (loud - quiet)
    out = []
    for i, (t, x) in enumerate(lines):
        limit = (lines[i + 1][0] if i + 1 < len(lines) else t + 8) - t
        limit = min(limit, 10.0)
        a, b = int((t + 0.5) * rate), min(len(v), int((t + limit) * rate))
        end, run_q = None, 0
        for k in range(a, b):
            if v[k] < thr:
                run_q += 1
                if run_q >= int(0.4 * rate):                  # quiet for 0.4 s: the line is over
                    end = (k - run_q + 1) / rate - t
                    break
            else:
                run_q = 0
        if end is None:
            end = limit * 0.95                                # sung right up to the next line
        out.append(round(max(0.8, min(end, limit - 0.05)), 2) if str(x).strip() else None)
    return out


def move_parts(v, lines, pts, rate=10):
    """Move each part of the song by what its singing check said (pts = [(time, move)]). Where two neighbors differ
    by a jump (a scene added, a verse cut), the switch goes between whichever two lines makes the words fit the
    singing best there."""
    out = apply_shift([(t, x) for t, x in lines], pts, 0.0)
    for (ta, sa), (tb, sb) in zip(pts, pts[1:]):
        if abs(sb - sa) <= 1.5:
            continue
        idx = [i for i, (t, _) in enumerate(lines) if ta - 15 <= t <= tb + 15]
        if len(idx) < 2:
            continue
        a = max(0, int((min(ta + sa, ta + sb) - 15) * rate))
        b = min(len(v), int((max(tb + sa, tb + sb) + 15) * rate))
        best = None
        for j in idx + [idx[-1] + 1]:                         # lines before j keep the first move, the rest take the second
            trial = [list(x) for x in out]
            for i in idx:
                trial[i][0] = round(lines[i][0] + (sa if i < j else sb), 2)
            trial.sort(key=lambda x: x[0])
            f = _fit(word_mask(trial, len(v), rate), v, a, b, [0]).get(0, -1)
            if best is None or f > best[0]:
                best = (f, trial)
        out = best[1]
    return out


VOICE = {}                                    # path -> the singing track (kept for the song being worked on)


def voice_of(path, rate=10):
    if path not in VOICE:
        VOICE.clear()
        VOICE[path] = vocal_track(path, rate)
    return VOICE[path]


def vocal_check(path, res, rate=10, move=True):
    """Do the words sit where the singing is, in THIS video? First the whole song: the words slide up to 20 s each way
    against the singing; clearly somewhere else = they're moved there. Then part by part (every 30 seconds): a part
    that's off while its neighbors agree gets moved on its own. The result is only "ok" when the parts say so:
    no clear answer = "unclear" (never graded as on time), parts still off = "off"."""
    lines = res.get("lines") or []
    if len(lines) < 6:
        return res
    try:
        v = voice_of(path, rate)
    except Exception as ex:
        log(f"{os.path.basename(path)}: singing check failed: {ex}")
        return res
    n = len(v)
    base = os.path.basename(path)
    mask = word_mask(lines, n, rate)
    R = 20 * rate
    sc = _fit(mask, v, 0, n, range(-R, R + 1, 2))
    best = max(sc, key=sc.get)
    sc.update(_fit(mask, v, 0, n, [best - 1, best + 1]))
    best = max(sc, key=sc.get)
    r_best, r0 = sc[best], sc.get(0, 0.0)
    away = [x for lag, x in sc.items() if abs(lag - best) > 2 * rate]   # the best spot more than 2 s from it
    margin = r_best - (max(away) if away else 0.0)
    shift = best / rate
    chk = {"shift": round(shift, 1), "r": round(r_best, 2), "r0": round(r0, 2), "margin": round(margin, 2)}
    whole = "unclear"
    if r_best < 0.12 or margin < 0.03:                        # the singing doesn't clearly point anywhere
        whole = "unclear"
    elif abs(shift) <= 0.6:
        whole = "ok"
    elif r_best - r0 > 0.06 and r_best >= 0.25 and move:      # clearly better somewhere else, on a solid match: move the words there
        lines = [[round(t + shift, 2), x] for t, x in lines]
        whole = "moved"
        log(f"{base}: words were {shift:+.1f} s off from the singing in this video, moved (match {r0:.2f} -> {r_best:.2f})")
    # part by part
    fixed = False
    parts = vocal_parts(v, lines, rate)
    clear = [p for p in parts if p["clear"]]
    off = [p for p in clear if abs(p["off"]) > 0.4]
    # On real songs this check hears the singer far less clearly than on test sound (matches around 0.3-0.4), so a
    # part is only moved when the evidence is strong: a solid match there, and clearly better than where the words are.
    strong = lambda p: p["r"] >= 0.3 and p.get("gain", 0) >= 0.1
    if move and off and len(clear) >= 3:
        pts = []
        for k, p in enumerate(clear):
            near = [q for q in (clear[k - 1] if k else None, clear[k + 1] if k + 1 < len(clear) else None) if q]
            agree = abs(p["off"]) <= 0.4 or (strong(p) and any(abs(q["off"] - p["off"]) <= 0.5 for q in near))
            pts.append((float(p["at"]), p["off"] if agree else 0.0))   # a lone part that disagrees isn't believed
        if any(abs(x) > 0.4 for _, x in pts):
            trial = move_parts(v, lines, pts, rate)
            again = vocal_parts(v, trial, rate)
            c2 = [p for p in again if p["clear"]]
            if len([p for p in c2 if abs(p["off"]) > 0.4]) < len(off) and len(c2) >= len(clear) - 1:
                lines, parts, clear, fixed = trial, again, c2, True
                off = [p for p in clear if abs(p["off"]) > 0.4]
                log(f"{base}: some parts of the song were off from the singing; moved those parts ({len(off)} still off)")
    ok = len(clear) - len(off)
    chk["parts"] = {"ok": ok, "off": len(off), "unclear": len(parts) - len(clear), "all": len(parts),
                    "worst": max((abs(p["off"]) for p in clear), default=None)}
    if len(clear) >= max(2, 0.4 * len(parts)) and not off and whole != "unclear":
        chk["result"] = "fixed" if fixed else whole           # "ok" or "moved": checked all the way through
    elif off and len([p for p in off if strong(p)]) >= max(2, 0.5 * len(clear)):
        chk["result"] = "off"                                 # most of the song clearly sits somewhere else
    elif off:
        chk["result"] = "unclear"                             # this check alone isn't sure enough to call a song off: on the
        # night of Dec 11 it said "off" for 90 of 123 real sing-alongs, including ones whose label captions and voice
        # timing agreed with each other to a fifth of a second
    elif whole in ("ok", "moved") and not off:
        chk["result"] = whole                                 # the whole-song check is sure, too few parts to add to it
        chk["thin"] = True
    else:
        chk["result"] = "off" if off else "unclear"
    if not move:                                              # a person timed these (the label's captions): they stand as they are.
        chk["by"] = "label captions"                          # The check is only a second opinion: agreeing makes it an A.
        agree = len(clear) >= 3 and ok >= 0.7 * len(clear)
        chk["result"] = "ok"
        if not agree:
            chk["thin"] = True
    res["lines"] = lines
    res["vcheck"] = chk
    if chk["result"] in ("ok", "moved", "fixed"):
        try:
            res["ends"] = line_ends(v, lines, rate)
        except Exception as ex:
            log(f"{base}: line ends failed: {ex}")
    return res


def v_score(res):
    """Which try at a sing-along's words is best: checked against the singing first, then how much of it."""
    c = res.get("vcheck") or {}
    p = c.get("parts") or {}
    return ({"ok": 4, "fixed": 3, "moved": 3, "unclear": 1, "off": 0}.get(c.get("result"), 1) - (0.5 if c.get("thin") else 0),
            p.get("ok", 0) - p.get("off", 0), c.get("r", 0.0), 1 if res.get("source") == "timed" else 0)


def video_words(path, deep=False):
    """A sing-along's words. Every way of placing them is checked against this video's own singing, part by part:
    1. this video's captions  2. its karaoke version's timing  3. (overnight) our own listening
    4. the lyrics site's timing as it is. A guest waiting: the first one that checks out is used. Overnight: all of
    them are tried and the best-checked one is kept."""
    base = os.path.basename(path)
    title = title_of(base)
    box = {}

    def get_caps():
        try:
            box["cap"] = captions(path)
        except Exception as e:
            log(f"captions failed: {e}")
    th = threading.Thread(target=get_caps, daemon=True)       # captions and the lyrics lookup at the same time
    th.start()
    recs, track, artist = candidates(title)
    th.join(100)
    vd = duration(path)
    len_diff = None
    if recs and vd:                                           # several versions of the words: the one as long as this video
        diffs = [abs(float(r.get("duration") or 0) - vd) if r.get("duration") else 999 for r in recs]
        k = diffs.index(min(diffs))
        if diffs[k] <= 3 and k:
            log(f"{base}: using the lyrics record that matches this video's length ({recs[k].get('duration')} s)")
            recs = [recs[k]] + recs[:k] + recs[k + 1:]
        if recs[0].get("duration"):
            len_diff = round(vd - float(recs[0]["duration"]), 1)   # far from 0: not the record (a video edit, live, a cover)
    name = dict(title=(recs[0].get("trackName") if recs else None) or track, artist=(recs[0].get("artistName") if recs else None) or artist)

    def plain():
        if not recs:
            return None
        return {"v": VERSION, "status": "ready", "source": "video", "shift": 0, "agree": 0,
                "lines": [[t, x] for t, x in parse_lrc(recs[0].get("syncedLyrics"))]}
    ways = [("captions", lambda: from_captions(path, recs, box.get("cap") or False)),
            ("karaoke version", lambda: video_from_karaoke(path, careful=deep)),
            ("lyrics site", plain)]
    if deep:
        ways.insert(2, ("listening", lambda: from_listening(path, recs)))
    tried = []
    for what, fn in ways:
        if deep and not idle():
            raise Busy()
        if what == "listening" and any((r.get("vcheck") or {}).get("result") == "ok" and not r["vcheck"].get("thin") for r in tried):
            continue                                          # already proven on time: no need to listen
        try:
            r = fn()
        except Busy:
            raise
        except Exception as e:
            log(f"{base}: {what} failed: {e}")
            r = None
        if not r or not r.get("lines"):
            continue
        r = vocal_check(path, r, move=r.get("via") != "captions")   # the label's own captions are never moved
        r.update({k: v for k, v in name.items() if not r.get(k)})
        tried.append(r)
        res_ = (r.get("vcheck") or {}).get("result")
        log(f"{base}: words from {what}: singing check says {res_ or 'not checked'} {(r.get('vcheck') or {}).get('parts') or ''}")
        if not deep and res_ in ("ok", "moved", "fixed"):
            break
    VOICE.clear()
    if not tried:
        return {"v": VERSION, "status": "none", "source": "video", "lines": []}
    best = max(tried, key=v_score)
    best["tried"] = len(tried)
    if len_diff is not None:
        best["len_diff"] = len_diff
    best["depth"] = "careful" if deep else "quick"
    return best


def words_for_file(path, deep=False):
    if is_video(path):                                        # a music video: no words on screen to read
        return video_words(path, deep)
    return _words_for_file(path, deep)


def _words_for_file(path, deep=False):
    base = os.path.basename(path)
    title = title_of(base)
    recs, track, artist = candidates(title)
    lrcs = [(r, parse_lrc(r.get("syncedLyrics"))) for r in recs]
    lrcs = [(r, l) for r, l in lrcs if l and l[0][0] <= float(CFG["align_secs"]) - 20]
    # read the video a piece at a time and stop as soon as enough lines agree (most songs: 30 to 45 s in)
    # quick (a guest is waiting): read until enough lines agree. Careful (overnight, nothing playing): read the whole song
    # at twice the frames, check every line, and stop for any guest's song.
    end = float(CFG.get("deep_secs", 420)) if deep else float(CFG["align_secs"])
    vlen = duration(path)
    if vlen:
        end = min(end, vlen)                                  # never past the end of the video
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
        if not deep:                                          # quick: look at a few more places, spread over the song
            more = spot_checks(path, lrc, d, at, lyric_band(pieces), int(CFG.get("spot_checks", 3)))
            if more:
                pieces += more
                shown = merge(pieces)
        pairs = sweep_pairs(lrc, shown, d)
        pts = shift_map(pairs, d)                             # the shift isn't the same all the way through: follow it
        if not pts and len(pairs) >= 8:                       # one shift fits: settle it on every line measured, not just the first few
            d2 = _median([x for _, x in pairs])
            if abs(d2 - d) <= 0.5:
                d = round(d2, 2)
        lines = apply_shift(lrc, pts, d)
        moved = {t: v for (t, _), (v, _) in zip(lrc, lines)}
        errs = sorted(abs(t + sft - moved[t]) for t, sft in pairs)   # each line vs the moment its wipe starts on the video
        cov, got_parts, all_parts = coverage(lrc, pairs)
        check = {"text": round(sc, 2), "line_err": round(errs[len(errs) // 2], 2) if errs else None, "lines_checked": len(errs),
                 "cover": cov, "parts": [got_parts, all_parts]}
        if pts:
            check["drift"] = round(max(q[1] for q in pts) - min(q[1] for q in pts), 2)
            log(f"{base}: the shift changes along the song by {check['drift']:.2f} s ({len(pts)} places), words follow it")
        log(f"{base}: timed words from LRCLIB, video is {d:+.2f} s from them ({n} lines agree, {got_parts} of {all_parts} parts checked)")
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


def fills_by_words(lines, klines, kfills):
    """A sing-along timed from its own captions: borrow each line's wipe from the karaoke version's line with the
    same words (in order), so the blue fill still moves word by word."""
    out, at = {}, 0
    for i, (_, x) in enumerate(lines):
        nx = norm(x)
        if len(nx.split()) < 2:
            continue
        for j in range(at, min(len(klines), at + 6)):
            if kfills.get(str(j)) and similar(nx, norm(klines[j][1])) >= 0.85:
                out[str(i)] = kfills[str(j)]
                at = j + 1
                break
    return out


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
        if c.get("depth") == "careful":                       # looked at carefully and the fill still isn't there: another upload
            try:
                push_until_ok(base, c)
            except Exception as e:
                log("better:", e)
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
        twin = karaoke_twin(path)
        k = cached(os.path.basename(twin)) if twin else None
        if twin and c.get("via") == "karaoke version" and (not k or k.get("fills_v") != FILL_V):
            continue                                          # its karaoke version isn't done yet
        if k and k.get("fills_v") == FILL_V and len(k.get("lines") or []) == len(c["lines"]) and c.get("via") == "karaoke version":
            c["fills"] = dict(k.get("fills") or {})
        elif k and k.get("fills_v") == FILL_V and (c.get("vcheck") or {}).get("result") in ("ok", "moved", "fixed"):
            c["fills"] = fills_by_words(c["lines"], k.get("lines") or [], k.get("fills") or {})   # same song, same lines
        else:
            c["fills"] = {}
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
            if chk.get("cover") is not None and chk["cover"] < 0.6 and g["on_time"] == "A":
                g["on_time"] = "B"                            # on time where we looked, but most of the song wasn't looked at
    elif src == "timed":                                      # matched by sound / older result without the check
        g["words"], g["on_time"] = "B", ("A" if c.get("agree", 0) >= 5 else "B")
    elif src == "screen":                                     # read off the video: reading mistakes likely, nothing to check against
        g["words"], g["on_time"] = ("C", "B") if len(lines) >= 12 else ("D", "C")   # a handful of lines isn't a song
    elif via:                                                 # YouTube captions
        g["words"], g["on_time"] = "B", "B"
    else:                                                     # the lyrics site's timing as it is: not checked
        g["words"], g["on_time"] = "B", "C"
    if c.get("words_from") == "heard" and g.get("words") in ("A", "B"):
        g["words"] = "C"                                      # nobody wrote these down: a machine heard them, some will be wrong
        g["on_time"] = "B" if g.get("on_time") == "A" else g.get("on_time")
    if lines and c.get("status") == "ready" and is_video_name(base):   # a music video: only its own singing proves the timing
        vc = c.get("vcheck") or {}
        pr = vc.get("parts") or {}
        if vc.get("by") == "voice timing" and vc.get("how") == "loose":   # borrowed words placed by the voice alone (3j):
            k = vc.get("kept", 0)                             # nothing else vouches for them, so the bar is higher
            g["on_time"] = "A" if k >= BORROW_OK["sure_a"] else "B" if k >= BORROW_OK["sure"] else "C"
        elif vc.get("by") == "voice timing":                  # each line set by the singer's own voice
            g["on_time"] = "A" if vc.get("kept", 0) >= 0.85 else "B"
        elif vc.get("result") == "ok":                        # A: every part of the song that could be checked is on time
            g["on_time"] = "A" if vc.get("agree_voice", 0) >= 0.85 or (pr.get("ok", 0) >= 3 and pr.get("ok", 0) >= 0.5 * max(1, pr.get("all", 0)) and not vc.get("thin")) else "B"
        elif vc.get("result") in ("moved", "fixed"):
            g["on_time"] = "B"                                # was off (all of it, or parts), moved to the singing
        elif vc.get("result") == "off":
            g["on_time"] = "D"                                # parts of the song are off and couldn't be fixed
        else:
            g["on_time"] = "C"                                # not checked against this video: never shown as on time
        g["vcheck"] = vc.get("result") or "not checked"
        if pr:
            g["parts"] = [pr.get("ok", 0), pr.get("all", 0)]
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
    if c.get("words_from"):
        g["from"] = c["words_from"]                           # "heard", or borrowed: "copy" / "lyrics site" / "captions" (3j)
    if (c.get("borrowed") or {}).get("from"):
        g["placed"] = "loose"                                 # placed by the voice alone, lines it doesn't sing left out
    if c.get("len_diff") is not None:
        g["len_diff"] = c["len_diff"]
    g["text"], g["line_err"] = chk.get("text"), chk.get("line_err")
    if not g.get("parts") and chk.get("parts"):
        g["parts"] = chk["parts"]                             # [parts of the song checked, parts with words]
    if chk.get("drift"):
        g["drift"] = chk["drift"]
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
        good += plays_fine(g, is_video(p))
        o = g.get("overall") or "?"
        counts[o] = counts.get(o, 0) + 1
        rows.append({"file": b, "title": title_of(b)[:70], "video": is_video(p), "ok": bool(plays_fine(g, is_video(p))),
                     **{k: g.get(k) for k in ("overall", "words", "on_time", "fill", "speed", "parts", "checked", "vcheck", "from", "placed")}})
    rows.sort(key=lambda r: ("ABCDF?".index(r["overall"] or "?"), "ABCD?".index(r["fill"] or "?")), reverse=True)
    kinds = {k: {"songs": sum(1 for r in rows if r["video"] == v), "ok": sum(1 for r in rows if r["video"] == v and r["ok"])}
             for k, v in (("karaoke", False), ("sing", True))}
    with LOCK:
        waiting = sum(1 for st in STATE["files"].values() if st in ("queued", "working"))
    GRADES["rows"] = [(r["file"], r["ok"]) for r in rows]
    GRADES.update(at=time.time(), summary={"songs": len(rows), "overall": counts, "worst": rows[:12], "careful": careful, "acceptable": good,
                                           "kinds": kinds, "waiting": waiting, "review": dict(REVIEW), "to_review": sum(1 for r in rows if r["checked"] != "careful"),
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
    if video:                                                 # a sing-along: on time against its own singing is what counts
        if g.get("len_diff") is not None and abs(g["len_diff"]) > 12 and g.get("vcheck") not in ("ok", "fixed"):
            return False                                      # not the record's length and not proven all the way through
        return True                                           # (its fill is copied or worked out from the singing)
    return g.get("fill_share") is not None and g["fill_share"] >= ACCEPT["fill"]


def plays_fine(g, video=False):
    """Good enough to SING from. A sing-along shows our words, so it has to be acceptable(). A karaoke version shows its
    own words on the TV (ours aren't drawn over it), so it plays fine as long as it has words on it at all, however far
    the lyric site's line times are from its wipe. (Andrew, Dec 12: "karaoke can mostly be what is out there", the work
    goes into the sing-alongs.) The letters on the report card still say how well OUR copy of its words lines up."""
    return acceptable(g, True) if video else g.get("words") != "F"


def g_rank(g):
    r = lambda v: "ABCDF".index(v) if v and v in "ABCDF" else 5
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
    if not path:
        return
    vid = is_video(path)
    lib = _lib()
    me = cached(base)
    if not me:
        return
    gme = grade(me, base, lib)
    with LOCK:
        others = [b for b, st in STATE["files"].items() if b != base and st == "ready"
                  and STATE["paths"].get(b) and is_video(STATE["paths"][b]) == vid and os.path.exists(STATE["paths"][b])]
    for b in others:
        if not same_song(base, b):
            continue
        c = cached(b)
        if not c:
            continue
        g = grade(c, b, lib)
        rk = lambda x: "ABCDF".index(x.get("overall")) if x.get("overall") in list("ABCDF") else 5
        worse = b if rk(gme) < rk(g) else base if rk(g) < rk(gme) else None   # a whole grade apart, not just the fill
        keep_g = g if worse == base else gme
        if worse and not (keep_g.get("words") in ("A", "B") and keep_g.get("on_time") in ("A", "B")):
            worse = None                                      # the one we'd keep isn't good itself: keep both for now
        if worse and vid and acceptable(grade(cached(worse), worse, lib), True):
            worse = None                                      # two good videos of a song: keep both (a guest may have picked it)
        if worse:
            try:
                if (pk_get("/api/retire?file=" + urllib.parse.quote(worse)) or {}).get("ok"):
                    log(f"kept the better version: retired {worse}")
                    with LOCK:
                        STATE["files"].pop(worse, None)
                    GRADES["at"] = 0
                    review_note("swapped")
            except Exception as e:
                log("retire:", e)
        if worse == base:
            return


def push_until_ok(base, c):
    """After a careful look, a song that still isn't acceptable: ask the player for another upload of it (up to 3),
    which gets graded and the better one kept. For a sing-along that's the next-best video (often the album-audio
    upload, whose timing matches the lyrics exactly). Saves how many tries so far."""
    path = STATE["paths"].get(base)
    if not path:
        return
    vid = is_video(path)
    g = grade(c, base, _lib())
    if not vid and c.get("fills_v") != FILL_V and g.get("on_time") in ("A", "B") and g.get("words") in ("A", "B"):
        return                                                # its fill hasn't been measured yet: judged again after that
    if plays_fine(g, vid) or c.get("better_tries", 0) >= int(CFG.get("better_tries", 3)) or c.get("best_we_can"):
        return                                                # (a karaoke version: only one with no words on it gets another upload)
    try:
        r = pk_get(f"/api/better?kind={'video' if vid else 'karaoke'}&file=" + urllib.parse.quote(base), timeout=150) or {}   # it searches YouTube: slow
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
        if c.get("via") == "voice":
            weak = False                                      # timed from this video's own singing: nothing better to retry
        if c.get("status") == "none" and c.get("names_v", 0) < NAMES_V and names_differ(base):
            return None                                       # no words found under its YouTube title: look again under the cleaned names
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


def pk_get(p, timeout=4):
    with urllib.request.urlopen(CFG["pikaraoke"].rstrip("/") + p, timeout=timeout) as r:
        return json.loads(r.read() or b"null")


WANTED = set()


def want_voice(path):
    """A sing-along somebody actually picked (playing or in line) that hasn't had its voice timing yet goes to the
    front of that queue: it's done as soon as nothing's playing, so it's right the next time it's sung."""
    base = os.path.basename(path)
    if base in WANTED or base in VA_FIRST or not is_video(path) or not voice_on():
        return
    c = raw_cached(base)
    if not c or c.get("status") not in ("ready", "none"):
        return                                                # its words aren't done yet: look again next time round
    WANTED.add(base)
    fa = c.get("fa") or {}                                    # (not the slow way for every song: once the fast way has had its go, that was it)
    if len(c.get("lines") or []) >= 6 and (c.get("va") or {}).get("v") != VA_V and not fa.get("use") and (slow_mode() == "all" or fa.get("v") != FA_V):
        VA_FIRST.append(base)
        VA_SKIP.discard(base)
        log(f"{base}: picked by a singer and not voice-timed yet, so it's next in line for voice timing")


def watcher():
    while True:
        try:
            n = pk_get("/now_playing") or {}
            STATE["playing"] = bool(isinstance(n, dict) and n.get("now_playing") and not n.get("is_paused"))
            hold = n.get("holding_file") if isinstance(n, dict) else None   # the player is holding this one for its words
            STATE["holding"] = os.path.basename(hold) if hold else ""
            if hold and os.path.exists(hold):
                remember(hold, first=True)
                want_voice(hold)
            if isinstance(n, dict) and n.get("file") and os.path.exists(n["file"]):
                remember(n["file"], first=True)               # our player says which file is on
                want_voice(n["file"])
            q = pk_get("/get_queue") or []
            line, order = set(), []
            for it in (q if isinstance(q, list) else []):
                f = it.get("file") if isinstance(it, dict) else None
                if f and os.path.exists(f):
                    remember(f, first=True)
                    want_voice(f)
                    line.add(os.path.basename(f))
                    order.append(os.path.basename(f))
            STATE["line_order"] = order                       # the line in play order (the set below has no order)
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
        if saved.get("v") == 3 and saved.get("pc") == PC_ID:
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
        same = w["off"] is not None and t["off"] is not None and abs(w["off"] - t["off"]) <= 0.2 and w["lines"] >= max(4, t["lines"] - 1)
        if same and w["secs"] <= 1.1 * t["secs"]:             # lands on the same timing as Tesseract and isn't slower
            wins += 1
        row["faster"] = round(t["secs"] / max(0.1, w["secs"]), 1)
        rows.append(row)
        log(f"OCR test {row['song']}: tesseract {t}, windows {w}")
    quicker = sum(r_["tesseract"]["secs"] for r_ in rows) > 1.25 * sum(r_["windows"]["secs"] for r_ in rows)
    eng = "windows" if wins >= max(2, len(rows) - 1) and quicker else "tesseract"
    OCR_PICK.update(v=3, pc=PC_ID, engine=eng, why=f"Windows OCR passed {wins} of {len(rows)} songs", tests=rows)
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
REVIEW = {"night": "", "looked": 0, "better": 0, "same": 0, "swapped": 0, "still_off": [], "last": ""}


def review_file():
    return os.path.join(CFG["cache"], "review.json")


def review_note(what, base=None, ok=True):
    """Keeps the overnight review's tally (one per night; a night runs noon to noon) and saves it for the phone app."""
    night = time.strftime("%Y-%m-%d", time.localtime(time.time() - 12 * 3600))
    if not REVIEW.get("loaded"):
        try:
            with open(review_file(), encoding="utf-8") as f:
                REVIEW.update(json.load(f))
        except Exception:
            pass
        REVIEW["loaded"] = True
    if what == "load":
        return
    if REVIEW.get("night") != night:
        REVIEW.update(night=night, looked=0, better=0, same=0, swapped=0, still_off=[])
    if what in ("better", "same"):
        REVIEW["looked"] += 1
    if what in REVIEW and isinstance(REVIEW[what], int):
        REVIEW[what] += 1
    if base:
        t = title_of(base)[:60]
        REVIEW["still_off"] = [x for x in REVIEW["still_off"] if x != t] + ([] if ok else [t])
        REVIEW["still_off"] = REVIEW["still_off"][-25:]
    REVIEW["last"] = time.strftime("%m-%d %H:%M")
    try:
        with open(review_file(), "w", encoding="utf-8") as f:
            json.dump(REVIEW, f)
    except Exception:
        pass


def careful_one():
    """The overnight review. While nothing's playing and nobody's in line, every song gets looked at start to finish:
    karaoke versions are read all the way through at twice the frames (every line checked against its own color wipe,
    drift followed); sing-alongs get every way of placing the words tried and checked against the singing, part by
    part. Songs that aren't good enough go first. The old words stay in use unless the new ones are as good or better.
    A song that still isn't good enough gets another upload fetched (up to 3), graded, and the better one kept."""
    if not idle():
        return False
    with LOCK:
        bases = [b for b, st in STATE["files"].items() if st == "ready"]
        paths = dict(STATE["paths"])
    lib, todo = _lib(), []
    for base in bases:
        path = paths.get(base)
        if base in CAREFUL_SKIP or not path or not os.path.exists(path):
            continue
        c = cached(base)
        vid = is_video(path)
        if not c or (c.get("depth") == "careful" and c.get("rv") == REVIEW_V) or (not vid and c.get("source") not in ("timed", "screen")):
            CAREFUL_SKIP.add(base)
            continue
        if vid and voice_due(c):
            continue                                          # voice timing does a sing-along's careful look; the review only takes the ones it couldn't do
        todo.append((acceptable(grade(c, base, lib), vid), base, path, c, vid))
    todo.sort(key=lambda x: x[0])                             # the ones that aren't good enough first
    for _, base, path, c, vid in todo:
        if vid:                                               # sing alongs: after their karaoke version is careful
            tw = karaoke_twin(path)
            tc = cached(os.path.basename(tw)) if tw else None
            if tc and not (tc.get("depth") == "careful" and tc.get("rv") == REVIEW_V) and os.path.basename(tw) not in CAREFUL_SKIP:
                continue
        CAREFUL_SKIP.add(base)
        t0 = time.time()
        try:
            new = words_for_file(path, deep=True)
        except Busy:
            CAREFUL_SKIP.discard(base)                        # try again later
            return False
        except Exception as e:
            log("careful:", base, e)
            return True
        new["depth"] = "careful"
        go = grade(c, base, lib)
        if vid:                                               # judged by the singing check alone
            better = new.get("status") == "ready" and new.get("lines") and (v_score(new) >= v_score(c) or not acceptable(go, True))
        else:
            better = new.get("status") == "ready" and new.get("lines") and (new.get("source") == "timed" or c.get("source") != "timed")
        if better:
            for k in ("file", "took", "retry", "pc", "better_tries", "best_we_can"):   # speed is about the first, quick time
                if k in c:
                    new[k] = c[k]
            if new.get("lines") == c.get("lines") and c.get("fills_v") == FILL_V:
                new["fills"], new["fills_v"] = c.get("fills"), FILL_V
        else:
            new = dict(c, depth="careful")                    # nothing better: keep what we had
        new["careful_took"] = round(time.time() - t0, 1)
        new["rv"] = REVIEW_V
        with open(cache_path(base), "w", encoding="utf-8") as f:
            json.dump(new, f)
        FILL_SEEN.discard(base)
        GRADES["at"] = 0
        g = grade(new, base, lib)
        good = plays_fine(g, vid)
        changed = better and new.get("lines") != c.get("lines")
        review_note("better" if changed else "same", base, ok=bool(good))
        log(f"{base}: overnight review {'changed the words' if changed else 'kept the words'}: "
            f"{go.get('on_time')} -> {g.get('on_time')} on time, {g.get('parts') or ''} parts checked ({new['careful_took']:.0f} s)")
        push_until_ok(base, new)
        return True
    return False


# ---------- 3f. voice timing (voicealign.py): each word timed from the video's own sound ----------
# SHADOW MODE: overnight it works the timing out, saves it beside the song and scores it (against human-made captions
# where a video has them, and against the words in use). Nothing here changes what plays. Turned on for real only
# once the scores on real songs say it's better: set "voice_use" in wordfinder.json (not wired yet, on purpose).
VA_V = 1
VA_SKIP = set()
VA = {"off": "", "running": "", "done": 0, "failed": 0}
VA_FIRST = []                                 # songs asked for by hand (/voice?file=...): these go before everything else
VA_HAND = set()                               # ...the ones asked for by hand (the rest of VA_FIRST are singers' picks)
VA_SEEN = {}                                  # backup mode: song -> its saved words' time stamp when it was last looked at


def slow_seen(base, mark=False):
    """Backup mode's skip list: a song is looked at again only when its saved words have changed (the fast way has
    had its go, the review redid it), so an idle PC isn't reading every song's words every two seconds."""
    try:
        m = os.path.getmtime(cache_path(base))
    except OSError:
        m = 0
    if mark:
        VA_SEEN[base] = m
        return True
    return VA_SEEN.get(base) == m


def voice_merge(vlines, rough, far=3.0, tol=1.5):
    """Voice timing is right to a fifth of a second on most lines but fails in clumps (a talking intro, a closing
    line repeated six times: 15 to 35 s out). The rough timing already in use (captions, lyrics site, karaoke
    version) may sit at the wrong place overall, but its SHAPE -- how far apart the lines are -- is right. So: find
    how far voice timing sits from the rough timing on most lines, and any line that breaks from its neighbors by
    more than `tol` seconds is put back where the neighbors say it belongs.
    vlines = [{"t", "end", "conf", "words"} or t None], rough = [seconds]. Returns (times, kept share 0..1, how many
    put back) or (None, 0, 0) when the two don't agree enough to trust either."""
    n = min(len(vlines), len(rough))
    d = [(vlines[i]["t"] - rough[i]) if vlines[i].get("t") is not None and rough[i] is not None else None for i in range(n)]
    have = [x for x in d if x is not None]
    if len(have) < 6:
        return None, 0.0, 0
    D = _median(have)
    inl = [i for i in range(n) if d[i] is not None and abs(d[i] - D) <= far]
    if len(inl) < 0.6 * len(have):
        return None, 0.0, 0
    out, fixed = [], 0
    for i in range(n):
        near = sorted(inl, key=lambda k: abs(k - i))[:9]       # the nearest lines that agree with the song as a whole
        loc = _median([d[k] for k in near if k != i] or [D])
        alone = (d[i] is not None and vlines[i].get("conf", 0) >= 0.5 and abs(d[i] - loc) <= 6
                 and all(0 <= k < n and d[k] is not None and abs(d[k] - loc) <= tol for k in (i - 1, i + 1))
                 and vlines[i - 1]["t"] < vlines[i]["t"] < vlines[i + 1]["t"])
        if alone:                                             # clearly heard, in order between two good lines: the
            out.append(round(vlines[i]["t"], 2))              # rough timing is what's off here, not the voice
        elif d[i] is None or abs(d[i] - loc) > tol:
            out.append(None if rough[i] is None else round(rough[i] + loc, 2))
            fixed += 1 if d[i] is not None else 0
        else:
            out.append(round(vlines[i]["t"], 2))
    last = -1e9
    for i, t in enumerate(out):                               # never out of order
        if t is not None:
            out[i] = last = max(t, last)
    return out, round(1 - fixed / max(1, len(have)), 2), fixed


def voice_fills(vlines, times, near=0.05):
    """Word-by-word fill for the TV from the voice timing: {line no.: [[seconds after the line starts, share filled]]}.
    Only for lines whose voice timing is within `near` seconds of where the line is shown."""
    out = {}
    for i, (ln, t) in enumerate(zip(vlines, times)):
        w = ln.get("words") or []
        if t is None or ln.get("t") is None or abs(ln["t"] - t) > near or len(w) < 2:
            continue
        pts = [[0.0, 0.0]] + [[round(max(0.0, b - t), 2), round((k + 1) / len(w), 3)] for k, (a, b) in enumerate(w)]
        if all(pts[k][0] <= pts[k + 1][0] for k in range(len(pts) - 1)) and pts[-1][0] <= 15:
            out[str(i)] = pts
    return out


def voice_on():
    return bool(CFG.get("voice", True)) and bool(CFG.get("voice_use", True)) and not VA["off"]


def slow_mode():
    """What the slow way (voicealign.py, about 5 minutes a song) still does. Since PC version 89 (Dec 11 2026,
    Andrew's call: "we are only doing the fast way, testing is over") the fast way (3h below) IS the voice timing:
    it scored as well as the slow way on this PC's own songs and takes seconds.
      "backup" (the default): the slow way only gets a try at a sing-along whose words fail their grade AND that the
               fast way has already had its go at without fixing it, and only while nobody's singing. No song is
               held for it.
      "all":   as before version 89 (every sing-along, songs held for it). wordfinder.json "voice_slow": true
      "off":   never. wordfinder.json "voice_slow": false
    What the slow way worked out before stays in use either way."""
    v = CFG.get("voice_slow", "backup")
    return "all" if v is True or v == "all" else "off" if v is False or v == "off" else "backup"


def voice_due(c):
    """True while a sing-along's voice timing is still to come: the overnight review waits for it (voice timing does a
    sing-along's careful look; the review only takes the ones it couldn't do)."""
    if len(c.get("lines") or []) < 6 or not voice_on() or (c.get("va") or {}).get("v") == VA_V:
        return False
    if slow_mode() == "all":
        return os.path.exists(os.path.join(HERE, "voicealign.py"))
    return (c.get("fa") or {}).get("v") != FA_V and fast_on() and os.path.exists(os.path.join(HERE, "fastvoice.py"))


def slow_backup(c, base, lib):
    """Backup mode: is this sing-along one for the slow way? Its words fail their grade and the fast way has had its
    go without fixing it."""
    fa = c.get("fa") or {}
    return fa.get("v") == FA_V and not fa.get("use") and not acceptable(grade(c, base, lib), True)


VOICE_OK = {"kept": 0.7, "heard": 0.4}        # below these the voice timing is saved and scored but not used


def label_caps(base, c):
    """True when this sing-along's words are timed by captions a person made (the record label's)."""
    if c.get("via") != "captions":
        return False
    if (c.get("vcheck") or {}).get("by") == "label captions":
        return True
    yt = re.search(r"---([\w-]{6,})\.\w+$", base)
    return bool(yt and glob.glob(os.path.join(CFG["cache"], "captions", yt.group(1) + ".*.vtt")))


def voice_apply(c, r, label=False):
    """Put a worked-out voice timing to use on this sing-along's words (c = its saved words, r = voicealign's result).
    - Words timed by the record label's own captions keep their line times (a person set those); the voice timing
      adds the word-by-word fill.
    - Every other sing-along gets its lines moved to the voice timing, with the lines where it went wrong (clumps at
      the start and end) put back by their neighbors, and the word-by-word fill with it.
    Returns what was done ("lines", "fill" or "" when it wasn't good enough to use); changes c in place."""
    vl, lines = r.get("lines") or [], c.get("lines") or []
    if len(vl) != len(lines) or len(lines) < 6:
        return ""
    times, kept, fixed = voice_merge(vl, [t for t, _ in lines])
    va = c.setdefault("va", {})
    va.update(kept=kept, put_back=fixed)
    weak = (r.get("sure") or 0) < FAST_OK["sure"] if r.get("by") == "fast" else (r.get("heard") or 0) < VOICE_OK["heard"]
    if times is None or kept < VOICE_OK["kept"] or weak:
        va["use"] = ""
        return ""
    if label:
        f = voice_fills(vl, [t for t, _ in lines], near=0.5)
        if len(f) < 0.5 * len(lines):
            va["use"] = ""
            return ""
        c["fills"], c["fills_v"], va["use"] = f, FILL_V, "fill"
        if kept >= 0.85:                                      # a person's captions and the singer's voice agree: proven
            c["vcheck"] = dict(c.get("vcheck") or {}, result="ok", by="label captions", agree_voice=kept)
        return "fill"
    if "lines_before_voice" not in c:                         # what we had, in case it ever needs putting back
        c["lines_before_voice"], c["via_before_voice"] = lines, c.get("via")
    lead = float(CFG.get("voice_lead", 0.15))                 # a line should show a touch before it's sung, as captions do
    c["fills"] = {k: [[0.0, 0.0]] + [[round(a + lead, 2), b] for a, b in f[1:]] for k, f in voice_fills(vl, times).items()}
    c["fills_v"] = FILL_V
    c["lines"] = [[round(max(0.0, t - lead), 2) if t is not None else lines[i][0], lines[i][1]] for i, t in enumerate(times)]
    c["ends"] = [round(ln["end"], 2) if ln.get("end") is not None and ln.get("t") is not None and abs(ln["t"] - times[i]) < 0.05 else None
                 for i, ln in enumerate(vl)]
    c["via"], c["source"] = "voice", c.get("source") or "timed"
    c["vcheck"] = {"result": "ok", "by": "voice timing", "kept": kept, "put_back": fixed, "heard": r.get("heard")}
    c["depth"], c["rv"] = "careful", REVIEW_V                 # this was the careful look: the overnight review leaves it be
    va["use"] = "lines"
    return "lines"


def voice_saved(base):
    try:
        with open(os.path.join(voice_dir(), re.sub(r"[^\w.-]+", "_", base)[:150] + ".json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def voice_dir():
    d = os.path.join(CFG["cache"], "voice")
    os.makedirs(d, exist_ok=True)
    return d


def compare_lines(mine, truth, far=15.0):
    """How far `mine` [(t, text)] is from `truth` [(t, text)], matching lines by their words: {"n", "med", "within"}
    (within = share of lines within 0.4 s)."""
    T = [(t, norm(x)) for t, x in truth if len(norm(x).split()) >= 2]
    d = []
    for t, x in mine:
        nx = norm(x)
        if t is None or len(nx.split()) < 2:
            continue
        m = [abs(t - tt) for tt, tx in T if abs(t - tt) <= far and similar(nx, tx) >= 0.7]
        if m:
            d.append(min(m))
    if len(d) < 4:
        return None
    d.sort()
    return {"n": len(d), "med": round(d[len(d) // 2], 2), "within": round(sum(1 for x in d if x <= 0.4) / len(d), 2)}


FIX = {"at": 0, "yts": []}


def fixable():
    """YouTube ids of sing-alongs whose words fail their grade and haven't had voice timing yet: the player holds one of
    these when it's picked, like a brand-new song, until voice timing has fixed it. (Counted again every 15 s.)"""
    if time.time() - FIX["at"] < 15:
        return FIX["yts"]
    out = []
    every = slow_mode() == "all"                              # not every song goes to the slow way: a song is held only until the
    if (voice_on() and os.path.exists(os.path.join(HERE, "voicealign.py"))) if every else (   # fast way has had its go (seconds)
            fast_on() and time.time() >= FA["wait"] and os.path.exists(os.path.join(HERE, "fastvoice.py"))):
        with LOCK:
            items = [(b, p) for b, p in STATE["paths"].items() if STATE["files"].get(b) == "ready"]
        lib = _lib()
        for b, p in items:
            m = re.search(r"---([\w-]{6,})\.\w+$", b)
            if not m or not is_video(p):
                continue
            c = raw_cached(b)
            if not c or len(c.get("lines") or []) < 6 or (c.get("va") or {}).get("v") == VA_V:
                continue
            if not every and (c.get("fa") or {}).get("v") == FA_V:
                continue                                      # the fast way had its go: it plays as it is
            try:
                if not acceptable(grade(c, b, lib), True):
                    out.append(m.group(1))
            except Exception:
                pass
    FIX.update(at=time.time(), yts=out)
    return out


def queued_now():
    with LOCK:
        return any(st == "queued" for st in STATE["files"].values())


def voice_one():
    """One sing-along gets its voice timing worked out. While nothing's playing: any of them, at full speed, and it
    stops at once for a guest. While a song IS playing: only songs singers have picked (playing or waiting in line)
    that aren't right yet, on two processor threads so the video on the TV isn't disturbed; a song waiting in line
    can then be fixed before its turn. It always gives way to a new song that needs its first words."""
    busy = bool(STATE.get("playing"))                         # a song is actually on the TV (a song being held doesn't count)
    mode = slow_mode()
    hand = [b for b in VA_FIRST if b in VA_HAND]              # asked for by hand (/voice?file=...): always allowed
    if not hand and (mode == "off" or (mode == "backup" and (busy or not idle()))):
        return False                                          # the fast way does this job now; backup work waits for a quiet room
    if not busy and not idle() and not VA_FIRST:
        return False                                          # people are in line: only their songs, not the overnight work
    if VA["off"] or not CFG.get("voice", True) or (busy and (not CFG.get("voice_while_playing", True) or not VA_FIRST)):
        return False
    script = os.path.join(HERE, "voicealign.py")
    if not os.path.exists(script):
        VA["off"] = "voicealign.py isn't installed"
        return False
    with LOCK:
        bases = [b for b, st in STATE["files"].items() if st == "ready"]
        paths = dict(STATE["paths"])
    todo, lib = [], _lib()
    for base in bases:
        path = paths.get(base)
        if (base not in hand and slow_seen(base) if mode != "all" else base in VA_SKIP) or not path or not is_video(path) or not os.path.exists(path):
            continue
        c = cached(base)
        va0 = (c or {}).get("va") or {}
        if mode != "all" and base not in hand:                # backup only: failing songs the fast way couldn't fix
            lib = lib or _lib()
            if not c or len(c.get("lines") or []) < 6 or va0.get("v") == VA_V or mode == "off" or not slow_backup(c, base, lib):
                slow_seen(base, True)                         # (looked at again when its saved words change)
                continue
        if c and va0.get("v") == VA_V and "use" not in va0 and not va0.get("error") and voice_on():
            r0 = voice_saved(base)                            # worked out before it was switched on: put it to use now
            if not r0 or len(r0.get("lines") or []) != len(c.get("lines") or []):
                c.pop("va")                                   # the words were redone since: it gets worked out again
                va0, did = {}, ""
            else:
                did = voice_apply(c, r0, label_caps(base, c))
                c["va"]["use"] = did
            with open(cache_path(base), "w", encoding="utf-8") as f:
                json.dump(c, f)
            GRADES["at"] = VA_SUM["at"] = 0
            if did:
                log(f"{base}: voice timing put to use ({did}; {c['va'].get('kept')} of its lines kept, {c['va'].get('put_back')} put back by their neighbors)")
        if not c or len(c.get("lines") or []) < 6 or va0.get("v") == VA_V:
            VA_SKIP.add(base)
            continue
        todo.append((2 if label_caps(base, c) else 1 if acceptable(grade(c, base, lib), True) else 0, base, path, c))   # the ones that aren't good enough first;
    if not todo:                                                                                     # label captions last (already a person's timing)
        return False
    first = [x for x in todo if x[1] in (hand if mode != "all" else VA_FIRST)]
    if mode != "all" and (busy or not idle()) and not first:
        return False
    if mode != "all":
        pass                                                  # by hand first, then the backup songs (nobody's singing)
    elif busy or not idle():                                  # people are singing: only the next few songs in line that
        nxt = next_up({x[1] for x in first}, int(CFG.get("voice_window", 3)))   # need it; the rest wait for a quiet moment
        first = [x for x in first if x[1] in nxt]
        first.sort(key=lambda x: (x[1] != STATE.get("holding"), x[0], nxt.index(x[1])))   # held one, failing ones, play order
    else:
        first.sort(key=lambda x: (x[1] != STATE.get("holding"), x[1] not in (STATE.get("line") or ())))   # the one being held, then ones in line
    if (busy or not idle()) and not first:
        return False
    _, base, path, c = first[0] if first else sorted(todo, key=lambda x: x[0])[0]
    if base in VA_FIRST:
        VA_FIRST.remove(base)
    by_hand = base in VA_HAND
    VA_HAND.discard(base)
    VA_SKIP.add(base)
    slow_seen(base, True)                                     # backup mode: one try, unless its saved words change
    VA["running"] = base
    t0 = time.time()
    out = os.path.join(voice_dir(), re.sub(r"[^\w.-]+", "_", base)[:150] + ".json")
    lyr = out + ".lyrics"
    with open(lyr, "w", encoding="utf-8") as f:
        json.dump([[t, x] for t, x in c["lines"]], f)
    try:
        os.remove(out)
    except OSError:
        pass
    p = subprocess.Popen([sys.executable, script, path, lyr, out, os.path.join(os.path.dirname(os.path.abspath(CFG["cache"])), "models"),
                          "--ffmpeg=" + FFMPEG] + (["--threads=%d" % int(CFG.get("voice_busy_threads", 2))] if busy else []),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **({"creationflags": LOW} if os.name == "nt" else {}))
    if busy:
        log(f"{base}: voice timing started while a song is playing (it was picked and isn't right yet)")
    limit = int(CFG.get("voice_limit", 1800)) * (2 if busy else 1)
    while p.poll() is None:
        time.sleep(2)
        # started at full speed with nothing playing: stop the moment a guest's song starts (it comes back gently).
        # started gently during a song: keep going, but always give way to a new song that needs its first words
        held = STATE.get("holding")                           # the player is holding another song the fast way can fix in seconds
        if ((not busy and STATE.get("playing") and base not in WANTED) or queued_now() or time.time() - t0 > limit
                or (mode != "all" and not by_hand and not idle())   # backup work: only while nobody's singing or in line
                or (held and held != base and fast_on() and ((raw_cached(held) or {}).get("fa") or {}).get("v") != FA_V)):
            kill_tree(p)
            p.wait(20)
            VA["running"] = ""
            if time.time() - t0 <= limit:
                VA_SKIP.discard(base)
                VA_SEEN.pop(base, None)                       # it gave way: its turn comes again
                if mode == "all" and base in WANTED and base not in VA_FIRST:   # a singer's pick keeps its place at the front
                    VA_FIRST.insert(0, base)
                return False
            break
    VA["running"] = ""
    try:
        os.remove(lyr)
    except OSError:
        pass
    try:
        with open(out, encoding="utf-8") as f:
            r = json.load(f)
    except Exception:
        r = {"error": "took too long" if time.time() - t0 > limit else "no result"}
    va = {"v": VA_V, "at": time.strftime("%m-%d %H:%M"), "took": round(time.time() - t0)}
    if r.get("error") or not r.get("lines"):
        va["error"] = r.get("error") or "no lines"
        VA["failed"] += 1
        if "No module named" in va["error"] or "ModuleNotFoundError" in va["error"]:
            VA["off"] = "not installed on this PC yet: " + va["error"][:120]   # don't try every song
            VA_SKIP.discard(base)
            VA_SEEN.pop(base, None)
            log("voice timing isn't installed on this PC yet:", va["error"][:120])
            return False                                      # nothing saved: it gets its turn once it's installed
        log(f"{base}: voice timing failed: {va['error']}")
    else:
        mine = [(ln.get("t"), x) for ln, (_, x) in zip(r["lines"], c["lines"])]
        conf = sorted(ln["conf"] for ln in r["lines"] if ln.get("t") is not None)
        va.update(heard=r.get("heard"), how=r.get("how"), lines=len(conf), weak=sum(1 for x in conf if x < 0.3),
                  secs=r.get("secs"), vs_now=compare_lines(mine, c["lines"]))
        try:
            cap = captions(path)
        except Exception:
            cap = None
        if cap and cap[0] == "manual":                        # a person timed these: the truth to score against
            va["vs_caps"] = compare_lines(mine, cap[1])
            if c.get("via") != "captions":
                va["now_vs_caps"] = compare_lines(c["lines"], cap[1])
        VA["done"] += 1
        log(f"{base}: voice timing worked out in {va['took']} s (heard {va.get('heard')}, vs the words in use {va.get('vs_now')}, vs captions {va.get('vs_caps')})")
    c2 = cached(base) or c                                    # the song may have been redone meanwhile
    c2["va"] = va
    if not va.get("error") and voice_on() and c2.get("lines") == c.get("lines"):
        did = voice_apply(c2, r, label_caps(base, c2))
        c2["va"]["use"] = did
        FIX["at"] = 0
        if did:
            GRADES["at"] = 0
            FILL_SEEN.discard(base)
            log(f"{base}: voice timing put to use ({did}; {va.get('kept')} of its lines kept, {va.get('put_back')} put back by their neighbors)")
            review_note("better" if did == "lines" else "same", base, ok=True)
    with open(cache_path(base), "w", encoding="utf-8") as f:
        json.dump(c2, f)
    VA_SUM["at"] = 0
    return True


VA_SUM = {"at": 0, "sum": {}}
TURN = [False]

# ---------- 3g. a sing-along with no words anywhere (no lyrics site, no karaoke version, no captions) ----------
# The PC writes the words down itself: voicealign.py --hear isolates the voice, Whisper turns it into text, and the
# same voice timing then places every word. A machine heard these, so the words grade C at best.
HEAR_V = 2                                    # 2: long pieces cut into lines, "oh oh oh" x100 trimmed
HEAR_SKIP = set()
HEAR = {"done": 0, "failed": 0, "running": ""}


def raw_cached(base):
    try:
        with open(cache_path(base), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def heard_result(r, lead=0.15):
    """voicealign --hear's result -> the song's saved words, or None when too little was really heard. Lines whose
    letters weren't heard in the singing are dropped (speech models make up lines over instrumental breaks)."""
    hl, vl = r.get("heard_lines") or [], r.get("lines") or []
    if r.get("error") or len(hl) != len(vl):
        return None
    keep = [i for i, ln in enumerate(vl) if ln.get("t") is not None and ln.get("conf", 0) >= 0.2]
    if len(keep) < 8 or sum(len(hl[i][1].split()) for i in keep) < 40 or len(keep) < 0.5 * len(vl):
        return None
    vk = [vl[i] for i in keep]
    times = [ln["t"] for ln in vk]
    fills = {k: [[0.0, 0.0]] + [[round(a + lead, 2), b] for a, b in f[1:]] for k, f in voice_fills(vk, times).items()}
    kept = round(len(keep) / len(vl), 2)
    return {"v": VERSION, "status": "ready", "source": "timed", "via": "voice", "words_from": "heard", "agree": len(keep), "shift": 0,
            "lines": [[round(max(0.0, ln["t"] - lead), 2), hl[i][1][:1].upper() + hl[i][1][1:]] for i, ln in zip(keep, vk)],
            "ends": [round(ln["end"], 2) if ln.get("end") is not None else None for ln in vk],
            "fills": fills, "fills_v": FILL_V, "depth": "careful", "rv": REVIEW_V,
            "vcheck": {"result": "ok", "by": "voice timing", "kept": kept, "heard": r.get("heard")},
            "va": {"v": VA_V, "use": "lines", "kept": kept, "heard": r.get("heard"), "how": "heard", "secs": r.get("secs")}}


def hear_one():
    """One sing-along that has no words at all gets them written down from its own singing (only while nothing's
    playing; stops at once for a guest)."""
    if not voice_on() or not CFG.get("hear", True) or not idle():
        return False
    script = os.path.join(HERE, "voicealign.py")
    if not os.path.exists(script):
        return False
    with LOCK:
        bases = [b for b, st in STATE["files"].items() if st in ("ready", "none")]
        paths = dict(STATE["paths"])
    for base in bases:
        path = paths.get(base)
        if base in HEAR_SKIP or not path or not is_video(path) or not os.path.exists(path):
            continue
        c = raw_cached(base)
        redo = bool(c) and c.get("words_from") == "heard" and c.get("via") == "voice" and c.get("hear_v") != HEAR_V   # written down by an older version
        if not c or c.get("v") != VERSION or c.get("hear_v") == HEAR_V or not (redo or (not c.get("lines") and c.get("status") == "none")):
            HEAR_SKIP.add(base)
            continue
        if not redo and borrow_on() and (c.get("bw") or {}).get("v") != BW_V:
            continue                                          # words from another version of the song come first (3j)
        HEAR_SKIP.add(base)
        HEAR["running"] = base
        t0 = time.time()
        out = os.path.join(voice_dir(), re.sub(r"[^\w.-]+", "_", base)[:150] + ".heard.json")
        try:
            os.remove(out)
        except OSError:
            pass
        p = subprocess.Popen([sys.executable, script, "--hear", path, out, os.path.join(os.path.dirname(os.path.abspath(CFG["cache"])), "models"),
                              "--ffmpeg=" + FFMPEG], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             **({"creationflags": LOW} if os.name == "nt" else {}))
        limit = int(CFG.get("hear_limit", 3600))              # the first one also downloads the model
        while p.poll() is None:
            time.sleep(2)
            if not idle() or time.time() - t0 > limit:
                kill_tree(p)
                p.wait(20)
                HEAR["running"] = ""
                if time.time() - t0 <= limit:
                    HEAR_SKIP.discard(base)                   # a guest's song: come back to it later
                    return False
                break
        HEAR["running"] = ""
        try:
            with open(out, encoding="utf-8") as f:
                r = json.load(f)
        except Exception:
            r = {"error": "took too long" if time.time() - t0 > limit else "no result"}
        err = r.get("error") or ""
        if "No module named" in err or "ModuleNotFoundError" in err:
            log("writing the words down isn't installed on this PC yet:", err[:120])
            return False                                      # nothing saved: tried again after the next update
        new = heard_result(r)
        c = raw_cached(base) or c
        if new:
            for k in ("file", "took", "retry", "pc", "title", "artist", "better_tries", "best_we_can"):
                if k in c:
                    new[k] = c[k]
            new["hear_v"], new["hear_took"] = HEAR_V, round(time.time() - t0)
            new["va"]["took"] = new["hear_took"]
            c = new
            HEAR["done"] += 1
            with LOCK:
                STATE["files"][base] = "ready"
            log(f"{base}: no words anywhere, so they were written down from the singing: {len(new['lines'])} lines, "
                f"{new['vcheck']['kept']} of what was heard kept, {new['hear_took']} s")
            review_note("better", base, ok=True)
        else:
            c["hear_v"], c["hear_error"] = HEAR_V, (err or "too little heard clearly")[:200]
            HEAR["failed"] += 1
            log(f"{base}: tried to write the words down from the singing: {c['hear_error']} ({len(r.get('heard_lines') or [])} lines heard, {time.time() - t0:.0f} s)")
        with open(cache_path(base), "w", encoding="utf-8") as f:
            json.dump(c, f)
        GRADES["at"] = VA_SUM["at"] = 0
        FILL_SEEN.discard(base)
        return True
    return False


def voice_summary():
    """The scorecard so far, across every sing-along that's been through it (for the phone app and /status?voice=1)."""
    if time.time() - VA_SUM["at"] < 60:
        return dict(VA_SUM["sum"], running=VA["running"] or HEAR["running"], off=VA["off"], wrote_failed=HEAR["failed"])
    with LOCK:
        bases = [b for b, st in STATE["files"].items() if st == "ready" and is_video_name(b)]
    rows, left, errs, mode, lib, backup = [], 0, 0, slow_mode(), None, 0
    for b in bases:
        c = cached(b)
        va = (c or {}).get("va")
        if not va or va.get("v") != VA_V:
            left += 1
            if mode == "backup" and c and len(c.get("lines") or []) >= 6 and ((c.get("fa") or {}).get("v") == FA_V and not c["fa"].get("use")):
                lib = lib or _lib()
                try:
                    backup += not acceptable(grade(c, b, lib), True)   # failing, and the fast way couldn't fix it: the slow way's to try
                except Exception:
                    pass
        elif va.get("error"):
            errs += 1
        else:
            rows.append((b, va))
    def pool(key):                                            # all songs' lines together, weighted by how many lines each had
        xs = [va[key] for _, va in rows if va.get(key)]
        n = sum(x["n"] for x in xs)
        return None if not n else {"songs": len(xs), "lines": n, "med": _median([x["med"] for x in xs]),
                                   "within": round(sum(x["within"] * x["n"] for x in xs) / n, 2)}
    took = [va["took"] for _, va in rows if va.get("took")]   # (songs whose words were written down carry no "took")
    s = {"done": len(rows), "left": left, "failed": errs, "secs_a_song": _median(took) if took else None, "on": voice_on(),
         "slow": mode, "backup_left": backup,                 # "backup": the fast way is the voice timing; this one only takes what it couldn't fix
         "wrote": sum(1 for _, va in rows if va.get("how") == "heard"),   # no words anywhere: written down from the singing
         "used": {k: sum(1 for _, va in rows if va.get("use") == k) for k in ("lines", "fill", "")},
         "heard": _median([va.get("heard") or 0 for _, va in rows]),
         "vs_captions": pool("vs_caps"), "now_vs_captions": pool("now_vs_caps"), "vs_now": pool("vs_now"),
         "weakest": [{"title": title_of(b)[:60], "heard": va.get("heard"), "vs_caps": va.get("vs_caps")}
                     for b, va in sorted(rows, key=lambda x: x[1].get("heard") or 0)[:8]]}
    VA_SUM.update(at=time.time(), sum=s)
    return dict(s, running=VA["running"] or HEAR["running"], off=VA["off"], wrote_failed=HEAR["failed"])


# ---------- 3h. FAST voice timing (fastvoice.py): the same job in seconds instead of minutes ----------
# A lighter tool takes the music away and a small model made for sung lyrics does the listening: about 10 s a song
# where voicealign.py needs 5 minutes. Scored Dec 11 on 20 real songs with hand-made timings: 95% of lines within
# 0.4 s. It marks each line "sure" when its two models agree (those are right 98% of the time).
# It runs on every sing-along and scores itself against the label's captions, next to the slow way on the SAME songs.
# Until PC version 88 it was put to use only once that test said it was as good as the slow way on THIS PC's songs
# (fast_verdict), and the slow way still did every song later. SINCE VERSION 89 (Dec 11, Andrew: "only the fast way,
# testing is over"; same 11 songs on this PC: fast 67% of lines within 0.4 s, slow 61%) it IS the voice timing: no
# test to pass, and the slow way is a backup for failing songs it couldn't fix (slow_mode). Songs the slow way
# had already done keep that timing.
# wordfinder.json: "fast": false = never run it; "fast_use": true / false = use it / never use it, whatever the test says.
FA_V = 1
FA = {"off": "", "running": "", "done": 0, "failed": 0, "wait": 0, "caught_up": False, "streak": 0}
FA_SKIP = {}                                  # song -> when its saved words last changed: looked at again if they change
FA_FIRST = []                                 # asked for by hand (/fast?file=...)
FA_TESTS = {"at": 0, "rows": {}}              # the test so far: song -> its two scores against the label's captions
FA_SUM = {"at": 0, "sum": {}}
FAST_OK = {"sure": 0.6}                       # under this share of sure lines the fast timing is scored but not used
FAST_TEST = {"songs": 5, "lines": 150, "behind": 0.05, "least": 0.6}
FAST_TEST.update(CFG.get("fast_test") or {})  # the test it has to pass: label-captioned songs and lines scored both ways,
                                              # at most this far behind the slow way, and never under "least"


def fast_file(base):
    return os.path.join(voice_dir(), re.sub(r"[^\w.-]+", "_", base)[:150] + ".fast.json")


def fast_saved(base):
    try:
        with open(fast_file(base), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def fast_seen(base, forget=False):
    """Remember that this song has been looked at as its saved words stand now (forget=True: look again next time)."""
    if forget:
        FA_SKIP.pop(base, None)
        return
    try:
        FA_SKIP[base] = os.path.getmtime(cache_path(base))
    except OSError:
        FA_SKIP[base] = 0


def fast_skip(base):
    try:
        return base in FA_SKIP and FA_SKIP[base] == os.path.getmtime(cache_path(base))
    except OSError:
        return base in FA_SKIP


def fast_tests(add=None):
    """The test's evidence, kept in its own file so it only ever grows (the review redoes songs and their saved notes
    start again; a score once measured still counts): {song: {"fast": score, "slow": score}} against label captions."""
    f = os.path.join(voice_dir(), "fast_test.json")
    if not FA_TESTS["at"]:
        FA_TESTS["at"] = time.time()
        try:
            with open(f, encoding="utf-8") as fh:
                FA_TESTS["rows"] = json.load(fh)
        except Exception:
            FA_TESTS["rows"] = {}
    new = {b: x for b, x in (add or {}).items() if FA_TESTS["rows"].get(b) != x}
    if new:
        FA_TESTS["rows"].update(new)
        try:
            with open(f, "w", encoding="utf-8") as fh:
                json.dump(FA_TESTS["rows"], fh)
        except OSError:
            pass
    return FA_TESTS["rows"]


def by_line(a, b):
    """Two timings of the same lines, compared line by line: {"n", "med", "within"} (within = share within 0.4 s)."""
    d = sorted(abs(x - y) for x, y in zip(a, b) if x is not None and y is not None)
    if len(d) < 4:
        return None
    return {"n": len(d), "med": round(d[len(d) // 2], 2), "within": round(sum(1 for x in d if x <= 0.4) / len(d), 2)}


def fast_summary():
    """The fast way's scorecard (for the phone app and /status?voice=1), with the test that decides whether it's used."""
    if time.time() - FA_SUM["at"] < 60 and FA_SUM["sum"]:
        return dict(FA_SUM["sum"], running=FA["running"], off=FA["off"], helper=helper_info())
    with LOCK:
        bases = [b for b, st in STATE["files"].items() if st == "ready" and is_video_name(b)]
    rows, left, errs = [], 0, 0
    for b in bases:
        c = raw_cached(b) or {}
        fa = c.get("fa")
        if not fa or fa.get("v") != FA_V:
            left += 1 if len(c.get("lines") or []) >= 6 else 0
        elif fa.get("error"):
            errs += 1
        else:
            rows.append((b, fa, c.get("va") or {}))
    def pool(xs):
        n = sum(x["n"] for x in xs)
        return None if not n else {"songs": len(xs), "lines": n, "med": _median([x["med"] for x in xs]),
                                   "within": round(sum(x["within"] * x["n"] for x in xs) / n, 2)}
    tests = fast_tests({b: {"fast": fa["vs_caps"], "slow": va["vs_caps"]} for b, fa, va in rows if fa.get("vs_caps") and va.get("vs_caps")})
    both = [(x["fast"], x["slow"]) for x in tests.values()]
    took = [fa["took"] for _, fa, _ in rows if fa.get("took")]
    steps = fast_steps([fa for _, fa, _ in rows])
    if (steps.get("quick") or {}).get("n", 0) >= 3:           # the way it runs now, once a few songs have been through it
        took = [steps["quick"]["total"]]
    if helper_url() and (steps.get("helper") or {}).get("n", 0) >= 3:
        took = [steps["helper"]["total"]]
    s = {"done": len(rows), "left": left, "failed": errs, "secs_a_song": _median(took) if took else None, "steps": steps,
         "sure": _median([fa.get("sure") or 0 for _, fa, _ in rows]) if rows else None,
         "used": {k: sum(1 for _, fa, _ in rows if fa.get("use") == k) for k in ("lines", "fill", "")},
         "vs_captions": pool([fa["vs_caps"] for _, fa, _ in rows if fa.get("vs_caps")]),
         "same_songs": {"fast": pool([f for f, _ in both]), "slow": pool([v for _, v in both])} if both else None,
         "vs_slow": pool([fa["vs_voice"] for _, fa, _ in rows if fa.get("vs_voice")]),
         "weakest": [{"title": title_of(b)[:60], "sure": fa.get("sure"), "vs_caps": fa.get("vs_caps")}
                     for b, fa, _ in sorted(rows, key=lambda x: x[1].get("sure") or 0)[:8]]}
    s["trusted"], s["why"] = fast_verdict(s)
    FA_SUM.update(at=time.time(), sum=s)
    return dict(s, running=FA["running"], off=FA["off"], helper=helper_info())


def helper_info():
    """For the scorecard: is a helper there, what is it, how many songs has it done since the word finder started."""
    seen = HELPER["seen"] or 0
    return {"on": bool(helper_url()), "name": HELPER["name"], "device": HELPER["device"], "jobs": HELPER["jobs"],
            "fails": HELPER["fails"], "error": HELPER["error"], "seen_ago": round(time.time() - seen) if seen else None}


def fast_steps(fas):
    """Where a fast job's seconds go on this PC, typical song: {"gentle": {...}, "quick": {...}} (gentle = Windows'
    lowest priority, as every job ran before PC version 85 and still does while a song is on the TV; quick = the way
    it runs when nothing's on the TV). start = getting going (the program starting, PyTorch, loading the models),
    sep = reading the video's sound and taking the music away, listen = listening and fitting the words."""
    groups = {"gentle": [], "quick": [], "helper": []}
    for fa in fas:
        secs, took = fa.get("secs") or {}, fa.get("took")
        if not took or not secs.get("separate"):
            continue
        work = sum(v for v in secs.values() if isinstance(v, (int, float)))
        sep, listen = secs.get("decode", 0) + secs["separate"], secs.get("listen", 0) + secs.get("align", 0)
        pri = (fa.get("mode") or {}).get("pri")
        if pri == "helper":                                   # done on the helper: "start" = unpacking the sound here + sending it
            sep, listen = secs["separate"], secs.get("listen", 0) + secs.get("align", 0)
            groups["helper"].append((took, max(0.0, took - sep - listen), sep, listen, (fa.get("mode") or {}).get("device")))
            continue
        key = "quick" if pri == "below" else "gentle"
        groups[key].append((took, max(0.0, took - work) + secs.get("torch", 0) + secs.get("load", 0), sep, listen,
                            (fa.get("mode") or {}).get("set")))
    out = {}
    for key, g in groups.items():
        if g:
            out[key] = {"n": len(g), "total": round(_median([x[0] for x in g])), "start": round(_median([x[1] for x in g])),
                        "sep": round(_median([x[2] for x in g])), "listen": round(_median([x[3] for x in g]))}
            if key == "quick":
                out[key]["set"] = g[-1][4]                    # did Windows take the settings ({"cpu","mem","qos","io"})
            if key == "helper":
                out[key]["device"] = g[-1][4]                 # "cuda" = its graphics card did the work, "cpu" = its processor
    return out


def fast_verdict(s):
    """(use it?, why) from the scorecard: the fast way has to score about as well as the slow way against captions a
    person timed, on the same songs on this PC, before it changes anything that plays."""
    u = CFG.get("fast_use")
    if u is True or u is False:
        return u, "switched on by hand" if u else "switched off by hand"
    same = s.get("same_songs")
    if slow_mode() != "all":                                  # PC version 89: the test is over, this IS the voice timing
        if same:
            n = same["fast"]["songs"]
            return True, (f"in use. The test it passed: {round(100 * same['fast']['within'])}% of lines within 0.4 s of the label's captions, "
                          f"the slow way {round(100 * same['slow']['within'])}%, on the same {n} song{'' if n == 1 else 's'}")
        return True, "in use"
    if not same or same["fast"]["songs"] < FAST_TEST["songs"] or same["fast"]["lines"] < FAST_TEST["lines"]:
        have = same["fast"]["songs"] if same else 0
        return False, f"still testing: {have} of {FAST_TEST['songs']} label-captioned songs scored both ways"
    f, v = same["fast"]["within"], same["slow"]["within"]
    ok = f >= max(FAST_TEST["least"], v - FAST_TEST["behind"])
    return ok, (f"{round(100 * f)}% of lines within 0.4 s of the label's captions, the slow way {round(100 * v)}%, "
                f"on the same {same['fast']['songs']} songs: " + ("as good, so it's in use" if ok else "not as good, so it's not used"))


def fast_on():
    """True when the fast timing may change what plays."""
    return (bool(CFG.get("fast", True)) and bool(CFG.get("voice", True)) and bool(CFG.get("voice_use", True))
            and not FA["off"] and bool(fast_summary().get("trusted")))


def fast_apply(c, r, label=False):
    """Put a fast voice timing to use on this sing-along's words, by the same rules as the slow way (voice_apply):
    lines that break from their neighbors are put back, label captions keep their line times. A line both models
    agree on counts as clearly heard. Returns "lines", "fill" or "" (not good enough); its notes go in c["fa"]."""
    r2 = dict(r, lines=[dict(ln, conf=0.9 if ln.get("sure") else min(ln.get("conf") or 0, 0.4)) for ln in r.get("lines") or []])
    had = c.pop("va", None)
    did = voice_apply(c, r2, label)
    v = c.pop("va", None) or {}
    if had is not None:
        c["va"] = had
    c.setdefault("fa", {}).update(kept=v.get("kept"), put_back=v.get("put_back"), use=did)
    if did == "lines":                                        # graded on the weaker of: lines kept, lines both models agree on
        c["vcheck"].update(how="fast", sure=r.get("sure"), kept=min(v.get("kept") or 0, r.get("sure") or 0))
    return did


def next_up(cands, n=3):
    """Of these songs, the ones among the next n to be sung (the one the player is holding, then the line in play
    order), in that order. With a long line only the songs about to come up get worked on; as songs finish and the
    line moves up, the next ones come into view."""
    order = []
    for b in [STATE.get("holding") or ""] + list(STATE.get("line_order") or []):
        if b and b not in order:
            order.append(b)
    return [b for b in order[:n] if b in cands]


# A HELPER: a faster computer on the home network (best with an NVIDIA graphics card) running `fastvoice.py --serve`.
# It says "I'm here" every half minute (/helper); while it's there, fast voice timing sends it the song's sound and gets
# the timing back in seconds, and this PC only unpacks the sound. No helper, or it doesn't answer: done here as before.
# wordfinder.json: "fast_helper": false = never use one; "fast_helper": "http://192.168.4.50:5560" = this one, always.
HELPER = {"url": "", "name": "", "device": "", "seen": 0, "down": 0, "jobs": 0, "fails": 0, "error": ""}


def helper_url():
    h = CFG.get("fast_helper")
    if h is False or time.time() < HELPER["down"]:
        return ""
    if isinstance(h, str) and h:
        return h.rstrip("/")
    return HELPER["url"] if time.time() - HELPER["seen"] < 120 else ""


def fast_remote(url, path, base, lines, loose=False):
    """Have the helper time this song: unpack the video's sound here (a second), send it with the lyrics, get the same
    result fastvoice.py would have written. None when the helper can't be reached or fails (then it's done here);
    the helper is left alone for a minute after that."""
    t0 = time.time()
    try:
        with urllib.request.urlopen(url + "/ping", timeout=3) as r:
            info = json.loads(r.read() or b"{}")
        if not info.get("ok"):
            raise RuntimeError("not a karaoke helper")
        pcm = run([FFMPEG, "-v", "error", "-i", path, "-vn", "-t", "1200", "-ac", "2", "-ar", "44100", "-f", "s16le", "-"],
                  timeout=120, check=True, capture_output=True).stdout
        t1 = time.time()
        head = json.dumps({"fmt": "s16", "name": title_of(base)[:80], "lines": [[t, x] for t, x in lines], "loose": bool(loose)}).encode("utf-8") + b"\n"
        req = urllib.request.Request(url + "/align", data=head + pcm, method="POST", headers={"Content-Type": "application/octet-stream"})
        with urllib.request.urlopen(req, timeout=int(CFG.get("fast_helper_limit", 150))) as r:
            res = json.loads(r.read())
        if not isinstance(res, dict) or not (res.get("lines") or res.get("error")):
            raise RuntimeError("no result")
        if res.get("lines"):
            there = sum(v for v in (res.get("secs") or {}).values() if isinstance(v, (int, float)))
            res.setdefault("secs", {}).update(unpack=round(t1 - t0, 1), send=round(max(0.0, time.time() - t1 - there), 1))
        HELPER["jobs"] += 1
        HELPER.update(name=info.get("name") or HELPER["name"], device=info.get("device") or HELPER["device"], error="")
        return res
    except Exception as e:
        HELPER.update(down=time.time() + 60, fails=HELPER["fails"] + 1, error=f"{type(e).__name__}: {e}"[:160])
        log(f"{base}: the helper at {url} didn't do it ({HELPER['error']}); doing it here, and leaving the helper alone for a minute")
        return None


def fast_local(script, base, path, c, rank, playing, t0, out=None, loose=False):
    """fastvoice.py on this PC, as its own program. Returns its result, or None when it gave way to a guest's song.
    loose: the words are from another version of the song (3j): lines may be left out, no rough timing is used."""
    out = out or fast_file(base)
    lyr = out + ".lyrics"
    with open(lyr, "w", encoding="utf-8") as f:
        json.dump([[t, x] for t, x in c["lines"]], f)
    try:
        os.remove(out)
    except OSError:
        pass
    models = os.path.join(os.path.dirname(os.path.abspath(CFG["cache"])), "models")
    first_time = not os.path.exists(os.path.join(models, "fast", "checkpoint_BDR"))
    # A song on the TV: two threads at Windows' lowest priority, so the video never stutters. Nothing on the TV: work
    # properly (below-normal priority, one thread per real core; fastvoice.py also undoes the slow-lane disk and
    # power-saving settings a background task hands down). "fast_gentle": true in wordfinder.json = always the gentle way.
    gentle = playing or bool(CFG.get("fast_gentle"))
    cores = os.cpu_count() or 4
    threads = (int(CFG.get("voice_busy_threads", 2)) if playing else max(1, cores - 1) if gentle
               else int(CFG.get("fast_threads") or max(2, cores // 2)))
    p = subprocess.Popen([sys.executable, script, path, lyr, out, models, "--ffmpeg=" + FFMPEG, "--threads=%d" % threads]
                         + ([] if gentle else ["--priority=below"]) + (["--loose"] if loose else []),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         **({"creationflags": LOW if gentle else 0x08004000} if os.name == "nt" else {}))   # no window + below normal
    limit = int(CFG.get("fast_limit", 240)) + (900 if first_time else 0)      # the first run also downloads the models (200 MB)
    stopped = False
    while p.poll() is None:
        time.sleep(1)
        # a new song needs its first words, or (this one being background work) somebody has just got in line
        gave_way = queued_now() or (rank > 0 and not idle() and base not in (STATE.get("line") or ()) and base != STATE.get("holding"))
        if gave_way or time.time() - t0 > limit:
            kill_tree(p)
            p.wait(20)
            stopped = True
            if gave_way and time.time() - t0 <= limit:        # a guest's song comes first: this one gets its turn again
                return None
            break
    try:
        os.remove(lyr)
    except OSError:
        pass
    try:
        with open(out, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"error": "took too long" if stopped else "no result"}


def fast_one():
    """One sing-along gets its fast voice timing. With nobody singing: any of them (the label-captioned ones first:
    they are the test). While people are singing: only once it's in use, only the songs they picked, on two
    processor threads. It always gives way to a new song that needs its first words."""
    if FA["off"] or not CFG.get("fast", True) or time.time() < FA["wait"] or queued_now():
        return False
    script = os.path.join(HERE, "fastvoice.py")
    if not os.path.exists(script):
        FA["off"] = "fastvoice.py isn't installed"
        return False
    playing = bool(STATE.get("playing"))
    quiet = idle()
    use = fast_on()
    if not quiet and not use and not FA_FIRST:
        return False
    if use and not FA["caught_up"]:                           # just switched on: songs scored before that get looked at again
        FA["caught_up"] = True
        FA_SKIP.clear()
    with LOCK:
        bases = [b for b, st in STATE["files"].items() if st == "ready"]
        paths = dict(STATE["paths"])
    picked = set(VA_FIRST) | set(STATE.get("line") or ()) | {STATE.get("holding") or ""}
    todo, lib = [], None
    for base in bases:
        path = paths.get(base)
        if not path or not is_video(path) or fast_skip(base) or not os.path.exists(path):
            continue
        c = cached(base)
        if not c or len(c.get("lines") or []) < 6:
            fast_seen(base)
            continue
        fa, slow = c.get("fa") or {}, (c.get("va") or {}).get("v") == VA_V
        if fa.get("v") == FA_V:
            if use and not slow and "use" not in fa and not fa.get("error"):   # scored before it was in use: put it to use now
                r0 = fast_saved(base)
                if r0 and len(r0.get("lines") or []) == len(c["lines"]):
                    did = fast_apply(c, r0, label_caps(base, c))
                    with open(cache_path(base), "w", encoding="utf-8") as f:
                        json.dump(c, f)
                    GRADES["at"] = FA_SUM["at"] = FIX["at"] = 0
                    if did:
                        FILL_SEEN.discard(base)
                        if base in VA_FIRST:
                            VA_FIRST.remove(base)
                        log(f"{base}: fast voice timing put to use ({did}; {c['fa'].get('kept')} of its lines kept, {r0.get('sure')} sure)")
            fast_seen(base)
            continue
        if base in FA_FIRST:
            rank = -1
        elif base in picked and not slow:
            rank = 0                                          # a singer is waiting on this one
        elif (c.get("va") or {}).get("vs_caps"):
            rank = 1                                          # the test: a person's captions, and the slow way already scored
        elif label_caps(base, c):
            rank = 2
        else:
            lib = lib or _lib()
            rank = 4 if acceptable(grade(c, base, lib), True) else 3
        todo.append((rank, base, path, c))
    if not quiet:
        todo = [x for x in todo if x[0] <= 0]
    if not todo:
        return False
    hp = helper_url()
    mine = [x for x in todo if x[0] == 0]                     # songs singers are waiting on
    if mine and not quiet:
        # in play order, failing ones first. When this PC does the work itself, only the next few in line that
        # need it (a long line would keep the mini PC busy all night); with a helper they all get done
        nxt = next_up({x[1] for x in mine}, 99 if hp else int(CFG.get("voice_window", 3)))
        lib = lib or _lib()
        keep = sorted((x for x in mine if x[1] in nxt),
                      key=lambda x: (x[1] != STATE.get("holding"), acceptable(grade(x[3], x[1], lib), True), nxt.index(x[1])))
        todo = [x for x in todo if x[0] < 0] + keep
        if not todo:
            return False
    rank, base, path, c = min(todo, key=lambda x: x[0]) if todo[0][0] != 0 else todo[0]
    if base in FA_FIRST:
        FA_FIRST.remove(base)
    FA["running"] = base
    t0 = time.time()
    r = fast_remote(hp, path, base, c["lines"]) if hp else None
    if r is not None and r.get("lines"):
        try:
            with open(fast_file(base), "w", encoding="utf-8") as f:   # kept beside the song, as the local way does
                json.dump(r, f)
        except OSError:
            pass
    if r is None:
        r = fast_local(script, base, path, c, rank, playing, t0)
        if r is None:                                         # it gave way to a guest's song: its turn comes again
            FA["running"] = ""
            return False
    FA["running"] = ""
    fa = {"v": FA_V, "at": time.strftime("%m-%d %H:%M"), "took": round(time.time() - t0)}
    if r.get("error") or not r.get("lines"):
        err = fa["error"] = r.get("error") or "no lines"
        if "No module named" in err or "ModuleNotFoundError" in err:
            FA["off"] = "not installed on this PC yet: " + err[:120]             # don't try every song
            log("fast voice timing isn't installed on this PC yet:", err[:120])
            return False
        if "download" in err or "urlopen" in err or "URLError" in err or "timed out" in err:
            FA["wait"] = time.time() + 900                    # its models couldn't be fetched: try again in a while
            log("fast voice timing: couldn't fetch its models, trying again in 15 minutes:", err[:160])
            return False
        FA["failed"] += 1
        FA["streak"] += 1
        log(f"{base}: fast voice timing failed: {err}")
        if FA["streak"] >= 4:                                 # something's wrong with the tool itself: don't walk the whole library
            FA["off"] = "stopped after 4 failures in a row: " + err[:120]
            log("fast voice timing stopped:", FA["off"])
    else:
        FA["streak"] = 0
        mine = [(ln.get("t"), x) for ln, (_, x) in zip(r["lines"], c["lines"])]
        fa.update(heard=r.get("heard"), sure=r.get("sure"), how=r.get("how"), lines=sum(1 for t, _ in mine if t is not None),
                  secs=r.get("secs"), mode=r.get("mode"), vs_now=compare_lines(mine, c["lines"]))
        try:
            cap = captions(path)
        except Exception:
            cap = None
        if cap and cap[0] == "manual":                        # a person timed these: the truth to score against
            fa["vs_caps"] = compare_lines(mine, cap[1])
        slow = voice_saved(base)
        if slow and len(slow.get("lines") or []) == len(r["lines"]):
            fa["vs_voice"] = by_line([ln.get("t") for ln in r["lines"]], [ln.get("t") for ln in slow["lines"]])
        FA["done"] += 1
        log(f"{base}: fast voice timing worked out in {fa['took']} s ({fa.get('sure')} of its lines sure, vs captions {fa.get('vs_caps')}, "
            f"vs the slow way {fa.get('vs_voice')}, vs the words in use {fa.get('vs_now')})")
    c2 = cached(base) or c                                    # the song may have been redone meanwhile
    c2["fa"] = fa
    FA_SUM["at"] = 0
    if not fa.get("error") and (c2.get("va") or {}).get("v") != VA_V and c2.get("lines") == c.get("lines") and fast_on():
        did = fast_apply(c2, r, label_caps(base, c2))
        FIX["at"] = 0
        if did:
            GRADES["at"] = 0
            FILL_SEEN.discard(base)
            if base in VA_FIRST:
                VA_FIRST.remove(base)                         # fixed: the slow way does it later, when nobody's singing
            log(f"{base}: fast voice timing put to use ({did}; {c2['fa'].get('kept')} of its lines kept, {c2['fa'].get('put_back')} put back by their neighbors)")
            review_note("better" if did == "lines" else "same", base, ok=True)
    with open(cache_path(base), "w", encoding="utf-8") as f:
        json.dump(c2, f)
    fast_seen(base)
    FIX["at"] = 0                                             # it's had its go: the player stops holding it
    if slow_mode() != "all" and base in VA_FIRST and base not in VA_HAND:
        VA_FIRST.remove(base)                                 # (not waiting for the slow way any more)
    return True


# ---------- 3i. words a machine heard, checked against the lyrics site's PLAIN words (SHADOW: changes nothing) ----------
# Andrew, Dec 11: "on a couple songs when words get a little difficult to understand it misses it... that site we used
# at first... would run alongside and match word for word what it's picking up and then where there is a gap it
# would fill it in." Where words are HEARD: a sing-along with no timed lyrics on the site and no label captions
# takes YouTube's automatic captions as its words, or the PC writes them down itself (words_from "heard"). The site
# often still has the song's words WITHOUT times; candidates() throws those records away. Plain words were no use
# without times, but the fast voice timing can time them.
# THIS VERSION ONLY LOOKS (PC version 90): each heard song is looked up once, the site's plain words are matched word
# for word against what was heard, and the result is noted beside the song (c["pl"]) and counted on the scorecard
# (voice.plain). Nothing that plays is changed. Filling the gaps is the next step, once these numbers are in.
# wordfinder.json: "plain": false = don't look.
PL_V = 2                                      # 2: looked up under the cleaned names too (version 92)
PL = {"wait": 0, "done": 0}
PL_SEEN = {}                                  # song -> its saved words' time stamp when it was last looked at
PL_SUM = {"at": 0, "sum": {}}
PLAIN_OK = {"match": 0.5, "words": 25}        # the same song: this share of the heard words turns up in the site's, in order
#   Measured Dec 11 on the 20 test songs: the same song with 1 word in 3 missing AND 1 in 3 wrong still matches 0.62 or
#   better; a different song's words never matched more than 0.27 (380 pairs).


def site_lines(text):
    """The lyrics site's plain words as lines (empty lines and tags like [Chorus] dropped)."""
    out = []
    for raw in (text or "").splitlines():
        x = re.sub(r"\s+", " ", re.sub(r"\[[^\]]*\]", " ", raw)).strip()
        if norm(x):
            out.append(x)
    return out


def same_words(H, S):
    """The longest run of words two lists share, in order: [(place in H, place in S)]. (Python's own text matcher
    jumps between repeated choruses and loses everything in between; this one can't.)"""
    n, m = len(H), len(S)
    rows = [[0] * (m + 1)]
    for i in range(1, n + 1):
        prev, h, cur = rows[-1], H[i - 1], [0] * (m + 1)
        for j in range(1, m + 1):
            cur[j] = prev[j - 1] + 1 if S[j - 1] == h else (prev[j] if prev[j] >= cur[j - 1] else cur[j - 1])
        rows.append(cur)
    out, i, j = [], n, m
    while i and j:
        if H[i - 1] == S[j - 1]:
            out.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif rows[i - 1][j] >= rows[i][j - 1]:
            i -= 1
        else:
            j -= 1
    return out[::-1]


def word_match(heard, site):
    """Word for word, in order: how much of what was heard is in the site's words, and what the site has that wasn't
    heard. heard, site = lists of lines. -> None, or {"match": share of the heard words found, "heard": words,
    "site": words, "missing": site words nobody heard, "site_lines": lines, "lines_missing": site lines with not one
    heard word in them}."""
    words = lambda x: norm(x).replace("'", "").split()
    H = [w for x in heard for w in words(x)]
    S, owner = [], []
    for k, x in enumerate(site):
        for w in words(x):
            S.append(w)
            owner.append(k)
    if not H or not S:
        return None
    pairs = same_words(H[:3000], S[:3000])
    n, got = len(pairs), {owner[j] for _, j in pairs}
    return {"match": round(n / len(H), 2), "heard": len(H), "site": len(S), "missing": len(S) - n,
            "site_lines": len(site), "lines_missing": len(site) - len(got)}


def plain_records(title):
    """The lyrics site's records for this song that have its words (timed or not). Raises when the site didn't answer."""
    track, artist, whole = split_title(title)
    t2, a2 = clean_names(track, artist)
    pairs, wholes = ([(track, artist), (artist, track)] if artist else []), [whole]
    if (t2, a2) != (track, artist):                           # the names as the site lists them, first
        pairs = ([(t2, a2), (a2, t2)] if a2 else []) + pairs
        wholes.insert(0, f"{a2} {t2}".strip())
    asks = ["/search?" + urllib.parse.urlencode({"track_name": t, "artist_name": a}) for t, a in pairs]
    asks += ["/search?q=" + urllib.parse.quote(w) for w in wholes]
    found, ids, answered = [], set(), 0
    for path in asks:
        try:
            rows = lrclib(path)
        except Exception:
            continue
        answered += 1
        for r in (rows if isinstance(rows, list) else [])[:6]:
            if isinstance(r, dict) and r.get("plainLyrics") and r.get("id") not in ids:
                ids.add(r.get("id"))
                found.append(r)
    if not answered:
        raise OSError("the lyrics site didn't answer")
    return found[:10]


def plain_one():
    """One sing-along whose words a machine heard is looked up on the lyrics site and matched word for word. Only
    while nobody's singing; a look takes a second or two. Returns True if it looked at one."""
    if not CFG.get("plain", True) or not idle() or queued_now() or time.time() < PL["wait"]:
        return False
    with LOCK:
        bases = [b for b, st in STATE["files"].items() if st == "ready" and is_video_name(b)]
    for base in bases:
        try:
            m = os.path.getmtime(cache_path(base))
        except OSError:
            continue
        if PL_SEEN.get(base) == m:
            continue
        c = raw_cached(base)
        if not c or c.get("words_from") != "heard" or len(c.get("lines") or []) < 6 or (c.get("pl") or {}).get("v") == PL_V:
            PL_SEEN[base] = m
            continue
        try:
            recs = plain_records(title_of(base))
        except Exception:
            PL["wait"] = time.time() + 900
            log("lyrics check: the lyrics site didn't answer, trying again in 15 minutes")
            return False
        heard, best = [x for _, x in c["lines"]], None
        for r in recs:
            sl = site_lines(r.get("plainLyrics"))
            wm = word_match(heard, sl) if len(sl) >= 4 else None
            if wm and (best is None or wm["match"] > best[0]["match"]):
                best = (wm, r)
        pl = {"v": PL_V, "at": time.strftime("%m-%d %H:%M"), "records": len(recs), "good": False}
        if best:
            wm, r = best
            pl.update(wm, id=r.get("id"), name=f"{r.get('artistName') or ''} - {r.get('trackName') or ''}"[:80], timed=bool(r.get("syncedLyrics")),
                      good=wm["match"] >= PLAIN_OK["match"] and wm["heard"] >= PLAIN_OK["words"])
        c2 = raw_cached(base) or c
        c2["pl"] = pl
        with open(cache_path(base), "w", encoding="utf-8") as f:
            json.dump(c2, f)
        try:
            PL_SEEN[base] = os.path.getmtime(cache_path(base))
        except OSError:
            pass
        PL["done"] += 1
        PL_SUM["at"] = 0
        log(f"{base}: lyrics check: " + ("the site has no words for it" if not best else
            f"{round(100 * pl['match'])}% of the {pl['heard']} heard words are in '{pl['name']}' ({pl['site']} words, {pl['missing']} of them not heard, "
            f"{pl['lines_missing']} of {pl['site_lines']} lines not heard at all)" + ("" if pl["good"] else ": not the same words, left alone")
            + ("; the site has TIMED words for it too" if pl.get("timed") else "")))
        return True
    return False


def plain_summary():
    """For the scorecard: how many sing-alongs have words a machine heard, and what the lyrics site has for them."""
    if time.time() - PL_SUM["at"] < 60 and PL_SUM["sum"]:
        return dict(PL_SUM["sum"], waiting=max(0, round(PL["wait"] - time.time())))
    with LOCK:
        bases = [b for b, st in STATE["files"].items() if st == "ready" and is_video_name(b)]
    rows, left = [], 0
    for b in bases:
        c = raw_cached(b) or {}
        if c.get("words_from") != "heard":
            continue
        pl = c.get("pl") or {}
        if pl.get("v") != PL_V:
            left += len(c.get("lines") or []) >= 6
            pl = {}
        rows.append((b, pl, c))
    good = [pl for _, pl, _ in rows if pl.get("good")]
    s = {"on": bool(CFG.get("plain", True)), "heard": len(rows), "left": left, "looked": sum(1 for _, pl, _ in rows if pl),
         "found": sum(1 for _, pl, _ in rows if pl.get("site")), "good": len(good), "timed": sum(1 for pl in good if pl.get("timed")),
         "missing": _median([round(pl["missing"] / pl["site"], 2) for pl in good]) if good else None,   # typical share of the site's words nobody heard
         "songs": [{"title": title_of(b)[:60], "by": "the PC's listening" if c.get("via") == "voice" else "YouTube's captions",
                    "looked": bool(pl), "good": bool(pl.get("good")), "match": pl.get("match"), "missing": pl.get("missing"),
                    "site": pl.get("site"), "timed": bool(pl.get("timed"))}
                   for b, pl, c in sorted(rows, key=lambda x: (not x[1].get("good"), -(x[1].get("missing") or 0), x[0]))[:60]]}
    PL_SUM.update(at=time.time(), sum=s)
    return dict(s, waiting=max(0, round(PL["wait"] - time.time())))


# ---------- 3j. a sing-along that still fails: BORROW THE WORDS from another version, placed by this video's own voice ----------
# Andrew, Dec 12: "If we have fails find how we can fix them maybe even using a cover to the real song to get the
# words and then match the song." A sing-along needs the TEXT of the words and WHEN each line is sung in this video.
# Fast voice timing answers "when" from the video's own singing, so a video whose words are missing or poor can take
# only the text from another version; that version's clock never matters. PC version 96.
#   Where the text comes from, cheapest first:  "own"  its own words, when they're right but won't line up (a video
#   that isn't the record's length);  "copy"  another copy of the song on this PC whose words are good (found by a
#   LOOSE title match: 'Nine Ball (Official Audio) Country Music' and 'Nine Ball');  "lyrics site"  asked again more
#   loosely (every bracket dropped, then trailing words);  "captions"  a person's captions on this video or on another
#   upload the player's search finds (only the captions are fetched, never the video).
#   Each text is placed by fastvoice.py --loose: lines this video doesn't sing are left out, singing there are no
#   words for is passed over. The song PASSES with it only when 85% of the placed lines are ones both models agree on
#   (measured Dec 12, 20 hand-timed songs x 7 kinds of "other version": those results had 96.4% of lines within
#   0.4 s, none under 80%; another song's words never got past 46% sure) and acceptable() says so. From 65% up it is
#   still USED on a song that has no words at all or whose words are known to be off (on time D): words to sing from
#   beat none, but it grades C on time and stays on the failing list.
#   A song that passes is never touched. The words it replaces are kept in words-cache/before-borrow/. A song it
#   can't fix is marked (bw) so it isn't tried every night, and listed for the app's "couldn't fix" list.
#   wordfinder.json: "borrow": false = off; "borrow_search": false = don't ask the player to search YouTube.
#   By hand: /borrow?file=<file> (try it again next), /borrow?file=<file>&undo=1 (put the old words back).
BW_V = 1
BW = {"running": "", "tried": 0, "fixed": 0, "wait": 0}
BW_SEEN = {}                                  # song -> its saved words' time stamp when it was last looked at
BW_FIRST = []                                 # asked for by hand
BW_SUM = {"at": 0, "sum": {}}
BORROW_OK = {"sure": 0.85, "sure_a": 0.9,     # share of the placed lines both models agree on: to PASS (B on time) / for an A
             "some": 0.65,                    # ...to be used at all, on a song that has no words or whose words are known to be
             #                                  off (on time D): it then has words to sing from, graded C, still on the failing list
             "lines": 8, "kept": 0.5}         # at least this many lines placed, and this share of the borrowed text sung here
BORROW_OK.update({k: v for k, v in (CFG.get("borrow_ok") or {}).items() if k in BORROW_OK})   # wordfinder.json "borrow_ok": {"sure": 0.8}
BORROW_MOST = 4                               # texts tried on one song (each is a fast voice timing run)


def borrow_on():
    return (bool(CFG.get("borrow", True)) and bool(CFG.get("fast", True)) and not FA["off"] and fast_on()
            and os.path.exists(os.path.join(HERE, "fastvoice.py")))


def sung_text(lines):
    """Just the words, line by line, of [[t, text]] / [(t, text)] / [text]: what gets borrowed."""
    out = []
    for x in lines:
        x = re.sub(r"\s+", " ", CAP_JUNK.sub(" ", str(x[1] if isinstance(x, (list, tuple)) else x))).strip(" -")
        if len(norm(x)) >= 2:
            out.append(x)
    return out


def same_text(a, b):
    """Two texts of a song that are (nearly) the same words: no point trying both."""
    wa, wb = norm(" ".join(a)).split(), norm(" ".join(b)).split()
    if not wa or not wb:
        return False
    left = {}
    for w in wa:
        left[w] = left.get(w, 0) + 1
    both = 0
    for w in wb:
        if left.get(w, 0) > 0:
            left[w] -= 1
            both += 1
    return both >= 0.95 * max(len(wa), len(wb))


def borrow_twins(base):
    """Other copies of this song on the PC, either kind, by a LOOSE match on the title: same_song(), or every word of
    the shorter title in the longer one ('Zach Bryan - Nine Ball' / '... Nine Ball (Official Audio) Country Music').
    A wrong pairing costs one try and nothing more: the words still have to fit this video's singing."""
    mine = set(song_key(title_of(base)).split())
    _, ar, _ = split_title(title_of(base))
    art = {w for w in norm(ar).split() if len(w) > 2} if ar else set()
    with LOCK:
        others = [(b, STATE["paths"].get(b)) for b, st in STATE["files"].items() if b != base and st == "ready"]
    out = []
    for b, p in others:
        if not p or not os.path.exists(p):
            continue
        theirs = set(song_key(title_of(b)).split())
        if not mine or not theirs:
            continue
        small, big = (mine, theirs) if len(mine) <= len(theirs) else (theirs, mine)
        if same_song(base, b) or (len(small) >= 2 and small <= big and (not art or art & theirs)):
            out.append(b)
    return out


def site_texts(title, vd):
    """The lyrics site asked again, more loosely than candidates() does, for every record that could be this song:
    the cleaned names, then with every bracket dropped, then with words dropped off the end of the song's name.
    -> [(what it is, [line, ...])], the record as long as this video first. Raises OSError when the site never
    answered (then nothing is concluded about the song)."""
    track, artist, whole = split_title(title)
    t2, a2 = clean_names(track, artist)
    bare = re.sub(r"\s+", " ", re.sub(r"[\(\[][^)\]]*[\)\]]", " ", t2)).strip(" -|:") or t2
    names = []
    for t in (t2, bare):
        if t and t not in names:
            names.append(t)
    w = bare.split()
    for k in (1, 2, 3):                                       # 'Nine Ball Country Music' -> '... Country' -> 'Nine Ball' -> 'Nine'
        if len(w) - k >= (1 if a2 else 2) and " ".join(w[:-k]) not in names:
            names.append(" ".join(w[:-k]))
    asks = (["/search?" + urllib.parse.urlencode({"track_name": t, "artist_name": a2}) for t in names] if a2 else [])
    asks += ["/search?q=" + urllib.parse.quote(f"{a2} {t}".strip()) for t in names[:2]]
    found, ids, answered = [], set(), 0
    for path in asks:
        try:
            rows = lrclib(path)
        except Exception:
            continue
        answered += 1
        for r in (rows if isinstance(rows, list) else [])[:6]:
            if isinstance(r, dict) and (r.get("syncedLyrics") or r.get("plainLyrics")) and r.get("id") not in ids:
                ids.add(r.get("id"))
                found.append(r)
    if not answered:
        raise OSError("the lyrics site didn't answer")
    ours = set(norm(whole).split())
    art = {x for x in norm(a2).split() if len(x) > 2}
    out = []
    for r in found:
        rt, ra = set(norm(r.get("trackName") or "").split()), set(norm(r.get("artistName") or "").split())
        if not rt or not rt <= ours or (art and not art & (ra | rt)):
            continue                                          # its name has words ours doesn't, or it's by someone else
        lines = [x for _, x in parse_lrc(r.get("syncedLyrics"))] if r.get("syncedLyrics") else site_lines(r.get("plainLyrics"))
        d = abs(float(r.get("duration") or 0) - vd) if r.get("duration") and vd else 999.0
        out.append((d > 3, -len(rt), d, f"{r.get('artistName') or ''} - {r.get('trackName') or ''}"[:70]
                    + (f" ({round(float(r['duration']))} s)" if r.get("duration") else ""), lines))
    out.sort(key=lambda x: x[:3])
    return [(what, lines) for _, _, _, what, lines in out[:6]]


def caption_texts(base, path):
    """Words a person typed as captions: on this video itself, or on another upload of the song (the official video,
    a lyric video) that the player's search finds. Only the captions are fetched, never the video, so nothing a guest
    could pick is added to the library. -> [("captions", what, [line, ...])]"""
    out = []

    def take(what, target):
        try:
            cap = captions(target)
        except Exception as e:
            log(f"{base}: captions for borrowing failed: {e}")
            return
        if cap and cap[0] == "manual" and len(cap[1]) >= BORROW_OK["lines"]:
            out.append(("captions", what, [x for _, x in cap[1]]))
    take("this video's own captions", path)
    if not CFG.get("borrow_search", True) or not YTDLP:
        return out
    track, artist, _ = split_title(title_of(base))
    t2, a2 = clean_names(track, artist)
    q = re.sub(r"\s+", " ", re.sub(r"[\(\[][^)\]]*[\)\]]", " ", f"{a2} {t2}")).strip()
    mine = re.search(r"---([\w-]{6,})\.\w+$", base)
    try:
        res = (pk_get("/api/search?kind=video&q=" + urllib.parse.quote(q), timeout=150) or {}).get("results") or []
    except Exception as e:
        log(f"{base}: couldn't search for other uploads to borrow captions from: {e}")
        return out
    looked = 0
    for r in res:
        yt = r.get("yt")
        if not yt or (mine and yt == mine.group(1)) or r.get("other") or not re.fullmatch(r"[\w-]{6,}", yt):
            continue
        if looked >= 3 or len(out) >= 2 or not idle():
            break
        looked += 1
        take(f"captions of another upload: {str(r.get('title') or yt)[:60]}", f"borrow---{yt}.mp4")
    return out


def borrow_texts(base, path, c, lib, vd):
    """Every text worth trying for this song, best bet first, no two the same: ([(kind, what, [line, ...])], whether
    the lyrics site answered)."""
    out = []

    def add(kind, what, lines):
        t = sung_text(lines)
        if len(t) >= BORROW_OK["lines"] and not any(same_text(t, x[2]) for x in out):
            out.append((kind, what, t))
    lines = c.get("lines") or []
    if len(lines) >= BORROW_OK["lines"] and c.get("words_from") != "heard" and grade(c, base, lib).get("words") in ("A", "B"):
        add("own", "its own words, placed again by the voice alone", lines)
    twins = borrow_twins(base)
    twins.sort(key=lambda b: (not is_video_name(b), b))        # another video of the song before its karaoke version
    for b in twins[:6]:
        k = cached(b)
        if not k or len(k.get("lines") or []) < BORROW_OK["lines"] or k.get("words_from") == "heard":
            continue
        if grade(k, b, lib).get("words") not in ("A", "B"):
            continue                                          # read off the screen, or doesn't match its own video
        add("copy", title_of(b)[:80], k["lines"])
    try:
        for what, t in site_texts(title_of(base), vd):
            add("lyrics site", what, t)
    except OSError:
        return out, False                                     # the site is down: the song gets another look when it's back
    return out, True


def loose_time(script, path, base, texts):
    """Fast voice timing, the loose way, for these words on this video: through the helper when there is one that
    knows how, else on this PC. None = it gave way to a guest's song."""
    lines = [[None, x] for x in texts]
    hp = helper_url() if time.time() >= BW.get("old_helper", 0) else ""
    r = fast_remote(hp, path, base, lines, loose=True) if hp else None
    if r is not None and r.get("lines") and r.get("how") != "loose":
        r = None                                              # an older helper: it placed them the plain way
        BW["old_helper"] = time.time() + 3600                 # (asked again in an hour: it updates itself)
        log("borrowing words: the helper hasn't got the new fast voice timing yet, so this PC places borrowed words itself for the next hour")
    if r is None:
        out = fast_file(base)[:-len(".fast.json")] + ".borrow.json"
        r = fast_local(script, base, path, {"lines": lines}, 5, bool(STATE.get("playing")), time.time(), out=out, loose=True)
    return r


def borrow_new(r, texts, kind, what):
    """The tool's loose result for a borrowed text -> (the song's new saved words, "") or (None, why not). The new
    words carry how sure they are (vcheck.kept): under BORROW_OK["sure"] they grade C on time and don't pass."""
    vl = r.get("lines") or []
    if r.get("how") != "loose" or len(vl) != len(texts):
        return None, "fast voice timing on this PC can't place borrowed words yet"
    keep = [i for i, ln in enumerate(vl) if ln.get("t") is not None]
    sure = r.get("sure") or 0.0
    if len(keep) < BORROW_OK["lines"] or len(keep) < BORROW_OK["kept"] * len(texts):
        return None, f"only {len(keep)} of its {len(texts)} lines are sung in this video"
    if sure < BORROW_OK["some"]:
        return None, f"doesn't fit this video's singing ({round(100 * sure)}% of its lines sure)"
    lead = float(CFG.get("voice_lead", 0.15))
    vk = [vl[i] for i in keep]
    times, last = [], -1e9
    for ln in vk:
        last = max(ln["t"], last)
        times.append(last)
    fills = {k: [[0.0, 0.0]] + [[round(a + lead, 2), b] for a, b in f[1:]] for k, f in voice_fills(vk, times).items()}
    new = {"v": VERSION, "status": "ready", "source": "timed", "via": "voice", "shift": 0,
           "agree": sum(1 for ln in vk if ln.get("sure")),
           "lines": [[round(max(0.0, t - lead), 2), texts[i][:1].upper() + texts[i][1:]] for i, t in zip(keep, times)],
           "ends": [round(ln["end"], 2) if ln.get("end") is not None else None for ln in vk],
           "fills": fills, "fills_v": FILL_V, "depth": "careful", "rv": REVIEW_V,
           "vcheck": {"result": "ok", "by": "voice timing", "how": "loose", "kept": sure, "sure": sure, "heard": r.get("heard"),
                      "left_out": len(texts) - len(keep)},
           "fa": {"v": FA_V, "at": time.strftime("%m-%d %H:%M"), "use": "lines", "how": "loose", "sure": sure, "heard": r.get("heard"),
                  "lines": len(keep), "secs": r.get("secs"), "mode": r.get("mode")},
           "borrowed": {"from": kind, "what": what[:120], "lines": len(texts), "left_out": len(texts) - len(keep)}}
    if kind != "own":
        new["words_from"] = kind
    return new, ""


def borrow_one():
    """One sing-along that has no words, or whose words fail their report card, gets the words of another version
    placed on it by its own singing (see the notes above). Only while nobody's singing; it gives way to a guest's
    pick like everything else. Returns True if it looked at a song."""
    if not borrow_on() or not idle() or queued_now() or time.time() < BW["wait"]:
        return False
    script = os.path.join(HERE, "fastvoice.py")
    with LOCK:
        bases = [b for b, st in STATE["files"].items() if st in ("ready", "none")]
        paths = dict(STATE["paths"])
    lib, pick = None, None
    for base in [b for b in BW_FIRST if b in bases] + bases:
        path = paths.get(base)
        if not path or not is_video(path) or not os.path.exists(path):
            continue
        try:
            m = os.path.getmtime(cache_path(base))
        except OSError:
            continue
        if BW_SEEN.get(base) == m and base not in BW_FIRST:
            continue
        c = raw_cached(base)
        lines = (c or {}).get("lines") or []
        bw = (c or {}).get("bw") or {}
        again = bw.get("site") is False and not bw.get("did") and time.time() - (bw.get("ts") or 0) > 6 * 3600   # the lyrics site was down that time
        if not c or c.get("v") != VERSION or c.get("status") not in ("ready", "none") or (bw.get("v") == BW_V and not again):
            if not (bw.get("site") is False and not bw.get("did")):
                BW_SEEN[base] = m
            continue
        if len(lines) >= 6 and (c.get("fa") or {}).get("v") != FA_V:
            continue                                          # the usual fast voice timing has its go first
        lib = lib or _lib()
        if lines and acceptable(grade(c, base, lib), True):
            BW_SEEN[base] = m
            continue                                          # it passes: never touched
        pick = (base, path, c)
        break
    if not pick:
        return False
    base, path, c = pick
    if base in BW_FIRST:
        BW_FIRST.remove(base)
    BW["running"] = base
    t0 = time.time()
    note = {"v": BW_V, "at": time.strftime("%m-%d %H:%M"), "ts": round(time.time()), "did": "", "tried": []}
    cands, site_ok = borrow_texts(base, path, c, lib, duration(path))
    if not site_ok:
        note["site"] = False
        log(f"{base}: borrowing words: the lyrics site didn't answer; trying what's on the PC, and the site again in a few hours")
    best, searched, i = None, False, 0
    while True:
        if i >= len(cands):
            if best or searched:
                break
            searched = True                                   # nothing so far: captions, on this video or another upload
            for k, w, t in caption_texts(base, path):
                t = sung_text(t)
                if len(t) >= BORROW_OK["lines"] and not any(same_text(t, y[2]) for y in cands):
                    cands.append((k, w, t))
            continue
        kind, what, texts = cands[i]
        i += 1
        if len(note["tried"]) >= BORROW_MOST + (2 if searched else 0):
            break
        r = loose_time(script, path, base, texts)
        if r is None:                                         # a guest's song comes first: this one starts over later
            BW["running"] = ""
            return False
        err = r.get("error") or ""
        if "No module named" in err or "ModuleNotFoundError" in err or "download" in err or "urlopen" in err or "URLError" in err:
            BW["running"] = ""
            BW["wait"] = time.time() + 900                    # the tool itself isn't ready: not this song's fault
            log("borrowing words: fast voice timing isn't ready, trying again in 15 minutes:", err[:120])
            return False
        new, why = (None, err[:160]) if err else borrow_new(r, texts, kind, what)
        full = bool(new) and (r.get("sure") or 0) >= BORROW_OK["sure"]
        note["tried"].append({"from": kind, "what": what[:80], "lines": len(texts), "left_out": r.get("left_out"), "sure": r.get("sure"),
                              "heard": r.get("heard"), "ok": full, **({"why": why} if why else {})})
        log(f"{base}: borrowing words, try {len(note['tried'])}: {kind} ({what[:60]}), {len(texts)} lines: "
            + (f"{'fits' if full else 'fits partly'} ({r.get('sure')} of the placed lines sure, {r.get('left_out')} lines not sung here)" if new else f"no: {why}"))
        if new:
            score = (full, new["agree"], r.get("sure") or 0)
            if best is None or score > best[0]:
                best = (score, new, kind, what)
            if (r.get("sure") or 0) >= BORROW_OK["sure_a"] and (r.get("left_out") or 0) <= 0.15 * len(texts):
                break                                         # as good as it gets: no need to try the rest
    BW["running"] = ""
    BW["tried"] += 1
    cur = raw_cached(base) or c
    if cur.get("lines") != c.get("lines") or cur.get("status") != c.get("status"):
        return True                                           # the song was redone while this ran: it's looked at again as it now stands
    if best:
        _, new, kind, what = best
        for k in ("file", "took", "retry", "pc", "title", "artist", "better_tries", "best_we_can", "names_v", "len_diff"):
            if k in cur and k not in new:
                new[k] = cur[k]
        if kind == "own" and (cur.get("check") or {}).get("text") is not None:
            new["check"] = {"text": cur["check"]["text"]}     # how well these words matched the karaoke video's: still true
        g = grade(new, base, lib)
        go = grade(cur, base, lib) if cur.get("lines") else {}
        passes = bool(acceptable(g, True))
        # not sure enough to pass, but the song has nothing, or words known to be off: words to sing from beat that
        some = not passes and g.get("on_time") == "C" and g.get("words") in ("A", "B") and (not cur.get("lines") or go.get("on_time") in ("D", "F"))
        if passes or some:
            old_dir = os.path.join(CFG["cache"], "before-borrow")
            os.makedirs(old_dir, exist_ok=True)
            with open(os.path.join(old_dir, os.path.basename(cache_path(base))), "w", encoding="utf-8") as f:
                json.dump(cur, f)                             # what it replaces, so it can be put back (/borrow?file=...&undo=1)
            note.update(did=kind, what=what[:120], took=round(time.time() - t0))
            if some:
                note["part"] = True
                note["why"] = (f"it has words now ({kind}), but only {round(100 * new['vcheck']['sure'])}% of its lines are sure "
                               f"({round(100 * BORROW_OK['sure'])}% needed to pass)")
            new["bw"] = note
            with open(cache_path(base), "w", encoding="utf-8") as f:
                json.dump(new, f)
            with LOCK:
                STATE["files"][base] = "ready"
            GRADES["at"] = FA_SUM["at"] = BW_SUM["at"] = FIX["at"] = 0
            FILL_SEEN.discard(base)
            BW["fixed"] += 1
            v = new["vcheck"]
            log(f"{base}: {'FIXED with' if passes else 'has words now, not proven on time:'} borrowed words ({kind}: {what[:60]}): {len(new['lines'])} lines, "
                f"{v['sure']} of them sure, {v['left_out']} not sung here left out; now {g.get('words')}/{g.get('on_time')} ({note['took']} s)")
            review_note("better", base, ok=passes)
            return True
        note["why"] = (f"words were found ({kind}) and {round(100 * new['vcheck']['sure'])}% of their lines are sure: not enough to pass "
                       f"({round(100 * BORROW_OK['sure'])}% needed), and not surely better than what it has")
    if not note.get("why"):
        tried = note["tried"]
        if not tried:
            note["why"] = ("no other version of this song with words was found (no other copy on the PC, " +
                           ("nothing on the lyrics site" if site_ok else "the lyrics site didn't answer") + ", no captions)")
        else:
            top = max(tried, key=lambda x: x.get("sure") or 0)
            note["why"] = (f"{len(tried)} set{'s' if len(tried) != 1 else ''} of words tried, none fits this video's singing "
                           f"(best: {top['from']}, {round(100 * (top.get('sure') or 0))}% of its lines sure, {round(100 * BORROW_OK['sure'])}% needed to pass)")
    note["took"] = round(time.time() - t0)
    cur["bw"] = note
    with open(cache_path(base), "w", encoding="utf-8") as f:
        json.dump(cur, f)
    BW_SUM["at"] = 0
    log(f"{base}: couldn't fix it with borrowed words: {note['why']} ({note['took']} s)")
    return True


def borrow_undo(base):
    """Put back the words a borrowed result replaced. The song is marked as tried, so it isn't borrowed again."""
    old = os.path.join(CFG["cache"], "before-borrow", os.path.basename(cache_path(base)))
    try:
        with open(old, encoding="utf-8") as f:
            c = json.load(f)
    except Exception:
        return False
    c["bw"] = {"v": BW_V, "at": time.strftime("%m-%d %H:%M"), "did": "", "tried": [], "why": "the borrowed words were taken off again by hand"}
    with open(cache_path(base), "w", encoding="utf-8") as f:
        json.dump(c, f)
    with LOCK:
        if base in STATE["files"]:
            STATE["files"][base] = "ready"
    GRADES["at"] = FA_SUM["at"] = BW_SUM["at"] = FIX["at"] = 0
    FILL_SEEN.discard(base)
    log(f"{base}: borrowed words taken off again, the old words are back")
    return True


def borrow_summary():
    """For the scorecard: which sing-alongs were fixed with borrowed words and from where, which couldn't be, how
    many failing ones haven't had their try yet."""
    if time.time() - BW_SUM["at"] < 60 and BW_SUM["sum"]:
        return dict(BW_SUM["sum"], running=BW["running"])
    lib = _lib()
    with LOCK:
        bases = [b for b, st in STATE["files"].items() if st in ("ready", "none")]
        paths = dict(STATE["paths"])
    fixed, frm, cant, left = [], {}, [], 0
    for b in bases:
        p = paths.get(b)
        if not p or not is_video(p) or not os.path.exists(p):
            continue
        c = raw_cached(b) or {}
        if c.get("v") != VERSION:
            continue
        bw = c.get("bw") or {}
        ok = bool(c.get("lines")) and bool(acceptable(grade(c, b, lib), True))
        if bw.get("v") == BW_V and bw.get("did") and c.get("borrowed") and ok:
            fixed.append({"title": title_of(b)[:60], "from": bw["did"], "what": bw.get("what"), "ok": ok,
                          "left_out": (c.get("borrowed") or {}).get("left_out")})
            frm[bw["did"]] = frm.get(bw["did"], 0) + 1
        elif not ok:
            if bw.get("v") == BW_V:
                m = re.search(r"---([\w-]{6,})\.\w+$", b)
                cant.append({"title": title_of(b)[:60], "file": b, "yt": m.group(1) if m else "", "why": bw.get("why") or "",
                             "words": bool(bw.get("part") and c.get("borrowed"))})
            else:
                left += 1
    cant.sort(key=lambda r: not r["words"])
    s = {"on": borrow_on(), "fixed": len(fixed), "from": frm, "songs": fixed[:40], "couldnt": cant[:40], "left": left,
         "improved": sum(1 for r in cant if r["words"]), "bar": BORROW_OK["sure"]}
    BW_SUM.update(at=time.time(), sum=s)
    return dict(s, running=BW["running"])


def fix_secs():
    """About how long a held song waits for its words to be fixed: seconds when the fast way is in use and hasn't
    had its go at that song yet, otherwise the slow way's minutes."""
    slow = (VA_SUM.get("sum") or {}).get("secs_a_song") or 300
    h = STATE.get("holding")
    try:
        if slow_mode() != "all":                              # nothing is held for the slow way any more
            return ((FA_SUM.get("sum") or {}).get("secs_a_song") or 20) + 5
        if h and fast_on() and ((raw_cached(h) or {}).get("fa") or {}).get("v") != FA_V:
            return ((FA_SUM.get("sum") or {}).get("secs_a_song") or 20) + 5
    except Exception:
        pass
    return slow


def worker():
    time.sleep(20)                                            # let the watcher find the songs first
    try:
        ocr_bench()
    except Exception as e:
        log("OCR test failed:", e)
    while True:
        job = None
        try:
            if plain_one():                                   # a second or two a song, each heard song once: just a look
                continue
        except Exception as e:
            PL["wait"] = time.time() + 900
            log("lyrics check:", e)
        try:
            if fast_one():                                    # seconds a song: before the minutes-long work below
                continue
        except Exception as e:
            FA["running"] = ""
            FA["wait"] = time.time() + 300
            log("fast voice timing:", e)
        try:
            if borrow_one():                                  # a failing sing-along: words from another version (3j)
                continue
        except Exception as e:
            BW["running"] = ""
            BW["wait"] = time.time() + 900
            log("borrowing words:", f"{type(e).__name__}: {e}")
        quiet = not STATE.get("playing")                      # nothing on the TV (a held song counts as nothing on)
        if VA_FIRST and not queued_now() and (quiet or (CFG.get("voice_while_playing", True) and time.time() - VA.get("busy_try", 0) > 20)):
            did = False                                       # picked by a singer or asked for by hand: before the overnight work
            if not quiet:
                VA["busy_try"] = time.time()                  # during a song: look at most every 20 s
            try:
                did = voice_one()
            except Exception as e:
                VA["running"] = ""
                log("voice timing:", e)
                del VA_FIRST[:]
            if did:
                continue
            if quiet and not STATE.get("playing") and not queued_now():
                del VA_FIRST[:1]                              # nothing it could do for the first one: move on
                continue
            # a song is playing and there was nothing to start: carry on with the usual work below
        with LOCK:
            todo = [b for b, s in STATE["files"].items() if s == "queued"]
            if todo:
                job = STATE["paths"].get(todo[0])
                STATE["files"][todo[0]] = "working" if job else "missing"
                STATE["busy"], STATE["busy_at"] = todo[0], time.time()
        if not job:
            if VA_FIRST and idle():                           # asked for by hand, or picked by a singer: before the fill and the review
                try:
                    if not voice_one():
                        time.sleep(2)
                except Exception as e:
                    VA["running"] = ""
                    log("voice timing:", e)
                    del VA_FIRST[:]
                continue
            try:
                if fill_one():
                    continue
            except Exception as e:
                log("fill timing:", e)
            TURN[0] = not TURN[0]                             # the review (karaoke versions) and the voice timing (sing-alongs) take turns
            did = False
            # songs with no words at all go first (there are only a few, and they have nothing to show until it's done)
            for step in ((hear_one, careful_one, voice_one) if TURN[0] else (hear_one, voice_one, careful_one)):
                try:
                    if step():
                        did = True
                        break
                except Exception as e:
                    VA["running"] = HEAR["running"] = ""
                    log("careful pass:" if step is careful_one else "voice timing:", e)
            if not did:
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
            res["names_v"] = NAMES_V
            res["pc"] = PC_ID             # seconds this PC needed (shown on /status)
            if res.get("depth") == "careful":
                res["rv"] = REVIEW_V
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
            body["review"] = dict(REVIEW)
            body["fixable"] = fixable()
            body["voice_secs"] = fix_secs()
            body["voice_running"] = VA["running"]
            if q.get("grades"):
                body["grades"] = grade_summary()
            if q.get("grades") or q.get("voice"):
                body["voice"] = voice_summary()
                body["voice"]["fast"] = fast_summary()
                body["voice"]["plain"] = plain_summary()
                body["voice"]["borrow"] = borrow_summary()
        elif u.path == "/ok":                                  # {youtube id: 1 good to go / 0 not yet}: the guest page's badge
            body = {}
            grade_summary()
            for fb, ok in GRADES.get("rows") or []:
                m = re.search(r"---([\w-]{6,})\.\w+$", fb)
                if m:
                    body[m.group(1)] = 1 if ok else 0
        elif u.path == "/helper":                              # a helper on the home network says it's there
            import ipaddress
            ip = self.client_address[0]
            try:
                home = ipaddress.ip_address(ip.split("%")[0])
                home = home.is_private or home.is_loopback or home.is_link_local
            except ValueError:
                home = False
            port = q.get("port", ["5560"])[0]
            if home and port.isdigit():
                url = ("http://[%s]:%s" if ":" in ip else "http://%s:%s") % (ip, port)
                if url != HELPER["url"] or time.time() - HELPER["seen"] > 120:
                    log(f"a helper is here: {q.get('name', ['?'])[0][:40]} at {url} ({q.get('device', ['?'])[0][:20]})")
                    FA_SUM["at"] = 0
                HELPER.update(url=url, name=q.get("name", [""])[0][:40], device=q.get("device", [""])[0][:20], seen=time.time())
            body = {"ok": bool(home)}
        elif u.path == "/fast":                                # work out this song's FAST voice timing next (a test by hand)
            base = q.get("file", [""])[0]
            c = cached(base)
            ok = bool(c) and base in STATE["files"] and is_video_name(base)
            if ok:
                if c.pop("fa", None) is not None:
                    with open(cache_path(base), "w", encoding="utf-8") as f:
                        json.dump(c, f)
                fast_seen(base, forget=True)
                FA["off"], FA["wait"], FA["streak"] = "", 0, 0
                FA_FIRST.append(base)
            body = {"ok": ok, "file": base, "note": "next in line for fast voice timing; see /status?voice=1 (voice.fast)" if ok else "no such sing-along"}
        elif u.path == "/borrow":                              # try borrowing this song's words again next / &undo=1: put the old words back
            base = q.get("file", [""])[0]
            c = raw_cached(base)
            ok = bool(c) and base in STATE["files"] and is_video_name(base)
            if ok and q.get("undo", [""])[0]:
                ok = borrow_undo(base)
                body = {"ok": ok, "file": base, "note": "the old words are back" if ok else "nothing saved to put back"}
            else:
                if ok:
                    if c.pop("bw", None) is not None:
                        with open(cache_path(base), "w", encoding="utf-8") as f:
                            json.dump(c, f)
                    BW_SEEN.pop(base, None)
                    BW["wait"] = 0
                    BW_FIRST.append(base)
                body = {"ok": ok, "file": base, "note": "next in line for borrowed words (only if it fails its report card); see /status?grades=1 (voice.borrow)" if ok else "no such sing-along"}
        elif u.path == "/voice":                               # work out this song's voice timing next (a test by hand)
            base = q.get("file", [""])[0]
            c = cached(base)
            ok = bool(c) and base in STATE["files"] and is_video_name(base)
            if ok:
                if c.get("va"):
                    c.pop("va")
                    with open(cache_path(base), "w", encoding="utf-8") as f:
                        json.dump(c, f)
                VA_SKIP.discard(base)
                VA_SEEN.pop(base, None)
                VA_HAND.add(base)                              # by hand: the slow way does it whatever "voice_slow" says
                VA["off"] = ""
                VA_FIRST.append(base)
            body = {"ok": ok, "va": (c or {}).get("va") if not ok else None}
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
    if len(sys.argv) > 3 and sys.argv[1] == "--listen":       # its own program: prints [[time, word], ...] on the last line
        with open(sys.argv[3], encoding="utf-8") as f:
            lrc = json.load(f)
        print(json.dumps(listen(sys.argv[2], [w for _, x in lrc for w in norm(x).split()])))
        return
    if len(sys.argv) > 2 and sys.argv[1] == "--scan":
        print(json.dumps(scan(sys.argv[2], float(CFG["align_secs"])), indent=1))
        return
    review_note("load")                                       # last night's tally, for the phone app
    threading.Thread(target=watcher, daemon=True).start()
    threading.Thread(target=worker, daemon=True).start()
    log(f"word finder on port {CFG['port']} (ffmpeg: {FFMPEG}, tesseract: {TESS})")
    ThreadingHTTPServer(("0.0.0.0", int(CFG["port"])), H).serve_forever()


if __name__ == "__main__":
    main()
