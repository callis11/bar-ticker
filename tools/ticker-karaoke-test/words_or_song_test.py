"""While the karaoke PC plays, the ticker shows the WORDS or WHAT SONG IS ON (Andrew, Jan 1, 2027: "Ticker needs to
play words or what song is on"). This runs the ticker's real program with its pretend display (--sim) against the
real karaoke player and word finder, and READS THE PRETEND LED SIGN itself (the picture at /api/frame.png, with
tesseract), for each of the app's three choices under "On the ticker while they sing":

    Words        the song's words on the sign, lined up by the karaoke PC, its name above them
    Song name    "NOW SINGING: <song> · <who> IS SINGING" in the scrolling line
    Just scores  neither

    python3 words_or_song_test.py [http://127.0.0.1:8201] [http://127.0.0.1:5555]      (the ticker, the player)

Needs Pillow and tesseract. README.md beside this file says how to start the two programs."""
import io, json, re, subprocess, sys, time, urllib.request
from PIL import Image
T = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8201"
PC = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:5555"
NOWORDS = "Fall Out Boy - Dance, Dance (Official Music Video)"      # the test word finder has no words for this one
SONGS = (("Andrew", "ZBnineBall01", "Zach Bryan - Nine Ball (Official Music Video)"), ("Tristan", "MBT3amVideo1", "Matchbox Twenty - 3AM (Official Music Video)"))


def get(u, body=None, t=15):
    req = urllib.request.Request(u, data=json.dumps(body).encode() if body is not None else None, headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=t) as r: return json.loads(r.read() or b"null")


res = []
def check(name, cond, show=""):
    res.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name + (("  -> " + str(show)[:150]) if show != "" else "")); sys.stdout.flush()


def wait(fn, secs=40, every=1.0):
    t0 = time.time()
    while time.time() - t0 < secs:
        try:
            v = fn()
            if v: return v
        except Exception: pass
        time.sleep(every)
    return None


def sign():
    """What the pretend LED sign says right now, read off its picture."""
    png = urllib.request.urlopen(T + "/api/frame.png", timeout=5).read()
    im = Image.open(io.BytesIO(png)).convert("L")
    im = im.resize((im.width * 4, im.height * 4), Image.LANCZOS).point(lambda p: 255 - p)
    buf = io.BytesIO(); im.save(buf, "PNG")
    out = subprocess.run(["tesseract", "stdin", "stdout", "--psm", "6"], input=buf.getvalue(), capture_output=True).stdout.decode("utf-8", "replace")
    return " / ".join(x.strip() for x in out.splitlines() if x.strip())


def watch(secs, stop=None):
    """Everything the sign said over `secs` seconds (the scrolling line goes by a piece at a time)."""
    seen, t0 = [], time.time()
    while time.time() - t0 < secs:
        s = sign()
        if s and s not in seen: seen.append(s)
        if stop and stop(" ".join(seen).upper()): break
        time.sleep(0.6)
    return " ".join(seen)


def playing():
    n = get(PC + "/now_playing") or {}
    if not n.get("now_playing"):
        for who, yt, title in SONGS: get(PC + "/api/add", {"who": who, "yt": yt, "title": title, "kind": "video", "channel": "x", "dur": 90})
        n = wait(lambda: (get(PC + "/now_playing") or {}).get("now_playing") and get(PC + "/now_playing"), 90) or {}
    return n


def choose(tile):                    # what the app's three tiles send
    get(T + "/api/party", {"action": "nowplaying", "on": tile == "song"})
    get(T + "/api/karaoke", {"action": "pk_where", "where": "both" if tile == "words" else "tv"})


if not re.match(r"https?://(127\.0\.0\.1|localhost)[:/]", T + "/"):
    sys.exit("This test changes the ticker's settings: it only runs against a scratch copy on this computer (127.0.0.1).")
# a quiet sign, so the scrolling line comes round quickly: no stocks, weather or extras (trivia, countdowns...)
get(T + "/api/state", {"extra_on": False, "stocks_on": False, "wx_on": False, "pl_on": False})
n = playing()
check("the karaoke PC is playing a song", n.get("now_playing"), n.get("now_playing"))
key = lambda n: re.sub(r"[^A-Z0-9 ]", "", (n.get("now_playing") or "").split(" - ")[-1].split("(")[0].upper()).split()[0]     # a word of the song's name

# ---- Words
choose("words")
v = wait(lambda: (lambda v: v if v.get("on") and v.get("line") and v["pikaraoke"].get("driving") else None)(get(T + "/api/karaoke")), 30)
pk = (v or {}).get("pikaraoke") or {}
check("Words: the ticker has the song's words, lined up by the karaoke PC", v and "karaoke PC" in (pk.get("note") or ""), pk.get("note"))
check("Words: it is on the line being sung", v and re.match(r"line \d+ of the song", v.get("line") or ""), v and v.get("line"))
s = wait(lambda: (lambda s: s if re.search(r"LINE \d+ OF THE SONG", s.upper()) else None)(sign()), 20)
check("Words: the sign itself shows the words", s, s)
n = playing(); s = wait(lambda: (lambda s: s if key(n) in s.upper() else None)(sign()), 20)
check("Words: and the song's name above them", s, s)

# ---- Words, and a song that has none: the song's name instead (the ticker always says the words or what song is on)
eid = ((get(PC + "/api/add", {"who": "Allie", "yt": "FOBdanceDa01", "title": NOWORDS, "kind": "video", "channel": "x", "dur": 90}) or {}).get("entry") or {}).get("id")
wait(lambda: any(q.get("id") == eid and q.get("status") == "ready" for q in get(PC + "/get_queue")), 40)
for _ in range(8):                                   # ⬆ until it is first in line, then on to it
    q = get(PC + "/get_queue")
    if not q or q[0].get("id") == eid: break
    get(T + "/api/karaoke", {"action": "pk_up", "id": eid}); time.sleep(0.5)
get(T + "/api/karaoke", {"action": "pk_skip"})
n = wait(lambda: (lambda n: n if n.get("now_playing") == NOWORDS else None)(get(PC + "/now_playing") or {}), 60) or {}
v = wait(lambda: (lambda v: v if "No words" in (v["pikaraoke"].get("note") or "") or "No timed words" in (v["pikaraoke"].get("note") or "") else None)(get(T + "/api/karaoke")), 40)
check("a song with no words: the ticker knows it has none", n and v, v and v["pikaraoke"].get("note"))
said = watch(170, lambda s: "NOW SINGING" in s and "DANCE" in s and "IS SINGING" in s)
check("a song with no words, Words picked: the sign says NOW SINGING and the song instead", "NOW SINGING" in said.upper() and "DANCE" in said.upper(), re.sub(r"\s+", " ", said)[-150:])
check("...and who is singing it", "ALLIE IS SINGING" in said.upper())
get(T + "/api/karaoke", {"action": "pk_skip"}); time.sleep(3)

# ---- Song name
choose("song"); n = playing()
v = wait(lambda: (lambda v: v if not v.get("on") and not v["pikaraoke"].get("driving") else None)(get(T + "/api/karaoke")), 15)
check("Song name: the words come off the sign", v is not None)
said = watch(170, lambda s: "NOW SINGING" in s and "IS SINGING" in s)
if "IS SINGING" not in said.upper():                 # the song changed while its line was going by: the next one's line
    playing(); said += " " + watch(170, lambda s: "IS SINGING" in s)
n2 = playing()
check("Song name: the scrolling line says NOW SINGING", "NOW SINGING" in said.upper(), re.sub(r"\s+", " ", said)[-150:])
check("Song name: ...with the song", key(n) in said.upper() or key(n2) in said.upper(), key(n) + " / " + key(n2))
check("Song name: ...and who is singing it", "IS SINGING" in said.upper())

# ---- Just scores
choose("none"); time.sleep(3)
said = watch(25)
check("Just scores: neither the words nor the song", "SINGING" not in said.upper() and "OF THE SONG" not in said.upper(), re.sub(r"\s+", " ", said)[:100])

# ---- and back to Words
choose("words"); playing()
v = wait(lambda: (lambda v: v if v.get("on") and v["pikaraoke"].get("driving") else None)(get(T + "/api/karaoke")), 30)
check("back to Words: the words return by themselves", v, v and v.get("line"))
print("%d of %d passed" % (sum(res), len(res)))
sys.exit(0 if all(res) else 1)
