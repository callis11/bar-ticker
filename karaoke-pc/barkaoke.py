#!/usr/bin/env python3
"""Bar Karaoke: the karaoke PC's own player (replaces PiKaraoke). Our code, run from the ticker app.

- Search YouTube for a song as a KARAOKE version or the real MUSIC VIDEO (yt-dlp), ranked so real karaoke channels /
  official videos come first; songs already on the PC come first of all.
- Download (yt-dlp, 720p mp4 so the PC plays it smoothly), keep the line, and play it full screen on the TV
  (tv.html in a kiosk browser). Between songs the TV shows who's up next.
- Every song can be switched between its karaoke version and its music video; the other version is fetched in the
  background so the switch is quick, and it picks up at the same spot.
- Talks the same language as PiKaraoke (/now_playing, /get_queue, /skip, /pause, /volume...) so the ticker and the
  word finder keep working, plus its own /api/... for search, adding songs and switching versions.

Runs on the karaoke PC: python barkaoke.py   (settings in barkaoke.json next to it: port, songs folder, tools)
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

HIDE = 0x08000000 if os.name == "nt" else 0          # CREATE_NO_WINDOW: yt-dlp / ffmpeg never pop a black window on the TV
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = {
    "port": 5555,                                              # same port PiKaraoke used: the ticker already points here
    "songs": os.path.join(os.path.expanduser("~"), "karaoke-songs"),
    "ytdlp": "", "ffmpeg": "", "browser": "",
    "open_tv": True,                                           # open the TV screen in a full-screen browser at start
    "intro_secs": 8,
    "fix_first": True,                                         # a sing-along with failing words is fixed before it plays, like a new song
    "fix_wait": 420,                                           # ...but it's held this long at most
    "words_wait": 120,                                         # up to this long on the "up next" card while the words get lined up                                           # the "up next" card between songs
    "height": 720,                                             # video size to download (the PC plays 720p smoothly)
}
try:
    with open(os.path.join(HERE, "barkaoke.json"), encoding="utf-8") as f:
        CFG.update(json.load(f))
except Exception:
    pass


def tool(name, extra=()):
    if CFG.get(name):
        return CFG[name]
    for c in extra:
        if c and os.path.exists(c):
            return c
    return shutil.which(name) or name


BIN = r"C:\ProgramData\karaoke\bin"
YTDLP = tool("ytdlp", [os.path.join(BIN, "yt-dlp.exe")]) if os.name == "nt" else tool("ytdlp", [shutil.which("yt-dlp") or ""])
FFMPEG = tool("ffmpeg")
os.environ["PATH"] = BIN + os.pathsep + os.path.dirname(FFMPEG) + os.pathsep + os.environ.get("PATH", "")
os.makedirs(CFG["songs"], exist_ok=True)
LIB_FILE = os.path.join(CFG["songs"], "library.json")


for _s in (sys.stdout, sys.stderr):                 # the log file is opened in Windows' own encoding, which has no emoji:
    try:                                             # a title like "\U0001f3a4 Karaoke ..." must print as "?", not raise
        _s.reconfigure(errors="replace")
    except Exception:
        pass


def log(*a):
    """Never raises. (Dec 11: an emoji in a song title raised here inside the download loop's own error handler and
    killed the background download thread for the night.)"""
    try:
        print(time.strftime("%H:%M:%S"), *a, file=sys.stderr, flush=True)
    except Exception:
        try:
            print(time.strftime("%H:%M:%S"), *(str(x).encode("ascii", "replace").decode() for x in a), file=sys.stderr, flush=True)
        except Exception:
            pass


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' ]+", " ", (s or "").lower())).strip()


NOISE = re.compile(r"[\(\[][^)\]]*(karaoke|instrumental|lyrics?|official|video|audio|hd|4k|remaster\w*|version|with vocals|sing ?along|backing track|in the style of)[^)\]]*[\)\]]", re.I)


def song_name(title):
    """'Journey - Don't Stop Believin' (Official Karaoke Version) | Sing King' -> "Journey - Don't Stop Believin'"."""
    words = lambda t: re.sub(r"\s+", " ", re.sub(r"\b(karaoke|official music video|official video|lyric video|lyrics)\b", "", t, flags=re.I)).strip(" -–—|:")
    for part in re.split(r"\s+[|│]\s+", NOISE.sub("", title or "")):
        if words(part):                                       # "Karaoke | Pour Me A Drink ...": the first part that says
            return words(part)                                # anything (it used to come out as "", see have_song)
    return ""


KARAOKE_CHANNELS = ("sing king", "karafun", "stingray karaoke", "the karaoke channel", "karaoke version", "party tyme",
                    "cc karaoke", "zzang karaoke", "karaokey", "sunfly", "musisi karaoke", "karaoke hits", "singsong")


# Which video a sing along uses, best first (Andrew's order):
#   1. the artist's VEVO upload   2. the official video on the artist's or label's own channel   3. their official
#   audio / album upload   4. a concert / live / TV performance   5. an acoustic version   6. a cover (a different
#   singer, and the hardest to line the words up with)
# ...unless the search itself says "cover", "live"/"concert" or "acoustic": then that kind comes first.
# NEVER: "unofficial" and fan videos, dance and drone videos, kids' channels, remixes and sped-up takes.
# Only 1 and 2 are ever fetched ahead of time.
NEVER_RECORD = re.compile(
    r"unofficial|fan[- ]?made|\btribute\b|\breaction\b|\bdance (video|version|cover|practice|challenge|tutorial|choreo\w*)\b|\bchoreograph\w*|\bdrone\b|\bkids? songs?\b|\bfor kids\b|\bkidz\b"
    r"|\b(8d|slowed|sped up|nightcore|remix|mashup|instrumental|tutorial)\b", re.I)
COVER = re.compile(r"[\(\[][^)\]]*\bcover\b|\bcover (by|version|song)\b|\bcover\s*$|\bcovers?\s*[-|]|\bcovered by\b", re.I)
LIVE_TAKE = re.compile(
    r"live\s*@|[\(\[]\s*live\b|\blive\s*[\)\]]|\blive (at|from|in|on|version|performance)\b|-\s*live\s*$|\bperformance\b|\bsessions?\b"
    r"|\b(stadium|arena|amphitheat\w+|concert|festival|finale|tour)\b|tiny desk|opry"
    r"|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\.? \d{1,2},? ?(19|20)\d\d|\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b", re.I)
ACOUSTIC = re.compile(r"\bacoustic\b|\bunplugged\b|\bstripped\b", re.I)
ASKS = {"acoustic": ("acoustic", "unplugged", "stripped"), "live": ("live", "concert"), "cover": ("cover",)}


ODD_KARAOKE = re.compile(r"\b(ukulele|piano|acoustic|unplugged|stripped|guitar only|acoustic guitar|slow(?:ed)? version|lower key|higher key|key of [a-g]\b"
                         r"|[+-]\d ?(?:key|semitones?)|melody|guide melody|instrumental only|music box|lullaby|8.?bit|nightcore|sped up|reverb)\b", re.I)


# Somebody else singing the song: TV talent shows and "<person> sings "Song" by <the artist>" uploads. These slip past
# the cover check (nobody writes "cover" on them) and past the live check's low score when nothing else is on the PC.
SOMEONE_ELSE = re.compile(
    r"\bthe voice\b\s*(\||:|-|top|season|\d|uk|australia|kids|usa|blind|battles?|knockouts?|finale|live|playoffs?)|american idol|got talent"
    r"|\bx factor\b|\bagt\b|\bbgt\b|blind auditions?|\bauditions?\b|\bknockouts?\b|battle rounds?"
    r"|\btop \d{1,2}\b\s*\||\|\s*(nbc|abc|cbs|fox|itv)\b|has everyone on their feet|\bcontestant\b|\bcoach(es)?\b"
    r"|\b(sings|covers)\s+[\"“‘']|[\"“”'‘’][^\"“”]{2,60}[\"“”'‘’]\s+by\s+\w", re.I)
SHOW_CHANNELS = ("the voice", "american idol", "got talent", "talent recap", "x factor", "nbc", "abc")


def someone_else(title, channel=""):
    """True when this upload is another person singing the song (a talent show, a "Song" by Artist performance)."""
    ch = (channel or "").strip().lower()
    if ch.endswith("vevo") or ch.endswith(" - topic"):        # the label's own upload is the record, whatever the title says
        return False
    return bool(SOMEONE_ELSE.search(title or "")) or ch in SHOW_CHANNELS


def other_take(title):
    """"acoustic" / "live" / "cover" / "" for a title (the first that fits)."""
    t = title or ""
    return "acoustic" if ACOUSTIC.search(t) else "live" if LIVE_TAKE.search(t) else "cover" if COVER.search(t) else ""


def never(title, q=""):
    """A fan video, remix, tutorial...: never the record. Unless the word that says so is in the song that was asked
    for ("Ignition (Remix)", "Tribute")."""
    asked = set(norm(q).split())
    for m in NEVER_RECORD.finditer(title or ""):
        w = norm(m.group(0)).split()
        if not w or not all(x in asked for x in w):
            return True
    return False


def not_the_record(title):
    """Not the record at all, or another take of it (cover, concert, acoustic)."""
    return bool(NEVER_RECORD.search(title or "")) or bool(other_take(title))


# record labels that post their artists' real videos under the label's own name ("RHINO" has The B-52's - Love Shack)
LABELS = re.compile(r"^\s*(rhino|atlantic|warner|sony|universal|umg|capitol|interscope|columbia|republic|big machine|island|rca|"
                    r"epic|def jam|motown|geffen|polydor|parlophone|emi|elektra|mercury|arista|bmg|legacy|big loud|broken bow|"
                    r"curb|mca|sub pop|roadrunner|fueled by ramen|hollywood)"
                    r"(\s+(records?|music|recordings|nashville|entertainment|group|label group|music group))*\s*$")   # the whole name, not a word in it
OWN_TAILS = ("music", "tv", "band", "channel", "hq", "online", "videos", "video", "live", "vevo", "official", "theband", "musicvideos")


def trusted_channel(title, channel, q=""):
    """The artist's own channel, their label, VEVO, or YouTube's album upload ("Topic"). The artist's own channel
    is one whose name is in the video's title or in what was searched for ("Burn It Down (Radio Edit)" on the
    channel "Parker McCollum", found by searching "parker mccollum burn it down")."""
    t, ch = (title or "").lower(), (channel or "").lower()
    if not ch:
        return False
    own = norm(ch.replace("vevo", "")).replace(" ", "").replace("'", "")
    flat = lambda x: norm(x).replace(" ", "").replace("'", "")
    if ch.endswith(" - topic") or ch.endswith("vevo") or "official" in ch or "records" in ch or LABELS.search(ch):
        return True
    if len(own) >= 3 and (own in flat(t) or own in flat(q)):
        return True
    # "TheKillersMusic", "ColdplayTV", "Bryan Adams Music": the artist's name with a word stuck on (the artist is what
    # the title says before " - "). Not a fan, lyrics, tribute, cover or karaoke channel with the name in it.
    artist = flat(re.split(r"\s+[-–—]\s+", t)[0]) if re.search(r"\s[-–—]\s", t) else ""
    return bool(len(artist) >= 4 and own.startswith(artist) and own[len(artist):] in OWN_TAILS)


def rank(r, kind, q=""):
    t, ch = (r.get("title") or "").lower(), (r.get("channel") or "").lower()
    sc = 0.0
    if kind == "karaoke":                                       # the music, the words, the singer carries it
        sc += 4 if any(k in ch for k in KARAOKE_CHANNELS) else 0
        sc += 2 if "karaoke" in t else -3
        sc -= 2 if re.search(r"\b(with lyrics|lyric video|cover|live|reaction|tutorial|duet with me|male key|female key)\b", t) else 0
        sc -= 3 if re.search(r"\b(with (lead )?vocals?|lead vocal|full vocals?|original vocals?)\b", t) else 0   # light backing vocals are fine
        odd = ODD_KARAOKE.findall(t)                            # not the record's own sound: only when that's what was asked for
        sc -= 6 if odd and not any(w in norm(q).split() for o in odd for w in norm(o).split()) else 0
    else:                                                       # sing along: the real song; our words go on top
        topic = ch.endswith(" - topic")                         # YouTube's album-cover upload of the record
        trusted = trusted_channel(t, ch, q) or "music" == ch[-5:] and norm(ch[:-5]) in norm(t)
        take, asked = other_take(t), norm(q).split()
        if never(t, q):
            sc = -10.0                                          # fan video, dance video, remix...: never
        elif someone_else(t, ch):                               # a talent show, somebody else singing it: last of all,
            sc = 13.0 if "cover" in asked[-2:] else 0.5         # unless a cover is what was asked for
        elif take:                                              # concert 3, acoustic 2, cover 1; first when asked for
            said = asked if take == "acoustic" else asked[-2:]   # "... live" at the end asks for it; "Live Like You Were Dying" doesn't
            sc = 13.0 if any(w in said for w in ASKS[take]) else {"live": 3.0, "acoustic": 2.0, "cover": 1.0}[take]
            sc += 0.5 if trusted else 0
        elif ch.endswith("vevo"):
            sc = 12.0                                           # 1. VEVO
        elif trusted:                                           # 2. the artist's or label's own channel
            sc = 7.0 if topic or re.search(r"official (audio|visuali[sz]er)|\baudio\b|visuali[sz]er", t) else 9.0
        else:                                                   # a stranger's upload ("official video" is easy to type)
            sc = 5.0 if "official" in t and "video" in t else 4.0
            words = re.sub(r"[\(\[].*?[\)\]]", " ", t).split()
            sc -= 4 if len(words) > 9 else 0                   # "Song - Artist A heartfelt and introspective song"
        if sc > 0:
            sc -= 6 if "karaoke" in t else 0
            sc -= 4 if re.search(r"\b(lyrics?|lyric video)\b", t) else 0   # words already on it: ours would double up
    d = r.get("duration") or 0
    sc -= 3 if d and (d < 90 or d > 600) else 0                  # shorts and hour-long mixes
    return sc


def pc_version():
    """The update number this PC is on (apply.ps1 saves it next to the player)."""
    try:
        with open(os.path.join(HERE, "version.txt"), encoding="utf-8-sig") as f:
            return f.read().strip()[:8] or "?"
    except Exception:
        return "?"


# ---------------- library: songs already on the PC ----------------
LOCK = threading.RLock()
try:
    with open(LIB_FILE, encoding="utf-8") as f:
        LIB = json.load(f)                                     # "ytid": {title, channel, kind, dur, file, added}
except Exception:
    LIB = {}


def scan_library():
    """Songs in the folder that the library doesn't list (copied from the old PC, or a library.json that got
    overwritten): add them back. Files are "Title---youtubeid.mp4" in a "karaoke" or "video" folder."""
    added = 0
    with LOCK:
        for kind in ("karaoke", "video", ""):                 # "": loose in the main folder (kind from the title)
            folder = os.path.join(CFG["songs"], kind) if kind else CFG["songs"]
            if not os.path.isdir(folder):
                continue
            for fn in os.listdir(folder):
                m = re.match(r"(.+)---([\w-]{6,})\.(mp4|mkv|webm)$", fn)
                if not m:
                    continue
                title, yt = m.group(1).strip(), m.group(2)
                path = os.path.join(folder, fn)
                x = LIB.get(yt)
                if x and x.get("file") and os.path.exists(x["file"]):
                    continue
                if x:
                    x["file"] = path                          # moved: just fix where it is
                else:
                    k = kind or ("karaoke" if "karaoke" in title.lower() else "video")
                    LIB[yt] = {"title": title, "channel": "", "kind": k, "dur": 0, "file": path, "added": os.path.getmtime(path)}
                added += 1
        if added:
            save_lib()
    if added:
        log("library: found", added, "songs in the folder")
    return added


def save_lib():
    with LOCK:
        tmp = LIB_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(LIB, f)
        os.replace(tmp, LIB_FILE)


def have(yt):
    x = LIB.get(yt)
    return x if x and x.get("file") and os.path.exists(x["file"]) else None


def search(q, kind):
    """Songs for a search: on the PC already first, then YouTube, best match first."""
    kind = "video" if kind == "video" else "karaoke"
    want = norm(q)
    local = [dict(v, yt=k, have=True, score=10.0) for k, v in LIB.items()
             if v.get("kind") == kind and want and all(w in norm(v.get("title")) for w in want.split()) and have(k)
             and k not in TRIES.get("_wrong", [])][:8]
    asks_cover = "cover" in want.split()[-2:]
    for r in local:                                           # a copy on the PC isn't good just because it's here
        if kind == "video" and not asks_cover and (someone_else(r.get("title"), r.get("channel")) or never(r.get("title"), q) or COVER.search(r.get("title") or "")):
            r["score"], r["other"] = 0.5, True                # somebody else singing: after everything YouTube has
        elif WORDS_OK["ok"].get(r["yt"]):
            r["score"] = 11.0                                 # words checked: before a copy that isn't
        if r["yt"] in TRIES.get("_chosen", []):
            r["score"], r["chosen"] = 20.0, True              # the owner said "this version": always first
            r.pop("other", None)
    local.sort(key=lambda r: -r["score"])
    poor = [r for r in local if r["score"] < 1]
    local = [r for r in local if r["score"] >= 1][:5]
    # sing along: the music video first; no good video -> the official audio (album cover) or what YouTube has
    queries = [f"{q} karaoke"] if kind == "karaoke" else [f"{q} official music video", f"{q} official audio"]
    out = ""
    for query in queries:
        try:
            out += subprocess.run([YTDLP, "-j", "--flat-playlist", "--no-warnings", f"ytsearch10:{query}"],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                                  **({"creationflags": HIDE} if HIDE else {})).stdout
        except Exception as e:
            log("search failed:", e)
    found = []
    for line in out.splitlines():
        try:
            j = json.loads(line)
        except ValueError:
            continue
        if not j.get("id") or not j.get("title") or j["id"] in TRIES.get("_wrong", []):
            continue                                          # ("wrong version", said the owner: never offered again)
        r = {"yt": j["id"], "title": j["title"], "channel": j.get("channel") or j.get("uploader") or "",
             "dur": int(j.get("duration") or 0), "kind": kind, "have": bool(have(j["id"])),
             "thumb": f"https://i.ytimg.com/vi/{j['id']}/mqdefault.jpg"}
        r["score"] = rank({"title": r["title"], "channel": r["channel"], "duration": r["dur"]}, kind, q)
        r["trusted"] = kind != "video" or (trusted_channel(r["title"], r["channel"], q) and not never(r["title"], q) and not other_take(r["title"])
                                           and not someone_else(r["title"], r["channel"]))
        if kind == "video" and someone_else(r["title"], r["channel"]):
            r["other"] = True
        qw = [w for w in want.split() if len(w) > 2]          # the song and artist asked for must be in it
        if qw:
            hit = sum(w in norm(r["title"] + " " + r["channel"]) for w in qw) / len(qw)
            r["score"] += 2 if hit == 1 else -4 if hit < 0.6 else 0
        if r["yt"] in TRIES.get("_chosen", []) and r["score"] > -3:
            r["score"], r["chosen"] = 20.0, True
        found.append(r)
    uniq = {}
    for r in found:
        uniq.setdefault(r["yt"], r)
    found = list(uniq.values())
    found.sort(key=lambda r: -r["score"])                     # stable: YouTube's order breaks ties
    seen = {r["yt"] for r in local + poor}
    res = local + [r for r in found if r["yt"] not in seen and r["score"] > -3][:10] + poor[:2]
    wait = dl_backlog() + dl_avg()
    for r in res:
        r.setdefault("thumb", f"https://i.ytimg.com/vi/{r['yt']}/mqdefault.jpg")
        r["song"] = song_name(r["title"])
        if r.get("have") and r["yt"] in WORDS_OK["ok"]:       # already on the PC: are its words good to go?
            r["words"] = WORDS_OK["ok"][r["yt"]]
        r["ready_in"] = 0 if r.get("have") else int(round(wait))
    return res


# ---------------- the line ----------------
STATE = {"queue": [], "now": None, "volume": 0.8, "seq": 0, "cmd": None,      # now: entry being played (or in its intro)
         "player": {"pos": 0.0, "paused": False, "at": 0.0, "id": None, "dur": 0.0}, "history": []}


def new_entry(who, yt, title, kind, channel="", dur=0):
    return {"id": uuid.uuid4().hex[:10], "who": (who or "").strip()[:30] or "Guest", "yt": yt, "title": title,
            "song": song_name(title), "kind": kind, "channel": channel, "dur": dur, "added": time.time(),
            "alt": None, "alt_kind": "video" if kind == "karaoke" else "karaoke", "status": "ready" if have(yt) else "getting",
            "progress": 0.0, "err": ""}


def add(who, yt, title, kind, channel="", dur=0):
    if not re.match(r"^[\w-]{6,20}$", yt or ""):
        raise ValueError("That's not a song I can get")
    e = new_entry(who, yt, title, "video" if kind == "video" else "karaoke", channel, dur)
    with LOCK:
        STATE["queue"].append(e)
    DL.want(yt, title, e["kind"], channel, dur)
    threading.Thread(target=find_alt, args=(e,), daemon=True).start()
    return e


def find_alt(e):
    """Line up the other version of this song (music video <-> karaoke) in the background, so a switch is quick."""
    try:
        res = [r for r in search(e["song"], e["alt_kind"]) if r["score"] >= 0 and r.get("trusted", True) and r["yt"] not in TRIES.get("_retired", [])]
        if res:
            e["alt"] = res[0]["yt"]
            # a sing along's karaoke version carries its timing and fill: get it right after the guest's video, not later
            DL.want(res[0]["yt"], res[0]["title"], e["alt_kind"], res[0]["channel"], res[0]["dur"], low=e["alt_kind"] != "karaoke")
    except Exception as ex:
        log("alt search failed:", ex)


def entry_file(e):
    x = have(e["yt"])
    return x["file"] if x else None


def public(e, tl=None):
    if not e:
        return None
    x = have(e["yt"]) or {}
    r_, w_, s_ = (tl or {}).get(e["id"], (None, None, None))
    return {"id": e["id"], "who": e["who"], "title": e["title"], "song": e["song"], "kind": e["kind"], "yt": e["yt"],
            "status": e["status"], "progress": round(e.get("progress", 0)), "err": e.get("err", ""),
            "dur": x.get("dur") or e.get("dur") or 0, "alt_ready": bool(e.get("alt") and have(e["alt"])),
            "switching": bool(e.get("switch_to")), "file": x.get("file", ""),
            "ready_in": secs(r_), "words_in": secs(w_), "starts_in": secs(s_)}


# ---------------- how long until each song is ready / starts ----------------
DL_TIMES = []                                                 # seconds the last downloads took
WF = {"at": 0, "st": {}}                                      # the word finder's /status, refreshed every few seconds


WORDS_OK = {"at": 0, "ok": {}}                                # {youtube id: 1 words good to go / 0 not yet}, from the word finder


def word_finder_loop():
    while True:
        try:
            with urllib.request.urlopen("http://127.0.0.1:5556/status", timeout=3) as r:
                WF.update(st=json.loads(r.read() or b"{}"), at=time.time())
        except Exception:
            WF["st"] = {}
        if time.time() - WORDS_OK["at"] > 90:
            WORDS_OK["at"] = time.time()
            try:
                with urllib.request.urlopen("http://127.0.0.1:5556/ok", timeout=20) as r:
                    WORDS_OK["ok"] = json.loads(r.read() or b"{}")
            except Exception:
                pass
        time.sleep(4)


def needs_fix(e):
    """True for a sing-along whose words fail their grade and that voice timing can still fix: it's treated like a
    brand-new song (held until its words are right), not played with words everyone can see are off."""
    if not e or not CFG.get("fix_first", True) or e.get("kind") != "video" or e.get("no_fix") or time.time() - WF["at"] > 15:
        return False
    return e.get("yt") in ((WF["st"] or {}).get("fixable") or ())


def words_pending(e):
    """True while the word finder is still lining up this song's words (it's in its line or working on it), or while
    it's fixing words that failed their grade."""
    if not e or time.time() - WF["at"] > 15:                  # word finder not answering: don't wait on it
        return False
    base = os.path.basename(entry_file(e) or "")
    return ((WF["st"] or {}).get("files") or {}).get(base) in ("queued", "working") or needs_fix(e)


def words_eta(e):
    """About how many seconds until the word finder has this song's words (its line, then its average time)."""
    st = WF["st"] or {}
    if needs_fix(e):                                          # voice timing: about five minutes a song on this PC
        return float(st.get("voice_secs") or 300)
    avg = float(st.get("avg_video" if e.get("kind") == "video" else "avg_karaoke") or st.get("avg") or 60)
    base = os.path.basename(entry_file(e) or "")
    state = (st.get("files") or {}).get(base)
    if state == "working":
        return max(5.0, avg - float(st.get("busy_for") or 0))
    ahead = sum(1 for f in (st.get("order") or []) if f != base and (st.get("files") or {}).get(f) in ("queued", "working"))
    return max(5.0, avg * (ahead + 1))


def dl_avg():
    t = sorted(DL_TIMES)
    return t[len(t) // 2] if t else 45.0


def dl_backlog():
    """Seconds until a new download could start (what's getting now, plus what's waiting ahead of it)."""
    a, wait = DL.active, 0.0
    if a and not a.get("low"):
        wait += max(3.0, a.get("eta") or 0, dl_avg() - (time.time() - a.get("t0", time.time())))
    wait += dl_avg() * sum(1 for j in DL.jobs if j["status"] == "waiting" and not j["low"])
    return wait


def timeline():
    """{entry id: (ready_in, words_in, starts_in)} in seconds; None where we can't tell. Call with LOCK held."""
    avg_dl, out = dl_avg(), {}
    ready_at, t = {}, 0.0
    a = DL.active
    if a:
        t = max(3.0, a.get("eta") or 0, avg_dl - (time.time() - a.get("t0", time.time())))
        ready_at[a["yt"]] = t
    for j in sorted([j for j in DL.jobs if j["status"] == "waiting"], key=lambda j: j["low"]):
        t += avg_dl
        ready_at.setdefault(j["yt"], t)
    wf = WF["st"] or {}
    wavg = float(wf.get("avg") or 90)
    files, order = wf.get("files") or {}, wf.get("order") or []
    kavg = lambda k: float(wf.get("avg_video" if k == "video" else "avg_karaoke") or wavg)
    busy_left = max(5.0, wavg - float(wf.get("busy_for") or 0)) if wf.get("busy") else 0.0
    intro = float(CFG["intro_secs"])
    now = STATE["now"]
    clock = 0.0
    if now:
        d = float((have(now["yt"]) or {}).get("dur") or now.get("dur") or 210)
        if now.get("phase") == "intro":
            clock = max(0.0, intro - (time.time() - now.get("phase_at", 0))) + d
        else:
            clock = max(0.0, d - player_pos())
    for e in STATE["queue"]:
        x = have(e["yt"])
        ready = 0.0 if x else ready_at.get(e["yt"])
        if e["status"] == "failed":
            ready = None
        words = None
        if x:
            base = os.path.basename(x["file"])
            st = files.get(base)
            if st == "ready":
                words = 0.0
            elif st == "working":
                words = busy_left
            elif st == "queued":
                words = busy_left + wavg * order.index(base) + kavg(e["kind"]) if base in order else busy_left + kavg(e["kind"])
        elif ready is not None and wf:
            words = ready + kavg(e["kind"])
        start = max(clock, ready if ready is not None else clock)
        out[e["id"]] = (ready, words, start + intro)
        clock = start + intro + float((x or {}).get("dur") or e.get("dur") or 210)
    return out


def secs(v):
    return None if v is None else int(round(v))


# ---------------- downloads ----------------
class Downloader:
    def __init__(self):
        self.jobs = []                                        # {yt,title,kind,channel,dur,low,status,progress,err}
        self.running = []                                     # being fetched right now
        # two lanes: one takes anything, one only guests' songs -- so a guest never waits behind a background download
        threading.Thread(target=self.loop, daemon=True).start()
        threading.Thread(target=self.loop, args=(True,), daemon=True).start()

    @property
    def active(self):
        """The download a guest is waiting on (else the background one), for the countdowns."""
        r = list(self.running)
        return next((j for j in r if not j["low"]), r[0] if r else None)

    def want(self, yt, title, kind, channel="", dur=0, low=False):
        if have(yt):
            self.done_one(yt)
            return
        with LOCK:
            j = next((j for j in self.jobs if j["yt"] == yt), None)
            if j:
                if not low and j["low"]:
                    j["low"] = False                          # someone wants it now: jump ahead of background fetches
                return
            self.jobs.append({"yt": yt, "title": title, "kind": kind, "channel": channel, "dur": dur, "low": low,
                              "status": "waiting", "progress": 0.0, "err": ""})

    def status(self):
        """PiKaraoke's /queue/downloads: guests' songs still being fetched (background versions left out)."""
        def info(j):
            return {"title": j["title"], "user": next((e["who"] for e in STATE["queue"] if e["yt"] == j["yt"]), ""),
                    "progress": round(j["progress"])}
        with LOCK:
            act = self.active if self.active and not self.active["low"] else None
            pend = [info(j) for j in self.jobs if not j["low"] and j is not act]
        return {"active": info(act) if act else None, "pending": pend, "errors": []}

    def loop(self, guests_only=False):
        while True:
            try:
                self.one(guests_only)
            except Exception as ex:                            # whatever happens, this thread keeps going:
                log("download loop:", repr(ex)[:200])          # without it nothing is fetched until the player restarts
                time.sleep(2)

    def one(self, guests_only=False):
        if True:
            with LOCK:
                todo = sorted([j for j in self.jobs if j["status"] == "waiting" and not (guests_only and j["low"])], key=lambda j: j["low"])
                j = todo[0] if todo else None
                if j and j["low"] and free_gb() < MIN_FREE_GB:  # disk getting full: drop the background ones
                    self.jobs = [x for x in self.jobs if not (x["low"] and x["status"] == "waiting")]
                    log(f"disk low ({free_gb():.1f} GB): background downloads dropped")
                    j = None
                if j:
                    j["status"] = "getting"
                    self.running.append(j)
            if not j:
                time.sleep(0.25 if guests_only else 1)
                return
            try:
                j["t0"] = time.time()
                was_low = j["low"]
                self.fetch(j)
                if not was_low:                                # guests' songs only: background ones go slowly on purpose
                    DL_TIMES.append(time.time() - j["t0"])     # how long a song takes to get on this PC
                    del DL_TIMES[:-12]
                with LOCK:
                    self.jobs.remove(j)
                self.done_one(j["yt"])
            except Exception as ex:
                log("download failed:", j["title"], ex)
                with LOCK:
                    if j in self.jobs:
                        self.jobs.remove(j)
                    for e in STATE["queue"]:
                        if e["yt"] == j["yt"]:
                            e["status"], e["err"] = "failed", "Couldn't get this one. Try another version."
            finally:
                with LOCK:
                    if j in self.running:
                        self.running.remove(j)

    def fetch(self, j):
        t_dl = time.time()
        folder = os.path.join(CFG["songs"], j["kind"])
        os.makedirs(folder, exist_ok=True)
        safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", j["title"])[:90].strip() or j["yt"]
        out = os.path.join(folder, f"{safe}---{j['yt']}.%(ext)s")   # "Title---id.mp4": the word finder reads the title
        h = int(CFG["height"])
        fmt = (f"bv*[height<={h}][vcodec^=avc1]+ba[ext=m4a]/b[height<={h}][ext=mp4]/bv*[height<={h}]+ba/b[height<={h}]/b")
        cmd = [YTDLP, "--no-playlist", "--newline", "--no-warnings", "-f", fmt, "--merge-output-format", "mp4"] + \
              ([] if j.get("low") else ["-N", "4"]) + [                     # a guest's song: 4 pieces at once, faster
               "--ffmpeg-location", FFMPEG, "-o", out, "https://www.youtube.com/watch?v=" + j["yt"]]
        kw = {"creationflags": HIDE | (0x40 if j.get("low") else 0)} if os.name == "nt" else {}   # hidden; background ones at idle priority,
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,   # same as the word finder
                             encoding="utf-8", errors="replace", **kw)
        for line in p.stdout:
            m = re.search(r"\[download\]\s+([\d.]+)%", line)
            e_ = re.search(r"ETA\s+(?:(\d+):)?(\d+):(\d+)", line)
            if e_:
                j["eta"] = int(e_.group(1) or 0) * 3600 + int(e_.group(2)) * 60 + int(e_.group(3))
            if m:
                j["progress"] = float(m.group(1))
                for e in STATE["queue"]:
                    if e["yt"] == j["yt"]:
                        e["progress"] = j["progress"]
        if p.wait() != 0:
            raise RuntimeError("yt-dlp exit %s" % p.returncode)
        hits = [f for f in os.listdir(folder) if f.endswith(f"---{j['yt']}.mp4")]
        if not hits:
            raise RuntimeError("no mp4 came out")
        with LOCK:
            LIB[j["yt"]] = {"title": j["title"], "channel": j["channel"], "kind": j["kind"], "dur": j["dur"],
                            "file": os.path.join(folder, hits[0]), "added": time.time(),
                            "dl_secs": round(time.time() - t_dl, 1),     # for the song's report card (speed)
                            "auto": bool(j.get("low"))}                   # fetched ahead of time (not a guest's own pick)
            save_lib()
        log("got", j["title"])

    def done_one(self, yt):
        with LOCK:
            for e in STATE["queue"] + ([STATE["now"]] if STATE["now"] else []):
                if e["yt"] == yt and e["status"] != "ready":
                    e["status"], e["progress"] = "ready", 100.0
                if e.get("switch_to") == yt:                  # a switch was waiting for this version: do it now
                    do_switch(e)


DL = Downloader()


# ---------------- getting popular songs ready ahead of time ----------------
PREP = {"running": False, "at": None, "asked": 0, "queued": 0, "done": 0, "now": "", "missed": []}
MIN_FREE_GB = 5.0                                             # background downloads stop when the disk gets this low


TRIES_FILE = os.path.join(CFG["songs"], "tries.json")        # song -> YouTube ids already tried for it
try:
    with open(TRIES_FILE, encoding="utf-8") as f:
        TRIES = json.load(f)
except Exception:
    TRIES = {}


def yt_of(base):
    m = re.search(r"---([\w-]{6,})\.\w+$", base or "")
    return m.group(1) if m else None


def better_version(base, kind):
    """The word finder graded this song poorly even after a careful look: fetch the next-best version of it from a
    different upload (in the background), so it can try that one. Returns the new YouTube id or None."""
    yt = yt_of(base)
    title = (LIB.get(yt) or {}).get("title") or re.sub(r"---[\w-]{6,}\.\w+$", "", base)
    name = song_name(title)
    key = norm(name)
    tried = set(TRIES.get(key, [])) | set(TRIES.get("_retired", [])) | {y for y, v in LIB.items() if v.get("kind") == kind and norm(song_name(v.get("title"))) == key}
    if yt:
        tried.add(yt)
    res = [r for r in search(name, kind) if r["yt"] not in tried and not r.get("have") and r["score"] >= 0 and r.get("trusted", True)]
    TRIES[key] = sorted(tried | ({res[0]["yt"]} if res else set()))
    with open(TRIES_FILE, "w", encoding="utf-8") as f:
        json.dump(TRIES, f)
    if not res:
        return None
    r = res[0]
    DL.want(r["yt"], r["title"], kind, r.get("channel", ""), r.get("dur", 0), low=True)
    log(f"better: trying another {kind} upload of {name}: {r['title']}")
    return r["yt"]


def purge_junk():
    """Sing-along videos picked before the stricter check (stock footage, fan uploads): move them out."""
    for yt, x in list(LIB.items()):
        if x.get("kind") != "video":
            continue
        if someone_else(x.get("title"), x.get("channel")) and not x.get("asked_cover"):
            if retire(x.get("file") or ""):                   # a talent show contestant: nobody means to pick these
                log("somebody else singing it, retired:", x["title"], "/", x.get("channel"))
            continue
        if x.get("auto") is False or yt in TRIES.get("_chosen", []):
            continue                                          # a guest picked this one on purpose: it stays
        stranger = not trusted_channel(x.get("title"), x.get("channel"))
        if NEVER_RECORD.search(x.get("title") or "") or (other_take(x.get("title")) and stranger) or (x.get("channel") and rank({"title": x["title"], "channel": x["channel"], "duration": x.get("dur")}, "video") <= -3):
            if retire(x.get("file") or ""):
                log("junk upload retired:", x["title"], "/", x["channel"])


def retire(base):
    """A worse version of a song we now have a better one of: move it out of the way (kept in 'retired', not deleted)."""
    yt = yt_of(base)
    x = LIB.get(yt) if yt else None
    if not x or not x.get("file") or not os.path.exists(x["file"]):
        return False
    if (STATE.get("now") or {}).get("yt") == yt or any(e.get("yt") == yt for e in STATE.get("queue", [])):
        return False                                          # someone's about to sing it: leave it alone
    if yt in TRIES.get("_chosen", []):
        return False                                          # the owner picked this version by hand: it stays
    TRIES.setdefault("_retired", [])
    if yt not in TRIES["_retired"]:                           # never fetch this upload again by itself (it kept coming back:
        TRIES["_retired"].append(yt)                          # retired, picked again as the "next best", graded, retired...)
        try:
            with open(TRIES_FILE, "w", encoding="utf-8") as f:
                json.dump(TRIES, f)
        except Exception:
            pass
    dest = os.path.join(CFG["songs"], "retired")
    os.makedirs(dest, exist_ok=True)
    os.replace(x["file"], os.path.join(dest, os.path.basename(x["file"])))
    with LOCK:
        LIB.pop(yt, None)
        save_lib()
    log("retired the weaker version:", os.path.basename(x["file"]))
    return True


TWIN_TRIED = set()


def fill_twins():
    """Sing-alongs whose karaoke version isn't on the PC: get it quietly in the background (a few each time, only
    while nothing is playing), so the word finder can line the video up by its sound and copy its word-by-word fill."""
    while True:
        time.sleep(600)
        try:
            if STATE.get("now") or STATE.get("queue") or free_gb() < 5:
                continue
            got = 0
            for yt, v in list(LIB.items()):
                if got >= 3:
                    break
                if v.get("kind") != "video" or yt in TWIN_TRIED or not have(yt):
                    continue
                TWIN_TRIED.add(yt)
                name = song_name(v.get("title"))
                if not name or have_song(name, "karaoke"):
                    continue
                res = [r for r in search(name, "karaoke") if r.get("score", 0) >= 1 and not r.get("have") and r["yt"] not in TRIES.get("_retired", [])]
                if res:
                    r = res[0]
                    DL.want(r["yt"], r["title"], "karaoke", r.get("channel", ""), r.get("dur", 0), low=True)
                    log("twin: getting the karaoke version of", name)
                    got += 1
        except Exception as e:
            log("fill_twins:", e)


def free_gb():
    try:
        return shutil.disk_usage(CFG["songs"]).free / 1e9
    except Exception:
        return 99.0


def have_song(name, kind):
    k = norm(song_name(name))
    if not k:
        return False
    for y, v in LIB.items():
        t = norm(song_name(v.get("title")))
        if len(t) < 2 or v.get("kind") != kind:               # (a title that boils down to nothing is "inside" every name: Dec 12,
            continue                                          #  one such upload made every song look like it had a karaoke version,
        if (k in t or t in k) and have(y):                    #  and none were fetched for weeks of batches)
            return True
    return False


def clean_track(track):
    """'I Had Some Help (Feat. Morgan Wallen)' / 'Rocky Mountain Low - feat. Koe Wetzel' -> the song's own name."""
    t = re.sub(r"\s*[\(\[][^)\]]*[\)\]]", "", track)
    t = re.sub(r"\s+-\s+(feat|ft|with|from|remaster).*$", "", t, flags=re.I)
    return t.strip() or track


def prep(songs):
    """The ticker sends the songs people sing most (or a chart to test): fetch the karaoke version of each one we don't
    have yet, then the music videos, quietly (after guests' songs), so the word finder lines them up in the
    background and they're instant on the night. Stops when the disk gets low."""
    if PREP["running"]:
        return
    songs = songs[:300]                                        # (the guests' page lists alone are about 160 songs)
    PREP.update(running=True, at=time.strftime("%Y-%m-%d %H:%M"), asked=len(songs), queued=0, done=0, now="", missed=[])
    try:
        for kind in ("karaoke", "video"):                      # every karaoke version first: they carry the words
            for sg in songs:
                track = clean_track(str(sg.get("track") or "").strip())
                artist = re.split(r",|&| feat\.? | ft\.? ", str(sg.get("artist") or ""))[0].strip()
                PREP["now"] = f"{kind}: {track}"
                if not track or have_song(track, kind):
                    PREP["done"] += 1
                    continue
                if free_gb() < MIN_FREE_GB:
                    log(f"prep: stopped, only {free_gb():.1f} GB free")
                    PREP["missed"].append(f"(disk full) {kind}: {track}")
                    PREP["done"] += 1
                    continue
                want = [w for w in norm(track).split() if len(w) > 1] or norm(track).split()
                aw = {w for w in norm(artist).split() if len(w) > 2}
                by_artist = lambda r: bool(aw & set(norm(r["title"] + " " + r.get("channel", "")).split()))
                try:
                    res = [r for r in search(f"{artist} {track}".strip(), kind) if not r["have"]
                           and all(w.replace("'", "") in norm(r["title"]).replace("'", "") for w in want)     # the song itself, not just the same artist ("Summer of '69" is posted as "Summer Of 69")
                           and (r["score"] >= (6 if kind == "video" else 2) or (kind != "video" and r["score"] >= 0 and by_artist(r)))
                           and r.get("trusted", True) and r["yt"] not in TRIES.get("_retired", [])]
                except Exception:
                    res = []
                if res:
                    DL.want(res[0]["yt"], res[0]["title"], kind, res[0]["channel"], res[0]["dur"], low=True)
                    PREP["queued"] += 1
                else:
                    PREP["missed"].append(f"{kind}: {artist} - {track}")
                PREP["done"] += 1
                time.sleep(3)                                  # go easy on YouTube
    finally:
        PREP.update(running=False, now="")
        log(f"prep: {PREP['queued']} downloads lined up from {PREP['asked']} songs, {len(PREP['missed'])} not found")


# ---------------- playing ----------------
def player_pos():
    p = STATE["player"]
    if p["id"] is None:
        return 0.0
    return p["pos"] + (0 if p["paused"] else max(0.0, time.time() - p["at"]))


def advance():
    """Pick the next song: the first one in line that's ready (a song still downloading waits its turn)."""
    with LOCK:
        if STATE["now"]:
            STATE["history"] = ([STATE["now"]] + STATE["history"])[:30]
        ready = [e for e in STATE["queue"] if e["status"] == "ready"]
        nxt = next((e for e in ready if not needs_fix(e)), None) or (ready[0] if ready else None)   # songs being fixed let the others go first
        if nxt:
            STATE["queue"].remove(nxt)
            nxt["phase"], nxt["phase_at"], nxt["seek"] = "intro", time.time(), 0.0
        STATE["now"] = nxt
        STATE["player"].update(pos=0.0, paused=False, at=time.time(), id=None)
        STATE["seq"] += 1


def do_switch(e):
    """Swap the song that's on between its karaoke version and its music video, at the same spot."""
    alt = e.get("alt")
    if not alt:
        return False
    if not have(alt):
        e["switch_to"] = alt
        DL.want(alt, LIB.get(alt, {}).get("title", e["song"]), e["alt_kind"])
        return True
    at = player_pos() if STATE["now"] is e else 0.0
    old_yt, old_kind = e["yt"], e["kind"]
    e["yt"], e["kind"], e["alt"], e["alt_kind"] = alt, e["alt_kind"], old_yt, old_kind
    e["title"] = LIB[alt]["title"]
    e.pop("switch_to", None)
    if STATE["now"] is e and e.get("phase") == "play":
        e["seek"] = at
        STATE["seq"] += 1
    return True


def watchdog():
    """Starts the next song when nothing's on; moves past the 'up next' card; skips a song that won't play."""
    while True:
        time.sleep(0.5)
        try:
            with LOCK:
                now = STATE["now"]
                if now is None:
                    if any(e["status"] == "ready" for e in STATE["queue"]):
                        advance()
                    continue
                if now.get("phase") == "intro" and time.time() - now["phase_at"] >= float(CFG["intro_secs"]):
                    waited = time.time() - now["phase_at"] - float(CFG["intro_secs"])
                    fixing = needs_fix(now)
                    cap = float(CFG["fix_wait"] if fixing else CFG["words_wait"])
                    if fixing and waited >= 8:                 # someone else's song is ready now: it goes first, this one keeps cooking
                        other = next((e for e in STATE["queue"] if e["status"] == "ready" and not needs_fix(e)), None)
                        if other:
                            now["wait_words"] = False
                            now.pop("phase", None)
                            STATE["queue"].insert(0, now)
                            STATE["now"] = None
                            advance()
                            continue
                    if fixing and waited >= cap:
                        now["no_fix"] = True                   # took too long: it plays as it is, and isn't held again
                    if words_pending(now) and waited < cap:   # no words yet: hold the song a bit
                        now["wait_cap"], now["fixing"] = cap, fixing
                        if not now.get("wait_words"):
                            now["wait_words"] = True
                            now["wait_from"] = time.time()
                            now["wait_est"] = words_eta(now)
                            STATE["seq"] += 1
                        continue
                    now["phase"], now["wait_words"] = "play", False
                    now["phase_at"] = time.time() - float(CFG["intro_secs"])   # the "TV never started" check counts from now
                    STATE["seq"] += 1
                if now.get("phase") == "play" and STATE["player"]["id"] != now["id"] and time.time() - now["phase_at"] > float(CFG["intro_secs"]) + 25:
                    log("TV never started", now["title"], "- skipping")
                    advance()
        except Exception as ex:
            log("watchdog:", ex)


def tv_state():
    """What the TV screen should show (it asks twice a second)."""
    with LOCK:
        now = STATE["now"]
        tl = timeline()
        nxt = [public(e, tl) for e in STATE["queue"][:5]]
        st = {"seq": STATE["seq"], "volume": STATE["volume"], "next": nxt, "cmd": STATE.get("cmd"),
              "now": None, "phase": "idle"}
        if now:
            st["now"] = public(now)
            st["phase"] = now.get("phase", "intro")
            st["intro_left"] = max(0.0, float(CFG["intro_secs"]) - (time.time() - now.get("phase_at", 0)))
            st["intro_total"] = float(CFG["intro_secs"])
            st["wait_words"] = bool(now.get("wait_words"))
            if st["wait_words"]:                                 # countdown so everyone can see it's working, not stuck
                gone = time.time() - now.get("wait_from", time.time())
                top = float(now.get("wait_cap") or CFG["words_wait"])
                cap = top - gone                                    # the song starts anyway at this point
                est = float(now.get("wait_est") or 60)
                st["words_left"] = round(max(0.0, min(cap, est - gone)), 1)
                st["words_total"] = round(min(est, top), 1)
                st["fixing"] = bool(now.get("fixing"))
                st["start_anyway"] = round(max(0.0, cap), 1)
            st["src"] = "/media/" + urllib.parse.quote(os.path.relpath(entry_file(now) or "", CFG["songs"]).replace("\\", "/"))
            st["seek"] = now.get("seek", 0.0)
        return st


def now_playing():
    """PiKaraoke's /now_playing, so the ticker and the word finder work unchanged."""
    with LOCK:
        now = STATE["now"]
        if not now or now.get("phase") != "play":
            return {"now_playing": None, "now_playing_user": None, "now_playing_position": None, "is_paused": False,
                    "holding_file": (entry_file(now) or "") if now and now.get("wait_words") else "",
                    "up_next": STATE["queue"][0]["title"] if STATE["queue"] else None,
                    "next_user": STATE["queue"][0]["who"] if STATE["queue"] else None}
        p = STATE["player"]
        x = have(now["yt"]) or {}
        return {"now_playing": now["title"], "now_playing_user": now["who"], "now_playing_url": now["id"] + ":" + now["yt"],
                "now_playing_duration": p.get("dur") or x.get("dur") or now.get("dur"),
                "now_playing_position": round(player_pos(), 2) if p["id"] == now["id"] else 0.0,
                "is_paused": bool(p["paused"]), "kind": now["kind"], "alt_ready": bool(now.get("alt") and have(now["alt"])),
                "switching": bool(now.get("switch_to")), "file": x.get("file", ""), "id": now["id"]}


def get_queue():
    with LOCK:
        tl = timeline()
        out = []
        for e in STATE["queue"]:
            r_, w_, s_ = tl.get(e["id"], (None, None, None))
            x = have(e["yt"]) or {}
            out.append({"title": e["title"], "user": e["who"], "file": entry_file(e) or "", "id": e["id"], "kind": e["kind"],
                        "status": e["status"], "progress": round(e.get("progress", 0)), "song": e["song"],
                        "dur": int(x.get("dur") or e.get("dur") or 0), "ready_in": secs(r_), "words_in": secs(w_), "starts_in": secs(s_)})
        return out


# ---------------- "wrong version": the owner picks another upload of a song in line ----------------
# The automatic pick is right most of the time. When it isn't, the owner taps "wrong version" in the app, gets the other
# uploads of that song, and taps the right one. That one takes the song's place in line and is remembered ("_chosen":
# first in every later search); the one it replaces is never offered again ("_wrong", and "_retired" so nothing fetches it).
def save_tries():
    try:
        with open(TRIES_FILE, "w", encoding="utf-8") as f:
            json.dump(TRIES, f)
    except Exception as ex:
        log("couldn't save tries.json:", ex)


def line_entry(eid):
    now = STATE["now"]
    return now if now and now["id"] == eid else next((e for e in STATE["queue"] if e["id"] == eid), None)


def alts(eid):
    """The other uploads of a song that's playing or in line, best first."""
    with LOCK:
        e = line_entry(eid)
        if not e:
            raise ValueError("That song isn't in line any more")
        song, kind, yt, title = e["song"], e["kind"], e["yt"], e["title"]
    res = [r for r in search(song, kind) if r["yt"] != yt and not r.get("other") and r["yt"] not in TRIES.get("_wrong", [])][:8]
    return {"song": song, "title": title, "kind": kind, "results": res}


def swap(eid, yt, title="", channel="", dur=0):
    """The owner says this song's upload is the wrong one and picked `yt` instead."""
    if not re.match(r"^[\w-]{6,20}$", yt or ""):
        raise ValueError("That's not a song I can get")
    with LOCK:
        e = line_entry(eid)
        if not e:
            raise ValueError("That song isn't in line any more")
        old, old_file, playing = e["yt"], entry_file(e), e is STATE["now"]
        if old == yt:
            raise ValueError("That's the version it already has")
        for key, add_, drop in (("_wrong", old, yt), ("_retired", old, yt), ("_chosen", yt, old)):
            lst = [y for y in TRIES.get(key, []) if y != drop]
            TRIES[key] = lst if add_ in lst else lst + [add_]
        save_tries()
        title = (title or (have(yt) or {}).get("title") or e["title"])[:160]
        if playing:                                           # stop the wrong one; the right one is next, as soon as it's here
            n = new_entry(e["who"], yt, title, e["kind"], channel, dur)
            STATE["queue"].insert(0, n)
            advance()
            e = n
        else:
            e.update(yt=yt, title=title, song=song_name(title), channel=channel, dur=dur, alt=None,
                     status="ready" if have(yt) else "getting", progress=0.0, err="")
        if yt in LIB:
            LIB[yt]["auto"] = False
            save_lib()
    DL.want(yt, title, e["kind"], channel, dur)
    threading.Thread(target=find_alt, args=(e,), daemon=True).start()
    log(f"wrong version: {old} out, {yt} in ({title})")
    try:
        if old_file:
            retire(old_file)                                  # out of the library (kept in 'retired', not deleted)
    except Exception as ex:                                   # (Windows won't move a file the TV still has open; purge_wrong() gets it later)
        log("wrong version: couldn't move the old file yet:", ex)
    return e


def control(what, val=None):
    with LOCK:
        if what == "skip":
            advance()
        elif what == "pause":
            STATE["cmd"] = {"n": STATE["seq"] + 1, "do": "toggle"}
            STATE["seq"] += 1
        elif what == "restart" and STATE["now"]:
            STATE["now"]["seek"] = 0.0
            STATE["seq"] += 1
        elif what == "volume":
            STATE["volume"] = max(0.0, min(1.0, float(val)))
            STATE["seq"] += 1
        elif what == "switch" and STATE["now"]:
            if not do_switch(STATE["now"]):
                raise ValueError("No other version found for this song")
        elif what == "remove":
            STATE["queue"] = [e for e in STATE["queue"] if e["id"] != val]
        elif what == "up":
            q = STATE["queue"]
            i = next((k for k, e in enumerate(q) if e["id"] == val), None)
            if i:
                q.insert(i - 1, q.pop(i))
        elif what == "switch_entry":
            e = next((e for e in STATE["queue"] if e["id"] == val), None)
            if e and e.get("alt"):
                do_switch(e)
                e["status"] = "ready" if have(e["yt"]) else "getting"
                if e["status"] == "getting":
                    DL.want(e["yt"], e["title"], e["kind"])


# ---------------- the ticker is off: this PC stands in for it ----------------
# The phone app and the guest page live on the ticker. When it's unplugged, karaoke shouldn't stop: this PC runs the
# same pages itself (ticker.py --standin, port 8080) until the ticker answers again. One address always works:
# http://<this PC>/ (the app) and http://<this PC>/play (guests). It sends you to the ticker when it's on, else here.
STANDIN = {"proc": None, "up": True, "fails": 0, "oks": 0, "ticker": "", "since": 0.0, "note": ""}
STANDIN_PORT = int(CFG.get("standin_port", 8080))
STANDIN_DIR = CFG.get("standin_dir") or r"C:\ProgramData\karaoke\standin"


def ticker_hosts():
    seen = [STANDIN["ticker"]] if STANDIN["ticker"] else []
    return seen + [h for h in (CFG.get("ticker_hosts") or ["192.168.5.0", "ticker.local"]) if h not in seen]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):                       # the ticker never sends this page elsewhere: a redirect
        return None                                            # means it's some other device (it comes back as an error)


def is_ticker(ip):
    """Something answers on port 80 at the ticker's address: is it the ticker? Away from home (the PC taken to a
    friend's house) that address can belong to a printer or a TV, and guests were then sent to it. The ticker's own
    small fixed page says "Bar Ticker". False = clearly something else, None = can't tell (slow, cut off, busy)."""
    try:
        req = urllib.request.Request(f"http://{ip}/manifest.json", headers={"User-Agent": "barkaoke"})
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)   # straight to the device, never
        with direct.open(req, timeout=4) as r:                                                # through a proxy set in Windows
            return b"Bar Ticker" in r.read(4000)
    except urllib.error.HTTPError as e:
        return False if 300 <= e.code < 500 else None
    except Exception:
        return None


def ticker_answers():
    """True if the real ticker's page answers (any of its known addresses). Remembers the one that did."""
    me = my_ips()
    for h in ticker_hosts():
        try:
            ip = socket.gethostbyname(h)
            if ip in me or ip.startswith("127."):             # never mistake this PC for the ticker
                continue
            with socket.create_connection((ip, 80), timeout=3):
                pass
            if is_ticker(ip) is False:                        # can't tell counts as the ticker, as before
                if STANDIN.get("other") != ip:
                    STANDIN["other"] = ip
                    log(f"{h} answers but it isn't the ticker (another device has that address here)")
                continue
            STANDIN["ticker"] = h
            return True
        except OSError:
            continue
    return False


def my_ips():
    out = set()
    try:
        out.update(i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET))
    except OSError:
        pass
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sk:   # the address this PC uses on the home network
            sk.connect(("192.168.255.255", 9))
            out.add(sk.getsockname()[0])
    except OSError:
        pass
    return out


def standin_running():
    p = STANDIN["proc"]
    return bool(p) and p.poll() is None


def standin_loop():
    script = os.path.join(STANDIN_DIR, "ticker.py")
    while True:
        try:
            up = ticker_answers()
            STANDIN["fails"], STANDIN["oks"] = (0, STANDIN["oks"] + 1) if up else (STANDIN["fails"] + 1, 0)
            if STANDIN["fails"] >= 3 and STANDIN["up"]:        # ~45 s without an answer: it's off
                STANDIN["up"] = False
                log("the ticker isn't answering: this PC stands in for it")
            if STANDIN["oks"] >= 2 and not STANDIN["up"]:
                STANDIN["up"] = True
                log("the ticker is back")
            if not STANDIN["up"] and not standin_running() and CFG.get("standin", True) and not standin_listening():
                if os.path.exists(script):
                    exe = sys.executable
                    out = open(os.path.join(STANDIN_DIR, "standin.log"), "a")
                    STANDIN["proc"] = subprocess.Popen([exe, script, "--standin", "--port", str(STANDIN_PORT)], cwd=STANDIN_DIR,
                                                       stdout=out, stderr=out, **({"creationflags": HIDE} if HIDE else {}))
                    STANDIN["since"], STANDIN["note"] = time.time(), ""
                else:
                    STANDIN["note"] = "the stand-in isn't installed on this PC yet"
            if STANDIN["up"] and standin_running():
                STANDIN["proc"].terminate()
                STANDIN["proc"] = None
        except Exception as e:
            log("stand-in:", e)
        time.sleep(15)


def standin_listening():
    try:
        with socket.create_connection(("127.0.0.1", STANDIN_PORT), timeout=1):
            return True
    except OSError:
        return False


STANDIN_TEST = threading.Lock()


def standin_test():
    """Can this PC run without the ticker? Starts the PC's own copy of the phone pages on a spare port for a few
    seconds, the same way standin_loop would, and reports whether they came up. Nothing guests use changes and the
    ticker doesn't have to be unplugged: /api/standin?test=1. (On Dec 11 these pages had crashed at start 174 times
    on Windows before anyone noticed; this is how to see it.)"""
    script = os.path.join(STANDIN_DIR, "ticker.py")
    port = STANDIN_PORT + 1
    out = {"ok": False, "installed": os.path.exists(script), "front_door": FRONT["ok"], "ticker_up": STANDIN["up"],
           "ticker": STANDIN["ticker"], "addresses": sorted(my_ips()), "tv_code": guest_qr().get("url", "")}
    try:                                                       # what apply.ps1 found when it last set the firewall
        with open(os.path.join(os.path.dirname(STANDIN_DIR.rstrip("\\/")), "firewall.txt"), encoding="utf-8", errors="replace") as f:
            out["firewall"] = [x.strip() for x in f.read().splitlines() if x.strip()][:20]
    except OSError:
        out["firewall"] = []
    if not out["installed"]:
        out["why"] = "the pages aren't on this PC yet (C:\\ProgramData\\karaoke\\standin)"
        return out
    if not STANDIN_TEST.acquire(blocking=False):
        out["why"] = "a test is already running"
        return out
    logf = os.path.join(STANDIN_DIR, "standin-test.log")
    proc, t0 = None, time.time()
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with open(logf, "w") as f:
            proc = subprocess.Popen([sys.executable, script, "--standin", "--port", str(port)], cwd=STANDIN_DIR,
                                    stdout=f, stderr=f, **({"creationflags": HIDE} if HIDE else {}))
        got = {}
        while time.time() - t0 < 25 and proc.poll() is None and len(got) < 2:
            for name, path in (("guest_page", "/play"), ("app", "/")):
                if name not in got:
                    try:
                        with direct.open(f"http://127.0.0.1:{port}{path}", timeout=3) as r:
                            body = r.read()
                        got[name] = {"bytes": len(body), "music_only": b'class="standin"' in body}
                    except Exception:
                        pass
            if len(got) < 2:
                time.sleep(1)
        out.update(got)
        out["secs"] = round(time.time() - t0, 1)
        if proc.poll() is not None:
            out["why"] = f"the pages stopped by themselves (exit {proc.poll()})"
        out["ok"] = all(got.get(k, {}).get("bytes", 0) > 1000 and got[k]["music_only"] for k in ("guest_page", "app"))
        if not out["ok"] and "why" not in out:
            out["why"] = "the pages didn't answer in 25 s"
    except Exception as e:
        out["why"] = f"{type(e).__name__}: {e}"[:200]
    finally:
        if proc and proc.poll() is None:
            proc.terminate()
        try:
            with open(logf, encoding="utf-8", errors="replace") as f:
                out["log"] = [x.rstrip()[:200] for x in f.read().splitlines() if x.strip()][-12:]
        except OSError:
            out["log"] = []
        STANDIN_TEST.release()
    return out


def front_door(handler, path):
    """/ or /app -> the phone app, /play -> the guest page: on the ticker when it's on, else on this PC."""
    page = "/play" if path.startswith("/play") else "/"
    host = (handler.headers.get("host") or "").rsplit(":", 1)[0] or "localhost"
    if STANDIN["up"]:
        return handler.reply(302, b"", "text/plain", {"location": f"http://{STANDIN['ticker'] or ticker_hosts()[0]}{page}"})
    if standin_listening():
        return handler.reply(302, b"", "text/plain", {"location": f"http://{host}:{STANDIN_PORT}{page}"})
    msg = STANDIN["note"] or "The ticker is off, so the karaoke PC is taking over. One moment…"
    body = (f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<meta http-equiv=refresh content=4><body style='font:20px system-ui;background:#0b0e14;color:#fff;text-align:center;padding:25vh 6vw'>"
            f"🎤<p>{msg}</p></body>").encode()
    return handler.reply(200, body, "text/html; charset=utf-8")


class Front(BaseHTTPRequestHandler):
    """Port 80 on this PC: nothing but the front door (so http://karaoke.local/ and /play always work)."""
    def log_message(self, *a):
        pass

    def reply(self, code, obj, ctype="application/json", extra=None):
        data = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(data)))
        self.send_header("cache-control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        front_door(self, urllib.parse.urlparse(self.path).path)


FRONT = {"ok": False}


def lan_ip():
    """This PC's address on the home network (what a phone would type)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sk:
            sk.connect(("192.168.255.255", 9))
            return sk.getsockname()[0]
    except OSError:
        return ""


def guest_qr():
    """The TV's "scan to pick your song" code, pointing at this PC's front door (so it works with the ticker on or
    off). {"n": squares per side, "q": "0101...", "url": ...}, or {} when it can't be made (the TV keeps its old code)."""
    ip = lan_ip()
    if not ip or ip.startswith("127."):
        return {}
    port = int(CFG.get("front_port", 80))
    url = f"http://{ip}/play" if FRONT["ok"] and port == 80 else f"http://{ip}:{port}/play" if FRONT["ok"] else f"http://{ip}:{CFG['port']}/play"
    try:
        import segno
        m = segno.make(url, error="m", micro=False).matrix
        return {"n": len(m), "q": "".join("1" if v else "0" for row in m for v in row), "url": url}
    except Exception:
        return {}


def front_loop():
    port = int(CFG.get("front_port", 80))
    while port:
        try:
            srv = ThreadingHTTPServer(("0.0.0.0", port), Front)
            FRONT["ok"] = True
            srv.serve_forever()
        except Exception as e:
            FRONT["ok"] = False
            log(f"front door on port {port}: {e} (http://<this PC>:{CFG['port']}/app still works)")
            time.sleep(300)


# ---------------- web ----------------
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def reply(self, code, obj, ctype="application/json", extra=None):
        data = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(data)))
        self.send_header("cache-control", "no-store")
        self.send_header("access-control-allow-origin", "*")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def media(self, rel):
        path = os.path.realpath(os.path.join(CFG["songs"], urllib.parse.unquote(rel)))
        if not path.startswith(os.path.realpath(CFG["songs"])) or not os.path.isfile(path):
            return self.reply(404, {"error": "no such song"})
        size = os.path.getsize(path)
        rng = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("range") or "")
        start, end = 0, size - 1
        if rng:
            if rng.group(1):
                start = int(rng.group(1))
                end = int(rng.group(2)) if rng.group(2) else size - 1
            elif rng.group(2):
                start = max(0, size - int(rng.group(2)))
        end = min(end, size - 1)
        self.send_response(206 if rng else 200)
        self.send_header("content-type", "video/mp4")
        self.send_header("accept-ranges", "bytes")
        self.send_header("content-length", str(end - start + 1))
        if rng:
            self.send_header("content-range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            try:
                while left > 0:
                    chunk = f.read(min(256 * 1024, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path in ("/", "/tv"):
            with open(os.path.join(HERE, "tv.html"), "rb") as f:
                return self.reply(200, f.read().replace(b"{{VER}}", pc_version().encode()), "text/html; charset=utf-8")
        if u.path.startswith("/media/"):
            return self.media(u.path[len("/media/"):])
        if u.path in ("/app", "/play"):                        # the front door, also on this port
            return front_door(self, "/" if u.path == "/app" else "/play")
        if u.path == "/api/qr":
            return self.reply(200, guest_qr())
        if u.path == "/api/standin" and q.get("test"):         # can this PC run without the ticker? (takes up to 25 s)
            return self.reply(200, standin_test())
        if u.path == "/api/standin":
            return self.reply(200, {"ticker_up": STANDIN["up"], "ticker": STANDIN["ticker"], "running": standin_running(),
                                    "listening": standin_listening(), "front": FRONT["ok"], "note": STANDIN["note"], "ips": sorted(my_ips())})
        if u.path == "/api/ready":                             # every song on the PC, for the guest page's "ready now" marks:
            # {kind: {song name squeezed: [1 words checked / 0 not yet, youtube id, title, seconds, channel]}}: with the
            # id in hand the guest page can put a ready song in line at once, without searching first
            out = {"karaoke": {}, "video": {}}
            for y, v in list(LIB.items()):
                k = norm(song_name(v.get("title"))).replace(" ", "").replace("'", "")
                if v.get("kind") == "video" and (someone_else(v.get("title"), v.get("channel")) or not_the_record(v.get("title"))):
                    continue                                   # somebody else singing it, a concert, a cover: never the one-tap pick
                if k and v.get("kind") in out and have(y) and y not in TRIES.get("_wrong", []):
                    ok = 1 if WORDS_OK["ok"].get(y) else 0
                    mine = y in TRIES.get("_chosen", [])       # the owner's pick is the one-tap pick
                    if k not in out[v["kind"]] or mine or (ok > out[v["kind"]][k][0] and out[v["kind"]][k][1] not in TRIES.get("_chosen", [])):
                        out[v["kind"]][k] = [ok, y, str(v.get("title") or "")[:160], int(v.get("dur") or 0), str(v.get("channel") or "")[:60]]
            return self.reply(200, out)
        if u.path == "/api/info":
            kinds = {k: sum(1 for y, v in LIB.items() if v.get("kind") == k and have(y)) for k in ("karaoke", "video")}
            return self.reply(200, {"app": "barkaoke", "ver": 1, "version": pc_version(), "prep": PREP, "songs": len(LIB), "kinds": kinds, "songs_dir": CFG["songs"],
                                    "free_gb": round(free_gb(), 1), "downloads_waiting": sum(1 for x in DL.jobs if x["status"] == "waiting")})
        if u.path == "/api/tv":
            return self.reply(200, tv_state())
        if u.path == "/api/better":                           # word finder: this one grades poorly, try another upload
            kind = q.get("kind", ["karaoke"])[0]
            return self.reply(200, {"yt": better_version(q.get("file", [""])[0], "video" if kind == "video" else "karaoke")})
        if u.path == "/api/retire":                           # word finder: we have a better version of this song
            return self.reply(200, {"ok": retire(q.get("file", [""])[0])})
        if u.path == "/now_playing":
            return self.reply(200, now_playing())
        if u.path == "/get_queue":
            return self.reply(200, get_queue())
        if u.path == "/queue/downloads":
            return self.reply(200, DL.status())
        if u.path == "/api/alts":
            try:
                return self.reply(200, alts((q.get("id") or [""])[0]))
            except ValueError as e:
                return self.reply(400, {"error": str(e)})
        if u.path == "/api/search":
            qq = (q.get("q") or [""])[0].strip()
            if not qq:
                return self.reply(400, {"error": "Type a song"})
            return self.reply(200, {"results": search(qq, (q.get("kind") or ["video"])[0])})
        if u.path == "/api/state":
            with LOCK:
                tl = timeline()
                return self.reply(200, {"now": public(STATE["now"]), "queue": [public(e, tl) for e in STATE["queue"]],
                                        "volume": STATE["volume"], "pos": round(player_pos(), 1), "version": pc_version()})
        self.reply(404, {"error": "not here"})

    def do_POST(self):
        n = int(self.headers.get("content-length") or 0)
        raw = self.rfile.read(n) if n else b""
        try:
            j = json.loads(raw or b"{}") if raw[:1] in (b"{", b"[") or not raw else {}
        except ValueError:
            j = {}
        u = urllib.parse.urlparse(self.path)
        try:
            if u.path == "/api/player":                         # the TV screen reports where it is
                with LOCK:
                    p = STATE["player"]
                    p.update(pos=float(j.get("pos") or 0), paused=bool(j.get("paused")), at=time.time(),
                             id=j.get("id"), dur=float(j.get("dur") or 0))
                    now = STATE["now"]
                    if j.get("ended") and now and j.get("id") == now["id"]:
                        advance()
                    elif j.get("error") and now and j.get("id") == now["id"]:
                        log("TV couldn't play", now["title"], j.get("error"))
                        advance()
                    if j.get("seeked") and now and j.get("id") == now["id"]:
                        now["seek"] = None                     # done
                    if j.get("cmd_done") and STATE.get("cmd") and STATE["cmd"]["n"] == j["cmd_done"]:
                        STATE["cmd"] = None
                return self.reply(200, tv_state())
            if u.path == "/api/add":
                e = add(j.get("who"), j.get("yt"), j.get("title") or "", j.get("kind"), j.get("channel", ""), int(j.get("dur") or 0))
                return self.reply(200, {"ok": True, "entry": public(e)})
            if u.path == "/api/prep":
                songs = [x for x in (j.get("songs") or []) if isinstance(x, dict)]
                threading.Thread(target=prep, args=(songs,), daemon=True).start()
                return self.reply(200, {"ok": True, "songs": len(songs)})
            if u.path == "/api/control" and j.get("do") == "swap":
                e = swap(j.get("id"), j.get("yt"), j.get("title") or "", j.get("channel", ""), int(j.get("dur") or 0))
                return self.reply(200, {"ok": True, "entry": public(e)})
            if u.path == "/api/control":
                control(j.get("do"), j.get("value", j.get("id")))
                return self.reply(200, {"ok": True})
            if u.path == "/skip":
                control("skip")
            elif u.path == "/pause":
                control("pause")
            elif u.path == "/vol_up":
                control("volume", STATE["volume"] + 0.1)
            elif u.path == "/vol_down":
                control("volume", STATE["volume"] - 0.1)
            elif u.path.startswith("/volume/"):
                control("volume", u.path.rsplit("/", 1)[1])
            else:
                return self.reply(404, {"error": "not here"})
            return self.reply(200, {"ok": True})
        except ValueError as e:
            return self.reply(400, {"error": str(e)})


def open_tv():
    """The TV screen: full screen in Edge (or Chrome), sound allowed to start by itself."""
    if not CFG.get("open_tv") or os.name != "nt":
        return
    cands = [CFG.get("browser"), r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
             r"C:\Program Files\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
    exe = next((c for c in cands if c and os.path.exists(c)), None)
    if not exe:
        log("no browser found for the TV screen")
        return
    prof = os.path.join(HERE, "tv-browser")
    url = "http://localhost:%d/tv" % int(CFG["port"])
    args = [exe, "--kiosk", url, "--no-first-run", "--autoplay-policy=no-user-gesture-required",
            "--user-data-dir=" + prof, "--disable-features=Translate", "--noerrdialogs", "--disable-session-crashed-bubble"]
    if "msedge" in exe.lower():
        args.insert(2, "--edge-kiosk-type=fullscreen")
    global TVP
    TVP = subprocess.Popen(args)


TVP = None


def keep_tv():
    """The TV screen comes back by itself when a song is up and the screen was closed (checked every 20 seconds).
    Closing it to work on the PC is fine: it stays closed until someone adds a song."""
    while True:
        time.sleep(20)
        try:
            busy = bool(STATE.get("now") or STATE.get("queue"))
            if busy and CFG.get("open_tv") and os.name == "nt" and (TVP is None or TVP.poll() is not None):
                log("TV screen not open: opening it")
                open_tv()
        except Exception as e:
            log("keep_tv:", e)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass                                                  # a TV/phone hanging up mid-video is normal


def main():
    threading.Thread(target=watchdog, daemon=True).start()
    threading.Thread(target=word_finder_loop, daemon=True).start()
    threading.Thread(target=standin_loop, daemon=True).start()
    threading.Thread(target=front_loop, daemon=True).start()
    srv = Server(("0.0.0.0", int(CFG["port"])), H)
    log(f"Bar Karaoke on port {CFG['port']} (songs: {CFG['songs']}, yt-dlp: {YTDLP})")
    threading.Thread(target=lambda: (time.sleep(2), open_tv()), daemon=True).start()
    threading.Thread(target=keep_tv, daemon=True).start()
    threading.Thread(target=fill_twins, daemon=True).start()
    threading.Thread(target=lambda: [(scan_library(), purge_junk(), time.sleep(600)) for _ in iter(int, 1)], daemon=True).start()
    srv.serve_forever()


if __name__ == "__main__":
    main()
