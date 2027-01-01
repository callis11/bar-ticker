"""One-time clean-up of the ticker's program (ticker.py), Jan 1, 2027. Three things nothing uses any more go:

  1. the "stand-in" mode (ticker.py --standin: this program run ON a karaoke PC to serve the phone app there, with
     its admin PIN for a travelling player). The karaoke PCs have their own app since PC version 186.
  2. support for a plain PiKaraoke as the karaoke player (its own search, enqueue and download pages). Both karaoke
     PCs run our player (barkaoke.py), and taking a slow answer for "a plain PiKaraoke" is what broke the app on
     New Year's Eve. The ticker now never asks which player it is.
  3. names nothing refers to.

What puts the karaoke PC's words, or the song's name, on the LEDs is NOT touched (pikaraoke_loop, Karaoke,
nowplaying_segments) -- except that "Words" now falls back to the song's name when a song has no words.

    python3 cut_ticker.py IN.py OUT.py

Every edit is exact and asserted: if the text isn't found the stated number of times, this stops."""
import re, sys
sys.path.insert(0, "/tmp/cut/srv")
from cutlib import drop_branches, prune, set_def
src = open(sys.argv[1], encoding="utf-8").read()
n0 = src.count("\n")


def sub(old, new, count=1):
    global src
    c = src.count(old)
    assert c == count, "expected %d of %r, found %d" % (count, old[:90], c)
    src = src.replace(old, new)


def rsub(pat, new, count=1, flags=re.S):
    global src
    c = len(re.findall(pat, src, flags))
    assert c == count, "expected %d of /%s/, found %d" % (count, pat[:90], c)
    src = re.sub(pat, new, src, flags=flags)


# ---------------- 1. the stand-in mode ----------------
sub('"engine": ENGINE.status(), "ver": CODE_VER, "standin": STANDIN[0]}', '"engine": ENGINE.status(), "ver": CODE_VER}')
sub('''        if STANDIN[0]:                                # a karaoke PC standing in has no LED sign: no words to line up
            return False                              # (Karaoke Go's Atom spent time on lyric lookups for nothing)
''', '')
sub("                time.sleep((2.5 if STANDIN[0] else 1) if n is not None else 3)", "                time.sleep(1 if n is not None else 3)")
sub('''                # count it for the Top 10 / faves (both versions = one song; the open mic's songs nobody picked don't
                # count). Before the words check: a stand-in (Karaoke Go) has no words to line up, and skipped this,
                # so its Top 10 never filled (Andrew, Dec 25).
''', '''                # count it for the Top 10 / faves (both versions = one song; the open mic's songs nobody picked don't
                # count)
''')
# the music choice a stand-in kept in a file
rsub(r'\nSTANDIN_MODE = os\.path\.join\(HERE, "standin-mode\.json"\)\n\n\ndef standin_mode_keep\(\):.*?\ndef standin_mode_forget\(\):\n    try:\n        os\.remove\(STANDIN_MODE\)\n    except OSError:\n        pass\n', "\n")
rsub(r"\n[ \t]*standin_mode_keep\(\)[^\n]*", "", len(re.findall(r"\n[ \t]*standin_mode_keep\(\)[^\n]*", src)) - 0)
# the pages: no admin gate, no place stamped on them, no PC remote served from here
sub('''                if admin_gate() and not self.is_admin():        # a travelling player: the app is the admin page, PIN first
                    return self.send(302, b"", "text/plain", {"Location": "/play?admin=1"})
                # the Pi's copy says''', '''                # the Pi's copy says''')
sub('''                if STANDIN[0]:                             # the karaoke PC standing in: the app shows its Music part only
                    page = self.page_body(page)
''', '')
rsub(r'            elif path == "/remote" and STANDIN\[0\]:.*?\n                    self\.send\(502, \("The karaoke PC\'s remote didn\'t answer: %s" % e\)\.encode\(\), "text/plain"\)\n', "")
sub('''                if path == "/ipad" and admin_gate() and not self.is_admin():
                    return self.send(302, b"", "text/plain", {"Location": "/ipad-play?admin=1"})
''', '')
sub('''                if STANDIN[0]:
                    page = self.page_body(page)
''', '')
sub('''                if STANDIN[0]:                             # the karaoke PC standing in: guests get the Music part only
                    page = self.page_body(page)
''', '')
rsub(r'                if STANDIN\[0\]:                           # a karaoke PC on its own, set to Jukebox on the PC or No music: there is\n.*?else \["The music is off right now", "Ask the host to turn karaoke on\."\]\}\)\n', "")
rsub(r'            elif path == "/api/admin":                    # is there an admin PIN here, and has this phone given it\?\n[^\n]*\n', "")
rsub(r'            if admin_gate\(\) and not self\.is_admin\(\):          # a travelling player: guests pick songs and play trivia, the\n.*?                    return self\.send\(403, \{"error": "Admin PIN needed", "admin": True\}\)\n', "")
rsub(r'            if path == "/api/input" and STANDIN\[0\]:.*?\n                    return self\.send\(200, \{"ok": False, "error": str\(e\)\[:80\]\}\)\n', "")
sub('''w = j.get("what") or ("karaoke" if SPOTIFY.cfg.get("mode") == "pikaraoke" or STANDIN[0] else "spotify")''', '''w = j.get("what") or ("karaoke" if SPOTIFY.cfg.get("mode") == "pikaraoke" else "spotify")''')
rsub(r'        def is_admin\(self\):\n.*?\n\n        def page_body\(self, page\):\n.*?\n            return page\.replace\(b"<body>", tag\.encode\(\), 1\)\n\n', "")
# the program's start
sub('''    ap.add_argument("--standin", action="store_true", help="karaoke PC: stand in for a ticker that's switched off (the apps and karaoke only, no LEDs)")\n''', '')
rsub(r'    elif args\.standin:\n.*?                if quiet >= 6:\n                    os\._exit\(0\)\n', "")

# buttons only a stand-in's page had: the PC's health line, its 🔄 Update, Karaoke Go's Wi-Fi; and the admin PIN's own page
n_before = src.count("\n")
src, n_act = drop_branches(src, ("make_handler", "do_POST"), lambda t: any(a in t for a in ('"pc_info"', '"pc_update"', '"pc_wifi"')), in_try=True, in_branch='"/api/karaoke"')
assert n_act == 3, n_act
src, n_adm = drop_branches(src, ("make_handler", "do_POST"), lambda t: '"/api/admin"' in t, in_try=False)
if n_adm == 0:
    src, n_adm = drop_branches(src, ("make_handler", "do_POST"), lambda t: '"/api/admin"' in t, in_try=True)
assert n_adm == 1, n_adm

# ---------------- 2. a plain PiKaraoke ----------------
sub('''        self.seen_at, self.driving, self.source, self.app = 0.0, False, "", ""''', '''        self.seen_at, self.driving, self.source = 0.0, False, ""''')
sub('''        """Songs for a guest (or the owner). Our player: karaoke version or music video, songs already on the PC
        first. PiKaraoke: what's on the PC, then YouTube karaoke versions."""
        if self.app == "barkaoke":
            j = json.loads(self.call("/api/search?kind=%s&q=%s" % ("video" if kind == "video" else "karaoke", urllib.parse.quote(q)), timeout=60) or b"{}")
            return self.rows(j)
        return self.search_pk(q)
''', '''        """Songs for a guest (or the owner): the karaoke version or the music video, songs already on the PC first."""
        j = json.loads(self.call("/api/search?kind=%s&q=%s" % ("video" if kind == "video" else "karaoke", urllib.parse.quote(q)), timeout=60) or b"{}")
        return self.rows(j)
''')
sub('''        if self.app != "barkaoke":
            raise ValueError("The karaoke PC isn't running our player")
        try:
            j = json.loads(self.call("/api/alts?id="''', '''        try:
            j = json.loads(self.call("/api/alts?id="''')
rsub(r'''        """Who's up next on PiKaraoke, plus songs still downloading, for the guests' page\."""
        if self\.app == "barkaoke":                            # our player lists songs still downloading in its line
            return (\[\{"who": .*?
                    for q in self\.queue if isinstance\(q, dict\)\])
        line = \[\{"who": .*?
        return line
''', lambda m: '''        """Who's up next on the karaoke PC, songs still downloading included, for the guests' page."""
        return ''' + re.sub(r"\n            ", "\n    ", m.group(1)) + "\n")
rsub(r'''        if self\.app == "barkaoke" and j\.get\("yt"\):            # our player: it fetches it if it doesn't have it yet
(.*?)
        elif j\.get\("pk_song"\):.*?
        else:
            raise ValueError\("Pick a song"\)
''', lambda m: '''        if not j.get("yt"):
            raise ValueError("Pick a song")
''' + re.sub(r"(?m)^    ", "", m.group(1)) + "\n")
# which player is it? Never asked now. The once-a-minute look at /api/info stays for one thing: a travelling player
# ("Karaoke Go") answering to the karaoke PC's name must never be taken for the PC at home.
rsub(r'''            # WHICH PLAYER IS IT \(Dec 31, 2026\)\..*?
            ours = "holding_file" in n or "alt_ready" in n
            if ours:
                self\.app = "barkaoke"
            if time\.time\(\) - getattr\(self, "_app_at", 0\) > 60:
                self\._app_at = time\.time\(\)
                traveller = False
                try:
                    info = json\.loads\(self\.call\("/api/info", timeout=2\) or b"\{\}"\)
                    self\.app = info\.get\("app"\) or "pikaraoke"
                    traveller = bool\(info\.get\("travel"\)\) and not STANDIN\[0\] and self\.base\(\) != self\.named\(\)   # \(found by name, not set by number\)
                except Exception as e:
                    if isinstance\(e, urllib\.error\.HTTPError\) and e\.code == 404 and not ours:
                        self\.app = "pikaraoke"[^\n]*
                    elif not self\.app:
                        self\._app_at = [^\n]*
                if traveller:                                   # that's Karaoke Go answering to the karaoke PC's name
                    self\.not_home\(\)
                    raise ValueError\("a travelling player answered"\)
            if self\.app == "barkaoke":
                self\.push_hits\(\)
''', '''            # Once a minute: is this really the PC at home? A travelling player ("Karaoke Go") that answers to the
            # karaoke PC's name is not: the ticker has nothing to do with it. A slow or failed look changes nothing.
            # (Until Jan 2027 this look also decided "our player or a plain PiKaraoke", and a busy PC that missed its
            # 2 s was taken for a plain PiKaraoke: the app fell back to an old view on New Year's Eve. There is only
            # our player now, so nothing asks.)
            if time.time() - getattr(self, "_app_at", 0) > 60:
                self._app_at = time.time()
                traveller = False
                try:
                    info = json.loads(self.call("/api/info", timeout=2) or b"{}")
                    traveller = bool(info.get("travel")) and self.base() != self.named()   # (found by name, not set by number)
                except Exception:
                    pass
                if traveller:                                   # that's Karaoke Go answering to the karaoke PC's name
                    self.not_home()
                    raise ValueError("a travelling player answered")
            self.push_hits()
''')
sub('''                "app": self.app,
''', '''                "app": "barkaoke",                                # (a page left open since before Jan 2027 still asks which player this is)
''')
sub('''            self._app_at = 0                                            # ...and ask the player there which one it is at once''', '''            self._app_at = 0                                            # ...and look at once whether it is a travelling player''')
sub('''    if PIKARAOKE.app != "barkaoke":
        PIKARAOKE.poll(with_queue=False)
    kind = "video" if PIKARAOKE.app == "barkaoke" else "karaoke"    # Sing along first; karaoke if there's no good one
    res = [r for r in PIKARAOKE.search(q, kind) if (r.get("yt") or r.get("pk_song") or r.get("pk_url")) and (kind == "karaoke" or (r.get("score") or 0) >= 1)]
    if not res and kind == "video":
        kind = "karaoke"
        res = [r for r in PIKARAOKE.search(q, kind) if r.get("yt") or r.get("pk_song") or r.get("pk_url")]
''', '''    kind = "video"                                                  # Sing along first; karaoke if there's no good one
    res = [r for r in PIKARAOKE.search(q, kind) if r.get("yt") and (r.get("score") or 0) >= 1]
    if not res:
        kind = "karaoke"
        res = [r for r in PIKARAOKE.search(q, kind) if r.get("yt")]
''')
rsub(r'''    if PIKARAOKE\.app == "barkaoke" and pick\.get\("yt"\):
(        body = \{"who": "The bar", "yt": pick\["yt"\].*?
        eid = \(out\.get\("entry"\) or \{\}\)\.get\("id"\))
    else:
        PIKARAOKE\.request\("The bar", pick\)
        eid = None
''', lambda m: re.sub(r"(?m)^    ", "", m.group(1)) + "\n")
sub('''"pk": True, "app": PIKARAOKE.app, "mode": "pikaraoke"''', '''"pk": True, "app": "barkaoke", "mode": "pikaraoke"''')
sub('''"pk": True, "app": PIKARAOKE.app})''', '''"pk": True, "app": "barkaoke"})''')
sub("# not the Pi (the karaoke PC standing in, a laptop): any bold face will do,", "# not the Pi (a laptop, or the karaoke PC running the words engine): any bold face will do,")

# ---------------- "Words", and a song that has none: the song's name instead ----------------
sub('''        if PARTY.get("nowplaying") and not PIKARAOKE.driving and n.get("now_playing"):''',
    '''        # "Song name" is picked, or "Words" is and this song has none on the sign (none found, or not yet): the
        # ticker always says the words or what song is on (Andrew, Jan 1, 2027). "Just scores" shows neither.
        if (PARTY.get("nowplaying") or PIKARAOKE.words_on()) and not PIKARAOKE.driving and n.get("now_playing"):''')

# ---------------- 3. what nothing refers to any more ----------------
src, removed = prune(src)
left = re.findall(r"\bSTANDIN\b|standin_|--standin|standing in\b|admin_gate|is_admin|page_body|self\.app\b|PIKARAOKE\.app\b|search_pk|pk_song", src)
assert not left, sorted(set(left))
src = re.sub(r"\n{4,}", "\n\n\n", src)
open(sys.argv[2], "w", encoding="utf-8", newline="\n").write(src)
print("%d -> %d lines" % (n0, src.count("\n")))
print("no longer referred to, removed:", ", ".join("%s (%d)" % r for r in removed))
