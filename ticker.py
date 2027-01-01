#!/usr/bin/env python3
"""
ParlayLabs Bar Ticker
---------------------
Scrolls every game on today (NFL, NBA, college football, college hoops, NHL, MLB)
with live scores and pre-game odds, plus ParlayLabs parlay results, across a chain of
HUB75 LED panels on a Raspberry Pi.

- Lions / Pistons / MSU touchdowns, wins and close games flash a full-screen alert.
- A control page on your home Wi-Fi (http://ticker.local) lets you pick what shows:
  scroll everything, stay on one game, a picture or GIF, or your own message.

Run on the Pi:      sudo python3 ticker.py
Try it on a PC:     python3 ticker.py --sim --demo        (control page at http://localhost:8080)
Scroll GIF:         python3 ticker.py --preview
Alert GIF:          python3 ticker.py --test-alert td     (td / win / close)
"""
import argparse, colorsys, html, io, json, math, os, random, re, subprocess, sys, tempfile, time, threading, urllib.parse, urllib.request
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageSequence
import pictures

if os.name == "nt":
    # On the karaoke PC this file runs as the Spotify words engine and as the stand-in, both under pythonw, which has
    # no window of its own. Any program it then starts (ffmpeg, git, pip, adb) got a black window of its own for a
    # moment, in front of the TV page, and the Windows taskbar came up with it. The engine looks for its line-in box
    # with ffmpeg every 10 seconds while none is plugged in: that was a flash on the TV every 10 seconds (Andrew,
    # Dec 14). So every program started from here is started with no window at all.
    _popen_init = subprocess.Popen.__init__

    def _popen_no_window(self, *a, **kw):
        kw["creationflags"] = kw.get("creationflags", 0) | 0x08000000      # CREATE_NO_WINDOW
        _popen_init(self, *a, **kw)
    subprocess.Popen.__init__ = _popen_no_window

HERE = os.path.dirname(os.path.abspath(__file__))

# ------------------------------------------------------------------ settings
TIMEZONE      = "America/Detroit"   # game times and the clock always show in this time zone, whatever the Pi is set to
def _panel_cfg():
    """(panel count, Pi end at the right?, panels upside down?) from panels.txt next to ticker.py, e.g. `2 right`.
    The number is how many 128x64 panels are wired up (each is 320 mm); everything is laid out and centered for it.
    Add `right` if the Pi's ribbon plugs into the RIGHT-hand panel (as you face the front) and the others chain off
    it toward the left. Add `flip` if the panels come up upside down. TICKER_PANELS=3 also works (number only).
    Updates from GitHub never touch panels.txt. No file = 5 panels, Pi end at the left."""
    words = (os.environ.get("TICKER_PANELS") or "").split()
    if not words:
        try:
            words = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "panels.txt")).read().lower().split()
        except OSError:
            words = []
    n = next((int(w) for w in words if w.isdigit()), 5)
    # "map 2:1 2:2 1:1 1:2 3:1x": port:place for each of the 5 panel spots, left to right; x = that panel is switched off
    # (not there yet / taken out). The ticker uses only the panels that are on, side by side.
    wiring = []
    for w in words[words.index("map") + 1:] if "map" in words else []:
        try:
            o, sp = w.rstrip("fx").split(":")
            wiring.append((int(o), int(sp) - 1, "f" in w[-2:], not w.endswith("x")))
        except ValueError:
            break
    custom = [(o, sp, fl) for o, sp, fl, on in wiring[:5] if on]
    if custom:
        n = len(custom)
    return max(1, min(5, n)), "right" in words, "flip" in words, custom[:5], wiring[:5]
PANELS, PI_AT_RIGHT, PANELS_FLIPPED, CUSTOM_MAP, WIRING = _panel_cfg()   # 128x64 P2.5 panels chained left-to-right
ROWS, COLS    = 64, 128
W             = COLS * PANELS   # 640 x 64 pixels
K             = ROWS // 32      # drawing scale (sizes below were first worked out for a 32-tall strip)
SCROLL_SPEED  = 80         # pixels per second (P2.5 pixels are small: 80 px/s is a relaxed crawl)
REFRESH_SEC   = 5          # default refresh for the whole board (changeable on the phone page, 5-60 s)
FAST_SEC      = 5          # leagues where my team (or the game you picked) is live: always this fast
ALERT_SECONDS = 10         # how long an alert takes over the ticker
WEB_PORT      = 80         # control page: http://ticker.local (set hostname "ticker" in Pi Imager)
GPIO_SLOWDOWN = 6          # higher = slower, cleaner signal to the panels (Pi 4: 4-6). Raise it if you see sparkles/noise
PWM_BITS      = 8          # color depth 1-11. Lower = faster refresh, so no smear/flicker when your eyes or a camera move
BONNET        = "triple"   # "triple" = Adafruit Triple LED Matrix Bonnet #6358, "single" = RGB Matrix Bonnet #3211
# Which Bonnet output drives each panel, left to right as you face the ticker:
#   (output 1-3, place in that output's chain starting at 0, mounted upside down?)
# Split over the Triple Bonnet's 3 outputs, each output only feeds 1-2 panels, so the picture refreshes
# ~2.5x faster than one long chain of 5 (smoother, no flicker on phone cameras).
# Run `sudo python3 ticker.py --test-panels` once it's built: each panel shows its number, so a mix-up is easy to fix here.
PANEL_MAP     = [(1, 0, False), (1, 1, False),      # output 1 -> panels 1 and 2
                 (2, 0, False), (2, 1, False),      # output 2 -> panels 3 and 4
                 (3, 0, False)]                     # output 3 -> panel 5
if BONNET == "single":                              # one output: all of them in a row
    PANEL_MAP = [(1, i, False) for i in range(PANELS)]
PANEL_MAP = PANEL_MAP[:PANELS]                      # fewer panels wired up: use the first ones
if PI_AT_RIGHT:
    # Wired from the right (what's built): port 1 = the two far-right panels, port 2 = the middle one, port 3 = the two
    # far-left. In each pair the right-hand panel plugs into the bonnet and the left one chains off it. Panels are added
    # from the right, so with 2, 3, 4 panels the ports fill in this order. Listed here right to left:
    FROM_RIGHT = [(1, 0, False), (1, 1, False), (2, 0, False), (3, 0, False), (3, 1, False)]
    PANEL_MAP = FROM_RIGHT[:PANELS][::-1] if BONNET != "single" else [(1, i, False) for i in range(PANELS)][::-1]
if CUSTOM_MAP:                                      # set on the phone page (Wiring): exactly what's plugged in where
    PANEL_MAP = CUSTOM_MAP
if PANELS_FLIPPED:
    PANEL_MAP = [(o, sp, not fl) for o, sp, fl in PANEL_MAP]
def tfmt(t, fmt):
    """strftime with "%-I" style (no leading zero). That spelling is Linux's; Windows wants "%#I" and raises
    "Invalid format string" on the other, which stopped this program at start on the karaoke PC (Dec 13)."""
    return t.strftime(fmt.replace("%-", "%#") if os.name == "nt" else fmt)


FONT_PATH     = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
if not os.path.exists(FONT_PATH):                    # not the Pi (the karaoke PC standing in, a laptop): any bold face will do,
    FONT_PATH = next((f for f in (                   # nothing is drawn on LEDs there, but the program must still start
        os.path.join(HERE, "fonts", "Oswald-SemiBold.ttf"), os.path.join(HERE, "fonts", "BarlowCondensed-Bold.ttf"),
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arialbd.ttf"),
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "segoeuib.ttf"),
        "/Library/Fonts/Arial Bold.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf") if os.path.exists(f)), FONT_PATH)
os.environ["TZ"] = TIMEZONE
if hasattr(time, "tzset"):
    time.tzset()
FONT_SIZE     = 36         # one-line text (headers, ParlayLabs, messages)
LINE_SIZE     = 25         # each line of a two-line game (away team on top, home underneath)
SETTINGS_FILE = os.path.join(HERE, "settings.json")
ALERTS_FILE = os.path.join(HERE, "alerts", "alerts.ticker")   # alerts you sent to GitHub from the laptop page
ALERTS_LOADED = os.path.join(HERE, "alerts-loaded.json")      # which version of that file is already on here
ALERTS_URL = "https://raw.githubusercontent.com/callis11/bar-ticker/main/alerts/alerts.ticker"
IMAGE_FILE    = os.path.join(HERE, "custom_image")      # the single picture from before the library (imported once)
PIC_DIR       = os.path.join(HERE, "pictures")          # your picture library (pictures, GIFs, videos)
PIC_EVERY     = [0, -1, 2, 5, 10]                       # pictures in the ticker: off / after each lap / every N minutes

# My teams, per league (DET in the NHL/MLB is the Red Wings/Tigers, so leagues matter)
#   (league, ESPN abbreviation): (name on the alert, main color, second color)
MY_TEAMS = {
    ("NFL", "DET"): ("LIONS",    (0, 118, 182), (190, 195, 200)),
    ("NBA", "DET"): ("PISTONS",  (200, 16, 46), (29, 66, 138)),
    ("CFB", "MSU"): ("SPARTANS", (0, 150, 70),  (255, 255, 255)),
    ("CBB", "MSU"): ("SPARTANS", (0, 150, 70),  (255, 255, 255)),
}
# "Close game" = late in the game and within this many points
CLOSE = {
    "NFL": dict(period=4, clock=8 * 60, margin=8),   # 4th quarter, under 8:00, one score
    "CFB": dict(period=4, clock=8 * 60, margin=8),
    "NBA": dict(period=4, clock=5 * 60, margin=6),   # 4th quarter, under 5:00
    "CBB": dict(period=2, clock=5 * 60, margin=6),   # 2nd half, under 5:00
    "NHL": dict(period=3, clock=10 * 60, margin=1),  # 3rd period, under 10:00, one goal (or OT)
    "MLB": dict(period=7, clock=None, margin=2),     # 7th inning or later, within 2 runs
}
CLOSE_GAMES = "@close"     # put in game_ids to follow every close game automatically
LIVE_GAMES  = "@live"      # follow every game in progress ("@live:NFL" for one league)
MY_GAMES    = "@mine"      # follow the Lions, Pistons and MSU
LINGER_SEC  = 15 * 60      # live games stay on this long after they end

def late(g):
    rule = CLOSE.get(g["league"])
    if not rule or g["state"] != "in":
        return False
    if g["period"] > rule["period"] or rule["clock"] is None:
        return g["period"] >= rule["period"]
    return g["period"] == rule["period"] and g["clock"] <= rule["clock"]

def is_close(g):
    """Late in the game and within one score (see CLOSE)."""
    return late(g) and abs(g["ascore"] - g["hscore"]) <= CLOSE[g["league"]]["margin"]

def is_ot(g):
    """Overtime (or extra innings)."""
    return g["state"] == "in" and (g.get("period") or 0) > REG_PERIODS.get(g["league"], 99)

def favorite(g):
    """"away" / "home": the team expected to win (better ranking or seed, else a big moneyline favorite), or None."""
    ar, hr = g.get("arank"), g.get("hrank")
    if ar and (not hr or ar < hr):
        return "away"
    if hr and (not ar or hr < ar):
        return "home"
    try:
        ma, mh = int(g.get("mla")), int(g.get("mlh"))
    except (TypeError, ValueError):
        return None
    return "away" if ma <= -200 and ma < mh else "home" if mh <= -200 and mh < ma else None

def is_upset(g):
    """Upset watch: late, and the favorite is losing."""
    fav = favorite(g)
    if not fav or not late(g):
        return False
    me, them = ("ascore", "hscore") if fav == "away" else ("hscore", "ascore")
    return g[me] < g[them]

TAKE_INFO = {"close": ("CLOSE GAME", (255, 170, 0), (255, 255, 255)), "ot": ("OVERTIME", (230, 40, 40), (255, 255, 255)),
             "upset": ("UPSET WATCH", (170, 60, 255), (255, 255, 255)), "final": ("FINAL", (40, 40, 40), (255, 215, 0))}

PARLAYLABS = "https://callis11.github.io/parlay-lab"
PL_REFRESH = 600           # check ParlayLabs every 10 minutes
PL_SPORTS  = {"NFL": "", "NBA": "/nba", "CFB": "/cfb", "CBB": "/cbb"}
WX_DEFAULT_PLACE = "Somerset Center, Michigan"   # weather town (change it on the phone: town name or ZIP)
DEFAULT_STOCKS = ["AAPL", "NVDA", "TSLA"]          # "My stocks" (change on the phone)
BIG_INDEXES = ["^GSPC", "^DJI", "^IXIC"]           # "The big ones": S&P 500, Dow, Nasdaq
DEFAULT_CRYPTO = ["BTC-USD", "ETH-USD", "SOL-USD"]
STOCK_ALERT_CHOICES = (2, 3, 5)                   # "moved this many % today" choices for the stock-mover alert

ESPN = "https://site.api.espn.com/apis/site/v2/sports"
LEAGUES = [  # (label, espn path, color)
    ("NFL", "football/nfl",                      (0, 120, 255)),
    ("NBA", "basketball/nba",                    (255, 90, 0)),
    ("CFB", "football/college-football",         (0, 200, 90)),
    ("CBB", "basketball/mens-college-basketball",(160, 80, 255)),
    ("NHL", "hockey/nhl",                        (200, 200, 200)),
    ("MLB", "baseball/mlb",                      (255, 40, 40)),
]
ROW_SRCS = ["games", "mix", "weather", "standings", "stocks", "parlay", "crawl", "off"]   # what a row of the split screen shows
PL_HIDDEN = True                                 # ParlayLabs hidden for now (a "how am I doing" version comes later)
TAKE_KINDS = ("close", "ot", "upset", "final")    # big moments in other games: close late, overtime, upset watch, final buzzer
TAKE_HOLD = 90                                   # a taken-over game stays up this long after it stops being a big moment
REG_PERIODS = {"NFL": 4, "CFB": 4, "NBA": 4, "CBB": 2, "NHL": 3, "MLB": 9}
CHAN = {"on": True}                              # show the TV channel next to every game
TOP_N = 10                                       # "all sports": the best ten games (the phone can expand it)
PIN_CHOICES = ["off", "mine", "live", "close", "picked"]   # split screen: what stays on the top row
TOP_H      = ROWS // 2 - 1                       # top row height when split (then a divider line, then the bottom row)
BOTTOM_H   = ROWS // 2
MOTIONS = ["scroll", "cut", "fade", "flash", "slide", "push"]   # crawl, or one item at a time
EFFECTS = ["steady", "scroll", "blink", "rainbow", "fireworks"]          # message styles
SCROLL_CHOICES = ["NFL", "NBA", "CFB", "CBB", "NHL", "MLB", "PL"]   # PL = ParlayLabs results
ROW_LEAGUES = ["NFL", "NBA", "CFB", "CBB", "NHL", "MLB", "BOWL", "MM"]   # a row's sports: BOWL = bowl games, MM = March Madness
CFB_TOP25_ONLY = True      # college slates are huge; scroll only ranked teams + my teams

WHITE, GOLD, GREEN, RED, GRAY = (255,255,255), (255,190,0), (0,230,80), (255,40,40), (130,130,130)
ODDS_COLOR, DOT = (0, 200, 200), ("  •  ", (60, 60, 60))

EXTRAS = ["trivia", "lastnight", "myweek", "fbweek", "standings", "countdown", "leaders", "pickem"]   # what the Extras screens can show
TRIVIA_CATS = ["LIONS", "NFL", "PISTONS", "NBA", "MSU", "COLLEGE", "RED WINGS", "NHL", "TIGERS", "MLB", "GOLF", "SOCCER", "OLYMPICS", "SPORTS TRIVIA"]

# ------------------------------------------------------------------ control state (set from the phone)
class Control:
    KEYS = {"mode": "scroll", "leagues": [], "game_ids": [], "rotate": 10, "message": "GO LIONS!", "color": "#ffbe00",
            "brightness": 60, "tv_delay": 0, "tv_teams": True, "alerts": True, "fit": "contain",
            "refresh": REFRESH_SEC, "odds": ["ou", "ml"], "odds_on": True,
            "msg_in_scroll": False, "effect": "steady",
            "group": "league", "days": "week", "pl_parts": ["record", "parlays", "props"], "pl_on": False,
            "speed": SCROLL_SPEED, "motion": "scroll", "hold": 5,
            "pl_count": 5, "pl_sports": [], "prop_types": [], "game_motion": "slide", "ranks": True,
            "sports_on": True, "stocks_on": True, "stocks": list(DEFAULT_STOCKS), "wx_on": True, "wx_place": WX_DEFAULT_PLACE, "wx_parts": ["now", "forecast"],
            "wx_places": [WX_DEFAULT_PLACE], "wx_days": 3, "wx_mode": "scroll", "wx_secs": 8, "wx_every": -1,
            # each section picks its own style: "scroll" (in the crawl) or a held one (fade/flash/cut/slide/push), one item at a time
            "sports_style": None, "pl_style": None, "stock_style": None, "wx_style": None, "sports_every": -1, "pl_every": -1,
            "stock_sets": ["big"], "crypto": list(DEFAULT_CRYPTO), "stock_mode": "scroll", "stock_secs": 8, "stock_every": -1,
            "wx_alerts": True, "wx_alert_level": "warnings", "stock_alerts": True, "stock_alert_pct": 3,
            "game_speed": SCROLL_SPEED, "msg_on_image": False, "pin": "off", "pin_last": "picked", "pin_leagues": [], "bottom_on": True, "top_src": "games", "bot_src": "mix", "bot_pin": "all", "bot_leagues": [], "top_ids": [], "bot_ids": [], "top_more": False, "bot_more": False, "take_on": True, "take_where": "bot", "take_kinds": list(TAKE_KINDS), "take_leagues": [], "take_secs": 8, "chan_on": True, "chill": False,
            # pictures: which ones (empty = all), one played on its own, seconds each, order, change style,
            # how often one pops up in the ticker, LED color boost
            "pic_ids": [], "pic_solo": "", "pic_secs": 10, "pic_order": "inorder", "pic_fx": "fade",
            "pic_every": 0, "pic_boost": True, "look": "classic",
            "shows": [{"id": "golions", "name": "Go Lions", "in_ticker": False, "c1": "#0076b6", "c2": "#ffffff",
                       "steps": [{"kind": "words", "text": "GO LIONS!", "fx": "steady", "bg": "color", "secs": 5}]}],
            "show_id": "", "show_every": -1, "logos": True,
            # Extras: trivia, last night's finals, standings, countdown to my teams' games, stat leaders (held screens)
            "extra_on": True, "extras": list(EXTRAS), "myweek_added": False, "fbweek_added": False, "extra_style": "fade", "extra_every": 5, "extra_times": {}, "trivia_secs": 12, "trivia_cats": [],
            "line_alerts": True, "wp_bar": False, "play_on": True,
            "slowdown": GPIO_SLOWDOWN,      # signal timing to the panels (Setup tab); takes effect on restart
            "smooth": "normal",             # scrolling smoothness vs color depth (Setup tab); takes effect on restart
            "scan": "progressive",          # panel row order: progressive or interlaced (Setup tab); restart
            # your messages on a schedule: [{"text", "days": [0-6, Mon=0], "start": "16:00", "end": "18:00", "color"}]
            "sched": [],
            # your own alert looks, per team and kind: {"NFL|DET|td": {...}} (see alert_theme)
            "themes": {},
            # favorite teams (gold, My teams, alerts): starts with the Lions, Pistons and MSU; add any team from the phone
            "favorites": [{"league": lg, "abbr": ab, "name": nm, "c1": "#%02x%02x%02x" % c1, "c2": "#%02x%02x%02x" % c2}
                          for (lg, ab), (nm, c1, c2) in MY_TEAMS.items()]}

    def __init__(self):
        self.__dict__.update(self.KEYS)
        self.lib = pictures.Library(PIC_DIR, W, ROWS)
        self.last_frame = Image.new("RGB", (W, ROWS))
        self.version = 0            # bumps on every change so the display redraws
        try:
            self.update(json.load(open(SETTINGS_FILE)), save=False)
        except (OSError, ValueError):
            pass
        if os.path.exists(IMAGE_FILE):                 # picture from before the library: becomes its first entry
            try:
                it = self.lib.import_legacy(IMAGE_FILE, self.fit)
                if self.mode == "image":
                    self.pic_solo = it["id"]
            except Exception:
                pass
        if self.mode == "image" and not self.lib.ready_ids():
            self.mode = "scroll"
        self.warm_themes()

    def style(self, kind):
        """A section's style right now. Chill shows sports, weather, stocks... full screen, one at a time, so a
        section set to Scroll fades in as a screen while Chill is on (your picks are kept for the other buttons)."""
        st = getattr(self, kind + "_style")
        return "fade" if self.chill and self.pin == "off" and st == "scroll" else st

    def update(self, d, save=True):
        if d.get("wx_place") and "wx_places" not in d:    # older single-town setting
            d = dict(d, wx_places=[d["wx_place"]])
        if d.get("game_id") and "game_ids" not in d:      # older single-game setting
            d = dict(d, game_ids=[d["game_id"]])
        for k, v in d.items():
            if k in self.KEYS:
                setattr(self, k, v)
        self.game_ids = [str(i) for i in (self.game_ids or [])][:40]
        self.rotate = max(3, min(60, int(self.rotate)))
        if self.mode == "game":                   # Scroll all + Games are one Ticker now
            self.mode = "scroll"
        self.leagues = [l for l in (self.leagues or []) if l in SCROLL_CHOICES and l != "PL"]  # sports; empty = all
        self.odds = [o for o in (self.odds or []) if o in ("ou", "ml", "spread")]
        self.msg_in_scroll = bool(self.msg_in_scroll)
        self.odds_on = bool(self.odds_on)
        self.msg_on_image = bool(self.msg_on_image)
        self.group = "time" if self.group == "time" else "league"
        self.days = "today" if self.days == "today" else "week"
        self.pl_parts = [x for x in (self.pl_parts or []) if x in ("record", "parlays", "props")]
        self.speed = max(20, min(200, int(self.speed)))
        self.motion = self.motion if self.motion in MOTIONS else "scroll"
        self.hold = max(2, min(15, int(self.hold)))
        self.ranks = bool(self.ranks)
        self.pin = self.pin if self.pin in PIN_CHOICES else "off"
        self.pin_last = self.pin_last if self.pin_last in PIN_CHOICES and self.pin_last != "off" else "picked"
        self.pin_leagues = [l for l in (self.pin_leagues or []) if l in ROW_LEAGUES]  # top-row sports; empty = all
        self.bottom_on = bool(self.bottom_on)
        self.top_src = self.top_src if self.top_src in ROW_SRCS else "games"
        self.bot_src = self.bot_src if self.bot_src in ROW_SRCS else "mix"
        self.bot_pin = self.bot_pin if self.bot_pin in PIN_CHOICES + ["all"] and self.bot_pin != "off" else "all"
        self.bot_leagues = [l for l in (self.bot_leagues or []) if l in ROW_LEAGUES]
        self.top_ids = [str(i) for i in (self.top_ids or [])][:60]     # exact games picked for this row
        self.bot_ids = [str(i) for i in (self.bot_ids or [])][:60]
        self.top_more, self.bot_more = bool(self.top_more), bool(self.bot_more)   # "all sports": top 10 or everything
        self.take_on = bool(self.take_on)                                          # big moments in other games take over
        self.take_where = self.take_where if self.take_where in ("top", "bot", "flash") else "bot"
        self.take_kinds = [k for k in (self.take_kinds or []) if k in TAKE_KINDS]
        self.take_leagues = [l for l in (self.take_leagues or []) if l in ROW_LEAGUES]
        self.take_secs = max(3, min(20, int(self.take_secs or 8)))
        self.chan_on = bool(self.chan_on)
        if PL_HIDDEN:                                  # ParlayLabs is put away for now: off everywhere
            self.pl_on = False
            self.top_src = "games" if self.top_src == "parlay" else self.top_src
            self.bot_src = "mix" if self.bot_src == "parlay" else self.bot_src
        CHAN["on"] = self.chan_on
        self.chill = bool(self.chill)
        self.play_on = bool(self.play_on)
        self.look = set_look(self.look)
        set_logos(self.logos)
        self.pic_ids = [str(i) for i in (self.pic_ids or [])][:200]
        self.pic_solo = str(self.pic_solo or "")
        self.pic_secs = max(3, min(120, int(self.pic_secs)))
        self.pic_order = "shuffle" if self.pic_order == "shuffle" else "inorder"
        self.pic_fx = self.pic_fx if self.pic_fx in ("fade", "slide", "cut") else "fade"
        self.pic_every = int(self.pic_every) if int(self.pic_every) in PIC_EVERY else 0
        self.shows = clean_shows(self.shows)
        self.show_every = int(self.show_every) if int(self.show_every) in PIC_EVERY else -1
        if self.mode == "show" and not any(sh["id"] == self.show_id for sh in self.shows):
            self.mode = "scroll"
        self.pic_boost = bool(self.pic_boost)
        self.favorites = apply_favorites(self.favorites)      # before themes: themes belong to favorite teams
        self.themes = clean_themes(self.themes)
        SHOW_RANKS["on"] = self.ranks
        WP_BAR["on"] = bool(self.wp_bar)
        self.game_motion = self.game_motion if self.game_motion in ("cut", "fade", "flash", "slide", "push", "scroll") else "slide"
        self.game_speed = max(20, min(200, int(self.game_speed)))
        self.pl_count = max(1, min(10, int(self.pl_count)))
        self.sports_on, self.stocks_on, self.wx_on = bool(self.sports_on), bool(self.stocks_on), bool(self.wx_on)
        self.stocks = clean_symbols(self.stocks)
        places = []
        for pl_ in (self.wx_places or []):
            pl_ = str(pl_).strip()[:60]
            if pl_ and pl_.lower() not in [q.lower() for q in places]:
                places.append(pl_)
        self.wx_places = places[:WX_MAX_PLACES] or [(str(self.wx_place or "").strip() or WX_DEFAULT_PLACE)[:60]]
        self.wx_place = self.wx_places[0]                 # first town: also used for the severe-weather alerts
        self.wx_days = 5 if str(self.wx_days) == "5" else 3
        self.stock_sets = [x for x in STOCK_SETS if x in (self.stock_sets or [])]
        self.crypto = clean_symbols(self.crypto)
        legacy = self.motion if self.motion in MOTIONS else "scroll"          # the old single "How it moves" choice
        for kind in ("sports", "pl", "stock", "wx"):
            st = getattr(self, kind + "_style")
            if st not in MOTIONS:                                              # not chosen yet: carry over the old setting
                old = getattr(self, kind + "_mode", "scroll")
                st = ("fade" if legacy == "scroll" else legacy) if old in ("screen", "both") else legacy
            setattr(self, kind + "_style", st)
            e = int(getattr(self, kind + "_every"))
            setattr(self, kind + "_every", e if e in SCREEN_EVERY else -1)
        for kind in ("wx", "stock"):
            setattr(self, kind + "_secs", min(SCREEN_SECS, key=lambda v: abs(v - int(getattr(self, kind + "_secs")))))
        self.wx_parts = [x for x in (self.wx_parts or []) if x in WX_PARTS]
        self.wx_alerts, self.stock_alerts = bool(self.wx_alerts), bool(self.stock_alerts)
        self.wx_alert_level = "watches" if self.wx_alert_level == "watches" else "warnings"
        try:
            self.stock_alert_pct = min(STOCK_ALERT_CHOICES, key=lambda v: abs(v - float(self.stock_alert_pct)))
        except (TypeError, ValueError):
            self.stock_alert_pct = 3
        self.pl_sports = [x for x in (self.pl_sports or []) if x in PL_SPORTS]      # empty = all sports
        self.prop_types = [x for x in (self.prop_types or []) if x in PROP_TYPES]  # empty = all types
        if self.effect not in EFFECTS:
            self.effect = "steady"
        self.extra_on, self.line_alerts, self.wp_bar = bool(self.extra_on), bool(self.line_alerts), bool(self.wp_bar)
        self.slowdown = max(1, min(10, int(self.slowdown)))
        self.smooth = self.smooth if self.smooth in SMOOTH else "normal"
        self.scan = self.scan if self.scan in ("progressive", "interlaced") else "progressive"
        if "myweek" not in (self.extras or []) and not getattr(self, "myweek_added", False):   # new Dec 15: on once, Andrew asked for it
            self.extras = list(self.extras or []) + ["myweek"]
        self.myweek_added = True
        if "fbweek" not in (self.extras or []) and not getattr(self, "fbweek_added", False):   # new Dec 15: on once, Andrew asked for it
            self.extras = list(self.extras or []) + ["fbweek"]
        self.fbweek_added = True
        self.extras = [x for x in EXTRAS if x in (self.extras or [])]
        self.extra_style = self.extra_style if self.extra_style in MOTIONS and self.extra_style != "scroll" else "fade"
        self.extra_every = int(self.extra_every) if int(self.extra_every) in SCREEN_EVERY else 5
        et = self.extra_times if isinstance(self.extra_times, dict) else {}
        self.extra_times = {k: int(v) for k, v in et.items() if k in EXTRAS and str(v).lstrip("-").isdigit() and int(v) in EXTRA_EVERY}
        self.trivia_secs = max(5, min(30, int(self.trivia_secs)))
        self.trivia_cats = [c for c in TRIVIA_CATS if c in (self.trivia_cats or [])]   # empty = every category
        sched = []
        for m in (self.sched or [])[:12]:
            try:
                txt = str(m.get("text") or "").strip()[:80]
                st, en = str(m.get("start") or "00:00")[:5], str(m.get("end") or "23:59")[:5]
                datetime.strptime(st, "%H:%M"); datetime.strptime(en, "%H:%M")
                days = sorted({int(x) for x in (m.get("days") or range(7)) if 0 <= int(x) <= 6})
                col = str(m.get("color") or "#ffbe00")
                if txt:
                    one = {"text": txt, "days": days, "start": st, "end": en, "color": col if re.fullmatch(r"#[0-9a-fA-F]{6}", col) else "#ffbe00"}
                    if m.get("laps") is not None:          # "in the crawl N times": goes away by itself after N laps
                        one["laps"] = max(0, min(50, int(m["laps"])))
                        if one["laps"] == 0:
                            continue
                    sched.append(one)
            except (TypeError, ValueError, AttributeError):
                pass
        self.sched = sched
        self.brightness = max(5, min(100, int(self.brightness)))
        self.tv_delay = max(0, min(120, int(self.tv_delay)))
        self.tv_teams = bool(self.tv_teams)               # show my teams (score strip, alerts, next game) on the karaoke PC's TV
        self.refresh = max(5, min(60, int(self.refresh)))
        self.version += 1
        if save:
            json.dump({k: getattr(self, k) for k in self.KEYS}, open(SETTINGS_FILE, "w"))

    def show_odds(self):
        """The odds to show right now: the picks, unless the master switch is off."""
        return self.odds if self.odds_on else []

    def theme(self, key):
        """An alert theme: yours if you made one, otherwise the classic look."""
        league, abbr, kind = key.split("|")
        return dict(default_theme(league, abbr, kind), **self.themes.get(key, {}))

    def warm_themes(self):
        """Get the alert GIFs ready ahead of time, so a touchdown never waits on them."""
        for th in [{"steps": sh["steps"]} for sh in self.shows]:    # shows' pictures too
            for st in th["steps"]:
                sz = (int(round(W * st["w"] / (2 if st["side"] == "both" else 1))), ROWS) if st["kind"] == "side" else None
                for pid in (st.get("pic"), st.get("pic2")):
                    if pid:
                        self.lib.rendered_async(pid, self.pic_boost, sz)
        for key, th in self.themes.items():
            full = self.theme(key)
            size = (side_width(full), ROWS) if full["style"] == "side" else None
            for pid in th.get("pics", []):
                self.lib.rendered_async(pid, self.pic_boost, size)
            for st in th.get("steps") or []:               # built alerts: each step's pictures at their size
                sz = None
                if st["kind"] == "side":
                    sz = (int(round(W * st["w"] / (2 if st["side"] == "both" else 1))), ROWS)
                for pid in (st.get("pic"), st.get("pic2")):
                    if pid and st["kind"] != "score":
                        self.lib.rendered_async(pid, self.pic_boost, sz)

    def playlist(self):
        """Pictures to show: the one you're playing on its own, else the ones you checked (none checked = all)."""
        ready = self.lib.ready_ids()
        if self.pic_solo in ready:
            return [self.pic_solo]
        return [i for i in self.pic_ids if i in ready] or ready

    def as_dict(self):
        return {k: getattr(self, k) for k in self.KEYS}

def hex_rgb(h):
    h = (h or "#ffffff").lstrip("#")
    try:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return WHITE

# ------------------------------------------------------------------ data
def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "parlaylabs-ticker"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)

def clock_secs(txt):
    try:
        m, s = (txt or "0:00").split(":")
        return int(m) * 60 + float(s)
    except ValueError:
        return 0

def tv_channel(comp):
    """The national TV channel(s) ESPN lists for a game: "FOX", "ESPN/ABC", "Prime Video" ("" if none listed)."""
    names = []
    for b in comp.get("geoBroadcasts") or []:
        if ((b.get("type") or {}).get("shortName") or "TV") in ("TV", "Streaming") and \
                ((b.get("market") or {}).get("type") or "National") == "National":
            n = ((b.get("media") or {}).get("shortName") or "").strip()
            if n and n not in names:
                names.append(n)
    if not names:
        for b in comp.get("broadcasts") or []:
            if (b.get("market") or "national") == "national":
                names += [n for n in (b.get("names") or []) if n and n not in names]
    return "/".join(names[:2])

def when(g):
    """Start time with the channel: "Thu 1:00 PM · FOX"."""
    t = short_time(g["detail"])
    return f"{t} · {g['tv']}" if g.get("tv") else t

def parse_game(label, ev):
    comp = ev["competitions"][0]
    teams = {c["homeAway"]: c for c in comp["competitors"]}
    a, h = teams["away"], teams["home"]
    st = ev.get("status") or comp.get("status") or {}
    odds = (comp.get("odds") or [{}])[0]
    sit = comp.get("situation") or {}               # football, while it's live: down, distance, ball
    poss = str(sit.get("possession") or "")
    ids = lambda c: {str(c.get("id") or ""), str((c.get("team") or {}).get("id") or "")} - {""}
    lp = sit.get("lastPlay") or {}                  # the play that just happened (sacks, picks, field goals...)
    lp_team = str((lp.get("team") or {}).get("id") or "")
    prob = lp.get("probability") or {}
    leaders = []                                    # [(cat, player, line)]: passing / rushing / receiving, or points...
    cats = {"passingYards": "PASS", "rushingYards": "RUSH", "receivingYards": "REC", "points": "PTS",
            "rebounds": "REB", "assists": "AST", "goals": "G", "assists ": "A"}
    for grp in (comp.get("leaders") or []):
        top = (grp.get("leaders") or [{}])[0]
        if grp.get("name") in cats and top.get("athlete"):
            leaders.append((cats[grp["name"]], top["athlete"].get("shortName") or "", top.get("displayValue") or ""))
    if not leaders:                                 # basketball / hockey: leaders per team, take the best of each
        for c in comp.get("competitors") or []:
            for grp in (c.get("leaders") or [])[:1]:
                top = (grp.get("leaders") or [{}])[0]
                if top.get("athlete"):
                    leaders.append((f"{(c.get('team') or {}).get('abbreviation', '')} {cats.get(grp.get('name'), (grp.get('abbreviation') or '').upper())}".strip(),
                                    top["athlete"].get("shortName") or "", top.get("displayValue") or ""))
    note = str(((comp.get("notes") or [{}])[0] or {}).get("headline") or "")
    post = (ev.get("season") or {}).get("type") == 3
    tourney = label == "CBB" and post and "championship" in note.lower() and not re.search(r"\b(NIT|CBI|CIT|women)", note, re.I)
    return dict(
        bowl=label == "CFB" and post, tourney=tourney, event=short_event(note) if post else "",
        wp_home=prob.get("homeWinPercentage"), leaders=leaders[:3],
        tv=tv_channel(comp),
        play_id=str(lp.get("id") or ""), play_type=str((lp.get("type") or {}).get("text") or ""),
        play_text=str(lp.get("text") or ""), play_yds=lp.get("statYardage"),
        play_team="away" if lp_team and lp_team in ids(a) else "home" if lp_team and lp_team in ids(h) else "",
        down=sit.get("shortDownDistanceText") or "", spot=sit.get("possessionText") or "",
        redzone=bool(sit.get("isRedZone")),
        poss="away" if poss and poss in ids(a) else "home" if poss and poss in ids(h) else "",
        id=f"{label}-{ev['id']}", league=label,
        away=a["team"]["abbreviation"], home=h["team"]["abbreviation"],
        aname=str(a["team"].get("name") or a["team"]["abbreviation"]), hname=str(h["team"].get("name") or h["team"]["abbreviation"]),
        acolor=_hexrgb(a["team"].get("color")), hcolor=_hexrgb(h["team"].get("color")),
        alogo=str(a["team"].get("logo") or ""), hlogo=str(h["team"].get("logo") or ""),
        aid=str(a["team"].get("id") or ""), hid=str(h["team"].get("id") or ""),
        aalt=_hexrgb(a["team"].get("alternateColor")), halt=_hexrgb(h["team"].get("alternateColor")),
        ascore=_score(a), hscore=_score(h),
        state=st["type"]["state"], detail=st["type"]["shortDetail"], status=st["type"].get("name", ""),
        period=st.get("period", 0), clock=clock_secs(st.get("displayClock")),
        ranked=any(c.get("curatedRank", {}).get("current", 99) <= 25 for c in (a, h)),
        arank=_rank(a), hrank=_rank(h),
        spread=odds.get("details"), total=odds.get("overUnder"),
        mla=moneyline(odds, "away"), mlh=moneyline(odds, "home"),
        start=start_time(ev.get("date")),
    )

def short_event(note):
    """'Goodyear Cotton Bowl Classic' -> 'COTTON BOWL'; 'Men's Basketball Championship - South Region - 1st Round' -> 'SOUTH · 1ST ROUND'."""
    n = note or ""
    if "championship" in n.lower() and " - " in n:                 # March Madness
        parts = [p.strip() for p in n.split(" - ")[1:]]
        parts = [re.sub(r"\s*Region$", "", p) for p in parts]
        return " · ".join(parts).upper()[:24]
    if re.match(r"(CFP|College Football Playoff)", n):            # the playoff: which round
        rnd = re.search(r"(First Round|Quarterfinal|Semifinal|National Championship)", n, re.I)
        return ("CFP " + ("TITLE GAME" if rnd and "champ" in rnd.group(1).lower() else rnd.group(1).upper() if rnd else "PLAYOFF"))
    m = re.search(r"([A-Z][\w'.&-]*(?:\s+[A-Z][\w'.&-]*)?\s+Bowl)", n)   # the bowl's own name, without the sponsor
    if m:
        words = m.group(1).split()
        return " ".join(words[-2:]).upper() if len(words) > 2 else m.group(1).upper()
    return re.sub(r"^(CFP|College Football Playoff)\s*", "CFP ", n).upper()[:24]

def lg_ok(g, lg):
    """Does game g fit the sports picked (empty = all)? BOWL = bowl games, MM = March Madness."""
    if not lg:
        return True
    return g["league"] in lg or ("BOWL" in lg and g.get("bowl")) or ("MM" in lg and g.get("tourney"))

def _hexrgb(h):
    try:
        h = str(h or "").lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) if len(h) == 6 else None
    except ValueError:
        return None

def _score(c):
    v = c.get("score")
    if isinstance(v, dict):                      # team schedules give {"value": 21.0, "displayValue": "21"}
        v = v.get("value")
    try:
        return int(float(v or 0))
    except (TypeError, ValueError):
        return 0

# ESPN team ids, for looking up a team's next game when it isn't on today's board
TEAM_IDS = {("NFL", "DET"): 8, ("NBA", "DET"): 8, ("CFB", "MSU"): 127, ("CBB", "MSU"): 127}
_team_lists = {}

def league_teams(league):
    """Every team in a league from ESPN: [{abbr, name, nickname, c1, c2}] (also fills in TEAM_IDS). Cached."""
    if league not in _team_lists:
        data = get_json(f"{ESPN}/{LEAGUE_PATHS[league]}/teams?limit=1000")
        out = []
        for t in (((data.get("sports") or [{}])[0].get("leagues") or [{}])[0].get("teams") or []):
            t = t.get("team") or {}
            ab = t.get("abbreviation")
            if not ab:
                continue
            TEAM_IDS.setdefault((league, ab), t.get("id"))
            out.append({"abbr": ab, "name": t.get("displayName") or ab, "nickname": t.get("name") or t.get("shortDisplayName") or ab,
                        "c1": "#" + (t.get("color") or "ffbe00"), "c2": "#" + (t.get("alternateColor") or "ffffff")})
        _team_lists[league] = sorted(out, key=lambda x: x["name"])
    return _team_lists[league]
LEAGUE_PATHS = {l: p for l, p, _ in LEAGUES}
NEXT_REFRESH = 30 * 60     # look up my teams' next games every 30 minutes

def date_label(ts):
    """'SUN 11/9 1:00 PM' (just the time for today)."""
    t = datetime.fromtimestamp(ts)
    if t.date() == datetime.now().date():
        return tfmt(t, "%-I:%M %p")
    return tfmt(t, "%a %-m/%-d %-I:%M %p").upper()

def fetch_next_game(league, team_id):
    """A team's next game that hasn't finished, from its ESPN schedule. Then that day's scoreboard,
    which has the odds once books post them. Returns a game dict or None."""
    path = LEAGUE_PATHS[league]
    now, nxt = time.time(), None
    # regular season first; once that's done, the postseason (bowl games, playoffs, the tournament)
    for extra in ("", "?seasontype=3"):
        try:
            sched = get_json(f"{ESPN}/{path}/teams/{team_id}/schedule{extra}")
        except Exception:
            continue
        for ev in sched.get("events", []):
            comp = (ev.get("competitions") or [{}])[0]
            state = ((ev.get("status") or comp.get("status") or {}).get("type") or {}).get("state")
            if state != "post" and start_time(ev.get("date")) > now - 6 * 3600:
                nxt = ev
                break
        if nxt:
            break
    if not nxt:
        return None
    game = parse_game(league, nxt)
    try:                                          # same game from the scoreboard, with odds if posted
        day = datetime.fromtimestamp(game["start"]).strftime("%Y%m%d")
        extra = "&groups=50" if league == "CBB" else "&groups=80" if league == "CFB" else ""
        board = get_json(f"{ESPN}/{path}/scoreboard?dates={day}{extra}")
        for ev in board.get("events", []):
            if str(ev.get("id")) == str(nxt.get("id")):
                game = parse_game(league, ev)
                break
    except Exception:
        pass
    if game["state"] == "pre" and game.get("start"):
        game["detail"] = date_label(game["start"])
    game["next"] = True
    return game

def start_time(iso):
    """ESPN start time ("2026-11-01T18:00Z") as seconds since 1970, or 0."""
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return 0

def moneyline(odds, side):
    """ESPN moneyline for one team, as text like "-142" / "+120", or None."""
    try:
        v = (odds.get(f"{side}TeamOdds") or {}).get("moneyLine")
        if v is None:
            ml = (odds.get("moneyline") or {}).get(side) or {}
            v = (ml.get("close") or ml.get("open") or {}).get("odds")
        if v in (None, "", "OFF", "EVEN"):
            return "EVEN" if v == "EVEN" else None
        v = int(float(str(v).replace("+", "")))
        return f"+{v}" if v > 0 else str(v)
    except (TypeError, ValueError):
        return None

def _rank(c):
    r = (c.get("curatedRank") or {}).get("current", 99)
    return r if isinstance(r, int) and 1 <= r <= 25 else None

SHOW_RANKS = {"on": True}  # the phone's "College rankings" switch

def team(g, side):
    """Team name for the ticker, with its AP Top 25 rank in front for college games: "#12 MSU"."""
    r = g.get("arank" if side == "away" else "hrank")
    return f"#{r} {g[side]}" if r and SHOW_RANKS["on"] else g[side]

def mine(g):
    """Returns (abbr, team-info) if one of my teams is in this game."""
    for side in ("away", "home"):
        key = (g["league"], g[side])
        if key in MY_TEAMS:
            return g[side], MY_TEAMS[key]
    return None, None

def fetch_league(label, path):
    data = get_json(f"{ESPN}/{path}/scoreboard")
    games = []
    for ev in data.get("events", []):
        try:
            games.append(parse_game(label, ev))
        except (KeyError, IndexError, ValueError):
            pass
    return games

def is_halftime(g):
    """Really halftime. (College basketball and soccer say "2nd Half" all game long, so don't just look for "half".)"""
    return g.get("state") == "in" and (g.get("status") == "STATUS_HALFTIME" or (g.get("detail") or "").strip().lower() == "halftime")


def short_time(detail):
    return detail.split(" - ")[-1].replace(" EST", "").replace(" EDT", "")

def odds_text(g, picks):
    """The odds the phone has switched on, for a game that hasn't started."""
    out = []
    if "ml" in picks and g.get("mla") and g.get("mlh"):
        out.append(f"{g['away']} {g['mla']} {g['home']} {g['mlh']}")
    if "ou" in picks and g.get("total"):
        out.append(f"O/U {g['total']}")
    if "spread" in picks and g.get("spread"):
        out.append(g["spread"])
    return "  ".join(out)

def is_today(g):
    return g["state"] == "in" or (g.get("start") and
           datetime.fromtimestamp(g["start"]).date() == datetime.now().date())

def slot_label(ts):
    """Start time slot like "SUN 1:00 PM" (just "1:00 PM" for today)."""
    t = datetime.fromtimestamp(ts)
    clock = tfmt(t, "%-I:%M %p")
    return clock if t.date() == datetime.now().date() else f"{t:%a} {clock}".upper()

def game_seg(g, odds):
    """One game in the scroll: drawn as a two-line block (see game_block)."""
    return ("", None, "game", g, tuple(odds))

def visible_games(games, only=None, days="week", raw=False):
    if raw:                                       # games you picked on the phone: show them as they are
        return list(games)
    out = []
    for g in games:
        if only and g["league"] not in only:
            continue
        if g["league"] in ("CFB", "CBB") and CFB_TOP25_ONLY and not (g["ranked"] or mine(g)[0] or g.get("bowl") or g.get("tourney")):
            continue
        if days == "today" and not is_today(g):
            continue
        out.append(g)
    return out

def time_segments(games, only=None, odds=("ou", "ml"), days="week", raw=False):
    """Every game grouped by when it plays: LIVE first, then each start time in order, then FINAL.
    Each game gets a small league tag since leagues are mixed together."""
    lg_color = {l: c for l, _, c in LEAGUES}
    games = visible_games(games, only, days, raw)
    live  = [g for g in games if g["state"] == "in"]
    pre   = sorted((g for g in games if g["state"] == "pre"), key=lambda g: (g.get("start") or 0, g["league"]))
    final = sorted((g for g in games if g["state"] == "post"), key=lambda g: -(g.get("start") or 0))
    groups = [("LIVE", RED, live)]
    for g in pre:
        label = slot_label(g["start"]) if g.get("start") else short_time(g["detail"]).upper()
        if groups[-1][0] != label:
            groups.append((label, (0, 180, 255), []))
        groups[-1][2].append(g)
    groups.append(("FINAL", (150, 150, 150), final))
    segs = []
    for label, color, gs in groups:
        if not gs:
            continue
        segs.append((f"  {label}  ", color, "hdr"))
        for g in gs:
            segs.append((f"{g['league']} ", lg_color[g["league"]]))
            segs.append(game_seg(g, odds))
            segs.append(DOT)
    return segs

def score_segments(games, only=None, odds=("ou", "ml"), days="week", raw=False):
    """Scrolling text for every game: live/final scores, and odds for games not started."""
    segs = []
    for label, _, color in LEAGUES:
        if only and label not in only:
            continue
        lg = [g for g in visible_games(games, None, days, raw) if g["league"] == label]
        lg.sort(key=lambda g: {"in": 0, "pre": 1, "post": 2}[g["state"]])   # live games first
        if not lg:
            continue
        segs.append((f"  {label}  ", color, "hdr"))
        for g in lg:
            segs.append(game_seg(g, odds))
            segs.append(DOT)
    return segs

# ---- ParlayLabs ----------------------------------------------------------------
TOP_GROUPS = ("Best of the week", "Lions parlays", "Pistons parlays", "Spartans parlays", "Michigan State parlays")
SHORT_WORDS = [("receiving yds", "rec yds"), ("rushing yds", "rush yds"), ("passing yds", "pass yds"),
               ("passing TDs", "pass TDs"), ("receptions", "rec"), ("reception", "rec"), ("anytime TD", "TD")]
PROP_LABELS = {"Anytime TD": "TD", "Receptions": "rec", "Receiving yards": "rec yds", "Rushing yards": "rush yds",
               "Passing yards": "pass yds", "Passing TDs": "pass TDs", "Points": "pts", "Rebounds": "reb",
               "Assists": "ast", "Threes": "3PM", "Steals": "stl", "Blocks": "blk",
               "Rush + rec yards": "rush+rec yds", "Pts + reb + ast": "PRA"}
# prop types you can pick on the phone (ParlayLabs label names)
PROP_TYPES = ["Anytime TD", "Receptions", "Receiving yards", "Rushing yards", "Rush + rec yards", "Passing yards",
              "Passing TDs", "Points", "Rebounds", "Assists", "Threes", "Pts + reb + ast"]
MY_ABBRS = {"NFL": {"DET"}, "NBA": {"DET"}, "CFB": {"MSU"}, "CBB": {"MSU"}}

def american(dec):
    if dec >= 2:
        return f"+{round((dec - 1) * 100)}"
    return f"-{round(100 / (dec - 1))}" if dec > 1 else "EVEN"

def leg_dec(a):
    return 1 + a / 100 if a > 0 else 1 + 100 / -a

def initial(name):
    """'Jahmyr Gibbs' -> 'J. Gibbs' (saves room on the strip)."""
    parts = name.split(" ", 1)
    return f"{parts[0][0]}. {parts[1]}" if len(parts) == 2 and len(parts[0]) > 2 else name

def short_leg(leg):
    txt = leg.get("n", "")
    if leg.get("kind") == "p" and leg.get("player") and txt.startswith(leg["player"]):
        txt = initial(leg["player"]) + txt[len(leg["player"]):]
    for a, b in SHORT_WORDS:
        txt = txt.replace(a, b)
    return txt

def top_parlays(slips, now=None):
    """This week's featured parlays from ParlayLabs, still open: one list of scroll segments per parlay."""
    now_ms = (time.time() if now is None else now) * 1000
    picks = [s for s in slips if s.get("status") == "open" and s.get("group") in TOP_GROUPS
             and any(_leg_ts(l) * 1000 > now_ms for l in s.get("legs", []))]
    out = []
    for s in picks:
        dec = 1.0
        for l in s["legs"]:
            dec *= leg_dec(l["a"])
        out.append([(f"{s['name']} {american(dec)}: ", WHITE),
                    (" · ".join(short_leg(l) for l in s["legs"]), (200, 200, 200)),
                    (f"  $10 pays ${10 * dec:,.0f}", GREEN), DOT])
    return out

def _leg_ts(leg):
    return start_time(leg.get("time")) if leg.get("time") else time.time() + 1

def over_candidates(data, odds, now=None):
    """Every player over for games that haven't started, priced -250 to +150 (worth showing)."""
    starts = {g["id"]: start_time(g.get("commence_time")) for g in (odds or {}).get("lines", [])}
    now, out = (time.time() if now is None else now), []
    for pr in data.get("props", []):
        if starts.get(pr.get("event"), now + 1) <= now:
            continue
        for L in pr.get("ladder", []):
            prices = L.get("prices") or {}
            if "p" not in L or not prices:
                continue
            price = max(prices.values())
            if -250 <= price <= 150:
                out.append({"player": pr["player"], "team": pr.get("team"), "label": pr["label"], "td": pr.get("td"),
                            "line": L["line"], "price": price, "p": L["p"], "hits": L.get("hits", 0), "n": L.get("n")})
    return out

def top_overs(cands, sport, types=(), limit=5):
    """Best over per player (in the prop types picked, all if none), most likely first.
    My teams' players go first (up to 2), in gold."""
    best = {}
    for c in cands:
        if types and c["label"] not in types:
            continue
        if c["player"] not in best or c["p"] > best[c["player"]]["p"]:
            best[c["player"]] = c
    ranked = sorted(best.values(), key=lambda c: -c["p"])
    mine_first = [c for c in ranked if c["team"] in MY_ABBRS.get(sport, ())][:2]
    segs = []
    for c in (mine_first + [c for c in ranked if c not in mine_first])[:limit]:
        label = PROP_LABELS.get(c["label"], c["label"].lower())
        line = "" if c["td"] else f"{math.floor(c['line']) + 1}+ "
        segs.append((f"{initial(c['player'])} {line}{label}", GOLD if c["team"] in MY_ABBRS.get(sport, ()) else WHITE))
        segs.append((f" {'+' if c['price'] > 0 else ''}{c['price']}", ODDS_COLOR))
        if c["n"]:
            segs.append((f"  hit {c['hits']}/{c['n']}", GRAY))
        segs.append(DOT)
    return segs

def parlaylabs(loader=None, sports=None, now=None):
    """For each sport: {"sport", "record", "parlays", "props"} scroll segments from the ParlayLabs site.
    The phone picks which parts show."""
    loader, out = loader or get_json, []
    for sport, sub in (sports or PL_SPORTS).items():
        try:
            slips = list(loader(f"{PARLAYLABS}{sub}/picks.json")["slips"].values())
        except Exception:
            continue
        block = {"sport": sport, "record": [], "parlays": [], "overs": []}
        done = [s for s in slips if s.get("status") in ("won", "lost")]
        if done:
            won = [s for s in done if s["status"] == "won"]
            # every pick is a $10 reference bet: win pays 10*decimal odds, loss is -10
            profit = sum(10 * s["dec"] - 10 for s in won) - 10 * (len(done) - len(won))
            rec = block["record"]
            rec.append((f"{len(won)}-{len(done)-len(won)}  ", WHITE))
            rec.append((f"{'+' if profit >= 0 else '-'}${abs(profit):.0f}  ", GREEN if profit >= 0 else RED))
            for s in reversed(sorted(done, key=lambda s: s.get("graded", 0))[-3:]):
                hit = s["status"] == "won"
                rec.append((f"{s['name']} {'WON' if hit else 'LOST'}", GREEN if hit else RED))
                if hit:
                    rec.append((f" ${10*s['dec']:.0f}", GREEN))
                rec.append(DOT)
            live = [s for s in slips if s.get("status") == "open"]
            if live:
                rec.append((f"{len(live)} parlays live  ", (0, 180, 255)))
        block["parlays"] = top_parlays(slips, now=now)
        try:
            block["overs"] = over_candidates(loader(f"{PARLAYLABS}{sub}/data.json"),
                                             loader(f"{PARLAYLABS}{sub}/odds.json"), now=now)
        except Exception:
            block["overs"] = []
        if block["record"] or block["parlays"] or block["overs"]:
            out.append(block)
    return out

def pl_segments(blocks, ctl):
    """ParlayLabs part of the scroll, using the phone's picks: which parts, how many, which sports, which prop types."""
    segs = []
    if not ctl.pl_on:                                    # ParlayLabs switched off on the phone
        return segs
    for b in blocks:
        if ctl.pl_sports and b["sport"] not in ctl.pl_sports:
            continue
        body = []
        if "record" in ctl.pl_parts:
            body += b["record"]
        if "parlays" in ctl.pl_parts and b["parlays"]:
            body += [("TOP PARLAYS  ", (0, 180, 255), "sub")] + [sg for one in b["parlays"][:ctl.pl_count] for sg in one]
        if "props" in ctl.pl_parts:
            ov = top_overs(b["overs"], b["sport"], ctl.prop_types, ctl.pl_count)
            if ov:
                body += [("TOP OVERS  ", (0, 180, 255), "sub")] + ov
        if body:
            segs += [(f"  PARLAYLABS {b['sport']}  ", GOLD, "hdr")] + body
    return segs

# ------------------------------------------------------------------ stocks + weather
# Both are free feeds with no account or key: Open-Meteo for weather (and finding your town), Yahoo Finance's
# public chart feed for quotes (delayed ~15 min, like most free quotes). They mix into the scroll after ParlayLabs.
WX_API     = "https://api.open-meteo.com/v1/forecast"
GEO_API    = "https://geocoding-api.open-meteo.com/v1/search"
YAHOO      = "https://query1.finance.yahoo.com/v8/finance/chart/"
WX_REFRESH = 600           # weather every 10 minutes
STOCK_OPEN_SEC, STOCK_CLOSED_SEC = 60, 900     # quotes every minute while the market is open, every 15 min otherwise
WX_FALLBACK = (41.98, -84.38)                  # only used if the town lookup can't be reached for the default place
STOCK_NAMES = {"^GSPC": "S&P 500", "^DJI": "DOW", "^IXIC": "NASDAQ", "^RUT": "RUSSELL", "^VIX": "VIX"}
STOCKS_COLOR, WX_COLOR = (0, 210, 140), (120, 190, 255)
LIGHT, RAIN_BLUE, SNOW_BLUE, STORM = (200, 200, 200), (70, 150, 255), (170, 225, 255), (255, 120, 40)
WX_PARTS = ("now", "forecast")
WX_MAX_PLACES = 4
STOCK_SETS = ("big", "mine", "movers", "penny", "crypto")   # what the stock part shows (any mix)
SHOW_MODES = ("scroll", "screen", "both")          # in the scroll, held on screen for a few seconds, or both
SCREEN_SECS = (4, 6, 8, 12, 20)                    # how long each screen stays
SCREEN_EVERY = (-1, 2, 5, 10)                      # how often screens pop up: after each lap / every N minutes
EXTRA_EVERY = (-1, 2, 5, 10, 15, 30)               # each extra (trivia, standings…) can have its own
STOCK_MOVER_SEC, STOCK_MOVER_CLOSED_SEC = 300, 1800
# "Top movers" = the biggest % movers today among these big names (plus your own stocks), not the whole market
MOVER_UNIVERSE = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AVGO", "JPM", "V", "LLY", "WMT", "XOM", "UNH",
                  "MA", "COST", "HD", "NFLX", "AMD", "ORCL", "CRM", "BAC", "KO", "PEP", "DIS", "INTC", "BA", "PLTR", "UBER", "GM", "F"]

# "Penny stocks" = whichever of these low-priced, heavily traded names are under $5 right now (a short list, not the whole market)
PENNY_UNIVERSE = ["SNDL", "NOK", "BB", "PLUG", "FCEL", "GPRO", "OPEN", "LCID", "CLOV", "AMC", "TLRY", "SIRI", "BBAI", "RIG", "NIO",
                  "TELL", "ZOM", "CIFR", "BTG", "HIVE", "WULF", "NU", "SOFI", "PSNY", "GRAB"]
PENNY_MAX = 5.0

def yahoo_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux aarch64) ParlayLabsTicker"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)

def clean_symbols(lst):
    """Stock symbols as typed on the phone: upper case, letters/numbers/. - = and a leading ^ for indexes."""
    out = []
    for s in lst or []:
        s = str(s).strip().upper()
        if re.fullmatch(r"\^?[A-Z0-9.\-=]{1,10}", s) and s not in out:
            out.append(s)
    return out[:12]

def market_open(now=None):
    """US stock market hours (with a little slack either side), Mon-Fri, Eastern time."""
    from zoneinfo import ZoneInfo
    t = datetime.fromtimestamp(now or time.time(), ZoneInfo("America/New_York"))
    return t.weekday() < 5 and (9, 0) <= (t.hour, t.minute) < (16, 15)

def fetch_stock(sym, loader=None):
    j = (loader or yahoo_json)(f"{YAHOO}{urllib.parse.quote(sym)}?range=1d&interval=1d")
    m = j["chart"]["result"][0]["meta"]
    price = float(m["regularMarketPrice"])
    prev = float(m.get("previousClose") or m.get("chartPreviousClose") or price)
    chg = price - prev
    return {"sym": sym, "name": STOCK_NAMES.get(sym, sym[:-4] if sym.endswith("-USD") else sym.lstrip("^")), "price": price, "chg": chg,
            "pct": 100 * chg / prev if prev else 0.0}

def fetch_stocks(symbols, loader=None, old=None):
    """(quotes in the phone's order, symbols that failed). A symbol that fails keeps its last quote, if it had one."""
    quotes, bad = [], []
    for sym in symbols:
        try:
            quotes.append(fetch_stock(sym, loader))
        except Exception:
            bad.append(sym)
            if old and sym in old:
                quotes.append(old[sym])
    return quotes, bad

def fmt_price(p):
    return f"{p:,.2f}" if p >= 1 else f"{p:.4f}"

def wanted_symbols(ctl):
    """Every symbol the picked sets need quotes for (movers are fetched separately)."""
    out = []
    if "big" in ctl.stock_sets:
        out += BIG_INDEXES
    if "mine" in ctl.stock_sets:
        out += ctl.stocks
    if "crypto" in ctl.stock_sets:
        out += ctl.crypto
    return list(dict.fromkeys(out))

def pick_movers(quotes, n=3):
    """Biggest gainers first, then the biggest losers."""
    ups = sorted([q for q in quotes if q["pct"] > 0], key=lambda q: -q["pct"])[:n]
    downs = sorted([q for q in quotes if q["pct"] < 0], key=lambda q: q["pct"])[:n]
    return ups + downs

def stock_groups(feed, ctl):
    """[(label, color, quotes)] for what's picked on the phone: the big indexes, my stocks, top movers, crypto.
    Quotes that have gone stale are left out rather than showing old prices."""
    if not ctl.stocks_on:
        return []
    now, data = time.time(), feed.stocks
    live = data and (feed.demo or not ((data["open"] or "crypto" in ctl.stock_sets) and now - data["at"] > 600))
    by = {q["sym"]: q for q in data["quotes"]} if live else {}
    closed = " · CLOSED" if live and not data["open"] else ""
    pick = lambda syms: [by[x] for x in syms if x in by]
    groups = []
    if "big" in ctl.stock_sets:
        groups.append((f"MARKETS{closed}", STOCKS_COLOR, pick(BIG_INDEXES)))
    if "mine" in ctl.stock_sets:
        groups.append((f"STOCKS{closed}", STOCKS_COLOR, pick(ctl.stocks)))
    mv = feed.movers
    if "movers" in ctl.stock_sets and mv and (feed.demo or now - mv["at"] < 7200):
        groups.append((f"TOP MOVERS{closed if live else ''}", (255, 170, 60), pick_movers(mv["quotes"])))
    pn = feed.penny
    if "penny" in ctl.stock_sets and pn and (feed.demo or now - pn["at"] < 7200):
        cheap = [q for q in pn["quotes"] if 0 < q["price"] < PENNY_MAX]
        groups.append((f"PENNY STOCKS{closed if live else ''}", (255, 215, 80), pick_movers(cheap, 4)))
    if "crypto" in ctl.stock_sets:
        groups.append(("CRYPTO", (255, 150, 40), pick(ctl.crypto)))
    return [g for g in groups if g[2]]

def stock_segments(groups, ctl):
    """Stock part of the scroll: a label per group, then AAPL 227.52 +0.55% for each (green up, red down)."""
    if ctl.style("stock") != "scroll":
        return []
    segs = []
    for label, color, quotes in groups:
        segs.append((f"  {label}  ", color, "hdr"))
        for q in quotes:
            pct = round(q["pct"], 2)
            col = GREEN if pct > 0 else RED if pct < 0 else GRAY
            segs += [(f"{q['name']} ", WHITE), (f"{fmt_price(q['price'])} ", LIGHT),
                     (f"{'+' if pct >= 0 else '-'}{abs(pct):.2f}%", col), DOT]
    return segs

# WMO weather codes (what Open-Meteo reports) -> words and a color
def wx_text(code):
    table = {0: ("Clear", GOLD), 1: ("Mostly clear", GOLD), 2: ("Partly cloudy", LIGHT), 3: ("Cloudy", (170, 170, 170)),
             45: ("Fog", GRAY), 48: ("Fog", GRAY), 51: ("Drizzle", RAIN_BLUE), 53: ("Drizzle", RAIN_BLUE),
             55: ("Drizzle", RAIN_BLUE), 56: ("Icy drizzle", SNOW_BLUE), 57: ("Icy drizzle", SNOW_BLUE),
             61: ("Light rain", RAIN_BLUE), 63: ("Rain", RAIN_BLUE), 65: ("Heavy rain", RAIN_BLUE),
             66: ("Freezing rain", SNOW_BLUE), 67: ("Freezing rain", SNOW_BLUE), 71: ("Light snow", SNOW_BLUE),
             73: ("Snow", SNOW_BLUE), 75: ("Heavy snow", SNOW_BLUE), 77: ("Snow grains", SNOW_BLUE),
             80: ("Showers", RAIN_BLUE), 81: ("Showers", RAIN_BLUE), 82: ("Heavy showers", RAIN_BLUE),
             85: ("Snow showers", SNOW_BLUE), 86: ("Snow showers", SNOW_BLUE),
             95: ("Thunderstorms", STORM), 96: ("Thunderstorms", STORM), 99: ("Thunderstorms", STORM)}
    return table.get(code, ("", LIGHT))

def temp_color(t):
    return SNOW_BLUE if t <= 32 else WHITE if t < 80 else (255, 170, 60) if t < 95 else RED

def compass(deg):
    return ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][int((deg % 360) / 45 + 0.5) % 8]

def place_label(place):
    return (place.split(",")[0].strip() or place).upper()[:18]

def locate(place, loader=None):
    """Town name ("Somerset Center, Michigan") or ZIP code -> {"lat", "lon", "title"} via Open-Meteo's place search."""
    loader = loader or get_json
    name, _, hint = place.partition(",")
    hint = hint.strip().lower()
    res = loader(f"{GEO_API}?name={urllib.parse.quote(name.strip())}&count=10&language=en&format=json").get("results") or []
    if not res:
        raise ValueError(f"couldn't find “{place}”")
    def score(r):                       # the state/region you typed, then US places
        regions = " ".join(str(r.get(k, "")) for k in ("admin1", "admin2", "country", "country_code")).lower()
        return (bool(hint) and hint in regions, r.get("country_code") == "US")
    r = max(res, key=score)             # max keeps the first (most relevant) result on ties
    title = ", ".join(x for x in (r.get("name"), r.get("admin1")) if x)
    return {"lat": r["latitude"], "lon": r["longitude"], "title": title}

def fetch_weather(loc, loader=None):
    q = (f"?latitude={loc['lat']}&longitude={loc['lon']}"
         "&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,wind_direction_10m"
         "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
         f"&temperature_unit=fahrenheit&wind_speed_unit=mph&timezone={urllib.parse.quote(TIMEZONE, safe='')}&forecast_days=6")
    j = (loader or get_json)(WX_API + q)
    c, d = j["current"], j["daily"]
    def day(i):
        return {"name": datetime.strptime(d["time"][i], "%Y-%m-%d").strftime("%a").upper(),
                "code": d["weather_code"][i], "hi": round(d["temperature_2m_max"][i]), "lo": round(d["temperature_2m_min"][i]),
                "rain": round(d["precipitation_probability_max"][i] or 0)}
    today = day(0)
    return {"temp": round(c["temperature_2m"]), "feels": round(c["apparent_temperature"]), "code": c["weather_code"],
            "wind": round(c["wind_speed_10m"]), "wdir": compass(c["wind_direction_10m"]),
            "hi": today["hi"], "lo": today["lo"], "rain": today["rain"], "days": [day(i) for i in range(1, len(d["time"]))]}

def wx_segments(wxs, ctl):
    """Weather part of the scroll: for each town, where, now (temp + sky), the details, then the next 3 or 5 days."""
    if not ctl.wx_on or ctl.style("wx") != "scroll":
        return []
    segs, many = [], len(wxs) > 1
    for place, wx in wxs.items():
        label = place_label(place)
        if "now" in ctl.wx_parts:
            desc, dc = wx_text(wx["code"])
            segs += [(f"{label} ", WHITE), ("", None, "wx", wx["code"]), (f"{wx['temp']}°  ", temp_color(wx["temp"])), (desc, dc), DOT]
            det = [(f"H {wx['hi']}° L {wx['lo']}°  ", LIGHT)]
            if wx["rain"] >= 20:
                det.append((f"Rain {wx['rain']}%  ", RAIN_BLUE))
            if abs(wx["feels"] - wx["temp"]) >= 5:
                det.append((f"Feels {wx['feels']}°  ", LIGHT))
            det.append((f"Wind {wx['wdir']} {wx['wind']}", GRAY))
            segs += det + [DOT]
        if "forecast" in ctl.wx_parts:
            for i, dy in enumerate(wx["days"][:ctl.wx_days]):
                desc, dc = wx_text(dy["code"])
                if i == 0 and (many or "now" not in ctl.wx_parts):
                    segs.append((f"{label}  ", WHITE))
                segs += [(f"{dy['name']} ", (0, 180, 255)), ("", None, "wx", dy["code"]), (f"{dy['hi']}°/{dy['lo']}°  ", WHITE), (desc, dc)]
                if dy["rain"] >= 30:
                    segs.append((f"  {dy['rain']}%", RAIN_BLUE))
                segs.append(DOT)
    return [(f"  WEATHER  ", WX_COLOR, "hdr")] + segs if segs else []

def extra_segments(feed, ctl):
    """Stocks + weather for the scroll (and the one-at-a-time cards)."""
    return stock_segments(stock_groups(feed, ctl), ctl) + wx_segments(feed.wxs_fresh(), ctl)

# ---- weather icons: drawn big then shrunk so the edges are smooth on the LEDs (same shapes as the demo page)
SUN_C, CLOUD_C, RAINCLOUD_C, STORMCLOUD_C = (255, 190, 0), (200, 200, 200), (150, 156, 168), (105, 110, 122)
RAIN_C, SNOW_C, FOG_C, BOLT_C = (70, 150, 255), (225, 242, 255), (160, 160, 160), (255, 210, 0)

def wx_kind(code):
    if code == 0: return "clear"
    if code in (1, 2): return "partly"
    if code in (45, 48): return "fog"
    if code in (51, 53, 55, 61, 63, 65, 80, 81, 82): return "rain"
    if code in (56, 57, 66, 67): return "sleet"
    if code in (71, 73, 75, 77, 85, 86): return "snow"
    if code in (95, 96, 99): return "storm"
    return "cloud"

_icons = {}
def wx_icon(kind, size):
    """RGBA icon on a 48-unit grid: clear, partly, cloud, fog, rain, sleet, snow, storm, plus up / down / warn for alerts."""
    if (kind, size) in _icons:
        return _icons[(kind, size)]
    SS = 4
    n = size * SS
    u = n / 48.0
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    circ = lambda cx, cy, r, fill: d.ellipse([(cx - r) * u, (cy - r) * u, (cx + r) * u, (cy + r) * u], fill=fill)
    def line(x1, y1, x2, y2, fill, w=2.6):
        d.line([x1 * u, y1 * u, x2 * u, y2 * u], fill=fill, width=max(1, int(w * u)))
    def sun(cx, cy, r, r0, r1):
        for i in range(8):
            a = i * math.pi / 4
            line(cx + math.cos(a) * r0, cy + math.sin(a) * r0, cx + math.cos(a) * r1, cy + math.sin(a) * r1, SUN_C)
        circ(cx, cy, r, SUN_C)
    def cloud(dx, dy, fill):
        circ(17 + dx, 28 + dy, 8, fill); circ(27 + dx, 23 + dy, 10, fill); circ(37 + dx, 29 + dy, 7, fill)
        d.rounded_rectangle([(11 + dx) * u, (27 + dy) * u, (43 + dx) * u, (37 + dy) * u], radius=5 * u, fill=fill)
    if kind == "clear":
        sun(24, 24, 9, 13, 20)
    elif kind == "partly":
        sun(17, 17, 6, 9, 13); cloud(2, 6, CLOUD_C)
    elif kind == "fog":
        for i, y in enumerate((14, 23, 32, 41)):
            line(8 + (i % 2) * 4, y, 38 + (i % 2) * 4, y, FOG_C, 3.4)
    elif kind in ("rain", "sleet"):
        cloud(0, -6, RAINCLOUD_C)
        for x in ((16, 25, 34) if kind == "rain" else (16, 34)):
            line(x + 3, 33, x, 41, RAIN_C)
        if kind == "sleet":
            circ(25, 37, 2.4, SNOW_C)
    elif kind == "snow":
        cloud(0, -6, RAINCLOUD_C)
        for x, y in ((15, 37), (24, 33), (33, 37), (20, 43), (29, 43)):
            circ(x, y, 2.4, SNOW_C)
    elif kind == "storm":
        cloud(0, -6, STORMCLOUD_C)
        d.polygon([(x * u, y * u) for x, y in ((27, 29), (19, 39), (24, 39), (21, 47), (32, 35), (26, 35))], fill=BOLT_C)
    elif kind in ("up", "down"):
        pts = ((24, 8), (43, 40), (5, 40)) if kind == "up" else ((24, 40), (43, 8), (5, 8))
        d.polygon([(x * u, y * u) for x, y in pts], fill=(255, 255, 255))
    elif kind == "warn":
        d.polygon([(x * u, y * u) for x, y in ((24, 5), (46, 43), (2, 43))], fill=BOLT_C)
        d.rounded_rectangle([22 * u, 17 * u, 26 * u, 31 * u], radius=2 * u, fill=(0, 0, 0))
        circ(24, 36, 2.4, (0, 0, 0))
    else:                                                  # cloud
        cloud(0, 0, CLOUD_C)
    out = im.resize((size, size), Image.LANCZOS)
    _icons[(kind, size)] = out
    return out

# ---- weather / stock screens: held on the whole strip for a few seconds (instead of crawling)
HEAD_H = 20
RULE   = (35, 35, 50)

def stock_per_screen():
    """How many quotes fit side by side on this strip (6 on the full 5 panels, 2 on two panels)."""
    return max(2, min(6, W // 104))

def fit_size(text, max_w, start, lo=11):
    for size in range(start, lo - 1, -1):
        if font(size).getlength(text) <= max_w:
            return size
    return lo

def runs_width(runs, f):
    return sum(f.getlength(t) for t, _ in runs)

def draw_runs(d, x, cy, runs, f):
    for t, col in runs:
        d.text((x, cy), t, font=f, fill=col, anchor="lm")
        x += f.getlength(t)

def screen_header(d, text, color, short=None):
    f = font(16)
    for t in [text] + (short or []):                      # a shorter strip: drop words until it fits
        if f.getlength(t) <= W - 14:
            break
    d.text((W // 2, HEAD_H // 2), t, font=f, fill=color, anchor="mm")   # centered over however many panels are on

def wx_days_per_screen():
    return max(2, min(5, W // 75))

def wx_screen_frame(wx, kind, days=3, start=0):
    """'Right now' or the next 3/5 days for one town, laid out across the whole strip."""
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    place = place_label(wx["place"])
    top, bh = HEAD_H + 2, ROWS - HEAD_H - 2
    if kind == "now":
        screen_header(d, f"WEATHER  ·  {place}  ·  NOW", WX_COLOR, [f"{place}  ·  NOW", place])
        desc, dc = wx_text(wx["code"])
        temp = f"{wx['temp']}°"
        parts = [[(f"H {wx['hi']}° L {wx['lo']}°", LIGHT)]]
        if wx["rain"] >= 20:
            parts.append([(f"Rain {wx['rain']}%", RAIN_BLUE)])
        if abs(wx["feels"] - wx["temp"]) >= 5:
            parts.append([(f"Feels {wx['feels']}°", LIGHT)])
        parts.append([(f"Wind {wx['wdir']} {wx['wind']}", GRAY)])
        for sc in (1.0, 0.85, 0.72, 0.6):                 # a shorter strip: fewer details first, then smaller
            isz = int((bh - 2) * sc)
            ft, fd, fs = font(int(36 * sc)), font(int(20 * sc)), font(max(10, int(15 * sc)))
            while True:
                det = [r for i, pt in enumerate(parts) for r in (pt if i == 0 else [("     ", LIGHT)] + pt)]
                right_w = max(fd.getlength(desc), runs_width(det, fs))
                total = isz + 16 + ft.getlength(temp) + 26 + right_w
                if total <= W - 12 or len(parts) == 1:
                    break
                parts.pop()                               # wind goes first, then feels-like, then rain
            if total <= W - 12:
                break
        x = max(4, (W - total) / 2)
        ic = wx_icon(wx_kind(wx["code"]), isz)
        img.paste(ic, (int(x), top + (bh - isz) // 2), ic)
        x += isz + 16
        d.text((x, top + bh / 2), temp, font=ft, fill=temp_color(wx["temp"]), anchor="lm")
        x += ft.getlength(temp) + 26
        d.text((x, top + 9), desc, font=fd, fill=dc, anchor="lm")
        draw_runs(d, x, top + 30, det, fs)
    else:
        shown = wx["days"][:days][start:start + wx_days_per_screen()]
        n = len(shown)
        screen_header(d, f"WEATHER  ·  {place}  ·  NEXT {min(days, len(wx['days']))} DAYS", WX_COLOR,
                      [f"{place}  ·  NEXT {min(days, len(wx['days']))} DAYS", place])
        colw, big = W / n, n <= 3 and W / n >= 190
        isz = 38 if big else 30 if colw >= 105 else 0       # narrow columns: no icons, just the day and temps
        for i, dy in enumerate(shown):
            cx = i * colw
            if i:
                d.line([(cx, top + 2), (cx, ROWS - 3)], fill=RULE)
            temps = [(f"{dy['hi']}°", WHITE), ("/", GRAY), (f"{dy['lo']}°", (150, 175, 210))]
            tsz = fit_size("".join(t for t, _ in temps), colw - isz - (34 if isz else 14), 22 if big else 19)
            ftm, fnm, frn = font(tsz), font(16 if big else 15), font(14)
            rain_w = frn.getlength(f"  {dy['rain']}%")
            show_rain = dy["rain"] >= 30 and fnm.getlength(dy["name"]) + rain_w <= colw - 12     # narrow column: skip the rain %
            tw = max(runs_width(temps, ftm), fnm.getlength(dy["name"]) + (rain_w if show_rain else 0))
            x = cx + (colw - (isz + (8 if isz else 0) + tw)) / 2
            if isz:
                ic = wx_icon(wx_kind(dy["code"]), isz)
                img.paste(ic, (int(x), top + (bh - isz) // 2), ic)
                x += isz + 8
            d.text((x, top + 10), dy["name"], font=fnm, fill=(0, 180, 255), anchor="lm")
            if show_rain:
                d.text((x + fnm.getlength(dy["name"]), top + 10), f"  {dy['rain']}%", font=frn, fill=RAIN_BLUE, anchor="lm")
            draw_runs(d, x, top + 31, temps, ftm)
    return img

def stock_screen_frame(data):
    """One group of quotes (markets, my stocks, top movers, crypto) side by side: name and change on top, price below."""
    label, color, quotes = data
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    screen_header(d, label.strip(), color)
    top, n = HEAD_H + 2, len(quotes)
    colw = W / n
    for i, q in enumerate(quotes):
        pct = round(q["pct"], 2)
        col = GREEN if pct > 0 else RED if pct < 0 else GRAY
        ptxt = f"{'+' if pct >= 0 else '-'}{abs(pct):.2f}%"
        x0, x1 = i * colw + 10, (i + 1) * colw - 10
        if i:
            d.line([(i * colw, top + 2), (i * colw, ROWS - 3)], fill=RULE)
        s1 = fit_size(q["name"] + "   " + ptxt, x1 - x0, 17 if n <= 4 else 14)
        f1 = font(s1)
        d.text((x0, top + 10), q["name"], font=f1, fill=WHITE, anchor="lm")
        d.text((x1, top + 10), ptxt, font=f1, fill=col, anchor="rm")
        price = fmt_price(q["price"])
        d.text((x0, top + 31), price, font=font(fit_size(price, x1 - x0, 24 if n <= 4 else 21)), fill=(215, 215, 215), anchor="lm")
    return img


def wx_piece(code, h=ROWS):
    """Weather icon as a strip piece (black behind it) for the scroll."""
    size = int(h * 0.8)
    img = Image.new("RGB", (size + 14, h))
    ic = wx_icon(wx_kind(code), size)
    img.paste(ic, (7, (h - size) // 2), ic)
    return img

# ---- notices: full-screen takeovers for severe weather and big stock moves
NWS_API       = "https://api.weather.gov/alerts/active"
WXA_REFRESH   = 120                                  # check the National Weather Service every 2 minutes
WXA_REFLASH   = ("Tornado Warning", "Severe Thunderstorm Warning", "Flash Flood Warning")   # flash again every 15 min while active
WXA_REFLASH_SEC = 900
NOTICE_SECONDS = 12
WINTERY = ("Winter", "Blizzard", "Snow", "Ice", "Freez", "Cold", "Chill", "Frost")

def nws_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "ParlayLabsTicker (github.com/callis11/bar-ticker)",
                                               "Accept": "application/geo+json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)

def fetch_wx_alerts(loc, level="warnings", loader=None):
    """Active National Weather Service alerts for the town: warnings (and watches if asked), most urgent first."""
    j = (loader or nws_json)(f"{NWS_API}?point={loc['lat']:.4f},{loc['lon']:.4f}")
    out = []
    for f in j.get("features", []):
        p = f.get("properties", {})
        ev = (p.get("event") or "").strip()
        if p.get("status") not in (None, "Actual"):                    # skip drills and tests
            continue
        if not (ev.endswith(("Warning", "Emergency")) or (level == "watches" and ev.endswith("Watch"))):
            continue
        out.append({"id": p.get("id") or f.get("id") or ev, "event": ev, "area": p.get("areaDesc", ""),
                    "ends": p.get("ends") or p.get("expires") or ""})
    return sorted(out, key=lambda a: (a["event"].endswith("Watch"), a["event"] not in WXA_REFLASH))

def until_text(iso):
    try:
        dt = datetime.fromisoformat(iso).astimezone()
    except (TypeError, ValueError):
        return ""
    clock = tfmt(dt, "%-I:%M %p")
    return f"until {clock}" if dt.date() == datetime.now().astimezone().date() else f"until {dt:%a} {clock}"

def wx_alert_color(ev):
    """Background color for the takeover."""
    if ev.endswith("Watch"): return (190, 120, 0)
    if any(w in ev for w in WINTERY): return (0, 90, 190)
    if "Thunderstorm" in ev: return (210, 95, 0)
    return (190, 0, 0)

def wx_alert_text_color(ev):
    """Color for the same alert in the scroll (on black)."""
    if ev.endswith("Watch"): return (255, 190, 0)
    if any(w in ev for w in WINTERY): return SNOW_BLUE
    if "Thunderstorm" in ev: return (255, 140, 40)
    return RED

class Notice:
    """A takeover that isn't a team alert: a big title, a detail line (scrolls if long), a color and an icon."""
    def __init__(self, kind, title, detail, c1, icon=None, secs=NOTICE_SECONDS):
        self.kind, self.title, self.detail, self.c1, self.icon, self.at = kind, title, detail, c1, icon, time.time()
        w, avail = font(19).getlength(detail), W - 90
        self.secs = max(secs, min(28, (avail + w) / 70 + 2)) if w > avail else secs

def wx_notice(a):
    area = ", ".join(x.strip() for x in a["area"].split(";")[:2] if x.strip())
    detail = "  ·  ".join(x for x in (until_text(a["ends"]), area) if x)
    return Notice("wx", a["event"].upper(), detail, wx_alert_color(a["event"]), "warn", 14)

def stock_notice(q):
    up = q["pct"] > 0
    word = f"{'+' if up else '-'}{abs(q['pct']):.1f}%"
    return Notice("stock", f"{q['name']}  {word}",
                  f"{q['name']} is {'up' if up else 'down'} {abs(q['pct']):.1f}% today  ·  now {q['price']:,.2f}",
                  (0, 125, 50) if up else (175, 20, 20), "up" if up else "down", 10)

def notice_frame(nt, t):
    """The takeover: flashes for the first couple of seconds, then holds; a long detail line scrolls."""
    flash = t < 2.4 and int(t * 5) % 2 == 1
    bg = (0, 0, 0) if flash else nt.c1
    img = Image.new("RGB", (W, ROWS), bg)
    d = ImageDraw.Draw(img)
    x0, col = 10, nt.c1 if flash else WHITE
    if nt.icon:
        sz = 52
        ic = wx_icon(nt.icon, sz)
        img.paste(ic, (10, (ROWS - sz) // 2), ic)
        x0 = 10 + sz + 12
    avail = W - x0 - 10
    centered(d, nt.title, fit_font(nt.title, avail, 30), col, x0 + avail // 2, 20)
    f2 = fit_font(nt.detail, avail, 19)
    w2 = f2.getlength(nt.detail)
    if w2 <= avail:
        centered(d, nt.detail, f2, col, x0 + avail // 2, 47)
    else:
        f2 = font(19)
        w2 = f2.getlength(nt.detail)
        layer = Image.new("RGB", (avail, 26), bg)
        sx = avail - (max(0.0, t - 1.0) * 70) % (avail + w2)
        centered(ImageDraw.Draw(layer), nt.detail, f2, col, int(sx + w2 / 2), 13)
        img.paste(layer, (x0, 34))
    return img

def wx_alert_segments(feed, ctl):
    """Active warnings at the very front of the scroll, red, so they're the first thing you see."""
    alerts = feed.alerts_now()
    if not ctl.wx_alerts or not alerts:
        return []
    segs = [("  WEATHER ALERT  ", RED, "hdr")]
    for a in alerts:
        segs += [(a["event"].upper(), wx_alert_text_color(a["event"])), (f"  {until_text(a['ends'])}", LIGHT), DOT]
    return segs

# ------------------------------------------------------------------ alerts
# ---- alert themes: your own look for each team's touchdown / red zone / win / close-game alert
ALERT_KINDS = {"NFL": ["td", "sack", "int", "fumble", "fg", "big", "redzone", "win", "close"], "CFB": ["td", "sack", "int", "fumble", "fg", "big", "redzone", "win", "close"],
               "NBA": ["lead", "win", "close"], "CBB": ["lead", "win", "close"], "NHL": ["goal", "win", "close"], "MLB": ["run", "hr", "win", "close"]}

def apply_favorites(favs):
    """Makes the phone's favorite-team list the one everything uses (gold games, My teams, alerts)."""
    clean, seen = [], set()
    for f in favs or []:
        try:
            lg, ab = str(f["league"]).upper(), str(f["abbr"]).upper().strip()[:6]
        except (KeyError, TypeError):
            continue
        if lg not in ALERT_KINDS or not ab or (lg, ab) in seen:
            continue
        seen.add((lg, ab))
        name = (str(f.get("name") or ab).strip().upper() or ab)[:14]
        clean.append({"league": lg, "abbr": ab, "name": name,
                      "c1": f.get("c1") if isinstance(f.get("c1"), str) and len(f["c1"]) == 7 else "#ffbe00",
                      "c2": f.get("c2") if isinstance(f.get("c2"), str) and len(f["c2"]) == 7 else "#ffffff"})
    MY_TEAMS.clear()
    for f in clean[:16]:
        MY_TEAMS[(f["league"], f["abbr"])] = (f["name"], hex_rgb(f["c1"]), hex_rgb(f["c2"]))
    return clean[:16]
THEME_STYLES = ["switch", "over", "side", "pics", "words", "steps"]   # GIF <-> words / words on the GIF / side by side / GIF / words / build my own
STEP_KINDS = ["pic", "words", "over", "side", "score"]   # build my own: picture / words / words on a picture / side by side / the score
MAX_STEPS = 20

def clean_step(st):
    """One step of a built alert, checked: what it shows, which picture(s), the words, how long."""
    if not isinstance(st, dict) or st.get("kind") not in STEP_KINDS:
        return None
    out = {"kind": st["kind"], "secs": max(0.5, min(15.0, round(float(st.get("secs") or 2) * 2) / 2)),
           "fade": bool(st.get("fade"))}
    for k in ("pic", "pic2"):
        if st.get(k): out[k] = str(st[k])[:40]
    if st.get("text") is not None: out["text"] = str(st["text"]).strip()[:40]
    out["fx"] = st["fx"] if st.get("fx") in WORD_FX else "flash"
    out["bg"] = st["bg"] if st.get("bg") in ("color", "black") else "color"
    out["side"] = st["side"] if st.get("side") in ("left", "right", "both") else "left"
    out["w"] = min(SIDE_W, key=lambda v: abs(v - float(st.get("w") or 0.4)))
    out["cmode"] = "custom" if st.get("cmode") == "custom" else "same"   # this step's own colors, or the alert's / show's
    for c, d in (("tc", "#ffffff"), ("bc", "#0076b6")):
        out[c] = st[c] if isinstance(st.get(c), str) and len(st[c]) == 7 and st[c].startswith("#") else d
    return out

def clean_shows(shows):
    """Your shows (Shows tab): a name, steps like a built alert (no score), colors, and whether it's in the ticker."""
    out, ids = [], set()
    for sh in (shows if isinstance(shows, list) else [])[:30]:
        if not isinstance(sh, dict):
            continue
        sid = str(sh.get("id") or "")[:20] or f"s{len(out)}"
        if sid in ids:
            continue
        ids.add(sid)
        steps = [c for c in (clean_step(x) for x in (sh.get("steps") or [])[:MAX_STEPS]) if c and c["kind"] != "score"]
        c = lambda k, d: sh[k] if isinstance(sh.get(k), str) and len(sh[k]) == 7 and sh[k].startswith("#") else d
        out.append({"id": sid, "name": str(sh.get("name") or "Show").strip()[:24] or "Show", "steps": steps,
                    "in_ticker": bool(sh.get("in_ticker")), "c1": c("c1", "#0076b6"), "c2": c("c2", "#ffffff")})
    return out

def show_len(sh):
    return max(1.0, sum(st["secs"] for st in sh["steps"])) if sh.get("steps") else 1.0

def show_frame(sh, t, lib, boost=True):
    """One frame of a show, t seconds in (it loops)."""
    if not sh.get("steps"):
        return Image.new("RGB", (W, ROWS))
    th = {"style": "steps", "steps": sh["steps"], "c1": sh["c1"], "c2": sh["c2"], "every": 1.5, "words": [], "custom_cols": True,
          "text_rgb": hex_rgb(sh["c2"]), "bg_rgb": hex_rgb(sh["c1"]),
          "word_fx": "flash", "word_bg": "color", "side": "left", "side_w": 0.4, "side_full": False,
            "color_mode": "team", "word_col": "#ffffff", "bg_col": "#0076b6"}
    ready = set(lib.ready_ids()) if lib else set()
    return built_frame(None, t % show_len(sh), th, lib, boost, ready, hex_rgb(sh["c1"]), hex_rgb(sh["c2"]), "")

def alert_len(th):
    """How long an alert runs: built ones add up their steps."""
    if th.get("style") == "steps" and th.get("steps"):
        return max(1.0, min(60.0, sum(st["secs"] for st in th["steps"])))
    return th["secs"]
WORD_FX = ["flash", "scroll", "slide", "pop", "blink", "rainbow", "fade", "steady"]   # how the words come in
WORD_BG = ["color", "black", "gif"]                 # behind the words: team color / black / the GIF still playing
SIDE_W = [0.3, 0.4, 0.5]                            # side by side: share of the strip the picture gets
SCROLL_PX = 260                                     # pixels a second for words scrolling across
ANY_CLOSE = "ANY|ALL|close"                         # the close-game alert for every other game
ANY_INFO = ("CLOSE GAME", (255, 170, 0), (255, 255, 255))   # GIF <-> words back and forth / words on the GIF / GIF only / classic

def rgb_hex(c):
    return "#%02x%02x%02x" % tuple(c)

def default_words(name, kind):
    return {"td": ["TOUCHDOWN!", f"{name}!"], "redzone": ["RED ZONE", f"{name}!"],
            "win": [name, "WIN!"], "close": ["CLOSE GAME", name],
            "sack": ["SACK!", f"{name} D!"], "int": ["INTERCEPTION!", f"{name}!"], "fumble": ["FUMBLE!", f"{name} BALL!"],
            "fg": ["FIELD GOAL!", f"{name}!"], "big": ["BIG PLAY!", f"{name}!"],
            "goal": ["GOAL!", f"{name}!"], "run": ["RUN SCORES!", f"{name}!"], "hr": ["HOME RUN!", f"{name}!"],
            "lead": ["LEAD CHANGE!", f"{name} AHEAD!"]}.get(kind, [name])

def default_theme(league, abbr, kind):
    if league == "ANY":                              # every game: flash, the score, back to the ticker
        return {"on": True, "style": "words", "pics": [], "words": ["CLOSE GAME", "{score}"], "every": 1.5,
                "secs": 8, "score": True, "c1": "#ffaa00", "c2": "#ffffff",
                "word_fx": "flash", "word_bg": "color", "side": "left", "side_w": 0.4, "side_full": False,
            "color_mode": "team", "word_col": "#ffffff", "bg_col": "#0076b6"}
    name, c1, c2 = MY_TEAMS[(league, abbr)]
    return {"on": True, "style": "switch", "pics": [], "words": default_words(name, kind), "every": 1.5,
            "secs": ALERT_SECONDS, "score": True, "c1": rgb_hex(c1), "c2": rgb_hex(c2),
            "word_fx": "flash", "word_bg": "color", "side": "left", "side_w": 0.4, "side_full": False,
            "color_mode": "team", "word_col": "#ffffff", "bg_col": rgb_hex(c1)}

def clean_themes(themes):
    out = {}
    for key, th in (themes or {}).items():
        try:
            league, abbr, kind = key.split("|")
        except ValueError:
            continue
        if key != ANY_CLOSE and ((league, abbr) not in MY_TEAMS or kind not in ALERT_KINDS.get(league, [])) \
                or not isinstance(th, dict):
            continue
        t = {}
        if "on" in th: t["on"] = bool(th["on"])
        if th.get("style") in THEME_STYLES: t["style"] = th["style"]
        if "pics" in th: t["pics"] = [str(i) for i in (th["pics"] or [])][:12]
        if "words" in th:
            words = [str(w).strip()[:24] for w in (th["words"] or []) if str(w).strip()][:4]
            if words: t["words"] = words
        if "every" in th: t["every"] = max(0.5, min(5.0, float(th["every"])))
        if "secs" in th: t["secs"] = max(4, min(30, int(th["secs"])))
        if "score" in th: t["score"] = bool(th["score"])
        if th.get("word_fx") in WORD_FX: t["word_fx"] = th["word_fx"]
        if th.get("word_bg") in WORD_BG: t["word_bg"] = th["word_bg"]
        if th.get("side") in ("left", "right", "both"): t["side"] = th["side"]
        if "side_full" in th: t["side_full"] = bool(th["side_full"])
        if th.get("color_mode") in ("team", "custom"): t["color_mode"] = th["color_mode"]
        for c in ("word_col", "bg_col"):
            if isinstance(th.get(c), str) and len(th[c]) == 7 and th[c].startswith("#"): t[c] = th[c]
        if isinstance(th.get("steps"), list):
            t["steps"] = [c for c in (clean_step(x) for x in th["steps"][:MAX_STEPS]) if c]
        if "side_w" in th:
            t["side_w"] = min(SIDE_W, key=lambda v: abs(v - float(th["side_w"])))
        for c in ("c1", "c2"):
            if isinstance(th.get(c), str) and len(th[c]) == 7 and th[c].startswith("#"): t[c] = th[c]
        out[key] = t
    return out

TV_FEED = []                                   # my teams' recent alerts, for the karaoke PC's TV screen


class Alert:
    def __init__(self, kind, game, abbr, info):
        self.kind, self.game, self.abbr, self.at = kind, game, abbr, time.time()
        self.name, self.c1, self.c2 = info
        self.key = f"{game['league']}|{abbr}|{kind}" if abbr else ANY_CLOSE
        g = game
        self.score = f"{team(g, 'away')} {g['ascore']}  {team(g, 'home')} {g['hscore']}  {g['detail']}"
        self.words = default_words(self.name, kind)

BIG_PLAY_YARDS = {"NFL": 25, "CFB": 30}

def play_alert(g, old):
    """What ESPN's newest play was, and which side it's good for: ("sack", "home") / (None, None)."""
    t = (g.get("play_type") or "").lower()
    other = lambda s: {"away": "home", "home": "away"}.get(s, "")
    offense = old.get("poss") or g.get("play_team") or ""   # who had the ball before the play
    if "sack" in t:
        return "sack", other(offense)
    if "interception" in t:
        return "int", other(offense)
    if "fumble" in t and ("opponent" in t or "return" in t):
        return "fumble", other(offense)
    if "field goal good" in t:
        return "fg", offense or g.get("play_team")
    try:
        yds = int(g.get("play_yds") or 0)
    except (TypeError, ValueError):
        yds = 0
    if ("rush" in t or "reception" in t or t == "pass") and "touchdown" not in t and yds >= BIG_PLAY_YARDS.get(g["league"], 25):
        return "big", offense or g.get("play_team")
    return None, None

def sport_events(g, old, side):
    """Hockey goals, baseball runs / home runs, and basketball lead changes in the second half, for one side."""
    sc, other = ("ascore", "hscore") if side == "away" else ("hscore", "ascore")
    lg, out = g["league"], []
    if g["state"] != "in" or old["state"] not in ("in", "pre"):
        return out
    if lg == "NHL" and g[sc] > old[sc]:
        out.append("goal")
    elif lg == "MLB" and g[sc] > old[sc]:
        txt = (g.get("play_text") or "").lower()
        out.append("hr" if "home run" in txt or "homer" in txt else "run")
    elif lg in ("NBA", "CBB") and (g.get("period") or 0) >= (3 if lg == "NBA" else 2):
        if g[sc] > g[other] and old[sc] <= old[other] and old[sc] + old[other] > 0:
            out.append("lead")
    return out

class AlertWatcher:
    """Compares each refresh with the last one and queues alerts for my teams."""
    def __init__(self):
        self.prev, self.close_shown, self.queue = {}, set(), []
        self.rz_at = {}                                  # game id -> when its last red-zone alert fired
        self.seen_any = set()
        self.take_fired, self.taking = {}, {}            # takeovers: kinds already shown per game; game id -> last time it qualified

    def take_check(self, g, ctl):
        """Close late / overtime / upset watch / final buzzer in a game that isn't one of yours: a flash with the score
        and channel, then the game is held where you picked (top row, bottom row, or just the flash)."""
        if not ctl.take_on or not lg_ok(g, set(ctl.take_leagues)):
            return
        kinds, fired, gid = set(ctl.take_kinds), self.take_fired.setdefault(g["id"], set()), g["id"]
        def fire(kind):
            fired.add(kind)
            a = Alert(kind, g, None, TAKE_INFO[kind])
            a.key, a.take, a.secs = f"TAKE|ALL|{kind}", True, ctl.take_secs
            tv = f"  ·  {g['tv']}" if g.get("tv") else ""
            short = f"{team(g, 'away')} {g['ascore']}  {team(g, 'home')} {g['hscore']}"
            a.words = [TAKE_INFO[kind][0], f"{short}{tv}"]
            a.score = f"{short}  {g['detail']}{tv}"
            self.queue.append(a)
        if g["state"] == "in":
            now = {k for k, f in (("close", is_close), ("ot", is_ot), ("upset", is_upset)) if f(g) and k in kinds}
            for k in ("ot", "upset", "close"):
                if k in now and k not in fired:
                    fire(k)
                    break                                  # one flash at a time; the next refresh can add another
            if now:
                self.taking[gid] = time.time()
        elif g["state"] == "post" and "final" in kinds and "final" not in fired and fired & {"close", "ot", "upset"} \
                and time.time() - self.taking.get(gid, 0) < TAKE_HOLD * 2:
            fire("final")
            self.taking[gid] = time.time() - TAKE_HOLD + 45   # the final stays up about 45 seconds more

    def held_alerts(self, g, old):
        """A game held on the top row that isn't one of my teams: touchdowns, big plays, red zone and the win,
        for whichever side it happens to, in that team's own colors."""
        def info(side):
            c1, _ = team_colors(g, side)
            alt = g.get("aalt" if side == "away" else "halt")
            c2 = alt if alt and alt != c1 and _lum(alt) >= 28 else WHITE
            return ((g.get("aname" if side == "away" else "hname") or g[side]).upper(), c1, c2)
        foot = g["league"] in ("NFL", "CFB")
        for side, sc in (("away", "ascore"), ("home", "hscore")):
            if foot and g[sc] - old[sc] >= 6:
                self.queue.append(Alert("td", g, g[side], info(side)))
            rz_now = g["state"] == "in" and g.get("redzone") and g.get("poss") == side
            rz_old = old.get("redzone") and old.get("poss") == side
            if foot and rz_now and not rz_old and time.time() - self.rz_at.get(g["id"], 0) > 120:
                self.rz_at[g["id"]] = time.time()
                self.queue.append(Alert("redzone", g, g[side], info(side)))
        if foot and g.get("play_id") and g["play_id"] != old.get("play_id"):
            kind, who = play_alert(g, old)
            if kind in ("sack", "int", "fumble", "fg", "big") and who in ("away", "home"):
                self.queue.append(Alert(kind, g, g[who], info(who)))
        for side in ("away", "home"):                    # hockey goals, baseball runs, basketball lead changes
            for kind in sport_events(g, old, side):
                self.queue.append(Alert(kind, g, g[side], info(side)))
        if old["state"] == "in" and g["state"] == "post" and g["ascore"] != g["hscore"]:
            win = "away" if g["ascore"] > g["hscore"] else "home"
            self.queue.append(Alert("win", g, g[win], info(win)))

    def check(self, games, ctl=None, held=()):
        for g in games:
            abbr, team = mine(g)
            if not abbr and g["id"] in held:              # the game you're holding on top: its own alerts
                old = self.prev.get(g["id"])
                self.prev[g["id"]] = g
                if old is not None:
                    self.held_alerts(g, old)
                if ctl and g["id"] in self.seen_any:
                    self.take_check(g, ctl)                  # a taken-over game held up top keeps its takeover going
                self.seen_any.add(g["id"])
                continue
            if not abbr:
                if g["id"] not in self.seen_any:            # first look (e.g. just switched on): no alert
                    self.seen_any.add(g["id"])
                    self.take_fired[g["id"]] = {k for k, f in (("close", is_close), ("ot", is_ot), ("upset", is_upset)) if f(g)}
                    continue
                if ctl:
                    self.take_check(g, ctl)                  # big moments in other games (your teams have their own alerts)
                continue
            old = self.prev.get(g["id"])
            self.prev[g["id"]] = g
            if old is None:                       # first time we've seen it: no alert
                continue
            my_now = g["ascore"] if g["away"] == abbr else g["hscore"]
            my_old = old["ascore"] if old["away"] == abbr else old["hscore"]
            opp    = g["hscore"] if g["away"] == abbr else g["ascore"]
            # touchdown: football score jumped 6+ (TD, or TD + extra point between refreshes)
            if g["league"] in ("NFL", "CFB") and my_now - my_old >= 6:
                self.queue.append(Alert("td", g, abbr, team))
            # red zone: my team just got the ball inside the 20 (once per trip; ignore flicker for 2 min)
            side = "away" if g["away"] == abbr else "home"
            rz_now = g["state"] == "in" and g.get("redzone") and g.get("poss") == side
            rz_old = old.get("redzone") and old.get("poss") == side
            if g["league"] in ("NFL", "CFB") and rz_now and not rz_old and time.time() - self.rz_at.get(g["id"], 0) > 120:
                self.rz_at[g["id"]] = time.time()
                self.queue.append(Alert("redzone", g, abbr, team))
            # big plays from ESPN's last play: sack / interception / fumble recovery / field goal / long gain
            if g["league"] in ("NFL", "CFB") and g.get("play_id") and g["play_id"] != old.get("play_id"):
                kind, who = play_alert(g, old)
                if kind and who == side:
                    self.queue.append(Alert(kind, g, abbr, team))
            for kind in sport_events(g, old, side):     # hockey goals, baseball runs, basketball lead changes
                self.queue.append(Alert(kind, g, abbr, team))
            # win: game just went final with my team ahead
            if old["state"] == "in" and g["state"] == "post" and my_now > opp:
                self.queue.append(Alert("win", g, abbr, team))
            # close game: late and within the margin; once per game, re-armed if it opens up
            is_late = late(g)
            if is_late and abs(my_now - opp) <= CLOSE[g["league"]]["margin"]:
                if g["id"] not in self.close_shown:
                    self.close_shown.add(g["id"])
                    self.queue.append(Alert("close", g, abbr, team))
            elif is_late:
                self.close_shown.discard(g["id"])

# ------------------------------------------------------------------ drawing
# ---- looks: how the whole ticker is drawn (picked on the phone, Ticker tab → Look)
LOOKS = ("classic", "broadcast", "team", "stadium", "big")
FACES = {"classic": FONT_PATH,
         "broadcast": os.path.join(HERE, "fonts", "BarlowCondensed-Bold.ttf"),   # tall narrow TV-style letters
         "big": os.path.join(HERE, "fonts", "BarlowCondensed-Bold.ttf"),
         "team": os.path.join(HERE, "fonts", "Oswald-SemiBold.ttf"),
         "stadium": "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"}  # old scoreboard numbers
AMBER, AMBER_DIM = (255, 165, 0), (150, 90, 0)
LOOK = "classic"

def set_look(name):
    global LOOK
    LOOK = name if name in LOOKS else "classic"
    if not os.path.exists(FACES[LOOK]):
        print("look: missing font", FACES[LOOK])
    return LOOK

_fonts = {}
def font(size):
    path = FACES.get(LOOK, FONT_PATH)
    key = (path, size)
    if key not in _fonts:
        try:
            _fonts[key] = ImageFont.truetype(path, size)
        except OSError:
            _fonts[key] = _any_font(size)
    return _fonts[key]

def _any_font(size):
    """The usual face, or whatever this machine has: a missing font must never stop the program from starting."""
    try:
        return ImageFont.truetype(FONT_PATH, size)
    except OSError:
        try:
            return ImageFont.load_default(size)
        except TypeError:                                # an older Pillow: its one small built-in face
            return ImageFont.load_default()
FONT = _any_font(FONT_SIZE)

def fit_font(text, max_w=W - 8, start=28 * K):
    for size in range(start, 9, -1):
        if font(size).getlength(text) <= max_w:
            return font(size)
    return font(10)

def centered(d, text, f, color, cx=W // 2, cy=ROWS // 2):
    l, t, r, b = d.textbbox((0, 0), text, font=f)
    d.text((cx - (r - l) // 2 - l, cy - (b - t) // 2 - t), text, font=f, fill=color)

def summary_frame(al, play, c1):
    """The play that caused the alert, on the team color: "J. Gibbs 12 Yd Run (J. Bates Kick)"."""
    img = Image.new("RGB", (W, ROWS), c1)
    d = ImageDraw.Draw(img)
    txt = WHITE if _lum(c1) < 150 else (0, 0, 0)
    f, lines = wrap_fit(play, W - 16, ROWS - 6, start=26, lo=11)
    draw_lines(d, lines, f, txt, W // 2, ROWS / 2)
    return img

def score_frame(al, t, c1, c2):
    """End of an alert: the score, big, with a pulsing team-color border."""
    img = game_frame(al.game)
    pulse = int(t * 2) % 2 == 0
    ImageDraw.Draw(img).rectangle([0, 0, W - 1, ROWS - 1], outline=c1 if pulse else c2, width=2 * K)
    return img

def side_width(th):
    """Width of the picture on each side (with pictures on both sides, the size is split between them)."""
    return int(round(W * th.get("side_w", 0.4) / (2 if th.get("side") == "both" else 1)))

def word_phase_len(th, word, region_w):
    """How long one word gets: the switch time, or long enough to scroll all the way across."""
    if th.get("word_fx") == "scroll":
        return max(th["every"], (region_w + font(28 * K).getlength(word)) / SCROLL_PX)
    return th["every"]

def full_len(th):
    return max(2.0, th["every"])                         # side by side, then the GIF full screen this long

def phase_at(th, t, words, region_w):
    """Which part of the alert is on at time t: ("pic" | "words" | "over" | "side" | "full", word #, pic #, start, length)."""
    style, start, i = th["style"], 0.0, 0
    while True:
        if style == "switch":
            kind, wi, pi = ("pic" if i % 2 == 0 else "words"), i // 2, i // 2
        elif style == "side" and th.get("side_full"):  # side by side, fade to the GIF full screen, back again
            kind, wi, pi = ("side" if i % 2 == 0 else "full"), i // 2, i // 2
        else:
            kind, wi, pi = {"pics": "pic", "words": "words", "over": "over", "side": "side"}[style], i, i
        length = th["every"] if kind == "pic" else full_len(th) if kind == "full" else word_phase_len(th, words[wi % len(words)], region_w)
        if t < start + length or i > 500:
            return kind, wi, pi, start, length
        start += length
        i += 1

def draw_words(img, x0, x1, word, th, kind, u, length, t, c1):
    """Draws one word into the strip between x0 and x1, the way the theme says it comes in.
    u = seconds into this word's turn, length = how long the turn lasts."""
    w, fx, bg = x1 - x0, th.get("word_fx", "flash"), th.get("word_bg", "color")
    custom = bool(th.get("custom_cols"))                   # your own word / background colors (else team colors)
    hot = th.get("bg_rgb") if custom else (255, 170, 0) if kind == "close" else (255, 30, 30) if kind == "redzone" else c1
    on = int(t * 4) % 2 == 0                               # 4 flashes a second
    d = ImageDraw.Draw(img)
    if bg == "color":
        d.rectangle([x0, 0, x1 - 1, ROWS - 1], fill=hot if (fx != "flash" or on) else (0, 0, 0))
    elif bg == "black":
        d.rectangle([x0, 0, x1 - 1, ROWS - 1], fill=(0, 0, 0))
    if kind == "win" and bg != "gif":
        fireworks(d, t, x0, x1)
    if fx == "blink" and blink_off(u):
        return img
    dark = th.get("text_rgb") if custom else (0, 0, 0) if kind == "close" else WHITE
    if fx == "flash":
        col = (dark if on else hot) if bg == "color" else ((dark if on else WHITE) if custom else (hot if on else WHITE))
    else:
        col = dark if bg == "color" or custom else (hot if bg == "black" else WHITE)
    f = font(28 * K) if fx == "scroll" else fit_font(word, w - 8)   # scrolling words stay full size, however long
    if fx == "pop":                                        # grows in with a little bounce
        p = min(1.0, u / 0.35)
        k = 0.3 + 0.7 * p + 0.12 * math.sin(math.pi * p)
        f = font(max(10, int(f.size * min(1.12, k))))
    tw = f.getlength(word)
    layer = Image.new("RGBA", (w, ROWS), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    x = (w - tw) / 2
    if fx == "scroll":                                     # right edge to off the left
        x = w - (w + tw) * min(1.0, u / length)
    elif fx == "slide":                                    # slides in, holds, slides out
        p = u / length
        if p < 0.25:
            x += (w + tw) / 2 * (1 - p / 0.25) ** 3           # eases to a stop in the middle
        elif p > 0.85:
            x -= (w + tw) / 2 * ((p - 0.85) / 0.15) ** 2
    l, tp, r, b = ld.textbbox((0, 0), word, font=f)
    y = (ROWS - (b - tp)) / 2 - tp
    stroke = 3 if bg == "gif" else 0
    if fx == "rainbow":                                    # letter by letter
        cx = x
        for n, ch in enumerate(word):
            ld.text((cx, y), ch, font=f, fill=rainbow(n, t) + (255,), stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
            cx += f.getlength(ch)
    else:
        ld.text((x, y), word, font=f, fill=tuple(col) + (255,), stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
    if fx == "fade":
        a = min(1.0, u / 0.3, (length - u) / 0.3)
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * max(0.0, a))))
    region = img.crop((x0, 0, x1, ROWS)).convert("RGBA")
    region.alpha_composite(layer)
    img.paste(region.convert("RGB"), (x0, 0))
    return img

def alert_frame(al, t, th=None, lib=None, boost=True):
    """One frame of an alert, t seconds in, in its theme's style:
       switch: your GIF, then the words, back and forth     over: the words coming across your GIF
       side:   your picture on one side (or both), the words in the rest; can fade to the GIF full screen and back
       pics:   just your GIFs                                words: just the words
    How the words come in (flash, scroll, slide, pop, blink, rainbow, fade) and what's behind them
    (team color, black, or the GIF still playing) are part of the theme too.
    The last few seconds show the score (unless the theme turns that off)."""
    if th is None:
        lg = al.game["league"]
        th = default_theme("ANY", "ALL", "close") if al.key == ANY_CLOSE else \
            default_theme(lg, al.abbr, al.kind) if (lg, al.abbr) in MY_TEAMS else \
            dict(default_theme("ANY", "ALL", "close"), words=al.words, c1=rgb_hex(al.c1), c2=rgb_hex(al.c2), secs=ALERT_SECONDS)
    th = dict(default_theme("ANY", "ALL", "close"), **th)  # older saved themes: fill in the new settings
    if th.get("color_mode") == "custom":                 # your own word and background colors everywhere there are words
        th = dict(th, custom_cols=True, text_rgb=hex_rgb(th.get("word_col") or "#ffffff"), bg_rgb=hex_rgb(th.get("bg_col") or th["c1"]))
    c1, c2 = hex_rgb(th["c1"]), hex_rgb(th["c2"])
    g = al.game                                          # {score} / {clock} / {league} fill in from the game
    short = f"{g['away']} {g['ascore']}  {g['home']} {g['hscore']}"
    words = [w.replace("{score}", short).replace("{clock}", g["detail"]).replace("{league}", g["league"]).replace("{play}", g.get("play_text") or "")
             for w in (th["words"] or al.words)] or ["!"]
    ready = set(lib.ready_ids()) if lib else set()
    if th["style"] == "steps" and th.get("steps"):
        return built_frame(al, t, th, lib, boost, ready, c1, c2, short)
    secs = th["secs"]
    tail = (4 if secs >= 8 else 2) if th["score"] else 0
    if t >= secs - tail:
        play = (g.get("play_text") or "").strip()
        if play and tail >= 4 and al.kind in ("td", "fg", "int", "fumble", "sack", "big") and t - (secs - tail) < 2.2:
            return summary_frame(al, play, c1)          # who did it, then the score
        return score_frame(al, t, c1, c2)
    pics = [p for p in th["pics"] if p in ready]
    if not pics:                                         # no picture (yet): just the words, on the team color
        th = dict(th, style="words", word_bg="black" if th["word_bg"] == "black" else "color")
    side = th["style"] == "side"
    pw = side_width(th) if side else 0
    words_x0, words_x1 = ((pw, W - pw) if th["side"] == "both" else (pw, W) if th["side"] == "left" else (0, W - pw)) if side else (0, W)
    kind, wi, pi, start, length = phase_at(th, t, words, words_x1 - words_x0)
    word = words[wi % len(words)]

    def picture(size=None, n=None):
        r = lib.rendered_async(pics[(pi if n is None else n) % len(pics)], boost, size) if pics else None
        if r is None:
            return None
        return r.frame(t, *(size or (W, ROWS)), period=6).copy()

    nside = 2 if th["side"] == "both" else 1           # fading to full screen: the last one you picked is the full-screen GIF
    full_id = pics[-1] if side and th.get("side_full") and len(pics) > nside else None
    pool = [p for p in pics if p != full_id] or pics

    def side_by_side(wi, pi, u, length):
        img = Image.new("RGB", (W, ROWS))
        spots = [(0, 0), (W - pw, 1)] if th["side"] == "both" else [(0 if th["side"] == "left" else W - pw, 0)]
        for x, nxt in spots:                             # picture words picture: two picked = one each side
            pic = picture((pw, ROWS), pics.index(pool[(pi + nxt) % len(pool)]))
            if pic is not None:
                img.paste(pic, (x, 0))
        bg = th["word_bg"] if th["word_bg"] != "gif" else "color"
        return draw_words(img, words_x0, words_x1, words[wi % len(words)], dict(th, word_bg=bg), al.kind, u, length, t, c1)

    img = Image.new("RGB", (W, ROWS))
    if kind == "pic":
        return picture() or draw_words(img, 0, W, word, dict(th, word_bg="color"), al.kind, t - start, length, t, c1)
    if kind == "side":
        return side_by_side(wi, pi, t - start, length)
    if kind == "full":                                   # the GIF full screen, fading in from and back to side by side
        full = picture(None, pics.index(full_id) if full_id else pi + nside)
        if full is None:
            return side_by_side(wi, pi, length, length)
        u, fade = t - start, min(0.5, length / 3)
        rw = words_x1 - words_x0
        if u < fade:
            n = word_phase_len(th, words[wi % len(words)], rw)
            return Image.blend(side_by_side(wi, pi, n, n), full, u / fade)
        if u > length - fade:
            n = word_phase_len(th, words[(wi + 1) % len(words)], rw)
            return Image.blend(full, side_by_side(wi + 1, pi + 1, 0, n), (u - (length - fade)) / fade)
        return full
    if kind == "over" or th["word_bg"] == "gif":           # words coming across the GIF, which keeps playing
        base = picture()
        if base is not None:
            return draw_words(base, 0, W, word, dict(th, word_bg="gif"), al.kind, t - start, length, t, c1)
        th = dict(th, word_bg="color")
    return draw_words(img, 0, W, word, th, al.kind, t - start, length, t, c1)

def built_frame(al, t, th, lib, boost, ready, c1, c2, short):
    """Build my own: the steps play in order, each for its own time; a step can fade in from the one before.
    Shows use it too, with no game (al is None)."""
    g = al.game if al else None
    kind_of = al.kind if al else "show"
    def fill(txt):
        txt = (txt or "").replace("{time}", time.strftime("%I:%M").lstrip("0"))
        if g is None:
            return txt
        return txt.replace("{score}", short).replace("{clock}", g["detail"]).replace("{league}", g["league"]).replace("{play}", g.get("play_text") or "")

    def picture(pid, size=None):
        if not pid or pid not in ready:
            return None
        r = lib.rendered_async(pid, boost, size)
        return None if r is None else r.frame(t, *(size or (W, ROWS)), period=6).copy()

    def step(st, u):
        kind, secs, text = st["kind"], st["secs"], fill(st.get("text"))
        look = dict(th, word_fx=st["fx"], word_bg=st["bg"])
        if st.get("cmode") == "custom":                    # this step's own colors
            look.update(custom_cols=True, text_rgb=hex_rgb(st["tc"]), bg_rgb=hex_rgb(st["bc"]))
        if kind == "score":
            return score_frame(al, t, c1, c2) if al else Image.new("RGB", (W, ROWS))
        img = Image.new("RGB", (W, ROWS))
        if kind == "pic":
            return picture(st.get("pic")) or img
        if kind == "over":
            base = picture(st.get("pic"))
            if base is not None:
                return draw_words(base, 0, W, text, dict(look, word_bg="gif"), kind_of, u, secs, t, c1) if text else base
            return draw_words(img, 0, W, text, look, kind_of, u, secs, t, c1) if text else img
        if kind == "side":
            both = st["side"] == "both"
            pw = int(round(W * st["w"] / (2 if both else 1)))
            spots = [(0, st.get("pic")), (W - pw, st.get("pic2") or st.get("pic"))] if both else \
                    [(0 if st["side"] == "left" else W - pw, st.get("pic"))]
            for x, pid in spots:
                pic = picture(pid, (pw, ROWS))
                if pic is not None:
                    img.paste(pic, (x, 0))
            x0, x1 = (pw, W - pw) if both else (pw, W) if st["side"] == "left" else (0, W - pw)
            return draw_words(img, x0, x1, text, look, kind_of, u, secs, t, c1) if text else img
        return draw_words(img, 0, W, text or "!", look, kind_of, u, secs, t, c1)

    steps, start = th["steps"], 0.0
    for i, st in enumerate(steps):
        if t < start + st["secs"] or i == len(steps) - 1:
            u = min(t - start, st["secs"])
            frame = step(st, u)
            fade = min(0.5, st["secs"] / 3)
            if st.get("fade") and i and u < fade:          # fade in from where the step before ended
                prev = steps[i - 1]
                return Image.blend(step(prev, prev["secs"]), frame, u / fade)
            return frame
        start += st["secs"]

def game_frame(g, rotate=0, odds=("ou", "ml")):
    """A single game, held on screen: away on the left, home on the right, clock in the middle.
    Before kickoff: moneyline next to each team, start time and O/U (or spread) in the middle."""
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    pre = g["state"] == "pre"
    ml = pre and "ml" in odds and g.get("mla") and g.get("mlh")
    away, home = team(g, "away"), team(g, "home")
    left  = (f"{away} {g['mla']}" if ml else away) if pre else f"{away} {g['ascore']}"
    right = (f"{g['mlh']} {home}" if ml else home) if pre else f"{g['hscore']} {home}"
    mid1  = when(g) if pre else g["detail"]
    mid2  = downs(g)                                     # live football: the down under the clock
    if pre:
        mid2 = (f"O/U {g['total']}" if "ou" in odds and g.get("total") else "") or \
               (g.get("spread") or "" if "spread" in odds else "")
    LS = 56 if logos_ready(g) else 0                     # team logos at both ends
    for size in range(24 * K, 9, -1):                    # shrink until everything fits
        big, small = font(size), font(max(9, size // 2 + 1))
        parts = mid1.split(" ", 1) if " " in mid1 and not mid2 else [mid1]
        mid_w = max([small.getlength(x) for x in parts] + [small.getlength(mid2)])
        if big.getlength(left) + big.getlength(right) + mid_w + 20 * K + (30 * K if g.get("poss") else 0) + 2 * (LS + 6 if LS else 0) <= W:
            break
    if LS:
        paste_logo(img, team_logo(g, "away", LS), 4, ROWS / 2, LS)
        paste_logo(img, team_logo(g, "home", LS), W - 4 - LS, ROWS / 2, LS)
    E = LS + 6 if LS else 0                              # where the names start / end
    my = mine(g)[0]
    col = lambda team: GOLD if team == my else WHITE
    lead_a = not pre and g["ascore"] > g["hscore"]
    lead_h = not pre and g["hscore"] > g["ascore"]
    lw, rw = big.getlength(left), big.getlength(right)
    # the team that's ahead: its name and score sit on a block of its team color (no underline)
    ca, cr = col(g["away"]), col(g["home"])
    if lead_a:
        fill, ca = team_colors(g, "away")
        d.rounded_rectangle([4 + E - 4, 5 * K, 4 + E + lw + 4, ROWS - 5 * K], radius=3 * K, fill=fill)
    if lead_h:
        fill, cr = team_colors(g, "home")
        d.rounded_rectangle([W - 4 - E - rw - 4, 5 * K, W - 4 - E + 4, ROWS - 5 * K], radius=3 * K, fill=fill)
    centered(d, left,  big, ca, cx=4 + E + lw // 2)
    centered(d, right, big, cr, cx=W - 4 - E - rw // 2)
    live = g["state"] == "in"
    gap_l, gap_r = 4 + E + lw, W - 4 - E - big.getlength(right)
    mx = int((gap_l + gap_r) / 2)                        # middle of the space between the teams
    gap = gap_r - gap_l - 6
    top, bot = int(ROWS * 0.29), int(ROWS * 0.71)
    if mid2 and live:
        centered(d, mid1, small, RED, cx=mx, cy=top)
        centered(d, mid2, small, down_color(g), cx=mx, cy=bot)
    elif mid2:
        centered(d, mid1, small, ODDS_COLOR, cx=mx, cy=top)
        centered(d, mid2, small, ODDS_COLOR, cx=mx, cy=bot)
    else:
        parts = mid1.split(" ", 1) if small.getlength(mid1) > gap and " " in mid1 else [mid1]
        for i, p in enumerate(parts):
            cy = ROWS // 2 if len(parts) == 1 else (top if i == 0 else bot)
            centered(d, p, small, RED if live else GRAY, cx=mx, cy=cy)
    if live and g.get("poss"):                           # little football next to the team with the ball
        bs = big.size / 22
        if g["poss"] == "away":
            draw_ball(d, gap_l + 5, ROWS / 2, bs)
        else:
            draw_ball(d, gap_r - 5 - 11 * bs, ROWS / 2, bs)
    if WP_BAR["on"] and live and g.get("wp_home") is not None:   # win probability: away color | home color along the bottom
        split = int(W * (1 - float(g["wp_home"])))
        d.rectangle([0, ROWS - 2, split, ROWS - 1], fill=team_colors(g, "away")[0])
        d.rectangle([split, ROWS - 2, W, ROWS - 1], fill=team_colors(g, "home")[0])
    if rotate:                                           # thin bar along the top = time until the next game
        d.rectangle([0, 0, int(W * (time.time() % rotate) / rotate), K - 1], fill=(50, 50, 80))
    return img

# ---- message effects -----------------------------------------------------------
FIREWORK_COLORS = [(255, 60, 60), (255, 190, 0), (0, 200, 255), (0, 230, 80), (255, 80, 220), (255, 255, 255)]

def blink_off(t):
    return t % 0.6 > 0.42                                   # on 0.42 s, off 0.18 s

def rainbow(i, t=0.0):
    r, g, b = colorsys.hsv_to_rgb(((i * 25 + t * 140) % 360) / 360, 1, 1)
    return int(r * 255), int(g * 255), int(b * 255)

def fireworks(d, t, x0=0, x1=W):
    """Bursts of sparks between x0 and x1. Each burst is worked out from the clock, so nothing to keep track of."""
    period, life = 0.2, 1.2
    x0, x1 = max(0, x0), min(W, x1)
    if x1 - x0 < 20 * K:
        return
    for n in range(int((t - life) / period), int(t / period) + 1):
        age = t - n * period
        if not 0 <= age <= life:
            continue
        r = random.Random(n * 7919)
        cx, cy = r.uniform(x0 + 6 * K, x1 - 6 * K), r.uniform(4 * K, ROWS - 6 * K)
        base = r.choice(FIREWORK_COLORS)
        fade = 1 - (age / life) ** 2                        # stays bright, then drops off
        col = tuple(int(c * fade) for c in base)
        if age < 0.1:                                       # the pop
            d.ellipse([cx - 3 * K, cy - 3 * K, cx + 3 * K, cy + 3 * K], fill=(255, 255, 255))
            continue
        size = (2 if age < 0.7 else 1) * K
        for k in range(22):
            a = 2 * math.pi * k / 22 + n
            dist = 34 * K * age * (0.7 + 0.3 * ((k * 37 + n) % 5) / 4)
            px = cx + math.cos(a) * dist
            py = cy + math.sin(a) * dist * 0.6 + 9 * K * age * age   # flatter for the short strip, then fall
            if -1 <= px < W and -1 <= py < ROWS:
                px, py = int(px), int(py)
                d.rectangle([px, py, px + size - 1, py + size - 1], fill=col)

def draw_fx_text(d, xy, text, f, color, effect, t, still_rainbow=False, outline_px=0):
    """Text with the chosen style. Returns its width. outline_px puts a black edge around it (over pictures)."""
    w = f.getlength(text)
    if effect == "blink" and blink_off(t):
        return w
    px = outline_px or (1 if effect == "fireworks" else 0)
    outline = dict(stroke_width=px, stroke_fill=(0, 0, 0)) if px else {}
    if effect == "rainbow":
        x, y = xy
        for i, ch in enumerate(text):
            d.text((x, y), ch, font=f, fill=rainbow(i, 0 if still_rainbow else t), **outline)
            x += f.getlength(ch)
    else:
        d.text(xy, text, font=f, fill=color, **outline)
    return w

STATUS_SIZE = 21          # clock / odds column of a two-line game
HDR_SIZE    = 28          # league / time-slot labels (black text on a colored box)
SUB_SIZE    = 21          # "TOP PARLAYS" style labels, stacked on two lines

def text_at(d, x, cy, text, f, color, **kw):
    """Draws text with its middle at height cy (caps and digits line up from one line to the next)."""
    l, t, r, b = f.getbbox("0A")
    d.text((x, cy - (b - t) / 2 - t), text, font=f, fill=color, **kw)
    return f.getlength(text)

BALL, LACE = (150, 75, 30), (255, 255, 255)
REDZONE = (255, 90, 60)

def downs(g):
    """'3rd & 7 · DET 35' for a live football game ('' otherwise, e.g. between quarters)."""
    if g["state"] != "in" or not g.get("down"):
        return ""
    return f"{g['down']} · {g['spot']}" if g.get("spot") else g["down"]

def down_color(g):
    return REDZONE if g.get("redzone") else WHITE

def draw_ball(d, x, cy, size=1.0):
    """Little football: marks the team that has the ball."""
    w, h = 11 * size, 7 * size
    d.ellipse([x, cy - h / 2, x + w, cy + h / 2], fill=BALL)
    d.line([(x + w * 0.3, cy), (x + w * 0.7, cy)], fill=LACE, width=max(1, round(size)))
    return w

def game_status(g, odds):
    """Right-hand column of a two-line game: [(text, color), ...] (one or two lines)."""
    if g["state"] == "pre":
        line2 = ((f"O/U {g['total']}" if "ou" in odds and g.get("total") else "") or
                 (g.get("spread") or "" if "spread" in odds else ""))
        first = when(g)
        if not line2 and " " in first and len(first) > 8:          # "Sun 4:25 PM" -> "Sun" / "4:25 PM"
            day, rest = first.split(" ", 1)
            return [(day.upper(), (170, 170, 170)), (rest, (170, 170, 170))]
        return [(first, (170, 170, 170))] + ([(line2, ODDS_COLOR)] if line2 else [])
    if g["state"] == "in":
        d = g["detail"]
        if downs(g):                                                  # football: clock on top, the down underneath
            return [(d, RED), (downs(g), down_color(g))]
        parts = d.split(" ", 1) if " " in d else [d]                # "4th 3:12" -> "4th" / "3:12"
        return [(p, RED) for p in parts]
    return [(g["detail"], (150, 150, 150))]

# ---- team logos (from ESPN's own logo pictures; downloaded once, kept in logos/ on the Pi, never put on GitHub)
LOGO_DIR = os.path.join(HERE, "logos")
SHOW_LOGOS = True
_logo_src, _logo_sized, _logo_lock = {}, {}, threading.Lock()
ESPN_LOGO_LEAGUE = {"NFL": "nfl", "NBA": "nba", "NHL": "nhl", "MLB": "mlb", "CFB": "ncaa", "CBB": "ncaa"}

def set_logos(on):
    global SHOW_LOGOS
    SHOW_LOGOS = bool(on)

def logo_url(g, side):
    url = g.get("alogo" if side == "away" else "hlogo")
    if url:
        return url
    lg = ESPN_LOGO_LEAGUE.get(g["league"])
    if lg == "ncaa":
        tid = g.get("aid" if side == "away" else "hid")
        return f"https://a.espncdn.com/i/teamlogos/ncaa/500/{tid}.png" if tid else ""
    return f"https://a.espncdn.com/i/teamlogos/{lg}/500/{g[side].lower()}.png" if lg else ""

def _fetch_logo(url):
    """Background download; the dark-background version first (made for black screens), then the normal one."""
    import hashlib
    os.makedirs(LOGO_DIR, exist_ok=True)
    path = os.path.join(LOGO_DIR, hashlib.sha1(url.encode()).hexdigest()[:16] + ".png")
    img = None
    try:
        if os.path.exists(path):
            img = Image.open(path).convert("RGBA")
        else:
            for u in ([url.replace("/500/", "/500-dark/")] if "/500/" in url else []) + [url]:
                try:
                    data = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "bar-ticker"}), timeout=15).read()
                    img = Image.open(io.BytesIO(data)).convert("RGBA")
                    break
                except Exception:
                    continue
            if img is not None:
                img.thumbnail((160, 160), Image.LANCZOS)
                img.save(path)
    except Exception as e:
        print("logo:", e)
    with _logo_lock:
        _logo_src[url] = img or False

def team_logo(g, side, size):
    """The team's logo fitted in a size x size box (RGBA), or None (logos off / not downloaded yet)."""
    if not SHOW_LOGOS:
        return None
    url = logo_url(g, side)
    if not url:
        return None
    with _logo_lock:
        src = _logo_src.get(url)
        if src is None:                                   # not asked for yet: get it in the background
            _logo_src[url] = "loading"
            threading.Thread(target=_fetch_logo, args=(url,), daemon=True).start()
            return None
    if not isinstance(src, Image.Image):
        return None
    key = (url, size)
    if key not in _logo_sized:
        im = src.copy()
        bbox = im.getbbox()                               # trim empty edges so the logo fills its box
        if bbox:
            im = im.crop(bbox)
        im.thumbnail((size, size), Image.LANCZOS)
        im = ImageEnhance.Color(im).enhance(1.25)         # a bit punchier on LEDs
        _logo_sized[key] = im
    return _logo_sized[key]

def paste_logo(img, logo, x, cy, size):
    """Pastes a logo centered in a size-wide slot at x, centered on height cy."""
    if logo is not None:
        img.paste(logo, (int(x + (size - logo.width) / 2), int(cy - logo.height / 2)), logo)

def logos_ready(g):
    return SHOW_LOGOS and team_logo(g, "away", 8) is not None and team_logo(g, "home", 8) is not None

def game_block(g, odds=("ou", "ml")):
    """One game as a two-line block for the 64-tall strip:
         | DET  24 |  4th
         | MIN  17 |  3:12
    League-colored edge on the left. Before kickoff: moneylines where the scores go, start time and O/U on the right."""
    f, fs = font(LINE_SIZE), font(STATUS_SIZE)
    pre, my = g["state"] == "pre", mine(g)[0]
    show_ml = pre and "ml" in odds and g.get("mla") and g.get("mlh")
    rows = []
    for side, sc, ml in (("away", "ascore", "mla"), ("home", "hscore", "mlh")):
        other = g["hscore"] if side == "away" else g["ascore"]
        if g[side] == my:
            col = GOLD
        elif pre or g[sc] >= other:
            col = WHITE
        else:
            col = (150, 150, 150)                                   # trailing / lost: dimmer
        right = (g[ml] if show_ml else "") if pre else str(g[sc])
        rows.append((team(g, side), right, col, ODDS_COLOR if pre else col))
    status = game_status(g, odds)
    nw = max(f.getlength(r[0]) for r in rows)
    sw = max(f.getlength(r[1]) for r in rows)
    stw = max(fs.getlength(t) for t, _ in status)
    ball_col = g["state"] == "in" and g.get("poss")
    LS = 28                                                          # logo size (each row is 32 tall)
    logo = logos_ready(g)
    x_logo = 26 if ball_col else 10                                  # room for the little football
    x_name = x_logo + (LS + 6 if logo else 0)
    x_score_r = x_name + nw + (14 + sw if sw else 0)
    x_div = x_score_r + 12
    x_stat = x_div + 12
    width = int(x_stat + stw + 8)
    img = Image.new("RGB", (width, ROWS))
    d = ImageDraw.Draw(img)
    lg = {l: c for l, _, c in LEAGUES}.get(g["league"], GRAY)
    d.rectangle([0, 4, 3, ROWS - 5], fill=lg)
    cys = (ROWS * 0.25, ROWS * 0.75)
    for (name, right, col, rcol), cy, side in zip(rows, cys, ("away", "home")):
        if ball_col and g["poss"] == side:
            draw_ball(d, 9, cy, 1.3)
        if logo:
            paste_logo(img, team_logo(g, side, LS), x_logo, cy, LS)
        text_at(d, x_name, cy, name, f, col)
        if right:
            text_at(d, x_score_r - f.getlength(right), cy, right, f, rcol)
    d.line([(x_div, 8), (x_div, ROWS - 9)], fill=(55, 55, 55))
    ys = [ROWS / 2] if len(status) == 1 else cys
    for (txt, col), cy in zip(status, ys):
        text_at(d, x_stat, cy, txt, fs, col)
    return img

BC_GOLD = (240, 185, 40)

def look_color(color, is_dot=False):
    """Colors of plain text in the scroll for the look you picked."""
    if is_dot:
        return {"broadcast": BC_GOLD, "stadium": AMBER_DIM, "big": (90, 90, 90)}.get(LOOK, color)
    if LOOK == "stadium" and isinstance(color, tuple) and color != RED:
        return AMBER
    if LOOK == "broadcast" and color == (0, 180, 255):  # the clock and time labels: gold instead of blue
        return BC_GOLD
    return color

def line_piece(parts, pad=14):
    """Draws a game on one line from parts: (text, color, font) / ("ball", side-size) / ("live",) / ("gap", px)."""
    widths = []
    for p in parts:
        widths.append(p[1] if p[0] == "gap" else 16 if p[0] == "ball" else 14 if p[0] == "live" else p[3] + 8 if p[0] == "logo"
                      else p[2].getlength(p[0]))
    img = Image.new("RGB", (int(sum(widths) + 2 * pad), ROWS))
    d = ImageDraw.Draw(img)
    x = pad
    for p, w in zip(parts, widths):
        if p[0] == "ball":
            draw_ball(d, x + 1, ROWS / 2, p[1])
        elif p[0] == "live":
            d.ellipse([x + 2, ROWS / 2 - 4, x + 10, ROWS / 2 + 4], fill=RED)
        elif p[0] == "logo":
            paste_logo(img, team_logo(p[1], p[2], p[3]), x, ROWS / 2, p[3])
        elif p[0] != "gap":
            text_at(d, x, ROWS / 2, p[0], p[2], p[1])
        x += w
    return img

def one_line_status(g, odds):
    """[(text, color)] after the teams on a one-line game: FINAL / 4TH 3:12 · 3RD & 7 · DET 35 / SUN 4:25 PM  O/U 51.5"""
    if g["state"] == "pre":
        out = [(when(g).upper(), (175, 175, 175))]
        extra = (f"O/U {g['total']}" if "ou" in odds and g.get("total") else "") or (g.get("spread") or "" if "spread" in odds else "")
        return out + ([(extra, (150, 150, 150))] if extra else [])
    if g["state"] == "in":
        return [(g["detail"].upper(), None)] + ([(downs(g).upper(), down_color(g))] if downs(g) else [])
    return [(g["detail"].upper(), None)]

def game_broadcast(g, odds):
    """TV style, one line:  CLE 27 @ TEN 24 FINAL   (gold status, the team with the ball gets a little football)"""
    f, fs = font(38), font(32)
    pre, my = g["state"] == "pre", mine(g)[0]
    show_ml = pre and "ml" in odds and g.get("mla") and g.get("mlh")
    parts = []
    for side, sc, ml in (("away", "ascore", "mla"), ("home", "hscore", "mlh")):
        if side == "home":
            parts += [("gap", 10), ("@", (150, 150, 150), fs), ("gap", 10)]
        if g["state"] == "in" and g.get("poss") == side:
            parts += [("ball", 1.3), ("gap", 4)]
        if logos_ready(g):
            parts.append(("logo", g, side, 40))
        parts.append((team(g, side), BC_GOLD if g[side] == my else WHITE, f))
        right = (g[ml] if show_ml else "") if pre else str(g[sc])
        if right:
            other = g["hscore"] if side == "away" else g["ascore"]
            col = (150, 150, 150) if pre else WHITE if g[sc] >= other or g["state"] == "in" else (170, 170, 170)
            parts += [("gap", 9), (right, col, f if not pre else fs)]
    parts.append(("gap", 16))
    if g["state"] == "in":
        parts += [("live",), ("gap", 2)]
    for i, (txt, col) in enumerate(one_line_status(g, odds)):
        parts += ([("gap", 12), ("·", (110, 110, 110), fs), ("gap", 12)] if i else []) + [(txt, col or BC_GOLD, fs)]
    return line_piece(parts)

def game_big(g, odds):
    """Big and bold, readable from across the room:  DET 24  MIN 17  4TH 3:12"""
    f, fs = font(52), font(34)
    pre, my = g["state"] == "pre", mine(g)[0]
    parts = []
    for side, sc in (("away", "ascore"), ("home", "hscore")):
        if side == "home":
            parts.append(("gap", 26))
        if logos_ready(g):
            parts.append(("logo", g, side, 50))
        parts.append((team(g, side), GOLD if g[side] == my else WHITE, f))
        if not pre:
            other = g["hscore"] if side == "away" else g["ascore"]
            parts += [("gap", 12), (str(g[sc]), (255, 225, 60) if g[sc] > other else WHITE, f)]
    parts.append(("gap", 22))
    status = one_line_status(g, odds)[0]
    parts.append((status[0], RED if g["state"] == "in" else (170, 170, 170), fs))
    return line_piece(parts, pad=18)

def _lum(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]

def team_colors(g, side):
    """(fill, text) for a team's color pill; falls back to the league color."""
    c = g.get("acolor" if side == "away" else "hcolor") or DEMO_COLORS.get(g[side])
    alt = g.get("aalt" if side == "away" else "halt")
    if not c or _lum(c) < 28:                        # nearly black shows as nothing on LEDs: use the other color
        c = alt if alt and _lum(alt) >= 28 else c
    if not c or _lum(c) < 28:
        c = {l: col for l, _, col in LEAGUES}.get(g["league"], GRAY)
    return c, ((0, 0, 0) if _lum(c) > 150 else WHITE)

def game_team(g, odds):
    """Team colors: each team in a pill of its own color, score next to it, time on the right (two lines)."""
    f, fp, fs = font(LINE_SIZE), font(LINE_SIZE - 3), font(STATUS_SIZE)
    pre, my = g["state"] == "pre", mine(g)[0]
    show_ml = pre and "ml" in odds and g.get("mla") and g.get("mlh")
    names = [team(g, s) for s in ("away", "home")]
    pw = max(fp.getlength(n) for n in names) + 18
    rights = [(g["mla"] if show_ml else "") if pre else str(g["ascore"]), (g["mlh"] if show_ml else "") if pre else str(g["hscore"])]
    sw = max(f.getlength(r) for r in rights)
    status = game_status(g, odds)
    stw = max(fs.getlength(t) for t, _ in status)
    logo = logos_ready(g)
    x_pill = 8 + (34 if logo else 0)
    x_score_r = x_pill + pw + 12 + sw
    ball = g["state"] == "in" and g.get("poss")
    x_stat = x_score_r + (32 if ball else 18)
    img = Image.new("RGB", (int(x_stat + stw + 12), ROWS))
    d = ImageDraw.Draw(img)
    for i, (side, cy) in enumerate((("away", ROWS * 0.25), ("home", ROWS * 0.75))):
        fill, tc = team_colors(g, side)
        if logo:
            paste_logo(img, team_logo(g, side, 28), 6, cy, 28)
        d.rounded_rectangle([x_pill, cy - 13, x_pill + pw, cy + 12], radius=6, fill=fill,
                            outline=GOLD if g[side] == my else None, width=2)
        text_at(d, x_pill + (pw - fp.getlength(names[i])) / 2, cy, names[i], fp, tc)
        if rights[i]:
            other = g["hscore"] if side == "away" else g["ascore"]
            col = ODDS_COLOR if pre else WHITE if g["ascore" if side == "away" else "hscore"] >= other else (150, 150, 150)
            text_at(d, x_score_r - f.getlength(rights[i]), cy, rights[i], f, col)
        if g["state"] == "in" and g.get("poss") == side:
            draw_ball(d, x_score_r + 8, cy, 1.1)
    ys = [ROWS / 2] if len(status) == 1 else (ROWS * 0.25, ROWS * 0.75)
    for (txt, col), cy in zip(status, ys):
        text_at(d, x_stat, cy, txt, fs, col)
    return img

def game_stadium(g, odds):
    """Old stadium scoreboard: amber letters, each score in its own box, live clock in red."""
    f, fs = font(LINE_SIZE - 1), font(STATUS_SIZE - 2)
    pre = g["state"] == "pre"
    show_ml = pre and "ml" in odds and g.get("mla") and g.get("mlh")
    names = [team(g, s) for s in ("away", "home")]
    rights = [(g["mla"] if show_ml else "") if pre else str(g["ascore"]), (g["mlh"] if show_ml else "") if pre else str(g["hscore"])]
    nw = max(f.getlength(n) for n in names)
    bw = max([f.getlength(r) for r in rights] + [f.getlength("00")]) + 10
    status = [(t, RED if g["state"] == "in" and i == 0 else AMBER_DIM if g["state"] != "in" else AMBER) for i, (t, _) in enumerate(game_status(g, odds))]
    stw = max(fs.getlength(t) for t, _ in status)
    x_box = 10 + nw + 10
    x_stat = x_box + bw + 14
    img = Image.new("RGB", (int(x_stat + stw + 12), ROWS))
    d = ImageDraw.Draw(img)
    for i, cy in enumerate((ROWS * 0.25, ROWS * 0.75)):
        text_at(d, 10, cy, names[i], f, AMBER)
        if rights[i] or not pre:
            d.rectangle([x_box, cy - 13, x_box + bw, cy + 12], outline=AMBER_DIM, width=1)
            text_at(d, x_box + (bw - f.getlength(rights[i])) / 2, cy, rights[i], f, AMBER)
    ys = [ROWS / 2] if len(status) == 1 else (ROWS * 0.25, ROWS * 0.75)
    for (txt, col), cy in zip(status, ys):
        text_at(d, x_stat, cy, txt, fs, col)
    return img

def game_piece(g, odds=("ou", "ml")):
    """One game in the scroll, drawn in the look you picked."""
    return {"broadcast": game_broadcast, "big": game_big, "team": game_team, "stadium": game_stadium}.get(LOOK, game_block)(g, odds)

# colors for the made-up demo games (real games get them from ESPN)
DEMO_COLORS = {"MIN": (79, 38, 131), "DET": (0, 118, 182), "CHI": (11, 22, 42), "GB": (24, 48, 40), "KC": (227, 24, 55),
               "BUF": (0, 51, 141), "PHI": (0, 76, 84), "DAL": (0, 53, 148), "NYJ": (18, 87, 64), "MIA": (0, 142, 151),
               "BOS": (0, 122, 51), "MSU": (24, 69, 59), "IOWA": (255, 205, 0), "DUKE": (0, 48, 135)}

HALF_SIZE = 20          # text size on a half-height row (split screen)

def game_line(g, odds=("ou", "ml"), h=BOTTOM_H, size=HALF_SIZE, bar=True):
    """One game on a single line, for a half-height row: | MIN 17  DET 24  4th 3:12
    Before kickoff: | KC @ BUF  4:25 PM  KC +120 BUF -142  O/U 51.5"""
    f, fs = font(size), font(max(10, size - 4))
    pre, my = g["state"] == "pre", mine(g)[0]
    parts = []                                            # (text, color, font)
    def tcol(side, sc, other):
        if g[side] == my: return GOLD
        if pre or g[sc] >= other: return WHITE
        return (150, 150, 150)
    if pre:
        lg_ = (lambda side: [("@LOGO" + side, None, f)]) if logos_ready(g) else (lambda side: [])
        parts += lg_("away") + [(team(g, "away"), tcol("away", "ascore", 0), f), (" @ ", GRAY, f)] + lg_("home") + \
                 [(team(g, "home"), tcol("home", "hscore", 0), f),
                  ("  " + when(g), (170, 170, 170), fs)]
        if g.get("event"):
            parts.append(("  " + g["event"], GOLD, fs))
        line = odds_text(g, odds)
        if line:
            parts.append(("  " + line, ODDS_COLOR, fs))
    else:
        ball = lambda side: [("@BALL", None, f)] if g["state"] == "in" and g.get("poss") == side else []
        if logos_ready(g):
            ball = (lambda b: lambda side: b(side) + [("@LOGO" + side, None, f)])(ball)
        parts += ball("away") + [(f"{team(g, 'away')} {g['ascore']}", tcol("away", "ascore", g["hscore"]), f), ("  ", WHITE, f)] \
                 + ball("home") + [(f"{team(g, 'home')} {g['hscore']}", tcol("home", "hscore", g["ascore"]), f),
                                   ("  " + g["detail"], RED if g["state"] == "in" else (150, 150, 150), fs)]
        if downs(g):
            parts.append(("  " + downs(g), down_color(g), fs))
        if CHAN["on"] and g.get("tv") and g["state"] == "in":
            parts.append(("  " + g["tv"], (120, 170, 255), fs))
    bsize = size / 22
    LH = h - 6                                            # logo size on a half-height row
    plen = lambda t, pf: 11 * bsize + 5 if t == "@BALL" else LH + 4 if t.startswith("@LOGO") else pf.getlength(t)
    width = int((9 if bar else 3) + sum(plen(t, pf) for t, _, pf in parts) + 6)
    img = Image.new("RGB", (width, h))
    d = ImageDraw.Draw(img)
    lg = {l: c for l, _, c in LEAGUES}.get(g["league"], GRAY)
    if bar:                                               # league-color bar in front (the crawl; not the held top row)
        d.rectangle([0, 3, 2, h - 4], fill=lg)
    x = 9 if bar else 3
    for t, c, pf in parts:
        if t == "@BALL":
            x += draw_ball(d, x, h / 2, bsize) + 5
        elif t.startswith("@LOGO"):
            paste_logo(img, team_logo(g, t[5:], LH), x, h / 2, LH)
            x += LH + 4
        else:
            x += text_at(d, x, h / 2, t, pf, c)
    return img

def quiet_frame(msg):
    """A short centered note in dim white."""
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    f = font(20)
    w = d.textlength(msg, font=f)
    d.text(((W - w) / 2, (ROWS - 20) / 2 - 2), msg, font=f, fill=(150, 150, 150))
    return img


def pinned_frame(games, t, ctl, TOP_H=TOP_H, info=None):
    """Top row of the split screen: the held games, as many as fit side by side.
    More than fit: pages of them, turning every few seconds (the "Each item stays" time)."""
    img = Image.new("RGB", (W, TOP_H))
    if not games:
        return img
    odds = ctl.show_odds()
    gap = 28
    for size in (22, 20, 18, 16):                         # biggest text that fits them all at once, else pages at 20
        pics = [game_line(g, odds, TOP_H, size, bar=False) for g in games]
        if sum(p.width for p in pics) + gap * (len(pics) - 1) <= W:
            break
    else:
        pics = [game_line(g, odds, TOP_H, 20, bar=False) for g in games]
    # a short strip: a game wider than the whole screen shrinks to fit (never clipped), centered
    pics = [p if p.width <= W - 8 else p.resize((W - 8, max(1, round(p.height * (W - 8) / p.width))), Image.LANCZOS) for p in pics]
    pages, cur, w = [], [], 0
    for p in pics:
        if cur and w + gap + p.width > W:
            pages.append(cur); cur, w = [], 0
        w += (gap if cur else 0) + p.width
        cur.append(p)
    pages.append(cur)
    if info is not None:
        info["pages"] = len(pages)
    page = pages[int(t / max(2, ctl.hold)) % len(pages)]
    d = ImageDraw.Draw(img)
    if len(page) == 1 and ctl.play_on:                     # one game up top, live: the play that just happened beside it
        g = games[pics.index(page[0])] if page[0] in pics else None
        txt = last_play(g)
        room = W - page[0].width - 30
        if txt and room >= 160:
            p = page[0]
            img.paste(p.crop((0, 0, p.width, TOP_H)), (6, (TOP_H - p.height) // 2 if p.height < TOP_H else 0))
            x0 = 6 + p.width + 12
            d.line([(x0 - 7, 6), (x0 - 7, TOP_H - 7)], fill=(60, 60, 60))
            f, lines = wrap_fit(txt, room, TOP_H - 2, start=14, lo=9)
            lines = lines[:2]
            lh = f.size + 1
            y0 = (TOP_H - lh * len(lines)) / 2 + lh / 2
            for i, ln in enumerate(lines):
                d.text((x0, y0 + i * lh), ln, font=f, fill=(225, 225, 225), anchor="lm")
            return img
    total = sum(p.width for p in page) + gap * (len(page) - 1)
    x = max(0, (W - total) // 2)
    for i, p in enumerate(page):
        if i:
            d.line([(x - gap // 2, 6), (x - gap // 2, TOP_H - 7)], fill=(60, 60, 60))
        img.paste(p.crop((0, 0, min(p.width, W - x), TOP_H)), (x, (TOP_H - p.height) // 2 if p.height < TOP_H else 0))
        x += p.width + gap
    if len(pages) > 1:                                    # little dots: which page this is
        for i in range(len(pages)):
            d.rectangle([W - 6 - (len(pages) - i) * 5, TOP_H - 3, W - 4 - (len(pages) - i) * 5, TOP_H - 2],
                        fill=WHITE if pages[i] is page else (70, 70, 70))
    return img

def last_play(g):
    """'Gibbs 12 yd run to the DET 45' for a live game (cleaned up a little), or ''."""
    if not g or g.get("state") != "in":
        return ""
    t = " ".join(str(g.get("play_text") or "").split())
    t = re.sub(r"\s*\((?:shotgun|no huddle(?:, shotgun)?)\)\s*", " ", t, flags=re.I).strip()
    return t[:160]


def play_frame(g, odds):
    """Games only, right after a new play: the score on top, the play underneath."""
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    p = game_line(g, odds, TOP_H, 20, bar=False)
    if p.width > W - 8:
        p = p.resize((W - 8, max(1, round(p.height * (W - 8) / p.width))), Image.LANCZOS)
    img.paste(p, ((W - p.width) // 2, (TOP_H - p.height) // 2 if p.height < TOP_H else 0))
    d.line([(8, TOP_H), (W - 8, TOP_H)], fill=(50, 50, 50))
    f, lines = wrap_fit(last_play(g), W - 16, BOTTOM_H - 2, start=16, lo=9)
    draw_lines(d, lines[:2], f, WHITE, W // 2, TOP_H + 1 + BOTTOM_H / 2)
    return img


PLAY_SEEN = {}            # game id -> (play text, when it showed up)
PLAY_SECS = 8             # Games only: how long a new play stays up


def hdr_block(text, color, h=ROWS):
    """League / time-slot / ParlayLabs label: black words on a colored box."""
    if LOOK == "broadcast":                          # TV style: just the label in gold with a thin gold line under it
        f, txt = font(int(26 * h / ROWS) + 2), text.strip()
        tw = f.getlength(txt)
        img = Image.new("RGB", (int(tw + 36), h))
        d = ImageDraw.Draw(img)
        text_at(d, 18, h / 2 - 2, txt, f, BC_GOLD)
        d.rectangle([18, int(h / 2 + f.size * 0.45), int(18 + tw), int(h / 2 + f.size * 0.45) + 1], fill=BC_GOLD)
        return img
    if LOOK == "stadium":
        color = AMBER if color != RED else RED
    k = h / ROWS
    f, txt = font(int(HDR_SIZE * k) + (2 if h < ROWS else 0)), text.strip()
    tw, pad = f.getlength(txt), int(11 * k)
    img = Image.new("RGB", (int(tw + 4 * pad), h))
    d = ImageDraw.Draw(img)
    m = int(12 * k)
    d.rounded_rectangle([pad, m, pad + tw + 2 * pad, h - m - 1], radius=max(3, int(6 * k)), fill=color)
    text_at(d, 2 * pad, h / 2, txt, f, (0, 0, 0))
    return img

def sub_block(text, color, h=ROWS):
    """Small label stacked on two lines ("TOP" / "PARLAYS") so it takes little room (one line on a half-height row)."""
    if h < ROWS:
        f = font(15)
        img = Image.new("RGB", (int(f.getlength(text.strip()) + 14), h))
        text_at(ImageDraw.Draw(img), 4, h / 2, text.strip(), f, color)
        return img
    f, words = font(SUB_SIZE), text.split()
    if len(words) > 1:
        best = min(range(1, len(words)), key=lambda i: max(f.getlength(" ".join(words[:i])), f.getlength(" ".join(words[i:]))))
        lines = [" ".join(words[:best]), " ".join(words[best:])]
    else:
        lines = words or [""]
    w = max(f.getlength(x) for x in lines)
    img = Image.new("RGB", (int(w + 18), ROWS))
    d = ImageDraw.Draw(img)
    ys = [ROWS / 2] if len(lines) == 1 else (ROWS * 0.3, ROWS * 0.7)
    for ln, cy in zip(lines, ys):
        text_at(d, 4, cy, ln, f, color)
    return img

def seg_kind(sg):
    return sg[2] if len(sg) > 2 else None

def seg_width(sg):
    k = seg_kind(sg)
    if k == "game":
        return game_piece(sg[3], sg[4]).width
    if k == "hdr":
        return hdr_block(sg[0], sg[1]).width
    if k == "sub":
        return sub_block(sg[0], sg[1]).width
    if k == "wx":
        return wx_piece(sg[3]).width
    return int(font(FONT_SIZE).getlength(sg[0]))

def text_strip(segs, stamp=True, hide_msg=False, h=ROWS):
    """Draws segments onto one long 64-tall image; we scroll a window across it.
    A segment is (text, color), or tagged: (text, color, "hdr"/"sub"/"msg") or ("", None, "game", game, odds).
    Games are two-line blocks; headers are colored boxes; everything else is one big line.
    Where your message sits is kept in img.info["spans"] so effects can find it while it scrolls by."""
    if stamp:
        segs = [("  " + tfmt(datetime.now(), "%-I:%M") + "  ", (0, 180, 255))] + (segs or [("No games right now", GRAY)])
    F = font(FONT_SIZE) if h == ROWS else font(HALF_SIZE)
    pieces = []
    for sg in segs:
        k = seg_kind(sg)
        if k == "game":
            pieces.append((sg, game_piece(sg[3], sg[4]) if h == ROWS else game_line(sg[3], sg[4], h)))
        elif k == "hdr":
            pieces.append((sg, hdr_block(sg[0], sg[1], h)))
        elif k == "sub":
            pieces.append((sg, sub_block(sg[0], look_color(sg[1]), h)))
        elif k == "wx":
            pieces.append((sg, wx_piece(sg[3], h)))
        else:
            pieces.append((sg, None))
    width = sum(p.width if p is not None else int(F.getlength(sg[0])) for sg, p in pieces) + 4
    img = Image.new("RGB", (max(width, 1), h))
    d = ImageDraw.Draw(img)
    x, spans = 0, []
    for sg, pic in pieces:
        if pic is not None:
            img.paste(pic, (x, 0))
            x += pic.width
            continue
        text, color = sg[0], look_color(sg[1], sg == DOT)
        is_msg = seg_kind(sg) == "msg"
        w = int(F.getlength(text))
        if is_msg:
            spans.append((x, x + w))
        if not (is_msg and hide_msg):
            if color == "rainbow":
                l, t, r, b = F.getbbox("0A")
                draw_fx_text(d, (x, h / 2 - (b - t) / 2 - t), text, F, None, "rainbow", 0, still_rainbow=True)
            else:
                text_at(d, x, h / 2, text, F, color)
        x += w
    img.info["spans"] = spans
    return img

def split_two(words, measure):
    """Best place to break a list of words into two lines (the longer line as short as possible)."""
    if len(words) < 2:
        return None
    return min(range(1, len(words)), key=lambda i: max(measure(words[:i]), measure(words[i:])))

def message_layout(txt):
    """How your message fits: (font, [lines]) when it sits still, or None when it has to scroll.
    Short messages get one big line; longer ones wrap onto two lines before falling back to scrolling."""
    f = fit_font(txt, start=26 * K)
    if f.size >= 15 * K:
        return f, [txt]
    words = txt.split()
    i = split_two(words, lambda ws: font(28).getlength(" ".join(ws)))
    if i:
        lines = [" ".join(words[:i]), " ".join(words[i:])]
        for size in range(14 * K, 9 * K - 1, -1):
            if all(font(size).getlength(ln) <= W - 8 for ln in lines):
                return font(size), lines
    return None

def message_frame(ctl, t, x, background=None):
    """Your message in its style, on black or over a picture. Returns (frame, scrolling?, width)."""
    txt, col, fx = (ctl.message or " ").strip() or " ", hex_rgb(ctl.color), ctl.effect
    img = background.copy() if background is not None else Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    lay = None if fx == "scroll" else message_layout(txt)
    scrolling = lay is None
    f, lines = (font(FONT_SIZE), [txt]) if scrolling else lay
    if fx == "fireworks":
        fireworks(d, t)
    outline = 2 * K if background is not None else 0
    ys = [ROWS / 2] if len(lines) == 1 else (ROWS * 0.27, ROWS * 0.73)
    l, top, r, b = f.getbbox("0A")
    w = 0
    for ln, cy in zip(lines, ys):
        lw = f.getlength(ln)
        px = x if scrolling else (W - lw) / 2
        w = max(w, draw_fx_text(d, (px, cy - (b - top) / 2 - top), ln, f, col, fx, t, outline_px=outline))
    return img, scrolling, w

# ---- one-at-a-time cards (Fade / Flash / Slide up) --------------------------------
def make_cards(segs):
    """Splits the scroll into cards: a small label on top (league, time slot, ParlayLabs part)
    and one game, parlay, prop or message underneath."""
    cards, label, sub, cur, icon = [], None, None, [], None
    def flush():
        nonlocal cur, icon
        body = [sg for sg in cur if sg[0].strip()]
        if body:
            lab = label if not sub else (f"{label[0]} · {sub[0]}" if label else sub[0], sub[1])
            card = {"label": lab, "segs": body, "msg": False}
            if icon is not None:                         # weather icon: drawn at the left of the card
                card["icon"] = icon
            cards.append(card)
        cur, icon = [], None
    cards.append({"label": None, "segs": [(tfmt(datetime.now(), "%-I:%M"), (0, 180, 255))], "msg": False})
    for sg in segs:
        tag = sg[2] if len(sg) > 2 else None
        if tag == "hdr":
            flush(); label, sub = (sg[0].strip(), sg[1]), None
        elif tag == "sub":
            flush(); sub = (sg[0].strip(), sg[1])
        elif tag == "msg":
            flush(); cards.append({"label": None, "segs": [(sg[0].strip(), sg[1])], "msg": True})
        elif tag == "wx":
            icon = sg[3]
        elif sg == DOT or sg[0].strip() == "•":
            flush()
        else:
            cur.append(sg)
    flush()
    return cards

LABEL_FONT = 8 * K
LABEL_H    = LABEL_FONT + 2
ICON_W     = 54                                      # room for a weather icon at the left of a card

def card_tokens(card):
    """The card's words with their colors, so long cards can wrap onto two lines."""
    import re
    toks = [(w, col) for txt, col, *_ in card["segs"] for w in re.findall(r"\S+\s*|\s+", txt)]
    while toks and not toks[0][0].strip():
        toks.pop(0)
    if toks:
        toks[0] = (toks[0][0].lstrip(), toks[0][1])
        toks[-1] = (toks[-1][0].rstrip(), toks[-1][1])
    return toks

def _line_w(toks, f):
    return sum(f.getlength(w) for w, _ in toks)

def card_layout(card):
    """(font size, lines) for a card that fits on screen (one big line, or two lines), or (None, [all]) to crawl."""
    toks = card_tokens(card)
    avail = W - 6 - (ICON_W if card.get("icon") is not None else 0)
    h = ROWS - (LABEL_H if card["label"] else 0)
    for size in range((24 if card["label"] is None else 19) * K, 11 * K - 1, -1):
        if _line_w(toks, font(size)) <= avail:
            return size, [toks]
    if sum(1 for w, _ in toks if w.strip()) > 1:
        # prefer breaking between parlay legs ("·") or where the color changes, then anywhere
        nice = [i for i in range(1, len(toks)) if toks[i - 1][0].rstrip().endswith(("·", ":")) or toks[i - 1][1] != toks[i][1]]
        for cuts in (nice, range(1, len(toks))):
            if not cuts:
                continue
            cut = min(cuts, key=lambda i: max(_line_w(toks[:i], font(20)), _line_w(toks[i:], font(20))))
            lines = [toks[:cut], toks[cut:]]
            lines[0][-1:] = [(lines[0][-1][0].rstrip().rstrip("·").rstrip(), lines[0][-1][1])]
            lines[1][:1] = [(lines[1][0][0].lstrip(), lines[1][0][1])]
            for size in range(h // 2 - 2, 15, -1):
                if all(_line_w(ln, font(size)) <= avail for ln in lines):
                    return size, lines
    return None, [toks]

def card_size(card):
    """Font size that fits (one or two lines), or None if it has to crawl across."""
    return card_layout(card)[0]

def card_length(card, ctl):
    if card.get("game"):
        return ctl.hold
    size, lines = card_layout(card)
    if size:
        return ctl.hold
    return max(ctl.hold, (W + _line_w(lines[0], font(FONT_SIZE))) / ctl.speed)

def card_frame(card, t, ctl):
    """Draws one card, t seconds after it came up."""
    if card.get("game"):
        return game_frame(card["game"], 0, ctl.show_odds())
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    size, lines = card_layout(card)
    f = font(size) if size else font(FONT_SIZE)
    if card["label"]:
        lt, lc = card["label"]
        d.text((3 * K, 0), lt.upper(), font=font(LABEL_FONT), fill=lc)
        top = LABEL_H
    else:
        top = 0
    h = ROWS - top
    x0 = 0
    if card.get("icon") is not None:
        sz = h - 4
        ic = wx_icon(wx_kind(card["icon"]), sz)
        img.paste(ic, (8, top + (h - sz) // 2), ic)
        x0 = ICON_W
    fx = ctl.effect if card["msg"] else "steady"
    if fx == "fireworks":
        fireworks(d, t)
    ys = [top + h / 2] if len(lines) == 1 else (top + h * 0.27, top + h * 0.73)
    l, tt, r, b = f.getbbox("0A")
    for toks, cy in zip(lines, ys):
        x = x0 + (W - x0 - _line_w(toks, f)) / 2 if size else W - t * ctl.speed
        y = cy - (b - tt) / 2 - tt
        for tx, col in toks:
            if col == "rainbow":
                draw_fx_text(d, (x, y), tx, f, None, "rainbow", t)
            else:
                draw_fx_text(d, (x, y), tx, f, col, fx, t)
            x += f.getlength(tx)
    return img

def bottom_item(kind, data, t, length, ctl, h=BOTTOM_H):
    """A pop-up item (weather, stocks, trivia, standings...) as one line for the bottom row, so the game held on
    top is never covered. Returns (image, seconds into this part, length of this part) for bottom_motion()."""
    def hdr(text, color=(0, 180, 255)):
        return (f"  {text}  ", color, "hdr")
    def clock(at):
        dd, rem = divmod(max(0, int(at - time.time())), 86400)
        hh, rem = divmod(rem, 3600)
        mm, ss = divmod(rem, 60)
        return f"{dd}d {hh}h {mm:02d}m" if dd else f"{hh}:{mm:02d}:{ss:02d}"
    segs = []
    if kind == "stock":
        label, color, quotes = data
        segs = [hdr(label.strip(), color)]
        for q in quotes:
            pct = round(q["pct"], 2)
            col = GREEN if pct > 0 else RED if pct < 0 else GRAY
            segs += [(f"{q['name']} ", WHITE), (f"{fmt_price(q['price'])} ", LIGHT),
                     (f"{'+' if pct >= 0 else '-'}{abs(pct):.2f}%    ", col)]
    elif kind == "wx":
        wx, part, start = data
        segs = [hdr("WEATHER", WX_COLOR), (f"{place_label(wx['place'])}  ", WHITE)]
        if part == "now":
            desc, dc = wx_text(wx["code"])
            segs += [("", None, "wx", wx["code"]), (f"{wx['temp']}°  ", temp_color(wx["temp"])), (f"{desc}   ", dc),
                     (f"H {wx['hi']}° L {wx['lo']}°", LIGHT)]
        else:
            for dy in wx["days"][start:min(ctl.wx_days, start + wx_days_per_screen())]:
                segs += [(f"  {dy['name']} ", (0, 180, 255)), ("", None, "wx", dy["code"]), (f"{dy['hi']}°/{dy['lo']}°  ", WHITE)]
    elif kind == "extra":
        sub, x = data
        if sub == "trivia":
            ask = ctl.trivia_secs
            if t < ask:
                cat = x.get("cat", "")
                segs = [hdr(f"{'HALFTIME ' if cat.startswith('HALFTIME') else ''}TRIVIA  {int(math.ceil(ask - t))}", TRIVIA_COLOR),
                        (x["q"], WHITE)]
                length = ask
            else:
                segs = [hdr("ANSWER", TRIVIA_ANS), (x["a"], TRIVIA_ANS)]
                t, length = t - ask, length - ask
        elif sub == "standings":
            first = x[2] if len(x) > 2 else 0
            segs = [hdr(x[0].upper())]
            for i, r in enumerate(x[1]):
                segs.append((f"{first + i + 1}. {r['abbr']} {r['rec']}    ", GOLD if r["mine"] else WHITE))
        elif sub == "lastnight":
            segs = [hdr(x[0])]
            for g in x[1]:
                segs.append((f"{g['away']} {g['ascore']}  {g['home']} {g['hscore']}      ", WHITE))
        elif sub == "countdown":
            abbr, info = mine(x)
            opp = x["home"] if x["away"] == abbr else x["away"]
            segs = [hdr("NEXT", GOLD), (f"{info[0] if info else x['home']} {'@' if x['away'] == abbr else 'vs'} {opp}  "
                                        f"in {clock(x.get('start') or time.time())}", WHITE)]
        elif sub == "leaders":
            segs = [hdr(f"{x['away']} {x['ascore']}  {x['home']} {x['hscore']}")]
            for cat, who, val in x.get("leaders") or []:
                segs += [(f"{cat} ", (0, 200, 200)), (f"{who} ", WHITE), (f"{val}      ", LIGHT)]
        elif sub == "keg":
            segs = [hdr("KEG", GOLD), (f"{x['beer'].upper()}  {x['pct']}% left, about {x['beers']} beers", WHITE)]
        elif sub == "cd":
            segs = [(f"{x['name'].upper()}  ", hex_rgb(x.get("color") or "#ffbe00")), (f"in {clock(x['at'])}", WHITE)]
        elif sub == "pickem":
            segs = [hdr("PICK'EM", GOLD)]
            for i, r in enumerate(x[:4]):
                segs.append((f"{i + 1}. {r['name']} {r['points']}    ", GOLD if i == 0 else WHITE))
    elif kind == "msg":
        segs = [(f"{data}", hex_rgb(ctl.color))]
    else:                                                # ParlayLabs card
        if data.get("label"):
            segs = [hdr(data["label"][0].upper(), data["label"][1])]
        segs += data["segs"]
    img = text_strip(segs, stamp=False, h=h)
    if img.width > W:                                    # too long for the row: hold, slide along it, hold
        k = max(0.0, min(1.0, (t - 1.5) / max(0.1, length - 3.0)))
        left = int(k * (img.width - W))
        img = img.crop((left, 0, left + W, h))
    return img, t, length

def segs_after_cards(feed):
    """Is there anything besides games for the bottom row to crawl (ParlayLabs, stocks, weather, messages)?"""
    return feed.bottom is not None and getattr(feed, "bottom_extra", False)

def pair_cards(games, odds):
    """Bottom-row cards for the split screen: two games side by side when they fit (each centered in its half,
    a thin divider between), smaller text if that's what it takes; a lone wide game gets the row to itself."""
    cards, i, gap = [], 0, 24
    while i < len(games):
        a = games[i]
        if i + 1 < len(games):
            b = games[i + 1]
            for size in (HALF_SIZE, HALF_SIZE - 2, HALF_SIZE - 4):
                pa, pb = game_line(a, odds, BOTTOM_H, size), game_line(b, odds, BOTTOM_H, size)
                if pa.width + pb.width + gap <= W:
                    break
            else:
                pa = pb = None
            if pa is not None:
                out = Image.new("RGB", (W, BOTTOM_H))
                half = W // 2
                if pa.width <= half - gap // 2 and pb.width <= half - gap // 2:     # each centered in its half
                    xa, xb = (half - pa.width) // 2, half + (half - pb.width) // 2
                else:                                                         # one runs long: side by side, centered
                    xa = (W - pa.width - pb.width - gap) // 2
                    xb = xa + pa.width + gap
                out.paste(pa, (xa, 0)); out.paste(pb, (xb, 0))
                dx = (xa + pa.width + xb) // 2
                ImageDraw.Draw(out).line([(dx, 6), (dx, BOTTOM_H - 7)], fill=(70, 70, 70))
                cards.append(out); i += 2
                continue
        for size in (HALF_SIZE, HALF_SIZE - 2, HALF_SIZE - 4):          # alone: never wider than the screen
            pa = game_line(a, odds, BOTTOM_H, size)
            if pa.width <= W:
                break
        cards.append(pa); i += 1
    return cards


def bottom_motion(card, t, length, motion, BOTTOM_H=BOTTOM_H):
    """One bottom-row game, centered, coming in and going out with the sports style (within the bottom row)."""
    out = Image.new("RGB", (W, BOTTOM_H))
    x0 = max(0, (W - card.width) // 2)
    tr, dy, dx = 0.3, 0, 0
    if motion == "slide":
        dy = int(BOTTOM_H * (1 - t / tr)) if t < tr else -int(BOTTOM_H * (t - (length - tr)) / tr) if t > length - tr else 0
    elif motion == "push":
        dx = int(W * (1 - t / 0.4)) if t < 0.4 else -int(W * (t - (length - 0.4)) / 0.4) if t > length - 0.4 else 0
    out.paste(card, (x0 + dx, dy))
    if motion == "fade":
        k = max(0.0, min(1.0, t / tr, (length - t) / tr))
        if k < 1:
            out = ImageEnhance.Brightness(out).enhance(k)
    elif motion == "flash" and t < 0.45 and int(t / 0.075) % 2:
        out = Image.new("RGB", (W, BOTTOM_H))
    return out

def with_motion(img, t, length, motion):
    """Fade / Flash / Slide-up / Slide-left in and out around a card or game."""
    tr = 0.3
    if motion == "push":                                 # comes in from the right, leaves to the left
        tr = 0.4
        if t < tr:
            dx = int(W * (1 - t / tr))
        elif t > length - tr:
            dx = -int(W * (t - (length - tr)) / tr)
        else:
            return img
        out = Image.new("RGB", (W, ROWS)); out.paste(img, (dx, 0))
        return out
    if motion == "fade":
        k = max(0.0, min(1.0, t / tr, (length - t) / tr))
        return ImageEnhance.Brightness(img).enhance(k) if k < 1 else img
    if motion == "flash":
        if t < 0.45 and int(t / 0.075) % 2:              # blinks in 3 times
            return Image.new("RGB", (W, ROWS))
        return img
    if motion == "slide":
        if t < tr:
            dy = int(ROWS * (1 - t / tr))
        elif t > length - tr:
            dy = -int(ROWS * (t - (length - tr)) / tr)
        else:
            return img
        out = Image.new("RGB", (W, ROWS)); out.paste(img, (0, dy))
        return out
    return img

# ------------------------------------------------------------------ feed
class Feed:
    """Pulls data in a background thread so the display never stutters."""
    def __init__(self, ctl, demo=False):
        self._extra_last = {}                            # when each extra (trivia, standings…) last showed
        self.ctl, self.demo, self.pl, self.games = ctl, demo, [], []
        self.last_ok, self.fails, self.last_error = time.time(), 0, ""
        self.last_state, self.ended = {}, {}       # to know when a game just finished
        self.force = False                         # set by the refresh button
        self.next_games = {}                       # my teams' next games when they're not on today's board
        self.strip = text_strip([("Loading…", GRAY)])
        self.strip_off = self.strip_mask = None
        self.pinned, self.bottom, self.bottom_off = [], None, None   # split screen
        self.sports_cards, self.pl_cards, self.warn = [], [], []
        self.stocks, self.movers, self.penny = None, None, None      # latest quotes / today's top movers (see extras_loop)
        self.wxs, self.wx_statuses = {}, {}        # latest weather per town
        self.stock_bad, self.wx_status, self.wx_loc = [], "", {}
        self.screens_alone = False                 # nothing else is on, so weather/stock screens just stay up
        self._strip_sig = None                     # what the strip was last drawn from (redrawn only when it changes)
        self.extra_kick = False
        self.notices = []                          # takeovers waiting to play (severe weather, big stock moves)
        self.wxa, self.wxa_at, self.wxa_seen, self.wxa_status = [], 0, {}, ""
        self.wxa_test = None                       # (alert, until) while the phone's test button is showing a pretend alert
        self.stock_fired = set()                   # (symbol, up?, day) already flashed
        self.watcher = AlertWatcher()
        self.standings, self.last_night, self.trivia, self.lines = [], [], load_trivia(), {}   # Extras
        threading.Thread(target=self.loop, daemon=True).start()
        threading.Thread(target=self.extras_loop, daemon=True).start()   # own thread: a slow quote never stalls the scores
        if not self.demo:
            threading.Thread(target=self.web_trivia_loop, daemon=True).start()

    def loop(self):
        """Hot leagues (my team or the pinned game live) every FAST_SEC, everything else every ctl.refresh."""
        by_league, last, last_pl, last_next = {}, {}, 0, 0
        while True:
            now = time.time()
            if self.force:                               # refresh button: skip the waits this time
                self.force, last, last_pl, last_next = False, {}, 0, 0
                self.extra_kick = True
            if self.demo:
                self.games, self.pl = DEMO_GAMES, demo_parlaylabs()
            else:
                hot = self.hot_leagues()
                for label, path, _ in LEAGUES:
                    wait = min(FAST_SEC, self.ctl.refresh) if label in hot else self.ctl.refresh
                    if now - last.get(label, 0) >= wait:
                        try:
                            by_league[label] = fetch_league(label, path)
                            self.last_ok, self.fails = time.time(), 0
                        except Exception as e:
                            self.fails += 1
                            self.last_error = str(e)
                        last[label] = now
                self.games = [g for l, _, _ in LEAGUES for g in by_league.get(l, [])]
                self.watcher.check(self.games, self.ctl, {g["id"] for g in self.pinned_games()})
                self.check_lines()
                self.note_finishes()
                if now - last_pl > PL_REFRESH:    # ParlayLabs files are big (~8 MB) and change slowly
                    self.pl, last_pl = parlaylabs() or self.pl, now
                if now - last_next > NEXT_REFRESH:
                    self.update_next_games(); last_next = now
            self.build_strip()
            time.sleep(1)

    def web_trivia_loop(self):
        """Every 6 hours, pull more sports questions from free trivia sites so the crawl's trivia keeps fresh."""
        time.sleep(90)
        while True:
            try:
                if fetch_web_trivia():
                    self.trivia = load_trivia()
            except Exception as e:
                print("web trivia", e)
            time.sleep(6 * 3600)

    def extras_loop(self):
        """Stocks and weather, in their own thread. Only fetches what's switched on, and again when you change
        the symbols or the town."""
        last_s = last_w = last_a = last_m = last_p = 0
        key_s = key_w = key_a = None
        while True:
            ctl, now = self.ctl, time.time()
            if self.extra_kick:
                self.extra_kick, last_s, last_w, last_a, last_m, last_p = False, 0, 0, 0, 0, 0
            ks, kw = (ctl.stocks_on, tuple(wanted_symbols(ctl)), "movers" in ctl.stock_sets, "penny" in ctl.stock_sets), (ctl.wx_on, tuple(ctl.wx_places))
            if ks != key_s:
                key_s, last_s, last_m, last_p = ks, 0, 0, 0
            if kw != key_w:
                key_w, last_w = kw, 0
            ka = (ctl.wx_alerts, ctl.wx_place, ctl.wx_alert_level)
            if ka != key_a:
                key_a, last_a = ka, 0
            if self.demo:
                self.stocks, self.movers, self.penny = demo_stocks(ctl), demo_movers(), demo_penny()
                self.wxs = {pl_: demo_weather(pl_) for pl_ in ctl.wx_places}
                self.wx_statuses = {pl_: "sample weather" for pl_ in ctl.wx_places}
            else:
                if ctl.stocks_on and wanted_symbols(ctl) and now - last_s >= (STOCK_OPEN_SEC if market_open() or "crypto" in ctl.stock_sets else STOCK_CLOSED_SEC):
                    self.update_stocks(); last_s = time.time()
                if ctl.stocks_on and "movers" in ctl.stock_sets and now - last_m >= (STOCK_MOVER_SEC if market_open() else STOCK_MOVER_CLOSED_SEC):
                    self.update_movers(); last_m = time.time()
                if ctl.stocks_on and "penny" in ctl.stock_sets and now - last_p >= (STOCK_MOVER_SEC if market_open() else STOCK_MOVER_CLOSED_SEC):
                    self.update_penny(); last_p = time.time()
                if ctl.wx_on and now - last_w >= WX_REFRESH:
                    self.update_weather(); last_w = time.time()
                if ctl.sports_on and now - getattr(self, "_st_at", 0) >= STANDINGS_SEC:      # (also for quiet nights)
                    self._st_at = time.time(); self.update_standings()
                if ctl.sports_on and now - getattr(self, "_ln_at", 0) >= LASTNIGHT_SEC:
                    self._ln_at = time.time(); self.last_night = fetch_last_night()
                    self.my_week = fetch_my_week()
                    self.fb_week = fetch_football_week()
                if ctl.wx_alerts and now - last_a >= WXA_REFRESH:
                    self.update_wx_alerts(); last_a = time.time()
            time.sleep(1)

    def update_stocks(self):
        old = {q["sym"]: q for q in (self.stocks or {}).get("quotes", [])}
        syms = wanted_symbols(self.ctl)
        quotes, self.stock_bad = fetch_stocks(syms, old=old)
        if quotes:                                   # "at" only moves when something fresh came in (old quotes go stale)
            fresh = len(self.stock_bad) < len(syms)
            self.stocks = {"quotes": quotes, "open": market_open(),
                           "at": time.time() if fresh else (self.stocks or {}).get("at", time.time())}
            self.check_movers(quotes)

    def update_movers(self):
        """Today's biggest movers among the big names (plus your own stocks): quotes every few minutes."""
        syms = list(dict.fromkeys(MOVER_UNIVERSE + [x for x in self.ctl.stocks if not x.startswith("^")]))
        quotes, _ = fetch_stocks(syms)
        if quotes:
            self.movers = {"quotes": quotes, "at": time.time()}

    def update_penny(self):
        """Quotes for the penny-stock list, plus any of your own stocks: the under-$5 ones are picked when it's drawn."""
        syms = list(dict.fromkeys(PENNY_UNIVERSE + [x for x in self.ctl.stocks if not x.startswith("^")]))
        quotes, _ = fetch_stocks(syms)
        if quotes:
            self.penny = {"quotes": quotes, "at": time.time()}

    def check_movers(self, quotes):
        """Flash once per symbol, per direction, per day when it's moved the chosen % while the market is open."""
        ctl = self.ctl
        if not ctl.stock_alerts or not market_open():
            return
        day = datetime.now().strftime("%Y-%m-%d")
        for q in quotes:
            if q["sym"] in self.stock_bad or q["sym"].endswith("-USD") or abs(q["pct"]) < ctl.stock_alert_pct:
                continue
            key = (q["sym"], q["pct"] > 0, day)
            if key not in self.stock_fired:
                self.stock_fired.add(key)
                self.notices.append(stock_notice(q))

    def locate_cached(self, place):
        loc = self.wx_loc.get(place)
        if not loc:
            try:
                loc = locate(place)
            except Exception:                          # lookup failed: fine for the default town, an error for any other
                if place != WX_DEFAULT_PLACE:
                    raise
                loc = {"lat": WX_FALLBACK[0], "lon": WX_FALLBACK[1], "title": place}
            self.wx_loc[place] = loc
        return loc

    def update_wx_alerts(self):
        """National Weather Service warnings for the town: a takeover when a new one appears (tornado, severe
        thunderstorm and flash flood warnings flash again every 15 min while they last)."""
        ctl, now = self.ctl, time.time()
        try:
            alerts = fetch_wx_alerts(self.locate_cached(ctl.wx_place), ctl.wx_alert_level)
        except Exception as e:
            self.wxa_status = f"error: {e}"
            return
        self.wxa, self.wxa_at, self.wxa_status = alerts, now, "ok"
        for a in alerts:
            last = self.wxa_seen.get(a["id"])
            if last is None or (a["event"] in WXA_REFLASH and now - last >= WXA_REFLASH_SEC):
                self.wxa_seen[a["id"]] = now
                self.notices.append(wx_notice(a))
        live = {a["id"] for a in alerts}
        for k in [k for k in self.wxa_seen if k not in live]:
            del self.wxa_seen[k]                        # it ended: a new one with the same name flashes again

    def alerts_now(self):
        """Warnings to show in the scroll: the real ones (if the last check is recent), or the phone's test one."""
        out = list(self.wxa) if time.time() - self.wxa_at < 1800 else []
        if self.wxa_test and time.time() < self.wxa_test[1]:
            out.insert(0, self.wxa_test[0])
        return out

    def next_notice(self):
        return self.notices.pop(0) if self.notices else None

    def update_weather(self):
        places = list(self.ctl.wx_places)
        data, statuses = {}, {}
        for place in places:
            try:
                loc = self.locate_cached(place)
                data[place] = dict(fetch_weather(loc), place=place, at=time.time())
                statuses[place] = loc["title"]
            except Exception as e:
                statuses[place] = f"error: {e}"
                if place in self.wxs:
                    data[place] = self.wxs[place]           # keep the last good one (it's hidden after 3 hours)
        self.wxs, self.wx_statuses = data, statuses
        self.wx_status = statuses.get(places[0], "")

    def wxs_fresh(self):
        """Weather per town in the phone's order, leaving out any that is 3+ hours old."""
        now = time.time()
        return {p: self.wxs[p] for p in self.ctl.wx_places if p in self.wxs and (self.demo or now - self.wxs[p]["at"] <= 3 * 3600)}

    def screen_list(self, kind=None):
        """Held items, one at a time: ("sports"|"pl", card), ("stock", (label, color, quotes)), ("wx", (weather, "now"|"forecast", start)).
        Only for the sections whose style isn't Scroll."""
        ctl, out = self.ctl, []
        if kind in (None, "sports") and ctl.sports_on and ctl.style("sports") != "scroll" and not self.pinned:
            out += [("sports", c) for c in self.sports_cards]
        if kind in (None, "pl") and ctl.style("pl") != "scroll":
            out += [("pl", c) for c in self.pl_cards]
        if kind in (None, "stock") and ctl.stocks_on and ctl.style("stock") != "scroll":
            for label, color, quotes in stock_groups(self, ctl):
                n = stock_per_screen()
                for i in range(0, len(quotes), n):
                    out.append(("stock", (label, color, quotes[i:i + n])))
        if kind in (None, "wx") and ctl.wx_on and ctl.style("wx") != "scroll":
            for wx in self.wxs_fresh().values():
                if "now" in ctl.wx_parts:
                    out.append(("wx", (wx, "now", 0)))
                if "forecast" in ctl.wx_parts:
                    per = wx_days_per_screen()
                    for i in range(0, min(ctl.wx_days, len(wx["days"])), per):      # a short strip shows the days in pages
                        out.append(("wx", (wx, "forecast", i)))
        if kind in (None, "extra") and (ctl.extra_on or self.quiet()):
            items = self.extra_items()
            if ctl.extra_times and not self.halftime():         # each extra on its own clock: only the ones due now
                now, last = time.time(), self._extra_last
                def due(k):
                    m = ctl.extra_times.get(k, ctl.extra_every)
                    return m < 0 or now - last.get(k, 0) >= m * 60
                items = [x for x in items if due(x[0])]
            out += [("extra", x) for x in items]
        if kind is None and ctl.chill:                  # Chill: three games, then something else, and around again
            games = [x for x in out if x[0] == "sports"]
            rest = [x for x in out if x[0] != "sports"]
            out = []
            while games or rest:
                out += games[:3] + rest[:1]
                games, rest = games[3:], rest[1:]
        return out

    def row_items(self, src, skip=()):
        """What a row cycles through, one at a time: [(kind, data)]. src: weather / stocks / standings / parlay / mix."""
        ctl, out = self.ctl, []
        src = "mix" if src == "crawl" else src
        mix = src == "mix"                               # Everything: follows the switches on the Ticker tab
        if mix and not ctl.sports_on:
            pass
        elif src in ("mix",):
            rest = self.held_games("bot", skip)
            if rest:
                out.append(("games", rest))
        if src == "weather" or (mix and ctl.wx_on):
            for wx in self.wxs_fresh().values():
                for part in (["now"] if "now" in ctl.wx_parts or not ctl.wx_parts else []) + (["forecast"] if "forecast" in ctl.wx_parts else []):
                    if part == "now":
                        out.append(("wx", (wx, "now", 0)))
                    else:
                        per = wx_days_per_screen()
                        for i in range(0, min(ctl.wx_days, len(wx["days"])), per):
                            out.append(("wx", (wx, "forecast", i)))
        if src == "stocks" or (mix and ctl.stocks_on):
            saved = ctl.stocks_on
            ctl.stocks_on = True
            try:
                for label, color, quotes in stock_groups(self, ctl):
                    n = stock_per_screen()
                    for i in range(0, len(quotes), n):
                        out.append(("stock", (label, color, quotes[i:i + n])))
            finally:
                ctl.stocks_on = saved
        if src == "standings" or (mix and ctl.extra_on):
            out += [("extra", x) for x in self.extra_items() if x[0] in ("standings", "lastnight", "myweek", "fbweek", "countdown", "leaders", "cd", "pickem")]
        if mix and ctl.extra_on:
            out += [("extra", x) for x in self.extra_items() if x[0] == "trivia"][:1]
        if not PL_HIDDEN and (src == "parlay" or (mix and ctl.pl_on)):
            out += [("pl", c) for c in self.pl_cards]
        if src == "mix" and ctl.msg_in_scroll and ctl.message.strip():
            out.append(("msg", ctl.message.strip()))
        return out

    def quiet(self):
        """Sports are on but nothing is live or starting today: time for last night's scores and the standings."""
        if not self.ctl.sports_on:
            return False
        today = datetime.now().strftime("%Y%m%d")
        return not any(g["state"] == "in" or (g["state"] == "pre" and g.get("start") and
                       datetime.fromtimestamp(g["start"]).strftime("%Y%m%d") == today)
                       for g in visible_games(self.games, self.ctl.leagues, "week"))

    def extra_items(self):
        """Extras for one round: a trivia question, last night's finals, standings, countdowns, stat leaders."""
        ctl, out = self.ctl, []
        want = lambda g: not ctl.leagues or g["league"] in ctl.leagues or mine(g)[0]
        if "countdown" in ctl.extras:
            soon = [g for g in self.my_games() if g["state"] == "pre" and g.get("start") and 0 < g["start"] - time.time() < 7 * 86400]
            out += [("countdown", g) for g in sorted(soon, key=lambda g: g["start"])[:2]]
        if "leaders" in ctl.extras:
            held = {g["id"] for g in self.pinned}
            live = [g for g in self.games if g["state"] in ("in", "post") and g.get("leaders") and
                    (mine(g)[0] or g["id"] in held or g["id"] in ctl.game_ids) and (g["state"] == "in" or self.linger_left(g))]
            out += [("leaders", g) for g in live[:2]]
        quiet = self.quiet()                          # no games today: last night + standings, whatever the Extras picks
        if ("lastnight" in ctl.extras or quiet) and self.last_night:
            per, shown = max(2, min(5, W // 105)), 0
            for lg, _, _ in LEAGUES:                     # one screen per league (my teams and ranked games first), 3 at most
                gs = [g for g in self.last_night if g["league"] == lg and want(g)]
                gs.sort(key=lambda g: (not mine(g)[0], not g.get("ranked")))
                if gs and shown < 3:
                    out.append(("lastnight", (f"LAST NIGHT  ·  {lg}", gs[:per])))
                    shown += 1
        if "myweek" in ctl.extras and getattr(self, "my_week", None):   # my teams' latest result this past week
            per = max(2, min(5, W // 105))
            gs = self.my_week
            for k in range(0, min(len(gs), per * 2), per):
                out.append(("lastnight", ("MY TEAMS  ·  LAST GAME", gs[k:k + per])))
        if "fbweek" in ctl.extras and getattr(self, "fb_week", None):   # this week's football finals, NFL then college
            per = max(2, min(5, W // 105))
            for lg in ("NFL", "CFB"):
                gs = [g for g in self.fb_week if g["league"] == lg and want(g)]
                pages = [gs[i:i + per] for i in range(0, min(len(gs), per * (6 if lg == "NFL" else 3)), per)]
                for k, chunk in enumerate(pages):          # the NFL's whole week: about 4 screens
                    name = "NFL" if lg == "NFL" else "COLLEGE"
                    out.append(("lastnight", (f"THIS WEEK  ·  {name}" + (f"  ({k + 1}/{len(pages)})" if len(pages) > 1 else ""), chunk)))
        if "standings" in ctl.extras or quiet:
            per = max(2, W // 100)
            for title, rows in self.standings:
                if len(rows) <= per:
                    out.append(("standings", (title, rows, 0)))
                    continue
                pages = [rows[i:i + per] for i in range(0, len(rows), per)]
                for k, chunk in enumerate(pages):          # e.g. Big Ten: 18 teams = 3 screens
                    out.append(("standings", (f"{title}  ({k + 1}/{len(pages)})", chunk, k * per)))
        out += [("cd", c) for c in countdowns() if 0 < c["at"] - time.time() < 30 * 86400][:2]
        if "pickem" in ctl.extras:                    # the Pick'em leaderboard: only when it's turned on
            _, board = pickem_score(self)
            if board:
                out.append(("pickem", board))
        if "trivia" in ctl.extras and self.trivia:
            pool = self.trivia_pool()
            ht = self.halftime()
            if ht:                                       # halftime of a game you're watching: a trivia round, 3 in a row
                n = int(time.time() // 60) * 3
                return [("trivia", dict(pool[(n + i) % len(pool)], cat=f"HALFTIME TRIVIA  ·  {pool[(n + i) % len(pool)].get('cat', '')}"))
                        for i in range(3)]
            out.insert(0, ("trivia", self.next_trivia(pool)))      # trivia leads the round
        return out

    def next_trivia(self, pool):
        """A different question every round: works through a shuffled deck of the picked categories, so nothing
        repeats until they've all been shown."""
        now = time.time()
        key = (len(pool), tuple(sorted({q.get("cat", "") for q in pool})))
        if getattr(self, "_deck_key", None) != key:
            self._deck_key, self._deck, self._deck_q = key, [], None
        if self._deck_q is None or self._deck_q >= len(pool):       # a new question only after the last one was shown
            if not self._deck:
                self._deck = list(range(len(pool)))
                random.shuffle(self._deck)
            self._deck_q = self._deck.pop() % len(pool)
        return pool[self._deck_q]

    def extra_shown(self, k):
        """An extra just finished on screen: start its own clock."""
        self._extra_last[k] = time.time()

    def trivia_done(self):
        """The trivia question just finished on screen: the next round gets a new one."""
        self._deck_q = None

    def trivia_pool(self):
        """The questions from the categories picked on the phone (all of them when none are picked)."""
        cats = set(self.ctl.trivia_cats)
        sports = [q for q in self.trivia if not q.get("game")]          # history questions are for the game only
        pool = [q for q in sports if not cats or q.get("cat") in cats] or sports
        random.Random(datetime.now().strftime("%Y%m%d")).shuffle(pool)   # mixed-up order (same all day), not by category
        return pool

    def game_pool(self, kinds, level="mix", kids=False, need=10):
        """Questions for a game, by topic and difficulty (1 easy, 2 medium, 3 hard). Kids = only the kid-friendly ones.
        If a level is too thin for the game, the next-closest level fills in."""
        if kids:
            return [q for q in self.trivia if q.get("kid") and q.get("choices")]
        pool = [q for q in self._game_topics(kinds) if q.get("choices")]
        want = {"easy": 1, "medium": 2, "hard": 3}.get(level)
        if not want:
            return pool
        exact = [q for q in pool if q.get("lvl", 2) == want]
        if len(exact) >= need:
            return exact
        near = sorted((q for q in pool if q.get("lvl", 2) != want), key=lambda q: abs(q.get("lvl", 2) - want))
        return exact + near[:need - len(exact)]

    def _game_topics(self, kinds):
        """Questions for a trivia game: SPORTS (every sports category) or any game category by name; none picked = all."""
        kinds = set(kinds or [])
        if not kinds:                                    # none picked: a mix of everything
            return list(self.trivia)
        return [q for q in self.trivia if (q.get("cat") in kinds) or ("SPORTS" in kinds and not q.get("game"))]

    def halftime_top(self):
        """One of my favorite teams' games, held on the top row, at halftime: the whole ticker turns into trivia."""
        if self.ctl.pin == "off" or not self.trivia:
            return None
        if len(self.pinned) != 1:                        # only when it's the one game on top
            return None
        g = self.pinned[0]
        return g if is_halftime(g) and mine(g)[0] else None

    def halftime(self):
        """A game you're watching (my teams, held on top, or picked) that's at halftime right now, else None."""
        ctl = self.ctl
        if not (ctl.extra_on and "trivia" in ctl.extras):
            return None
        held = {g["id"] for g in self.pinned} | set(ctl.game_ids)
        for g in self.games:
            if is_halftime(g) and (mine(g)[0] or g["id"] in held):
                return g
        return None

    def update_standings(self):
        out = []
        for label, path, _ in LEAGUES:
            want = {ab for (lg, ab) in MY_TEAMS if lg == label}
            if not want or not standings_in_season(label):
                continue                                 # no team of mine, or that league's season is over
            try:
                out += fetch_standings(label, path, want)
            except Exception as e:
                print("standings", label, e)
        self.standings = out

    def check_lines(self):
        """Line-move alert: a spread moves 1.5+ points (or flips) / a total moves 2+ before kickoff."""
        ctl = self.ctl
        for g in self.games:
            if g["state"] != "pre":
                continue
            sp, tot = spread_num(g), g.get("total")
            old = self.lines.get(g["id"])
            self.lines[g["id"]] = (sp, tot)
            watched = mine(g)[0] or g["id"] in ctl.game_ids or g["id"] in {p["id"] for p in self.pinned}
            if old is None or not ctl.line_alerts or not ctl.sports_on or not watched:
                continue                                 # only my teams and the games I picked / hold on top
            if time.time() - getattr(self, "_line_at", 0) < 300:
                continue                                 # at most one line-move takeover every 5 minutes
            moved = []
            if sp and old[0] and (sp[0] != old[0][0] or abs(sp[1] - old[0][1]) >= LINE_MOVE["spread"]):
                moved.append(f"{old[0][0]} {old[0][1]:+g} → {sp[0]} {sp[1]:+g}")
            try:
                if tot and old[1] and abs(float(tot) - float(old[1])) >= LINE_MOVE["total"]:
                    moved.append(f"O/U {old[1]} → {tot}")
            except (TypeError, ValueError):
                pass
            if moved:
                self._line_at = time.time()
                self.notices.append(Notice("line", "LINE MOVE  ·  " + "   ".join(moved),
                                           f"{g['away']} @ {g['home']}  ·  {when(g)}", (0, 110, 150), "up", 9))

    def shown_games(self):
        """Games on the ticker: the ones picked on the phone (incl. My teams / Live / Close),
        or every game in the chosen sports when nothing is picked."""
        ctl = self.ctl
        if not ctl.sports_on:                            # scores switched off on the phone
            return [], True
        if ctl.game_ids:
            return self.picked(), True
        return visible_games(self.games, ctl.leagues, ctl.days), True

    def build_strip(self):
        ctl = self.ctl
        games, raw = self.shown_games()
        self.warn = wx_alert_segments(self, ctl)                        # active warnings go first
        pl_core = pl_segments(self.pl, ctl)
        pl = (pl_core if ctl.style("pl") == "scroll" else []) + extra_segments(self, ctl)      # ParlayLabs, then stocks, then weather
        build = time_segments if ctl.group == "time" else score_segments
        game_segs = build(games, None, ctl.show_odds(), "week", raw) if ctl.style("sports") == "scroll" else []
        segs = self.warn + sched_segments(ctl) + pk_next_segments() + nowplaying_segments() + game_segs + pl   # warnings, your scheduled messages, games, ParlayLabs, stocks, weather
        self.sports_cards = self.game_cards(games)
        self.pl_cards = make_cards(pl_core)[1:]                          # the clock card isn't one of them
        # nothing in the scroll but there are held items: they just keep cycling (no going back to a blank ticker)
        self.screens_alone = (bool(self.screen_list()) and not segs and not (ctl.msg_in_scroll and ctl.message.strip())
                              and not self.pinned_games())          # a held game on top: the split screen is the main show
        if not segs and not (ctl.sports_on or ctl.pl_on or ctl.stocks_on or ctl.wx_on):
            segs = [("Everything is switched off - turn something on from your phone", GRAY)]
        elif not segs and not self.screens_alone:
            segs = [("Waiting for the next update…", GRAY)]
        if ctl.msg_in_scroll and ctl.message.strip():
            # your message comes around before each league (and before ParlayLabs)
            col = "rainbow" if ctl.effect == "rainbow" else hex_rgb(ctl.color)
            note = [(f"   {ctl.message.strip()}   ", col, "msg"), DOT]
            mixed = []
            for seg in segs:
                if len(seg) > 2 and seg[2] == "hdr":
                    mixed += note
                mixed.append(seg)
            segs = mixed or note
        # Drawing the strip is the heavy part and this runs every second: skip it when nothing it's drawn from changed,
        # otherwise the redraw steals time from the display thread and the scroll hitches once a second.
        try:
            logos = len(os.listdir(LOGO_DIR)) if os.path.isdir(LOGO_DIR) else 0
        except OSError:
            logos = 0
        sig = (repr(segs), repr(self.sports_cards), repr(self.pl_cards), repr(self.pinned_games()), ctl.version, datetime.now().strftime("%H%M"), LOOK, logos)
        if sig == self._strip_sig:
            return
        self._strip_sig = sig
        self.strip = text_strip(segs)
        self.build_split(pl, build)
        # blink: a copy with the message blanked out, swapped in for the "off" moments
        self.strip_off = text_strip(segs, hide_msg=True) if ctl.msg_in_scroll and ctl.effect == "blink" else None
        # fireworks: which pixels are text, so sparks can go behind the words
        self.strip_mask = (self.strip.convert("L").point(lambda v: 255 if v > 0 else 0)
                           if ctl.msg_in_scroll and ctl.effect == "fireworks" else None)

    def pinned_games(self):
        """Games held on the top row (split screen), or [] for the normal full-height ticker."""
        ctl = self.ctl
        if ctl.pin == "off":
            return []
        return self.held_games("top")

    def taken_games(self):
        """Other games having a big moment right now (close late, OT, upset watch), newest first."""
        if not self.ctl.take_on or self.ctl.take_where == "flash":
            return []
        now, out = time.time(), []
        for gid, at in sorted(self.watcher.taking.items(), key=lambda x: -x[1]):
            g = self.game(gid)
            if g and now - at < TAKE_HOLD and not mine(g)[0]:
                out.append(g)
        return out[:3]

    def held_games(self, which, skip=()):
        """The games one row shows. skip: ids of the games on the top row right now, for the bottom row:
        a game that's held on top never shows underneath as well."""
        out = self._held_games(which, skip)
        if which == "top" and self.ctl.take_where == "top":   # big moments share the top row
            have = {g["id"] for g in out}
            out = out + [g for g in self.taken_games() if g["id"] not in have]
        return out

    def _held_games(self, which, skip=()):
        """The games one row shows. Filter (My teams / Live / Close / Picked / All), sports (none picked = all of them),
        exact games picked inside a sport, and "all sports" is capped to the best ten unless expanded.
        Games in skip (on the other row) are left out before the best ten are counted, so the row stays full."""
        ctl = self.ctl
        top = which == "top"
        f = ctl.pin if top else ctl.bot_pin
        lg = set((ctl.pin_leagues or ctl.leagues) if top else (ctl.bot_leagues or ctl.leagues))
        ids = set(ctl.top_ids if top else ctl.bot_ids)
        more = ctl.top_more if top else ctl.bot_more
        ok = lambda g: lg_ok(g, lg)
        live = lambda g: g["state"] == "in" or self.linger_left(g)
        if f == "mine":
            now = [g for g in self.my_games() if live(g)]
            if not now:                                  # none of your teams on: close games instead
                now = [g for g in self.games if g["state"] == "in" and is_close(g) and ok(g)]
        elif f == "live":
            now = [g for g in self.games if live(g) and ok(g)]
        elif f == "close":
            now = [g for g in self.games if g["state"] == "in" and is_close(g) and ok(g)]
        elif f == "picked" and top and ctl.game_ids:
            tapped = [g for g in (self.game(i) for i in ctl.game_ids if not i.startswith("@")) if g]
            return tapped or self.picked()
        elif f == "all":
            now = [g for g in visible_games(self.games, None, ctl.days) if ok(g)]
        else:
            now = []
        if ids:                                          # exact games picked: those (in the sports chosen)
            chosen = [g for g in now if g["id"] in ids]
            if chosen:
                return [g for g in chosen if g["id"] not in skip]
        now = [g for g in now if g["id"] not in skip]
        order = {"in": 0, "pre": 1, "post": 2}
        now.sort(key=lambda g: (not mine(g)[0], order.get(g["state"], 3), not is_close(g), not g.get("ranked"),
                                g.get("start") or 0, g["league"]))
        if not lg and not more:                          # all sports: just the best ten
            now = now[:TOP_N]
        return now

    def build_split(self, pl, build):
        """Bottom row of the split screen: everything that isn't held on top, on one line."""
        ctl = self.ctl
        self.pinned = self.pinned_games()
        if not self.pinned:
            self.bottom = self.bottom_off = None
            self.bottom_cards = []
            return
        ids = {g["id"] for g in self.pinned}
        games, raw = self.shown_games()
        rest = [g for g in games if g["id"] not in ids]
        if not rest:                                     # you picked only the held games: the rest of your sports crawls underneath
            rest, raw = [g for g in visible_games(self.games, ctl.leagues, ctl.days) if g["id"] not in ids], False
        segs = self.warn + sched_segments(ctl) + pk_next_segments() + nowplaying_segments() + (build(rest, None, ctl.show_odds(), "week", raw) if ctl.sports_style == "scroll" else []) + pl
        # sports set to Cut / Fade / Slide...: the other games take turns on the bottom row, one at a time, in that style
        self.bottom_cards = [] if ctl.sports_style == "scroll" else pair_cards(rest[:40], tuple(ctl.show_odds()))
        self.bottom_extra = bool(segs) or bool(ctl.msg_in_scroll and ctl.message.strip())   # something besides games to crawl
        if ctl.msg_in_scroll and ctl.message.strip():
            col = "rainbow" if ctl.effect == "rainbow" else hex_rgb(ctl.color)
            note = [(f"   {ctl.message.strip()}   ", col, "msg"), DOT]
            mixed = []
            for seg in segs:
                if len(seg) > 2 and seg[2] == "hdr":
                    mixed += note
                mixed.append(seg)
            segs = mixed or note
        self.bottom = text_strip(segs, h=BOTTOM_H)
        self.bottom_off = text_strip(segs, hide_msg=True, h=BOTTOM_H) if ctl.msg_in_scroll and ctl.effect == "blink" else None

    def game_cards(self, games):
        """Each game as a big scoreboard card, in the same order as the scroll."""
        order = {"in": 0, "pre": 1, "post": 2}
        if self.ctl.group == "time":
            games = sorted(games, key=lambda g: (order[g["state"]],
                           (g.get("start") or 0) * (-1 if g["state"] == "post" else 1)))
        else:
            lg_order = {l: i for i, (l, _, _) in enumerate(LEAGUES)}
            games = sorted(games, key=lambda g: (lg_order.get(g["league"], 9), order[g["state"]], g.get("start") or 0))
        return [{"label": None, "segs": [], "msg": False, "game": g} for g in games]

    def note_finishes(self):
        now = time.time()
        for g in self.games:
            if g["state"] == "post" and self.last_state.get(g["id"]) == "in":
                self.ended[g["id"]] = now
            self.last_state[g["id"]] = g["state"]

    def linger_left(self, g):
        """Seconds a just-finished game stays on with Live games (0 if not)."""
        if g["state"] != "post" or g["id"] not in self.ended:
            return 0
        return max(0, int(LINGER_SEC - (time.time() - self.ended[g["id"]])))

    def hot_leagues(self):
        ids = self.ctl.game_ids
        follow_all = CLOSE_GAMES in ids or LIVE_GAMES in ids                       # every live league is hot
        follow = set()                                                            # or just these leagues
        for i in ids:
            if i.startswith((LIVE_GAMES + ":", CLOSE_GAMES + ":")):
                follow |= set(i.split(":", 1)[1].split(","))
        return {g["league"] for g in self.games
                if g["state"] == "in" and (mine(g)[0] or g["id"] in ids or follow_all or g["league"] in follow)}

    def picked(self):
        """Games chosen on the phone. "Close games" expands to every close game right now; "Live games"
        to every game in progress plus ones that ended in the last 15 minutes."""
        out = []
        for gid in self.ctl.game_ids:
            base, _, lgs = gid.partition(":")             # "@live:NFL,CFB" -> just those leagues
            lgs = set(lgs.split(",")) if lgs else None
            ok = lambda g: not lgs or g["league"] in lgs
            if base == CLOSE_GAMES:
                out += [g for g in self.games if is_close(g) and ok(g) and g not in out]
            elif base == LIVE_GAMES:
                out += [g for g in self.games if g not in out and ok(g)
                        and (g["state"] == "in" or self.linger_left(g))]
            elif gid == MY_GAMES:
                out += [g for g in self.my_games() if g not in out]
            elif (g := self.game(gid)) and g not in out:
                out.append(g)
        return out

    def my_games(self):
        """One game for every one of my teams, always: the game it's playing now (or today, or that just
        ended), otherwise its next game with the day, date, time and odds once they're posted."""
        out = []
        for (league, abbr) in MY_TEAMS:
            theirs = [g for g in self.games if g["league"] == league and abbr in (g["away"], g["home"])]
            now = [g for g in theirs if g["state"] == "in" or self.linger_left(g)
                   or (g["state"] == "pre" and is_today(g))]
            upcoming = sorted((g for g in theirs if g["state"] == "pre"), key=lambda g: g.get("start") or 0)
            g = (now or upcoming or [self.next_games.get((league, abbr))])[0]
            if g and g not in out:
                if g["state"] == "pre" and not is_today(g) and g.get("start"):
                    g = dict(g, detail=date_label(g["start"]))   # show the date for later games
                out.append(g)
        order = {"in": 0, "post": 1, "pre": 2}
        return sorted(out, key=lambda g: (order[g["state"]], g.get("start") or 0))

    def update_next_games(self):
        """Looks up the next game for any of my teams that isn't on the current board."""
        for key in list(MY_TEAMS):
            league, abbr = key
            if any(g["league"] == league and abbr in (g["away"], g["home"]) and g["state"] != "post"
                   for g in self.games):
                continue
            try:
                if key not in TEAM_IDS:                  # a team you added: find its ESPN id
                    league_teams(league)
                tid = TEAM_IDS.get(key)
                if not tid:
                    continue
                g = fetch_next_game(league, tid)
                if g:
                    self.next_games[key] = g
            except Exception:
                pass

    def game(self, gid):
        return next((g for g in self.games + list(self.next_games.values()) if g["id"] == gid), None)

    TEST_PLAYS = {"sack": "Sacked at {opp} 28 for -7 yards", "int": "Intercepted at {me} 40, returned 22 yards",
                  "fumble": "Fumble recovered by {me} at {opp} 31", "fg": "48 yard field goal is GOOD",
                  "big": "Pass complete for 41 yards to the {opp} 12"}

    def test_alert(self, team_key, kind):
        """The phone's Test button: a pretend alert for that team, shown right away."""
        if team_key == "WX|TEST":                       # pretend tornado warning: takeover now, and in the scroll for a minute
            soon = (datetime.now().astimezone() + timedelta(minutes=45)).isoformat()
            a = {"id": "test", "event": "Tornado Warning", "area": "Your county (test)", "ends": soon}
            self.wxa_test = (a, time.time() + 60)
            self.notices.insert(0, wx_notice(a))
            return
        if team_key == "STOCK|TEST":
            self.notices.insert(0, stock_notice({"sym": "NVDA", "name": "NVDA", "price": 181.23, "pct": -4.2}))
            return
        if team_key == "ANY|ALL":
            al = Alert("close", fake("NBA", "LAL", "BOS", 101, 99, "in", "4th 1:12"), None, ANY_INFO)
            al.at = 0
            self.watcher.queue.insert(0, al)
            return
        league, abbr = team_key.split("|")
        info = MY_TEAMS[(league, abbr)]
        opp = {"NFL": "MIN", "CFB": "IOWA", "NBA": "BOS", "CBB": "DUKE", "NHL": "TOR", "MLB": "CLE"}[league]
        if opp == abbr:
            opp = {"NFL": "GB", "CFB": "OSU", "NBA": "NY", "CBB": "UK", "NHL": "MTL", "MLB": "NYY"}[league]
        a, h, clock = {"NBA": (99, 101, "4th 2:31"), "CBB": (68, 70, "2nd 2:31"), "NHL": (2, 3, "3rd 4:12"),
                       "MLB": (4, 5, "Bot 9th")}.get(league, (17, 24, "4th 3:12"))   # (them, you): you're ahead
        g = fake(league, opp, abbr, a, h, "post" if kind == "win" else "in",
                 "Final" if kind == "win" else clock,
                 down="1st & Goal" if kind == "redzone" else "", spot=f"{opp} 9" if kind == "redzone" else "",
                 poss="home" if kind == "redzone" else "", redzone=kind == "redzone")
        g["play_text"] = self.TEST_PLAYS.get(kind, "").format(opp=opp, me=abbr)
        al = Alert(kind, g, abbr, info)
        al.at = 0                                        # skip the TV delay
        self.watcher.queue.insert(0, al)

    def next_alert(self):
        q = self.watcher.queue
        if not self.ctl.alerts:                              # the Team alerts switch: everything off
            q.clear()
            return None
        if not self.ctl.sports_on:                           # scores switched off: your favorite teams still alert, no matter what
            q[:] = [a for a in q if (a.game["league"], a.abbr) in MY_TEAMS]
        if q and time.time() - q[0].at >= self.ctl.tv_delay:   # hold it to line up with the TV
            a = q.pop(0)
            if a.abbr and (a.game["league"], a.abbr) in MY_TEAMS:      # my teams only: the karaoke PC's TV shows these too
                TV_FEED.append({"id": int(time.time() * 1000), "kind": a.kind, "name": a.name, "c1": rgb_hex(a.c1), "c2": rgb_hex(a.c2),
                                "words": a.words if isinstance(a.words, list) else [str(a.words)], "score": a.score, "at": time.time()})
                del TV_FEED[:-20]
            return a
        return None

def demo_stocks(ctl):
    """Pretend quotes for --demo / --sim (no internet needed)."""
    sample = {"^GSPC": (6812.34, 0.42), "^DJI": (47921.10, 0.18), "^IXIC": (23104.55, -0.31), "AAPL": (278.52, 0.84),
              "NVDA": (181.23, -1.62), "TSLA": (412.80, 2.37), "MSFT": (487.10, 0.55), "BTC-USD": (97250.40, 1.12),
              "ETH-USD": (3412.75, -0.64), "SOL-USD": (241.18, 3.05), "DOGE-USD": (0.3842, -2.2)}
    quotes = []
    for sym in wanted_symbols(ctl):
        price, pct = sample.get(sym, (100.0, 0.0))
        quotes.append({"sym": sym, "name": STOCK_NAMES.get(sym, sym[:-4] if sym.endswith("-USD") else sym.lstrip("^")),
                       "price": price, "chg": price * pct / 100, "pct": pct})
    return {"quotes": quotes, "open": True, "at": time.time()}

def demo_movers():
    sample = [("NVDA", 181.23, -4.2), ("TSLA", 412.80, 5.6), ("AMD", 164.30, 3.9), ("INTC", 24.10, -3.1), ("PLTR", 81.50, 6.8),
              ("META", 601.20, -1.9), ("AAPL", 278.52, 0.84)]
    return {"quotes": [{"sym": x, "name": x, "price": pr, "chg": pr * pc / 100, "pct": pc} for x, pr, pc in sample], "at": time.time()}

def demo_penny():
    sample = [("SNDL", 1.62, 7.4), ("PLUG", 2.31, 5.1), ("NOK", 4.85, 2.2), ("BB", 3.9, -0.8), ("FCEL", 3.1, -4.6), ("AMC", 2.9, -3.2)]
    return {"quotes": [{"sym": x, "name": x, "price": pr, "chg": pr * pc / 100, "pct": pc} for x, pr, pc in sample], "at": time.time()}

def demo_weather(place):
    days = [("WED", 61, 41, 30, 60), ("THU", 71, 33, 25, 70), ("FRI", 2, 36, 24, 10), ("SAT", 3, 38, 27, 20), ("SUN", 0, 44, 31, 0)]
    return {"temp": 34, "feels": 27, "code": 3, "wind": 12, "wdir": "NW", "hi": 39, "lo": 28, "rain": 40, "place": place,
            "at": time.time(), "days": [{"name": n, "code": c, "hi": h, "lo": l, "rain": r} for n, c, h, l, r in days]}

def demo_parlaylabs():
    """Uses the sample ParlayLabs files in demo/ (a snapshot of the site) when testing without internet."""
    def load(url):
        return json.load(open(os.path.join(HERE, "demo", url.rsplit("/", 1)[-1])))
    try:
        return parlaylabs(loader=load, sports={"NFL": ""}, now=0)   # snapshot: ignore start times
    except Exception:
        return []

def fake(league, away, home, a, h, state, detail, spread=None, total=None, period=4, clock=180, mla=None, mlh=None,
         hours=0, arank=None, hrank=None, down="", spot="", poss="", redzone=False):
    return dict(id=f"{league}-{away}{home}", league=league, away=away, home=home, ascore=a, hscore=h,
                state=state, detail=detail, period=period, clock=clock, ranked=True, spread=spread, total=total,
                mla=mla, mlh=mlh, start=_demo_start(hours), arank=arank, hrank=hrank,
                down=down, spot=spot, poss=poss, redzone=redzone)

def _demo_start(hours):
    """Sample start times: on the hour, `hours` from now."""
    t = time.time() + hours * 3600
    return t - t % 1800

DEMO_GAMES = [
    fake("NFL", "MIN", "DET", 17, 24, "in", "4th 3:12", hours=-3, down="3rd & 7", spot="DET 35", poss="home"),
    fake("NFL", "CHI", "GB", 10, 14, "in", "2nd 0:45", period=2, hours=-1, down="1st & Goal", spot="CHI 8", poss="home", redzone=True),
    fake("NFL", "KC", "BUF", 0, 0, "pre", "Sun 4:25 PM EST", "BUF -2.5", 51.5, mla="+120", mlh="-142", hours=26),
    fake("NFL", "PHI", "DAL", 0, 0, "pre", "Sun 4:25 PM EST", "DAL +3", 47.5, mla="-150", mlh="+128", hours=26),
    fake("NFL", "NYJ", "MIA", 20, 23, "post", "Final", hours=-5),
    fake("NBA", "DET", "BOS", 0, 0, "pre", "7:30 PM EST", "BOS -6.5", 224.5, mla="+225", mlh="-275", hours=4),
    fake("CFB", "MSU", "IOWA", 21, 17, "in", "3rd 9:58", period=3, hours=-2, hrank=22, down="2nd & 4", spot="IOWA 41", poss="away"),
    fake("CBB", "MSU", "DUKE", 0, 0, "pre", "Tue 9:00 PM EST", "DUKE -3", 148.5, mla="+130", mlh="-155", hours=72, arank=15, hrank=6),
]
for _g, _tv in zip(DEMO_GAMES, ["FOX", "NBC", "CBS", "FOX", "CBS", "ESPN", "BTN", "ESPN"]):
    _g["tv"] = _tv
DEMO_GAMES.append(dict(fake("CFB", "MSU", "BC", 0, 0, "pre", "Sat 3:30 PM EST", "MSU -2.5", 44.5, mla="-135", mlh="+115", hours=120),
                      tv="ESPN", bowl=True, event="PINSTRIPE BOWL"))

# ------------------------------------------------------------------ extras: trivia, last night, standings, countdown, stat leaders
TRIVIA_FILE = os.path.join(HERE, "trivia.json")
STANDINGS_SEC, LASTNIGHT_SEC = 1800, 1800
LINE_MOVE = {"spread": 1.5, "total": 2.0}               # line-move alert when a spread / total moves this much

TRIVIA_WEB_FILE = os.path.join(HERE, "trivia_web.json")   # sports questions pulled from free trivia sites (grows over time)
TRIVIA_WEB_MAX = 1500


def load_trivia():
    try:
        qs = [q for q in json.load(open(TRIVIA_FILE)) if q.get("q") and q.get("a")]
    except (OSError, ValueError):
        qs = []
    try:
        qs += [q for q in json.load(open(TRIVIA_WEB_FILE)) if q.get("q") and q.get("a")]
    except (OSError, ValueError):
        pass
    random.Random(int(time.time() // 86400)).shuffle(qs)   # a new order every day
    return qs

def _web_q(cat, q, right, wrong, diff):
    q, right = html.unescape(q).strip(), html.unescape(right).strip()
    wrong = [html.unescape(w).strip() for w in wrong][:3]
    if not q or not right or len(q) > 160 or len(right) > 40 or len(wrong) < 3:
        return None                                          # too long for the ticker / not multiple choice
    choices = [right] + wrong
    random.shuffle(choices)
    return {"cat": cat, "q": q, "a": right, "choices": choices, "lvl": {"easy": 1, "medium": 2, "hard": 3}.get(diff, 2), "web": True}


def fetch_web_trivia():
    """More sports questions from free trivia sites (Open Trivia DB, The Trivia API), saved on the Pi so the
    pool keeps growing and the crawl's trivia rarely repeats. Returns how many new ones it added."""
    try:
        have = json.load(open(TRIVIA_WEB_FILE))
    except (OSError, ValueError):
        have = []
    seen = {q["q"].lower() for q in have}
    new = []
    def add(item):
        if item and item["q"].lower() not in seen:
            seen.add(item["q"].lower()); new.append(item)
    for i in range(2):                                       # Open Trivia DB: Sports, 50 at a time, one call per 5 s
        try:
            j = get_json("https://opentdb.com/api.php?amount=50&category=21&type=multiple")
            for r in j.get("results", []):
                add(_web_q("SPORTS TRIVIA", r.get("question", ""), r.get("correct_answer", ""), r.get("incorrect_answers", []), r.get("difficulty")))
        except Exception as e:
            print("opentdb", e)
        time.sleep(6)
    try:                                                     # The Trivia API: sport & leisure
        j = get_json("https://the-trivia-api.com/v2/questions?categories=sport_and_leisure&limit=50")
        for r in (j if isinstance(j, list) else []):
            qt = r.get("question")
            add(_web_q("SPORTS TRIVIA", qt.get("text", "") if isinstance(qt, dict) else str(qt or ""),
                       r.get("correctAnswer", ""), r.get("incorrectAnswers", []), r.get("difficulty")))
    except Exception as e:
        print("the-trivia-api", e)
    if new:
        try:
            tmp = TRIVIA_WEB_FILE + ".tmp"
            json.dump((have + new)[-TRIVIA_WEB_MAX:], open(tmp, "w"))
            os.replace(tmp, TRIVIA_WEB_FILE)
        except OSError:
            pass
    return len(new)


def wrap_fit(text, max_w, max_h, start=30, lo=12, lines_max=2):
    """Biggest font where the text fits in max_w x max_h on 1-2 lines: (font, [lines])."""
    words = text.split()
    for size in range(start, lo - 1, -1):
        f = font(size)
        lh = size * 1.12
        if f.getlength(text) <= max_w and lh <= max_h:
            return f, [text]
        if lines_max >= 2 and 2 * lh <= max_h and len(words) > 1:
            best = None
            for i in range(1, len(words)):
                a, b = " ".join(words[:i]), " ".join(words[i:])
                w = max(f.getlength(a), f.getlength(b))
                if w <= max_w and (best is None or w < best[0]):
                    best = (w, [a, b])
            if best:
                return f, best[1]
    f = font(lo)
    return f, [text]

def draw_lines(d, lines, f, color, cx, cy):
    lh = f.size * 1.12
    y0 = cy - lh * (len(lines) - 1) / 2
    for i, ln in enumerate(lines):
        d.text((cx, y0 + i * lh), ln, font=f, fill=color, anchor="mm")

TRIVIA_COLOR, TRIVIA_ANS = (255, 190, 0), (0, 230, 120)

def trivia_frame(q, t, ask):
    """The question with a countdown, then the answer."""
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    if t < ask:
        left = int(math.ceil(ask - t))
        cat = q.get("cat", "SPORTS")
        d.text((W // 2, 8), cat if cat.startswith("HALFTIME") else f"TRIVIA  ·  {cat}", font=font(13), fill=TRIVIA_COLOR, anchor="mm")
        num_w = 34
        f, lines = wrap_fit(q["q"], W - 16 - num_w, ROWS - 18, start=24)
        draw_lines(d, lines, f, WHITE, (W - num_w) // 2, 16 + (ROWS - 16) / 2)
        centered(d, str(left), font(26), TRIVIA_COLOR if left > 3 else RED, cx=W - num_w // 2 - 4, cy=ROWS // 2 + 6)
    else:
        d.text((W // 2, 8), "ANSWER", font=font(13), fill=TRIVIA_ANS, anchor="mm")
        f, lines = wrap_fit(q["a"], W - 16, ROWS - 18, start=30)
        draw_lines(d, lines, f, TRIVIA_ANS, W // 2, 16 + (ROWS - 16) / 2)
    return img

# ---------------------------------------------------------------------------------------------------------------
# Trivia game: people join on their phones (ticker.local/play), pick an answer to each question, fastest right wins

GAME_LETTERS = "ABCD"
GAME_COLORS = [(255, 70, 70), (60, 140, 255), (255, 190, 0), (0, 220, 110)]     # A red, B blue, C gold, D green
GAME_REVEAL = 9          # seconds after each question: answer (first half), then the scores
GAME_GO = 4              # "get ready" before the first question
GAME_BREAK = 25          # scores between rounds (the host can start the next round sooner)


TEAMS = [("RED", (255, 70, 70)), ("BLUE", (60, 150, 255)), ("GREEN", (40, 215, 95)), ("GOLD", (255, 190, 0))]


class TriviaGame:
    """One game at a time. Everything runs off the clock, so the display and the phones always agree."""

    def __init__(self):
        self.lock = threading.Lock()
        self.teams = 0                                   # 0 = everyone for themselves, or 2-4 teams
        self.state, self.players, self.qs, self.n = "off", {}, [], 0
        self.rounds, self.secs, self.t0, self.answers, self.last = 10, 20, 0.0, {}, {}
        self.sets = 1                                    # rounds; self.rounds = questions in each round

    # ---- host (the main phone page) ----
    def open(self):
        """Put the join screen on the ticker (people can join any time, even before this)."""
        with self.lock:
            self.state, self.answers, self.last, self.n = "lobby", {}, {}, 0

    def clear_players(self):
        with self.lock:
            self.players = {}

    def set_teams(self, n):
        """Solo (0) or 2-4 teams. Players already in are spread out evenly; they can switch on their phone."""
        n = int(n or 0)
        n = n if n in (2, 3, 4) else 0
        with self.lock:
            self.teams = n
            if n:
                counts = [0] * n
                for p in self.players.values():
                    if p.get("team") is not None and p["team"] < n:
                        counts[p["team"]] += 1
                for p in self.players.values():
                    if p.get("team") is None or p["team"] >= n:
                        t = counts.index(min(counts)); p["team"] = t; counts[t] += 1

    def pick_team(self, pid, t):
        with self.lock:
            if pid in self.players and self.teams and 0 <= int(t) < self.teams and self.state in ("off", "lobby", "go", "break"):
                self.players[pid]["team"] = int(t)
                return True
        return False

    def team_board(self):
        """Teams ranked by their average score (fair when one team has more people), plus each team's best player."""
        out = []
        for t in range(self.teams):
            mem = [p for p in self.players.values() if p.get("team") == t]
            if not mem:
                continue
            tot = sum(p["score"] for p in mem)
            best = max(mem, key=lambda p: p["score"])
            name, col = TEAMS[t]
            out.append({"team": t, "name": name, "color": "#%02x%02x%02x" % col, "score": round(tot / len(mem)),
                        "total": tot, "n": len(mem), "mvp": best["name"], "mvp_score": best["score"]})
        return sorted(out, key=lambda r: (-r["score"], -r["total"]))

    def start(self, pool, rounds=None, secs=None, sets=None):
        with self.lock:
            if rounds: self.rounds = max(3, min(30, int(rounds)))
            if sets: self.sets = max(1, min(5, int(sets)))
            if secs: self.secs = max(8, min(60, int(secs)))
            qs = [q for q in pool if q.get("choices")]
            random.shuffle(qs)
            self.qs = []
            for q in qs[:self.rounds * self.sets]:
                ch = list(q["choices"]); right = ch[0]; random.shuffle(ch)
                self.qs.append({"cat": q.get("cat", ""), "q": q["q"], "choices": ch, "right": ch.index(right), "a": q.get("a", right),
                                "tune": q.get("tune"), "tune_ms": q.get("tune_ms", 30000)})
            for p in self.players.values():
                p.update(score=0, right=0)
            self.n, self.answers, self.last = 0, {}, {}
            self.state, self.t0 = "go", time.time()

    def pause_for(self, secs):
        """An alert covered the ticker for `secs`: give the question / scores that time back."""
        with self.lock:
            if self.state in ("go", "question", "reveal", "break"):
                self.t0 += secs
                self.answers = {k: (c, took - secs if took > secs else took, n) for k, (c, took, n) in self.answers.items()}

    def next_round(self):
        with self.lock:
            if self.state == "break":
                self.state, self.t0, self.answers = "question", time.time(), {}

    def per(self):
        return max(1, min(self.rounds, len(self.qs)))

    def end(self):
        with self.lock:
            self.state = "off"

    # ---- players ----
    def join(self, name, pid=None):
        name = " ".join(str(name or "").split())[:14]
        if not name:
            raise ValueError("Type a name")
        with self.lock:
            if pid in self.players:
                self.players[pid]["name"] = name
                return pid
            for k, p in self.players.items():          # same name again (new phone, cleared page): same player
                if p["name"].lower() == name.lower():
                    return k
            pid = os.urandom(6).hex()
            self.players[pid] = {"name": name, "score": 0, "right": 0}
            if self.teams:                                # teams on: start them on the smallest team
                counts = [sum(1 for p in self.players.values() if p.get("team") == t) for t in range(self.teams)]
                self.players[pid]["team"] = counts.index(min(counts))
            return pid

    def answer(self, pid, choice):
        self.tick()
        with self.lock:
            if self.state != "question" or pid not in self.players:
                return False
            q = self.qs[self.n]
            if not (0 <= int(choice) < len(q["choices"])):
                return False
            old = self.answers.get(pid)
            if old and (old[2] >= 1 or old[0] == int(choice)):   # one change allowed, then it's final
                return False
            self.answers[pid] = (int(choice), time.time() - self.t0, 1 if old else 0)   # speed counts from the last tap
            return True

    # ---- the clock ----
    def tick(self):
        with self.lock:
            now = time.time()
            for _ in range(3):
                if self.state == "go" and now - self.t0 >= GAME_GO:
                    self.state, self.t0 = "question", self.t0 + GAME_GO
                elif self.state == "question" and now - self.t0 >= self.secs:   # always the full time: no early answers
                    self._score(min(now, self.t0 + self.secs))
                elif self.state == "reveal" and now - self.t0 >= GAME_REVEAL:
                    self.n += 1
                    if self.n >= len(self.qs):
                        self.state, self.t0 = "final", now
                    elif self.n % self.per() == 0:        # end of a round: scores for a bit
                        self.state, self.t0, self.answers = "break", self.t0 + GAME_REVEAL, {}
                    else:
                        self.state, self.t0, self.answers = "question", self.t0 + GAME_REVEAL, {}
                elif self.state == "break" and now - self.t0 >= GAME_BREAK:
                    self.state, self.t0, self.answers = "question", self.t0 + GAME_BREAK, {}
                else:
                    break

    def _score(self, at):
        q, self.last = self.qs[self.n], {}
        for pid, (c, took, _) in self.answers.items():
            pts = 0
            if c == q["right"]:
                pts = 100 + int(100 * max(0.0, 1 - took / self.secs))     # 100 for right, up to 100 more for fast
                self.players[pid]["score"] += pts
                self.players[pid]["right"] += 1
            self.last[pid] = pts
        self.state, self.t0 = "reveal", at

    def board(self):
        return sorted(({"name": p["name"], "score": p["score"], "right": p["right"], "pid": k} for k, p in self.players.items()),
                      key=lambda r: (-r["score"], -r["right"], r["name"].lower()))

    def view(self, pid=None):
        """What a phone needs to draw the game."""
        self.tick()
        with self.lock:
            now = time.time()
            per = self.per()
            out = {"state": self.state, "players": len(self.players), "rounds": self.rounds, "secs": self.secs,
                   "sets": self.sets, "set": min(self.n // per + 1, self.sets) if self.qs else 1,
                   "sets_total": max(1, -(-len(self.qs) // per)) if self.qs else self.sets,
                   "names": [p["name"] for p in self.players.values()][:40],
                   "teams_n": self.teams, "teams": self.team_board() if self.teams else [],
                   "team_names": [{"name": n, "color": "#%02x%02x%02x" % c,
                                   "n": sum(1 for p in self.players.values() if p.get("team") == i)} for i, (n, c) in enumerate(TEAMS[:self.teams])]}
            if self.state == "break":
                out["left"] = max(0, GAME_BREAK - (now - self.t0))
                out["done_set"] = self.n // per
            if self.state in ("go", "question", "reveal") and self.qs:
                q = self.qs[min(self.n, len(self.qs) - 1)]
                out.update(n=self.n % per + 1, total=per, cat=q["cat"], q=q["q"], choices=q["choices"],
                           answered=len(self.answers))
                if self.state == "go":
                    out.update(q="", choices=[], left=max(0, GAME_GO - (now - self.t0)))
                elif self.state == "question":
                    out["left"] = max(0.0, self.secs - (now - self.t0))
                else:
                    out.update(right=q["right"], answer=q["choices"][q["right"]],
                               got=sum(1 for v in self.last.values() if v))
            board = self.board()
            out["board"] = [{"name": r["name"], "score": r["score"]} for r in board[:15]]
            if pid in self.players:
                me = self.players[pid]
                mine_ = self.answers.get(pid)
                out["me"] = {"name": me["name"], "score": me["score"], "right": me["right"], "team": me.get("team"),
                             "rank": next(i for i, r in enumerate(board) if r["pid"] == pid) + 1,
                             "pick": mine_[0] if mine_ else None, "changed": bool(mine_ and mine_[2]),
                             "points": self.last.get(pid)}
            return out


GAME = TriviaGame()


def game_header(d, text, color=TRIVIA_COLOR):
    d.text((W // 2, 8), text, font=font(13), fill=color, anchor="mm")


JOIN_QR = [
    "1111111011110100101111111",
    "1000001010010110001000001",
    "1011101010101100001011101",
    "1011101001100111101011101",
    "1011101010111110001011101",
    "1000001001111110001000001",
    "1111111010101010101111111",
    "0000000000111100100000000",
    "1001111110101011010010111",
    "1011100010011001110011110",
    "1111011100001011011111001",
    "1001010111100001010011111",
    "1101101101101000111000001",
    "1010110011100011000110010",
    "1110001000011111110001111",
    "1000010000110010100010101",
    "1000111000100100111110110",
    "0000000011111001100010010",
    "1111111010010110101011001",
    "1000001010001100100010010",
    "1011101011101011111111011",
    "1011101011000100001101011",
    "1011101000001010000010111",
    "1000001001100011011110111",
    "1111111010101111101001001",
]   # QR code for http://192.168.5.0/play (the ticker's fixed address in eero: works on every phone; made with the qrcode library)


def draw_join_qr(img, x=2):
    """The QR code for the guest page, 2 pixels a square, lit background so phone cameras read it.
    Returns how wide it is."""
    n = len(JOIN_QR)
    quiet, px = 2, 2
    size = (n + quiet * 2) * px
    y = (ROWS - size) // 2
    d = ImageDraw.Draw(img)
    d.rectangle([x, y, x + size - 1, y + size - 1], fill=(170, 170, 170))       # not full white: LEDs bloom
    for r, row in enumerate(JOIN_QR):
        for c, bit in enumerate(row):
            if bit == "1":
                x0, y0 = x + (c + quiet) * px, y + (r + quiet) * px
                d.rectangle([x0, y0, x0 + px - 1, y0 + px - 1], fill=(0, 0, 0))
    return size


def pk_next_info():
    """(name, song, seconds until it starts or None) for the next song in the karaoke PC's line, or None."""
    try:
        if not PIKARAOKE.active() or not PIKARAOKE.up:
            return None
        for q in PIKARAOKE.status()["queue"]:
            if q.get("title"):
                return (str(q.get("user") or "").upper(), q["title"], q.get("starts_in"))
    except Exception:
        pass
    return None


def pk_next_text():
    n = pk_next_info()
    if not n:
        return ""
    who, song, left = n
    when = f"  ·  IN {left // 60}:{left % 60:02d}" if isinstance(left, int) and left > 0 else ""
    return f"UP NEXT:  {who + '  ·  ' if who else ''}{song}{when}"


def pk_next_segments():
    t = pk_next_text()
    return [(f"   {t}   ", KARAOKE_COLOR), DOT] if t else []


def up_next_names(limit=4):
    """Who's singing after this song, for the ticker (like karaoke bars scroll the next singers)."""
    try:
        line = SPOTIFY.line()
    except Exception:
        return ""
    seen, names = set(), []
    for r in line:
        if r["who"].lower() not in seen:
            seen.add(r["who"].lower()); names.append(r["who"].upper())
    return "  ·  ".join(names[:limit])


def trivia_game_frame():
    """What the ticker shows during a trivia game."""
    v = GAME.view()
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    st, board = v["state"], v["board"]
    if st == "lobby":
        qw = draw_join_qr(img) + 8                     # scan to join (or type the address)
        cx = qw + (W - qw) // 2
        d.text((cx, 9), "TRIVIA GAME  ·  SCAN OR GO TO", font=font(fit_size("TRIVIA GAME  ·  SCAN OR GO TO", W - qw - 12, 14)), fill=TRIVIA_COLOR, anchor="mm")
        f, lines = wrap_fit("ticker.local/play", W - qw - 16, 26, start=26)
        draw_lines(d, lines, f, WHITE, cx, 30)
        if v.get("teams_n"):                          # teams: how many on each
            tn = v["team_names"]
            cw = (W - qw) / len(tn)
            for i, t in enumerate(tn):
                d.text((qw + int(i * cw + cw / 2), ROWS - 9), f"{t['name']} {t['n']}", font=font(14), fill=_hex(t["color"]), anchor="mm")
        else:
            names = "  ·  ".join(v["names"]) if v["names"] else "Waiting for players…"
            n = f"{v['players']} IN:  " if v["players"] else ""
            f2 = font(fit_size(n + names, W - qw - 12, 14))
            d.text((cx, ROWS - 9), n + names, font=f2, fill=(0, 200, 255), anchor="mm")
    elif st == "go":
        game_header(d, (f"{v['sets_total']} ROUNDS OF {v['total']}" if v["sets_total"] > 1 else f"{v['total']} QUESTIONS") + "  ·  GET READY")
        centered(d, str(int(math.ceil(v["left"]))) if v["left"] > 0.5 else "GO!", font(36), TRIVIA_COLOR, cy=ROWS // 2 + 6)
    elif st == "question":
        left = int(math.ceil(v["left"]))
        rnd = f"R{v['set']}  ·  " if v["sets_total"] > 1 else ""
        game_header(d, f"{rnd}Q{v['n']}/{v['total']}  ·  {v['cat']}  ·  {v['answered']}/{v['players']} IN")
        num_w = 30
        f, lines = wrap_fit(v["q"], W - 12 - num_w, 26, start=20, lo=11)
        draw_lines(d, lines, f, WHITE, (W - num_w) // 2, 29)
        centered(d, str(left), font(22), TRIVIA_COLOR if left > 5 else RED, cx=W - num_w // 2 - 2, cy=29)
        ch = v["choices"]
        cw = W / len(ch)
        for i, c in enumerate(ch):
            x0, x1 = int(i * cw) + 2, int((i + 1) * cw) - 2
            d.rounded_rectangle([x0, ROWS - 20, x1, ROWS - 2], radius=3, outline=GAME_COLORS[i], width=1)
            txt = f"{GAME_LETTERS[i]} {c}"
            fs = font(fit_size(txt, x1 - x0 - 6, 13, lo=8))
            d.text(((x0 + x1) / 2, ROWS - 11), txt, font=fs, fill=GAME_COLORS[i], anchor="mm")
    elif st == "reveal":
        t = GAME_REVEAL - (time.time() - GAME.t0)
        if t > GAME_REVEAL / 2 or not board:
            r = v["right"]
            game_header(d, f"ANSWER  ·  {v['got']} OF {v['players']} GOT IT", TRIVIA_ANS)
            txt = f"{GAME_LETTERS[r]}  {v['answer']}"
            f, lines = wrap_fit(txt, W - 16, ROWS - 20, start=28)
            draw_lines(d, lines, f, GAME_COLORS[r], W // 2, 16 + (ROWS - 16) / 2)
        else:
            game_header(d, f"SCORES AFTER {v['n']} OF {v['total']}" + (f"  ·  ROUND {v['set']}" if v["sets_total"] > 1 else ""))
            score_row(d, v, board, 18)
    elif st == "break":
        game_header(d, f"END OF ROUND {v['done_set']} OF {v['sets_total']}  ·  NEXT ROUND IN {int(math.ceil(v['left']))}", GOLD)
        score_row(d, v, board, 20)
    elif st == "final":
        winner_frame(img, d, v, board)
    return img


def score_row(d, v, board, size):
    """Top players (or teams) side by side."""
    if v.get("teams_n") and v.get("teams"):
        top = [{"name": f"TEAM {t['name']}", "score": t["score"], "col": _hex(t["color"]), "sub": f"avg · {t['n']} player{'s' if t['n'] != 1 else ''}"}
               for t in v["teams"]]
    else:
        top = [{"name": r["name"], "score": r["score"], "col": GOLD if i == 0 else WHITE, "sub": ""}
               for i, r in enumerate(board[:min(len(board), max(3, W // 160))])] or [{"name": "NO PLAYERS", "score": 0, "col": GRAY, "sub": ""}]
    cw = W / len(top)
    for i, row in enumerate(top):
        cx = int(i * cw + cw / 2)
        label = f"{i + 1}. {row['name']}"
        d.text((cx, 30), label, font=font(fit_size(label, cw - 8, size)), fill=row["col"], anchor="mm")
        sc = f"{row['score']}" + (f"  {row['sub']}" if row["sub"] else "")
        d.text((cx, 51), sc, font=font(fit_size(sc, cw - 8, 16, lo=9)), fill=(0, 200, 255), anchor="mm")


def _hex(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def draw_trophy(d, cx, cy, col):
    """A little gold cup."""
    d.polygon([(cx - 11, cy - 14), (cx + 11, cy - 14), (cx + 8, cy + 2), (cx - 8, cy + 2)], fill=col)   # bowl
    d.arc([cx - 18, cy - 13, cx - 6, cy - 1], 90, 270, fill=col, width=2)                              # handles
    d.arc([cx + 6, cy - 13, cx + 18, cy - 1], 270, 90, fill=col, width=2)
    d.rectangle([cx - 2, cy + 2, cx + 2, cy + 8], fill=col)                                             # stem
    d.rectangle([cx - 9, cy + 8, cx + 9, cy + 12], fill=col)                                            # base


def winner_frame(img, d, v, board):
    """The end: trophies, confetti, the winner flashing (a team and its MVP, or the champion)."""
    t = time.time()
    rnd = random.Random(int(t * 8))
    for _ in range(70):                                  # confetti twinkling across the whole screen
        x, y = rnd.randrange(W), rnd.randrange(ROWS)
        d.point((x, y), fill=rnd.choice([(255, 70, 70), (60, 150, 255), (40, 215, 95), (255, 190, 0), (255, 70, 200), WHITE]))
    flash = GOLD if int(t * 2) % 2 else WHITE
    draw_trophy(d, 26, 30, GOLD)
    draw_trophy(d, W - 26, 30, GOLD)
    if v.get("teams_n") and v.get("teams") and v["teams"][0]["total"] > 0:
        w = v["teams"][0]
        col = _hex(w["color"])
        game_header(d, "TRIVIA CHAMPIONS", GOLD)
        f, lines = wrap_fit(f"TEAM {w['name']} WINS!", W - 90, 28, start=28)
        draw_lines(d, lines, f, col if int(t * 2) % 2 else WHITE, W // 2, 29)
        rest = f"MVP: {w['mvp']} {w['mvp_score']}   " + "   ".join(f"{i + 2}. {r['name']} {r['score']}" for i, r in enumerate(v["teams"][1:]))
        d.text((W // 2, ROWS - 8), rest, font=font(fit_size(rest, W - 90, 13)), fill=(170, 170, 170), anchor="mm")
    elif board and board[0]["score"] > 0:
        w = board[0]
        game_header(d, "TRIVIA CHAMPION", GOLD)
        f, lines = wrap_fit(f"{w['name']}  ·  {w['score']}", W - 90, 30, start=30)
        draw_lines(d, lines, f, flash, W // 2, 31)
        rest = "   ".join(f"{i + 2}. {r['name']} {r['score']}" for i, r in enumerate(board[1:4]))
        if rest:
            d.text((W // 2, ROWS - 8), rest, font=font(fit_size(rest, W - 90, 13)), fill=(170, 170, 170), anchor="mm")
    else:
        centered(d, "NO WINNER THIS TIME", font(24), GRAY)


# ---------------------------------------------------------------------------------------------------------------
# Karaoke: timed lyrics from LRCLIB (lrclib.net, free, no account). Play the song anywhere, tap Go when it starts.

LRCLIB = "https://lrclib.net/api"
LRC_LINE = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")


def lrclib_get(path):
    req = urllib.request.Request(LRCLIB + path, headers={"User-Agent": "bar-ticker (github.com/callis11/bar-ticker)"})
    with urllib.request.urlopen(req, timeout=12) as r:
        return json.loads(r.read())


def lrclib_search(q):
    rows = lrclib_get("/search?q=" + urllib.parse.quote(q))
    out = [{"id": r["id"], "track": r.get("trackName") or r.get("name"), "artist": r.get("artistName"),
            "album": r.get("albumName"), "secs": int(r.get("duration") or 0), "synced": bool(r.get("syncedLyrics"))}
           for r in rows if not r.get("instrumental")]
    out.sort(key=lambda r: not r["synced"])                 # timed lyrics first
    return out[:15]


def parse_lrc(text):
    """'[01:02.34] words' -> [(62.34, 'words'), ...] in time order (lines with several stamps repeat)."""
    lines = []
    for raw in (text or "").splitlines():
        stamps = LRC_LINE.findall(raw)
        words = LRC_LINE.sub("", raw).strip()
        for m, s in stamps:
            lines.append((int(m) * 60 + float(s), words))
    return sorted(lines)


# "Clean words": these get stars on the ticker.
CLEAN_ANYWHERE = ["fuck", "shit", "bitch", "nigga", "nigger", "asshole", "jackass", "dumbass", "badass", "damn", "bullshit"]
CLEAN_START = ["cunt", "pussy", "bastard", "whore", "slut", "fag", "retard", "piss", "twat", "wank", "jizz", "skank", "dyke", "kike", "wetback"]
CLEAN_EXACT = ["ass", "asses", "hoe", "hoes", "dick", "dicks", "cock", "cocks", "cum", "cums", "cumming", "tits", "titties",
               "spic", "spics", "chink", "chinks"]
_CLEAN_RE = re.compile(r"\b(?:\w*(?:" + "|".join(CLEAN_ANYWHERE) + r")\w*|(?:" + "|".join(CLEAN_START) + r")\w*|(?:"
                       + "|".join(CLEAN_EXACT) + r"))\b", re.I)


def clean_words(text):
    """'what the fuck' -> 'what the f***' (keeps the first letter so you can still sing along)."""
    return _CLEAN_RE.sub(lambda m: m.group(0)[0] + "*" * (len(m.group(0)) - 1), text or "")


SYNC_FILE = os.path.join(HERE, "sync_log.json")     # how well karaoke lined up, song by song (for the weekly check)


class SyncLog:
    """Keeps score of how well the karaoke words lined up on every song: how the start was found, every
    correction the ticker made by itself (words heard, singing rhythm, music video), and every time someone had
    to fix it by hand (👆 Tap, Sooner/Later). Once a week it looks back over the songs, writes a report for the
    Music tab, and if the hand fixes keep pointing the same way it moves the words by that much for good."""

    def __init__(self):
        try:
            self.d = json.load(open(SYNC_FILE))
        except (OSError, ValueError):
            self.d = {"songs": [], "reports": [], "checked": 0}
        self.cur = None
        self.lock = threading.Lock()

    def save(self):
        try:
            tmp = SYNC_FILE + ".tmp"
            json.dump(self.d, open(tmp, "w"))
            os.replace(tmp, SYNC_FILE)
        except OSError:
            pass

    def begin(self, title, artist, mismatch=0):
        with self.lock:
            self._close()
            self.cur = {"title": title, "artist": artist, "at": time.time(), "source": "other", "start": "spotify",
                        "mismatch": mismatch, "auto": [], "hand": [], "restart": ""}

    def note(self, key, value):
        with self.lock:
            if self.cur is not None:
                self.cur[key] = value

    def event(self, kind, secs):
        """kind: words / rhythm / video (the ticker fixed it) or tap / nudge (someone fixed it by hand)."""
        with self.lock:
            if self.cur is None:
                return
            when = round(time.time() - self.cur["at"])
            (self.cur["hand"] if kind in ("tap", "nudge") else self.cur["auto"]).append([kind, round(float(secs), 2), when])
        if kind != "memory" and "SONGMEM" in globals():
            SONGMEM.note_fix(-float(secs))               # the song being learned gets lined up the same way

    def _close(self):
        c = self.cur
        self.cur = None
        if not c or time.time() - c["at"] < 40:          # skipped right away: says nothing about the timing
            return
        c["secs"] = round(time.time() - c["at"])
        self.d["songs"] = (self.d["songs"] + [c])[-600:]
        self.save()

    def report(self, days=7):
        since = time.time() - days * 86400
        songs = [s for s in self.d["songs"] if s["at"] >= since]
        n = len(songs)
        def share(f):
            return round(100 * sum(1 for s in songs if f(s)) / n) if n else 0
        hand_secs = [h[1] for s in songs for h in s["hand"]]
        auto_secs = [a[1] for s in songs for a in s["auto"]]
        by_src = {}
        for s in songs:
            b = by_src.setdefault(s["source"], [0, 0])
            b[0] += 1
            b[1] += 1 if s["hand"] else 0
        worst = sorted((s for s in songs if s["hand"]), key=lambda s: -sum(abs(h[1]) for h in s["hand"]))[:5]
        return {
            "days": days, "songs": n,
            "good": share(lambda s: not s["hand"] and not s["auto"]),          # lined up with no help at all
            "self_fixed": share(lambda s: not s["hand"] and s["auto"]),       # the ticker fixed it by itself
            "needed_you": share(lambda s: bool(s["hand"])),                   # someone had to tap / nudge
            "mic_start": share(lambda s: s["start"] == "mic"),
            "start_ignored": share(lambda s: s["start"] == "ignored"),
            "start_missed": share(lambda s: s["start"] == "missed"),
            "videos": share(lambda s: s["mismatch"]),
            "restart_seek": share(lambda s: s["restart"] == "seek"),
            "hand_median": round(sorted(hand_secs)[len(hand_secs) // 2], 2) if hand_secs else 0,
            "auto_median": round(sorted(auto_secs)[len(auto_secs) // 2], 2) if auto_secs else 0,
            "by_source": {k: {"songs": v[0], "needed_you": round(100 * v[1] / v[0])} for k, v in by_src.items()},
            "worst": [{"title": s["title"], "artist": s["artist"], "fixes": len(s["hand"]),
                       "secs": round(sum(h[1] for h in s["hand"]), 1)} for s in worst],
        }

    def weekly(self):
        """Once a week: write the report, and if the hand fixes lean the same way, fix that for good."""
        with self.lock:
            if time.time() - self.d.get("checked", 0) < 7 * 86400:
                return
            self.d["checked"] = time.time()
        r = self.report(7)
        r["at"] = time.strftime("%Y-%m-%d")
        r["change"] = ""
        since = time.time() - 7 * 86400
        # the first hand fix in each song is the honest one (later ones may undo an over-correction)
        first = [s["hand"][0][1] for s in self.d["songs"] if s["at"] >= since and s["hand"]]
        if len(first) >= 6:
            med = sorted(first)[len(first) // 2]
            same = sum(1 for x in first if x * med > 0) / len(first)
            if abs(med) >= 0.4 and same >= 0.7:
                step = max(-2.0, min(2.0, med * 0.7))      # move most of the way, never more than 2 s a week
                with KARAOKE.lock:
                    KARAOKE.offset = max(-5.0, min(5.0, KARAOKE.offset + step))
                SPOTIFY.cfg["karaoke_offset"] = KARAOKE.offset
                SPOTIFY.save()
                r["change"] = (f"Words now come {abs(step):.1f} s {'sooner' if step > 0 else 'later'} on every song: "
                               f"{round(same * 100)}% of the fixes last week went that way.")
        with self.lock:
            self.d["reports"] = (self.d.get("reports", []) + [r])[-12:]
            self.save()


SYNCLOG = SyncLog()


def synclog_loop():
    while True:
        time.sleep(3600)
        try:
            SYNCLOG.weekly()
        except Exception as e:
            print("sync report:", e)


class Karaoke:
    def __init__(self):
        self.lock = threading.Lock()
        self.clear()

    def clear(self):
        self.on, self.lines, self.title, self.artist, self.secs = False, [], "", "", 0
        self.t0, self.paused, self.err = None, None, ""
        self.offset = getattr(self, "offset", 0.0)
        self.start_delay = getattr(self, "start_delay", 0.0)    # seconds to hold the words at a new song (off unless picked)
        self.hold, self._song_at, self._last_pos, self._last_at = 0.0, time.time(), None, 0.0
        self.mic_wait, self.anchor = False, None        # waiting for the mic to hear the song start / it did, at this time
        self.mismatch = 0
        self.shift = 0.0                                 # this song only: how far the mic/words/tap moved it (videos)
        self.intro = None                                # a request coming up: who, song, and when it starts
        if abs(getattr(self, "offset", 0.0)) > 5:        # Sooner/Later is for speaker delay: never more than a few s
            self.offset = 0.0
        if "MIC" in globals():
            MIC.wide, MIC.pending = [], None
        self._mic_since = time.time() - 6

    def load(self, song_id):
        self.load_record(lrclib_get(f"/get/{int(song_id)}"))

    FIX_FILE = os.path.join(HERE, "song_fixes.json")      # songs you lined up with 👆 Tap: remembered for next time

    def fixes(self):
        try:
            return json.load(open(self.FIX_FILE))
        except (OSError, ValueError):
            return {}

    def song_key(self):
        return (self.title + "|" + self.artist).lower()

    def save_fix(self):
        d = self.fixes()
        if abs(self.shift) < 0.3:
            d.pop(self.song_key(), None)
        else:
            d[self.song_key()] = round(self.shift, 2)
        try:
            json.dump(d, open(self.FIX_FILE, "w"))
        except OSError:
            pass

    def load_record(self, r, track="", artist="", secs=0):
        """Words from an LRCLIB record (None = no words found for this song)."""
        r = r or {}
        new_song = bool(track or r)
        lines = parse_lrc(r.get("syncedLyrics"))
        if not lines:                                    # no timing: spread the plain words evenly over the song
            plain = [ln.strip() for ln in (r.get("plainLyrics") or "").splitlines() if ln.strip()]
            dur = float(r.get("duration") or 180)
            lines = [(dur * i / max(1, len(plain)), ln) for i, ln in enumerate(plain)]
        with self.lock:
            self.clear()
            self.on, self.lines = True, lines
            self.title = r.get("trackName") or track
            self.artist = r.get("artistName") or artist
            self.secs = int(r.get("duration") or secs or 0)
            # the words are timed to the album version: if what's playing is a different length (a music video,
            # live take, radio edit), say so, because the words won't line up all the way through
            self.mismatch = round(float(secs) - float(r["duration"])) if secs and r.get("duration") and abs(float(secs) - float(r["duration"])) > 4 else 0
            if new_song:
                SYNCLOG.begin(self.title, self.artist, self.mismatch)
                self.shift = float(self.fixes().get(self.song_key(), 0.0))   # tapped into line before: start lined up
                self.hold, self._song_at = float(self.start_delay), time.time()
                if "MIC" in globals() and MIC.ok and SPOTIFY.cfg.get("mic_sync", True) and SPOTIFY.follow:
                    self.mic_wait, self.hold = True, 0.0
                    MIC.state = "listening"
                    if not float(SPOTIFY.cfg.get("song_gap", 4)):   # no pause between songs: it may already have started
                        since = time.time() - 6
                        early = [t for t in MIC.onsets if t >= since]
                        if early:
                            self._anchor_at(early[-1])

    def _anchor_at(self, t):
        """The mic heard the song begin at time t: the words start from there (plus any Early/Late)."""
        sp = self._last_pos + (t - self._last_at) if self._last_pos is not None else None
        if sp is not None and abs(sp) > 1.5:
            # Spotify says the song was already 1.5+ s in (or not started) when the mic heard sound: what it heard
            # wasn't the song starting (talking, or the TV wouldn't jump back to the start). Trust Spotify instead.
            self.mic_wait = False
            MIC.state = "spotify"
            SYNCLOG.note("start", "ignored")
            MIC.last = {"at": time.strftime("%H:%M:%S", time.localtime(t)), "ahead": round(sp, 1), "song": self.title, "ignored": True}
            return
        self.t0, self.anchor, self.mic_wait, self.paused = t - self.offset, t, False, None
        SYNCLOG.note("start", "mic")
        MIC.state = "synced"
        MIC.last = {"at": time.strftime("%H:%M:%S", time.localtime(t)), "ahead": round(sp, 1) if sp is not None else None,
                    "song": self.title}

    def mic_onset(self, t):
        with self.lock:
            if self.mic_wait and t >= self._mic_since:
                self._anchor_at(t)

    def rearm_mic(self):
        """Play was just pressed after the pause between songs: the start the mic hears next is the real one."""
        with self.lock:
            if "MIC" in globals() and MIC.ok and SPOTIFY.cfg.get("mic_sync", True):
                self.mic_wait, self.anchor, self.t0, self.paused = True, None, time.time(), None
                self._song_at, self._mic_since = time.time(), time.time() - 0.3
                MIC.state = "listening"

    def sync(self, pos, playing):
        """Spotify says we're `pos` seconds in: line the words up (small drift is left alone so they don't jitter)."""
        with self.lock:
            now = time.time()
            if pos is None:
                self.paused = self.paused or now
                return
            if self.anchor is not None or self.mic_wait:         # mic sync: the mic's clock, not Spotify's
                sp_t0 = now - pos - self.offset - self.shift
                if not playing:
                    self.paused = self.paused or now
                elif self.paused:                                # picked back up after a pause
                    if self.t0 is not None:
                        self.t0 += now - self.paused
                    self.paused = None
                if self.mic_wait:
                    if now - self._song_at > 12:                 # never heard a clear start: back to Spotify's clock
                        self.mic_wait = False
                        MIC.state = "missed"
                        SYNCLOG.note("start", "missed")
                    else:
                        self.t0 = now                             # hold the words at the very start until the music begins
                        self._last_pos, self._last_at = pos, now
                        return
                elif self.t0 is not None and abs(sp_t0 - self.t0) > (8 if now - self._song_at < 20 else 3):
                    self.anchor = None                           # mic and Spotify disagree by seconds: follow Spotify again
                else:
                    self._last_pos, self._last_at = pos, now
                    return
            # new song: speakers/TVs often start the sound a few seconds after Spotify starts its clock, then
            # Spotify corrects itself (its position jumps back). Hold the words back until that happens.
            exp = self._last_pos + (now - self._last_at) if self._last_pos is not None and not self.paused else None
            if self.hold and exp is not None and pos < exp - 1.5:
                self.hold = 0.0                           # Spotify caught up with the real sound: no more holding
            if self.hold and now - self._song_at > 45:
                self.hold = 0.0                           # never corrected: stop holding (Early/Late still work)
            self._last_pos, self._last_at = pos, now
            want = now - pos - self.offset - self.shift + self.hold
            if self.t0 is None or abs(want - self.t0) > 0.35 or self.paused:
                self.t0 = want
            self.paused = None if playing else (self.paused or now)

    def act(self, action, val=0):
        with self.lock:
            now = time.time()
            if action == "go":
                self.t0, self.paused = now, None
            elif action == "pause" and self.t0 is not None and self.paused is None:
                self.paused = now
            elif action == "resume" and self.paused is not None:
                self.t0 += now - self.paused
                self.paused = None
            elif action == "nudge" and self.t0 is not None:
                SYNCLOG.event("nudge", float(val))
                self.t0 -= float(val)                     # +0.5 = words come sooner
                self.offset = max(-5.0, min(5.0, self.offset + float(val)))   # (remembered for later songs: speaker delay)
                if "SPOTIFY" in globals():
                    SPOTIFY.cfg["karaoke_offset"] = self.offset; SPOTIFY.save()
            elif action == "tapsync" and self.t0 is not None and self.lines:
                # "the singer just started THIS line": line its time up with right now, and keep that for later songs
                p = self.pos()
                j = self.next_index(p)
                if j is not None:
                    delta = self.lines[j][0] - p
                    SYNCLOG.event("tap", delta)
                    self.t0 -= delta
                    self.shift += delta                  # this song only (a video's intro shouldn't carry over)
                    self.hold = 0.0
                    self.save_fix()                      # ...but remembered for the next time this song plays
            elif action == "stop":
                self.clear()

    def pos(self):
        if self.t0 is None:
            return None
        return (self.paused or time.time()) - self.t0

    def view(self):
        with self.lock:
            p = self.pos()
            i = self.index(p)
            return {"on": self.on, "title": self.title, "artist": self.artist, "secs": self.secs,
                    "started": self.t0 is not None, "paused": self.paused is not None, "pos": p,
                    "sp_pos": (self._last_pos + (time.time() - self._last_at)) if self._last_pos is not None and not self.paused else self._last_pos,
                    "line": (clean_words if SPOTIFY.cfg.get("clean") else str)(self.lines[i][1] if i is not None and i >= 0 else ""),
                    "lines": len(self.lines),
                    "next_line": (lambda j: (clean_words if SPOTIFY.cfg.get("clean") else str)(self.lines[j][1]) if j is not None else "")(self.next_index(p) if p is not None else None),
                    "offset": round(self.offset, 2), "mismatch": self.mismatch, "start_delay": self.start_delay, "holding": round(self.hold, 1),
                    "spotify": SPOTIFY.status(), "pikaraoke": PIKARAOKE.status(),
                    "mic": (ENGINE.mic or MIC.status()) if ENGINE.live() else MIC.status(), "engine": ENGINE.status(), "ver": CODE_VER, "standin": STANDIN[0]}

    def next_index(self, p):
        """The line about to be sung (or the one that just started, within 1.5 s)."""
        for k, (t, words) in enumerate(self.lines):
            if words and t >= p - 1.5:
                return k
        return None

    def index(self, p):
        if p is None:
            return None
        i = -1
        for k, (t, _) in enumerate(self.lines):
            if t <= p:
                i = k
            else:
                break
        return i


KARAOKE = Karaoke()
KARAOKE_COLOR, KARAOKE_SUNG = (120, 210, 255), (255, 70, 200)


def draw_note(d, x, cy, h, color):
    """A little music note drawn with shapes (the LED fonts don't have a ♪ character)."""
    r = max(2, h // 4)
    stem_x = x + 2 * r - 1
    d.ellipse([x, cy + h / 2 - 2 * r, x + 2 * r, cy + h / 2], fill=color)            # the note head
    d.line([(stem_x, cy - h / 2), (stem_x, cy + h / 2 - r)], fill=color, width=max(1, h // 8))
    d.line([(stem_x, cy - h / 2), (stem_x + r + 1, cy - h / 2 + r + 1)], fill=color, width=max(1, h // 8))   # the flag
    return 2 * r + r + 2                                                              # width it took


def note_text(d, text, f, color, cx, cy, notes=(True, True)):
    """Centered text with a drawn note before and/or after it."""
    h = int(f.size * 0.8)
    tw = f.getlength(text)
    nw = h // 4 * 3 + 2
    gap = f.size // 2
    total = tw + (nw + gap) * sum(notes)
    x = cx - total / 2
    if notes[0]:
        draw_note(d, x, cy, h, color); x += nw + gap
    d.text((x, cy), text, font=f, fill=color, anchor="lm"); x += tw + gap
    if notes[1]:
        draw_note(d, x, cy, h, color)


INTRO_SECS = 6          # a request: how long to show "NEXT UP" and count down before the song starts


def intro_frame(it):
    """A requested song is next: say who's singing, the song, and count them in."""
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    left = max(0, it["until"] - time.time())
    num = str(int(math.ceil(left))) if left > 0.05 else "GO!"
    nf = font(44)
    nw = max(nf.getlength("GO!"), nf.getlength("8")) + 16
    d.text((W - nw / 2 - 4, ROWS // 2 + 2), num, font=nf, fill=KARAOKE_SUNG, anchor="mm")
    qw = draw_join_qr(img) + 8                         # scan to add your own song
    area = W - nw - 16 - qw
    cx = qw + 8 + area // 2
    who = f"{it['who'].upper()}, YOU'RE UP!"
    note_text(d, who, font(fit_size(who, area - 20, 22, lo=12)), KARAOKE_COLOR, cx, 13, (True, False))
    song = f"{it['track']}  ·  {it['artist']}"
    f = font(fit_size(song, area, 16, lo=10))
    d.text((cx, 34), song, font=f, fill=(220, 220, 220), anchor="mm")
    nxt = up_next_names()
    pkn = pk_next_info()
    if pkn and isinstance(pkn[2], int) and pkn[2] > 0:
        tail = f"THEN: {pkn[0] or pkn[1]}  ·  IN {pkn[2] // 60}:{pkn[2] % 60:02d}"
    else:
        tail = f"THEN: {nxt}" if nxt else "SCAN TO ADD A SONG  ·  ticker.local/play"
    f3 = font(fit_size(tail, area, 13, lo=9))
    d.text((cx, 54), tail, font=f3, fill=(0, 200, 255), anchor="mm")
    return img


def karaoke_frame():
    it = KARAOKE.intro
    if it and time.time() < it["until"] + 0.8:
        return intro_frame(it)
    with KARAOKE.lock:
        k = KARAOKE
        p, lines = k.pos(), k.lines
        img = Image.new("RGB", (W, ROWS))
        d = ImageDraw.Draw(img)
        # Top line: how long is left of the song first (Andrew, Dec 14: "put the song count down on ticker so we know
        # how much time's left"), then the song. Characters the LED font can't draw (emoji, symbols) came out as
        # boxes ("□□ : TAYLOR ..."): they're dropped.
        led = lambda t: re.sub(r"\s+", " ", re.sub(r"[^\x20-\x7E\u00A0-\u024F\u2018-\u201D\u00B7]", " ", t or "")).strip(" :-·|")
        song = "  ·  ".join(x for x in (led(k.title).upper(), led(k.artist).upper()) if x)
        if SPOTIFY.follow and SPOTIFY.singer:
            song = f"{led(SPOTIFY.singer).upper()} IS SINGING  ·  {song}"
        left = (k.secs - p) if (k.secs and p is not None) else None
        head = (f"{int(left // 60)}:{int(left % 60):02d} LEFT  ·  " if left is not None and left >= 0 else "") + song
        note_text(d, head, font(fit_size(head, W - 30, 12, lo=9)), (150, 150, 150), W // 2, 7, (True, False))
        if not lines and k.title:
            f, ln = wrap_fit("No words found for this one", W - 16, 30, start=24)
            draw_lines(d, ln, f, GRAY, W // 2, 34)
            return img
        if not k.title:
            f, ln = wrap_fit("Play a song on Spotify", W - 16, 30, start=24)
            draw_lines(d, ln, f, WHITE, W // 2, 34)
            return img
        if p is None and SPOTIFY.follow:
            f, ln = wrap_fit("GET READY…", W - 16, 30, start=26)
            draw_lines(d, ln, f, KARAOKE_SUNG, W // 2, 34)
            return img
        if p is None:
            f, ln = wrap_fit("Tap GO when the song starts", W - 16, 30, start=24)
            draw_lines(d, ln, f, WHITE, W // 2, 34)
            return img
        i = k.index(p)
        nxt_t = lines[i + 1][0] if i + 1 < len(lines) else None
        cur = lines[i][1] if i >= 0 else ""
        clean = clean_words if SPOTIFY.cfg.get("clean") else (lambda x: x)
        sung = [j for j, (_, t) in enumerate(lines) if t.strip()]      # lines with words, in order
        if i < 0 or not cur.strip():                           # before the first words, or an instrumental break
            wait = (nxt_t - p) if nxt_t is not None else 0
            if nxt_t is None:
                qw = draw_join_qr(img) + 8                 # song's over: who's next, and scan to add yours
                nxt = up_next_names()
                cx = qw + (W - qw) // 2
                note_text(d, "THE END", font(24), KARAOKE_SUNG, cx, 26)
                tail = f"UP NEXT: {nxt}" if nxt else "SCAN TO ADD A SONG  ·  ticker.local/play"
                d.text((cx, 52), tail, font=font(fit_size(tail, W - qw - 12, 14, lo=9)), fill=(0, 200, 255), anchor="mm")
            elif wait > 3:
                note_text(d, str(int(math.ceil(wait))), font(26), KARAOKE_COLOR, W // 2, 34)
                nxt = up_next_names()
                if nxt and wait > 6:                        # a long break: show who's coming up
                    t = f"UP NEXT: {nxt}"
                    d.text((W // 2, 57), t, font=font(fit_size(t, W - 20, 12, lo=9)), fill=(0, 200, 255), anchor="mm")
            else:                                              # nearly time: show the next two lines to get ready
                nxt_j = next((j for j in sung if j > i), None)
                if nxt_j is None:
                    centered(d, "GET READY…", font(22), KARAOKE_SUNG, cy=34)
                else:
                    pg = sung.index(nxt_j) // 2
                    pair = [clean(lines[j][1]) for j in sung[pg * 2:pg * 2 + 2]]
                    f = font(min(fit_size(t, W - 12, 24, lo=11) for t in pair))
                    for t, y in zip(pair, (27, 50) if len(pair) > 1 else (36,)):
                        d.text((W // 2, y), t, font=f, fill=(200, 200, 200), anchor="mm")
        else:
            # two lines at a time, karaoke style: sing the top one, then the bottom one, then the next two
            t_cur = lines[i][0]
            span = max(1.0, min((nxt_t or t_cur + 4) - t_cur, 8.0))
            frac = max(0.0, min(1.0, (p - t_cur) / (span * 0.9)))   # how far through the line we are
            pg = sung.index(i) // 2
            page = sung[pg * 2:pg * 2 + 2]
            texts = [clean(lines[j][1]) for j in page]
            f = font(min(fit_size(t, W - 12, 24, lo=11) for t in texts))
            ys = (27, 50) if len(page) > 1 else (36,)
            for j, t, y in zip(page, texts, ys):
                w = f.getlength(t)
                x = (W - w) / 2
                if j < i:                                      # already sung
                    d.text((x, y), t, font=f, fill=KARAOKE_SUNG, anchor="lm")
                elif j > i:                                    # coming up
                    d.text((x, y), t, font=f, fill=(200, 200, 200), anchor="lm")
                else:                                          # singing now: lights up as it goes
                    d.text((x, y), t, font=f, fill=KARAOKE_COLOR, anchor="lm")
                    if frac > 0:
                        layer = Image.new("RGB", (W, ROWS)); ImageDraw.Draw(layer).text((x, y), t, font=f, fill=KARAOKE_SUNG, anchor="lm")
                        mask = Image.new("L", (W, ROWS)); ImageDraw.Draw(mask).rectangle([0, 0, int(x + w * frac), ROWS], fill=255)
                        img.paste(layer, (0, 0), mask_text(layer, mask))
        if k.paused is not None:
            d.text((W - 4, 7), "PAUSED", font=font(11), fill=RED, anchor="rm")
        return img


def mask_text(layer, mask):
    """Only the lit pixels of the sung layer, inside the mask."""
    lit = layer.convert("L").point(lambda v: 255 if v > 30 else 0)
    return Image.composite(lit, Image.new("L", lit.size, 0), mask)


# ---------------------------------------------------------------------------------------------------------------
# Spotify: follow what's playing (song + how far in) so karaoke words stay in time by themselves

try:                                                        # which version is running (to tell if an update landed)
    CODE_VER = subprocess.run(["git", "-C", HERE, "log", "-1", "--format=%h %cd", "--date=format:%m-%d %H:%M"],
                              capture_output=True, text=True, timeout=5).stdout.strip()
except Exception:
    CODE_VER = ""
SPOTIFY_FILE = os.path.join(HERE, "spotify.json")
REQ_FILE = os.path.join(HERE, "requests.json")
PLAYS_FILE = os.path.join(HERE, "plays.json")       # every song played in the basement, for "Basement faves"


class Plays:
    """Counts songs that get played (for at least 40 s) so guests can see the basement's favorites and what's
    already been sung tonight."""

    def __init__(self):
        try:
            self.d = json.load(open(PLAYS_FILE))
        except (OSError, ValueError):
            self.d = {"songs": {}, "log": []}
        self.cur = None                                  # (id, started, who) of the song on now
        self.lock = threading.Lock()

    def save(self):
        try:
            tmp = PLAYS_FILE + ".tmp"
            json.dump(self.d, open(tmp, "w"))
            os.replace(tmp, PLAYS_FILE)
        except OSError:
            pass

    def seen(self, p, who):
        """Called whenever Spotify reports a song; counts it once it has played 40 s."""
        if not p:
            return
        with self.lock:
            if not self.cur or self.cur[0] != p["id"]:
                self.cur = [p["id"], time.time(), who, False]
            if not self.cur[3] and p["playing"] and p["pos"] >= 40:
                self.cur[3] = True
                song = self.d["songs"].setdefault(p["id"], {"track": p["track"], "artist": p["artist"], "n": 0})
                song["n"] += 1
                song["last"] = time.time()
                if who:
                    song["sung"] = song.get("sung", 0) + 1     # it was someone's karaoke request
                self.d["log"] = (self.d["log"] + [{"id": p["id"], "track": p["track"], "artist": p["artist"],
                                                   "who": who or "", "at": time.time()}])[-300:]
                if len(self.d["songs"]) > 3000:          # keep the file small: drop the one-offs
                    self.d["songs"] = {k: v for k, v in self.d["songs"].items() if v["n"] > 1}
                self.save()

    def hide(self, uri, on=True):
        """The owner takes a song off the Basement Top 10 (a wrong version, a joke pick). It keeps counting, just never listed."""
        k = str(uri or "")
        k = k[len("spotify:track:"):] if k.startswith("spotify:track:") else k   # karaoke PC songs are "pk:..." (a colon of their own)
        with self.lock:
            if k == "*":                                   # bring every hidden song back
                for v in self.d["songs"].values():
                    v.pop("hidden", None)
            elif k in self.d["songs"]:
                # the same song is often counted more than once (Spotify's copy, the karaoke PC's copy, another
                # release of it): take every copy off, or the next one just moves up into its place
                mine = self.d["songs"][k]
                for v in self.d["songs"].values():
                    if v is mine or self.copies(v, mine):
                        if on:
                            v["hidden"] = True
                        else:
                            v.pop("hidden", None)
            else:
                return False
            self.save()
            return True

    @staticmethod
    def same(v):
        """A song's name without the extras, to spot copies of it: 'Friends in Low Places - Remastered' by 'Garth Brooks; X'."""
        t = re.sub(r"[\(\[].*?[\)\]]|\s[-–]\s.*$|\bfeat\..*$|\bft\..*$", " ", str(v.get("track") or "").lower())
        a = re.split(r"[;,&]|\bfeat\b|\bft\b|\band\b", str(v.get("artist") or "").lower())[0]
        return re.sub(r"\W+", "", t) + "|" + re.sub(r"\W+", "", a)

    def hidden_count(self):
        with self.lock:
            return sum(1 for v in self.d["songs"].values() if v.get("hidden"))

    @classmethod
    def copies(cls, a, b):
        """True when two counted songs are the same song: same title, and the same first artist or one of them has no
        artist (the karaoke PC's copy of 'Sweet Caroline' often has none; Spotify's says Neil Diamond)."""
        ta, aa = cls.same(a).split("|")
        tb, ab = cls.same(b).split("|")
        if ta and ta == tb and (aa == ab or not aa or not ab):
            return True
        # the karaoke PC's file was named "Song - Artist", so its copy has the two the wrong way round:
        # "Morgan Wallen & Jelly Roll" by "Been By Now" is "Been By Now" by "Morgan Wallen"
        full = lambda v: re.sub(r"\W+", "", str(v.get("artist") or "").lower())
        swapped = lambda x, tx, y, ty, ay: bool(ay) and len(ty) >= 3 and full(x) == ty and (tx.startswith(ay) or ay.startswith(tx))
        return swapped(a, ta, b, tb, ab) or swapped(b, tb, a, ta, aa)

    def merged(self, count="n"):
        """Every song that isn't hidden, with its copies added together (Spotify's copy + the karaoke PC's copy + a
        remaster are one song to the people at the bar). Most played first. Call with the lock held."""
        out = []
        for k, v in sorted(self.d["songs"].items(), key=lambda kv: (not kv[1].get("artist"), -kv[1].get("n", 0))):
            if v.get("hidden"):
                continue
            m = next((x for x in out if self.copies(x, v)), None)
            if m:
                m["n"] += v.get("n", 0)
                m["sung"] += v.get("sung", 0)
                m["last"] = max(m["last"], v.get("last", 0))
            else:                                             # the copy with an artist comes first, so it names the row
                out.append({"key": k, "track": v["track"], "artist": v.get("artist", ""), "n": v.get("n", 0),
                            "sung": v.get("sung", 0), "last": v.get("last", 0)})
        return sorted(out, key=lambda x: (-x[count], -x["last"]))

    def faves(self, n=25):
        """The Top 10 / More faves: the songs picked the most climb the chart (Andrew, Dec 25: "if it's continued to
        be selected, move up the chart"); plays break ties, so songs nobody picked only fill in below."""
        with self.lock:
            m = sorted(self.merged(), key=lambda x: (-x["sung"], -x["n"], -x["last"]))
            return [{"uri": "spotify:track:" + x["key"], "track": x["track"], "artist": x["artist"], "n": x["n"], "sung": x["sung"]}
                    for x in m[:n]]

    def hits(self, n=75, least=30):
        """The basement's hits, for the karaoke PC's open mic ("Basement hits"): the songs played most here. A song
        counts when it has played at least twice or somebody asked for it; one-off songs (mostly the jukebox's own
        random picks) only fill the list up to `least` while there isn't much history yet. Most played first."""
        with self.lock:
            m = self.merged()
        real = [x for x in m if x["n"] >= 2 or x["sung"]]
        if len(real) < least:
            real += [x for x in m if x not in real][:least - len(real)]
        return [{"track": x["track"], "artist": x["artist"]} for x in real[:n]]

    def asked(self, n=25):
        """Songs guests have requested the most."""
        with self.lock:
            return [{"uri": "spotify:track:" + x["key"], "track": x["track"], "artist": x["artist"], "n": x["sung"]}
                    for x in self.merged("sung") if x["sung"]][:n]

    def recent(self, days=7):
        """Every song played in the last few days (newest first, each once) -- e.g. last weekend's karaoke night."""
        with self.lock:
            since, seen, out = time.time() - days * 86400, set(), []
            for e in reversed(self.d["log"]):
                if e["at"] > since and e["id"] not in seen:
                    seen.add(e["id"])
                    out.append({"uri": "spotify:track:" + e["id"], "track": e["track"], "artist": e["artist"]})
            return out

    def tonight(self):
        with self.lock:
            since = time.time() - 8 * 3600
            return [{"uri": "spotify:track:" + e["id"], "track": e["track"], "artist": e["artist"], "who": e["who"],
                     "at": time.strftime("%I:%M", time.localtime(e["at"])).lstrip("0")}
                    for e in reversed(self.d["log"]) if e["at"] > since]


PLAYS = Plays()          # client id + refresh token (kept out of git)
SPOTIFY_RETURN = "https://callis11.github.io/bar-ticker/spotify.html"
SPOTIFY_SCOPE = ("user-read-currently-playing user-read-playback-state user-modify-playback-state "
                 "user-top-read user-library-read playlist-read-private playlist-read-collaborative")   # the last four: read-only, so the
SPOTIFY_READ = "user-top-read"                           # karaoke PC can get the owner's own music ready (spotify_songs)
REQUESTS_EACH = 2        # songs one person can have waiting in the queue


class Spotify:
    def __init__(self):
        try:
            self.cfg = json.load(open(SPOTIFY_FILE))
        except (OSError, ValueError):
            self.cfg = {}
        self.token, self.token_until, self.pending = None, 0, {}
        self.follow, self.now, self.err, self.seen = False, None, "", ""
        self.requests, self.singer, self.sent = [], None, None   # waiting line (ours), who's singing, the one handed to Spotify
        self.peek_until = 0
        self.sung = {}                                   # songs each person has had tonight (for a fair order)
        self.held = None                                 # the device we paused between songs, until it plays again
        self.note = ("", 0.0)                            # a problem worth showing for a few minutes
        try:                                             # tonight's requests survive an update/restart
            j = json.load(open(REQ_FILE))
            if time.time() - j.get("at", 0) < 6 * 3600:
                self.requests, self.sent, self.sung = j.get("requests", []), j.get("sent"), j.get("sung", {})
        except (OSError, ValueError):
            pass
        self._req_saved = None
        self.auto_on, self.quiet_since = False, None       # sing-along started by itself / when the music stopped
        self.last_dev, self.last_music, self.filled_at = None, 0.0, 0.0   # keep-the-music-going
        self.idle_since = None
        self._genre_cache = {}
        self.mix = []                                    # the random mix that's playing (Spotify uris)
        self._skip_song, self._skip_votes = None, set()  # jukebox 👎 votes for the song that's on                           # when the music stopped (a request waiting starts after 15 s)

    def save_requests(self):
        snap = json.dumps({"requests": self.requests, "sent": self.sent, "sung": self.sung})
        if snap != self._req_saved:
            try:
                j = json.loads(snap); j["at"] = time.time()
                with open(REQ_FILE, "w") as fh:
                    json.dump(j, fh)
                self._req_saved = snap
            except OSError:
                pass

    def save(self):
        tmp = SPOTIFY_FILE + ".tmp"
        json.dump(self.cfg, open(tmp, "w"))
        os.replace(tmp, SPOTIFY_FILE)

    def status(self):
        return {"client_id": self.cfg.get("client_id", ""), "connected": bool(self.cfg.get("refresh")),
                "can_queue": "user-modify-playback-state" in self.cfg.get("scope", ""),
                "can_read": SPOTIFY_READ in self.cfg.get("scope", ""), "learned": len(self.cfg.get("lib_sent", [])),
                "requests": [dict({k: r[k] for k in ("who", "track", "artist", "uri")}, votes=len(r.get("votes", [])),
                                  voters=r.get("votes", []), next=bool(r.get("boost"))) for r in self.line()], "singer": self.singer,
                "skip_votes": len(self._skip_votes) if self._skip_song and self._skip_song == (self.now or {}).get("track") else 0,
                "skip_need": self.SKIP_VOTES,
                "follow": self.follow, "auto": bool(self.cfg.get("auto")), "song_gap": float(self.cfg.get("song_gap", 4)), "device_name": self.cfg.get("device_name", ""), "juke_on": self.cfg.get("juke_on", "tv"), "pc_name": self.pc_name(), "tv_addr": self.cfg.get("tv_addr", ""), "tv_hdmi": int(self.cfg.get("tv_hdmi", 1)), "tv_msg": TVCTL["msg"], "mode": self.cfg.get("mode", "karaoke"), "music_on": self.music_on(), "song_memory": self.cfg.get("song_memory", True), "fill": bool(self.cfg.get("fill", True)), "fill_kinds": self.cfg.get("fill_kinds", self.FILL_DEFAULT), "clean": bool(self.cfg.get("clean")), "now": self.now, "error": self.err or (self.note[0] if time.time() - self.note[1] < 180 else ""), "seen": self.seen, "return_url": SPOTIFY_RETURN}

    def login_url(self, client_id, home):
        import base64, hashlib
        self.cfg["client_id"] = client_id.strip()
        self.save()
        verifier = base64.urlsafe_b64encode(os.urandom(48)).rstrip(b"=").decode()
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        key = os.urandom(8).hex()
        self.pending[key] = verifier
        q = urllib.parse.urlencode({"client_id": self.cfg["client_id"], "response_type": "code", "redirect_uri": SPOTIFY_RETURN,
                                    "scope": SPOTIFY_SCOPE, "code_challenge_method": "S256", "code_challenge": challenge,
                                    "state": key + "|" + home})
        return "https://accounts.spotify.com/authorize?" + q

    def _token_call(self, form):
        req = urllib.request.Request("https://accounts.spotify.com/api/token", data=urllib.parse.urlencode(form).encode(),
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        with urllib.request.urlopen(req, timeout=12) as r:
            j = json.loads(r.read())
        self.token, self.token_until = j["access_token"], time.time() + int(j.get("expires_in", 3600)) - 60
        if j.get("refresh_token") or j.get("scope"):
            self.cfg["refresh"] = j.get("refresh_token") or self.cfg.get("refresh")
            if j.get("scope"):
                self.cfg["scope"] = j["scope"]
            self.save()

    def callback(self, code, state):
        key = (state or "").split("|")[0]
        verifier = self.pending.pop(key, None)
        if not verifier:
            raise ValueError("That login link is old. Tap Connect Spotify again.")
        self._token_call({"grant_type": "authorization_code", "code": code, "redirect_uri": SPOTIFY_RETURN,
                          "client_id": self.cfg.get("client_id", ""), "code_verifier": verifier})
        self.err = ""

    def disconnect(self):
        self.cfg.pop("refresh", None); self.save()
        self.token, self.follow, self.now = None, False, None

    def api(self, method, path, params=None, body=None):
        """Call Spotify's Web API as you. Returns the JSON (or {}), raises ValueError with a plain-English reason."""
        if not self.cfg.get("refresh"):
            raise ValueError("Spotify isn't connected")
        if not self.token or time.time() > self.token_until:
            self._token_call({"grant_type": "refresh_token", "refresh_token": self.cfg["refresh"], "client_id": self.cfg.get("client_id", "")})
        url = "https://api.spotify.com/v1" + path + ("?" + urllib.parse.urlencode(params) if params else "")
        data = json.dumps(body).encode() if body is not None else (b"" if method in ("POST", "PUT") else None)
        hdr = {"Authorization": "Bearer " + self.token}
        if body is not None:
            hdr["Content-Type"] = "application/json"
        req = urllib.request.Request(url, method=method, data=data, headers=hdr)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                body = r.read()
            try:                                           # play/pause/next/queue sometimes answer with plain text, not JSON
                return json.loads(body) if body.strip() else {}
            except ValueError:
                return {}
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise ValueError("Nothing's playing on the bar's Spotify. Start some music first.")
            if e.code == 403:
                raise ValueError("Spotify said no (reconnect Spotify on the Music tab, and it needs Premium)")
            raise ValueError(f"Spotify error {e.code}")

    def device(self):
        """The id of the speaker/TV Spotify is playing on, or None. Remembers it for keeping the music going."""
        try:
            j = self.api("GET", "/me/player")
            dev = ((j or {}).get("device") or {}).get("id")
            if dev:
                self.last_dev = dev
            return dev
        except Exception:
            return None

    FILL = {"newcountry": ["genre:country year:2022-2026", "genre:country year:2019-2026"],
            "country": ["genre:country", "genre:country year:2000-2018"],
            "oldcountry": ["genre:country year:1970-1999", "genre:classic-country"],
            "90s": ["year:1990-1999", "genre:pop year:1990-1999", "genre:rock year:1990-1999", "genre:r-n-b year:1990-1999"],
            "grunge": ["genre:grunge", "genre:grunge year:1990-1999", "genre:alt-rock year:1990-1999"],
            "rap": ["genre:hip-hop", "genre:hip-hop year:1995-2015", "genre:rap"],
            "2000s": ["year:2000-2009", "genre:pop year:2000-2009", "genre:rock year:2000-2009", "genre:hip-hop year:2000-2009"],
            "topcountry": [], "toppop": [], "tophiphop": [], "toprock": []}       # this week's charts (CHARTS), not a search
    # This week's top songs by style. Spotify won't let our kind of app read its own lists ("Hot Country", "Today's Top
    # Hits": closed to new apps since Nov 2024), so the songs come from Apple's chart (open to anyone) and are found on
    # Spotify one by one. Apple's genre numbers; rock is rock + alternative.
    CHARTS = {"topcountry": [6], "toppop": [14], "tophiphop": [18], "toprock": [21, 20]}

    def chart_uris(self, k, n):
        """n random songs from this week's top 60 in a style, as Spotify songs. Each song's Spotify match is kept, the
        chart itself for 6 hours."""
        cache = self.__dict__.setdefault("_charts", {})
        found = self.__dict__.setdefault("_chart_hits", {})
        top = cache.get(k)
        if not top or time.time() - top[0] > 6 * 3600:
            songs = []
            for gid in self.CHARTS[k]:
                try:
                    for e in chart_feed(gid)[:60]:
                        t = re.sub(r"\s*[\(\[](feat|ft|with)[^)\]]*[\)\]]", "", (e.get("im:name") or {}).get("label") or "", flags=re.I).strip()
                        a = ((e.get("im:artist") or {}).get("label") or "").strip()
                        if t and a:
                            songs.append((t, a))
                except Exception as ex:
                    print("jukebox chart:", k, ex, file=sys.stderr)
            if not songs:
                raise ValueError("couldn't read this week's chart")
            top = cache[k] = (time.time(), songs)
        out, no_swear = [], self.cfg.get("clean") or k in self.NO_SWEARING
        for t, a in random.sample(top[1], len(top[1])):
            if len(out) >= n:
                break
            key = (t.lower(), a.lower())
            if key not in found:
                first = re.split(r"\s*(?:,|&| and | feat\.?| ft\.?| x )\s*", a, maxsplit=1, flags=re.I)[0]
                j = self.api("GET", "/search", {"q": f'track:"{t}" artist:"{first}"', "type": "track", "limit": 1})
                hit = ((j.get("tracks") or {}).get("items") or [None])[0]
                found[key] = (hit["uri"], bool(hit.get("explicit"))) if hit and hit.get("uri") else None
            if found[key] and not (no_swear and found[key][1]) and found[key][0] not in out:
                out.append(found[key][0])
        return out
    FILL_DEFAULT = ["newcountry", "country", "oldcountry", "90s", "grunge", "rap"]
    NO_SWEARING = set()                                      # styles that skip explicit songs even when Clean words is off

    def music_on(self):
        """The Stop music button: while it's off, the ticker never starts music by itself."""
        return self.cfg.get("music_on", True) and self.cfg.get("mode") not in ("pikaraoke", "bluetooth")   # Karaoke night / Bluetooth: the ticker never starts music

    def bluetooth(self):
        """Bluetooth: the music comes from a phone through the amp. The ticker only reads what's playing."""
        return self.cfg.get("mode") == "bluetooth"

    def quiet(self):
        """Jukebox or Bluetooth: no karaoke words, just the music."""
        return self.cfg.get("mode") in ("jukebox", "bluetooth")

    def shows_song(self):
        """Is the song's name going on the ticker? Jukebox and Bluetooth: yes unless switched off. Otherwise only if asked."""
        v = PARTY.get("nowplaying")
        if self.quiet():
            return v is not False
        return bool(v)

    def plays_on(self):
        """Where Spotify should play: the TV, or the karaoke PC (jukebox only: Spotify Karaoke needs the TV,
        because that's what the PC listens to)."""
        if self.cfg.get("mode") == "jukebox" and self.cfg.get("juke_on") == "pc":
            return "pc"
        return "tv"

    def pc_name(self):
        return (self.cfg.get("pc_name") or "karaoke").strip().lower()

    def preferred(self):
        """The Spotify device to use right now (the TV or the karaoke PC), if it's online; else None (= whatever's on)."""
        want = self.plays_on()
        if time.time() - getattr(self, "_pref_at", 0) < 15 and getattr(self, "_pref_for", None) == want:
            return getattr(self, "_pref_id", None)
        dev = None
        try:
            ds = self.api("GET", "/me/player/devices").get("devices", [])
            pcn = self.pc_name()
            is_pc = lambda d: pcn and pcn in (d.get("name") or "").lower()
            if want == "pc":
                dev = next((d["id"] for d in ds if is_pc(d)), None)
            else:                                            # the TV: a Spotify device that says it's a TV
                dev = next((d["id"] for d in ds if not is_pc(d) and (d.get("type") or "").lower() == "tv"), None)
        except Exception:
            dev = getattr(self, "_pref_id", None)
        self._pref_at, self._pref_id, self._pref_for = time.time(), dev, want
        return dev

    def move_to(self, where):
        """Switch the jukebox between the TV and the karaoke PC; moves what's playing over if music is on."""
        self.cfg["juke_on"] = "pc" if where == "pc" else "tv"
        self._pref_at = 0
        self.save()
        if self.cfg.get("mode") != "jukebox" or not self.cfg.get("refresh"):
            return ""
        dev = self.preferred()
        if not dev:
            return ("Can't find the karaoke PC in Spotify: open Spotify on the PC and sign in" if where == "pc"
                    else "Can't find the TV in Spotify: open Spotify on the TV")
        try:
            p = self.playing()
            self.api("PUT", "/me/player", body={"device_ids": [dev], "play": bool(p and p.get("playing"))})
        except Exception as e:
            return "Couldn't move the music: " + str(e)[:60]
        return ""

    def active_device(self):
        """The speaker/TV Spotify is on right now, or None. Things the ticker starts by itself only use this,
        so it never wakes up (turns on) a TV that's off."""
        pref = self.preferred()
        if pref:
            return pref
        dev = self.device()                                      # what's playing right now (only an active device shows)
        if dev:
            return dev
        try:
            ds = self.api("GET", "/me/player/devices").get("devices", [])
        except Exception:
            return None
        return next((d["id"] for d in ds if d.get("is_active")), None)

    def fill(self, auto=True):
        """Nothing playing and nobody's asked for anything: start a handful of random songs."""
        dev = self.active_device() if auto else self.any_device()
        if auto and not dev:
            return False                                         # TV's off / nothing active: leave it alone
        kinds = [k for k in self.cfg.get("fill_kinds", self.FILL_DEFAULT) if k in self.FILL] or ["country"]
        per = max(3, 24 // len(kinds))                          # an even mix of every style picked
        uris = []
        for k in kinds:
            if k in self.CHARTS:
                try:
                    uris += [u for u in self.chart_uris(k, per) if u not in uris]
                except Exception as e:
                    print("jukebox chart:", k, e, file=sys.stderr)
                continue
            got = []
            for q in random.sample(self.FILL[k], min(2, len(self.FILL[k]))):
                j = self.api("GET", "/search", {"q": q, "type": "track", "limit": 10, "offset": random.randint(0, 200)})
                for t in (j.get("tracks") or {}).get("items", []):
                    no_swear = self.cfg.get("clean") or k in self.NO_SWEARING
                    if t.get("uri") and not (no_swear and t.get("explicit")) and t["uri"] not in uris and t["uri"] not in got:
                        got.append(t["uri"])
            random.shuffle(got)
            uris += got[:per]
        random.shuffle(uris)
        if not uris:
            raise ValueError("couldn't find songs")
        self.mix = uris[:30]                                     # remembered, so a song can be restarted with the rest after it
        self.api("PUT", "/me/player/play", {"device_id": dev} if dev else None, body={"uris": self.mix})
        self.filled_at = time.time()
        self.sent = None
        return True

    def resume(self, dev=None):
        """Start the music again after the pause between songs. Some TVs drop off as 'active' while paused,
        so name the device, try a few times, and as a last resort hand playback back to it."""
        dev = None if dev == "?" else dev
        last = None
        for i in range(4):
            try:
                self.api("PUT", "/me/player/play", {"device_id": dev} if dev else None)
                time.sleep(1.5)
                j = self.api("GET", "/me/player")
                if (j or {}).get("is_playing"):
                    return True
            except Exception as e:
                last = e
                time.sleep(1)
        if dev:
            try:
                self.api("PUT", "/me/player", body={"device_ids": [dev], "play": True})
                return True
            except Exception as e:
                last = e
        raise ValueError(str(last or "it stayed paused"))

    GENRES = {"country": "genre:country", "newcountry": "genre:country year:2022-2026", "rock": "genre:rock",
              "pop": "genre:pop year:2020-2026", "hiphop": "genre:hip-hop", "90s": "year:1990-1999", "2000s": "year:2000-2009",
              "80s": "year:1980-1989", "classic": "genre:classic-rock", "party": "genre:party"}

    def genre(self, key):
        """About 20 well-known songs in a style, from Spotify search (kept 15 minutes)."""
        q = self.GENRES.get(key)
        if not q:
            raise ValueError("Unknown style")
        hit = self._genre_cache.get(key)
        if hit and time.time() - hit[0] < 900:
            return hit[1]
        out, seen = [], set()
        for off in (0, 10):
            for r in self.search(q, offset=off):
                k = (r["track"].lower(), r["artist"].split(",")[0].lower())
                if k not in seen and not (self.cfg.get("clean") and r.get("explicit")):
                    seen.add(k); out.append(r)
        self._genre_cache[key] = (time.time(), out)
        return out

    def search(self, q, offset=0):
        j = self.api("GET", "/search", {"q": q, "type": "track", "limit": 10, "offset": offset})
        return [{"uri": t["uri"], "id": t["id"], "track": t["name"], "artist": ", ".join(a["name"] for a in t.get("artists", [])),
                 "secs": int(t.get("duration_ms", 0) / 1000), "explicit": bool(t.get("explicit")),
                 "art": ((t.get("album") or {}).get("images") or [{}])[-1].get("url", "")}
                for t in (j.get("tracks") or {}).get("items", [])]

    def request(self, who, uri, track, artist, host=False):
        who = " ".join(str(who or "").split())[:14]
        if not who:
            raise ValueError("Put your name in first")
        if not str(uri).startswith("spotify:track:"):
            raise ValueError("Pick a song from the list")
        waiting = self.line()
        if not host and len([r for r in waiting if r["who"].lower() == who.lower()]) >= REQUESTS_EACH:   # the owner's app: no limit
            raise ValueError(f"You've got {REQUESTS_EACH} songs waiting. " + ("Wait for those to play first!" if self.jukebox() else "Sing those first!"))
        if any(r["uri"] == uri for r in waiting):
            raise ValueError("That one's already in line")
        if not self.sent and not self.now and not self.requests:
            self.api("GET", "/me/player")                # nothing playing at all: say so now, not later
        self.requests.append({"who": who, "uri": uri, "id": uri.split(":")[-1], "track": str(track)[:80],
                              "artist": str(artist)[:80], "at": time.time(), "votes": [who.lower()]})
        if not self.jukebox():
            self.follow = True                           # karaoke: the words come up when it plays
        # (not handed to Spotify's queue any more: the ticker starts each request itself when it's their turn)

    def host_edit(self, uri, what):
        """From the owner's Music tab: ✕ take a request out, or ⬆ make it play next."""
        r = next((r for r in self.requests if r["uri"] == uri), None)
        if not r:
            raise ValueError("That song isn't in line any more")
        if what == "remove":
            self.requests.remove(r)
        elif what == "next":
            r["boost"] = time.time()

    def unpick(self, who, uri):
        """A guest takes back a song they asked for themselves (the Bar Night page's ✕ Remove)."""
        who = str(who or "").strip().lower()
        r = next((r for r in self.requests if r["uri"] == uri), None)
        if not r:
            raise ValueError("That song isn't in line any more")
        if not who or str(r.get("who") or "").strip().lower() != who:
            raise ValueError("You can only take out your own songs")
        self.requests.remove(r)

    def vote(self, who, uri):
        """Jukebox: a guest's 👍 on a song in line (once each; tap again to take it back)."""
        who = " ".join(str(who or "").split())[:14].lower()
        r = next((r for r in self.requests if r["uri"] == uri), None)
        if not who or not r:
            raise ValueError("That song isn't in line any more")
        v = r.setdefault("votes", [])
        v.remove(who) if who in v else v.append(who)

    SKIP_VOTES = 3                                       # jukebox: this many 👎 skips the song that's on

    def vote_skip(self, who):
        who = " ".join(str(who or "").split())[:14].lower()
        cur = (self.now or {}).get("track")
        if not who or not cur:
            raise ValueError("Nothing's playing")
        if getattr(self, "_skip_song", None) != cur:
            self._skip_song, self._skip_votes = cur, set()
        self._skip_votes.add(who)
        if len(self._skip_votes) >= self.SKIP_VOTES:
            self._skip_votes = set()
            self.skip_soon()
            return True
        return False

    def fair(self, avoid=None):
        """The waiting line in a fair order: everyone's 1st song before anyone's 2nd, never the same person twice in a row.
        Whoever is singing now (or already handed to Spotify) counts as having had a turn."""
        boosted = sorted((r for r in self.requests if r.get("boost")), key=lambda r: -r["boost"])   # host said "play next"
        pool, out, last = [r for r in self.requests if not r.get("boost")], list(boosted), (avoid or "").lower()
        taken = dict(self.sung)
        if self.sent:
            k = self.sent["who"].lower(); taken[k] = taken.get(k, 0) + 1
        for r in boosted:
            last = r["who"].lower(); taken[last] = taken.get(last, 0) + 1
        juke = self.jukebox()
        while pool:
            ok = [r for r in pool if r["who"].lower() != last] or pool
            r = min(ok, key=lambda r: (-len(r.get("votes", [])) if juke else 0, taken.get(r["who"].lower(), 0), r["at"]))
            pool.remove(r); out.append(r)
            last = r["who"].lower(); taken[last] = taken.get(last, 0) + 1
        return out

    def line(self):
        """Everyone still waiting, in the order they'll go. (The ticker starts each request itself now, so the
        last one sent is the song that's on, not someone waiting.)"""
        return self.fair(self.sent["who"] if self.sent else self.singer)

    def pump(self):
        """Hand Spotify one request at a time (Spotify's queue can't be reordered, so ours does the ordering)."""
        if self.sent or not self.requests:
            return
        nxt = self.fair(self.singer)[0]
        self.api("POST", "/me/player/queue", {"uri": nxt["uri"]})
        self.requests.remove(nxt)
        self.sent = dict(nxt, sent_at=time.time())

    def jukebox(self):
        """Jukebox mode: requests just play, one after another; no countdown, no words, the ticker keeps its scores."""
        return self.cfg.get("mode") == "jukebox"

    def device_for(self, kind):
        """Name That Tune: the Spotify device to play on. kind 'tv' = the TV, 'pc' = the karaoke PC, anything else = whatever is
        playing. Returns (id, name), or (None, None) when that device isn't listed (then it plays where Spotify already is)."""
        if kind not in ("tv", "pc"):
            return None, None
        try:
            ds = self.api("GET", "/me/player/devices").get("devices", [])
        except Exception:
            return None, None
        def is_pc(d): return d.get("type") == "Computer"
        def is_tv(d): return d.get("type") in ("TV", "CastVideo", "GameConsole", "STB", "AVR", "AudioDongle") or \
            bool(re.search(r"\b(tv|vizio|roku|samsung|lg|sony|chromecast|fire|bravia|tcl|hisense)\b", d.get("name", ""), re.I))
        pick = next((d for d in ds if (is_pc(d) if kind == "pc" else is_tv(d) and not is_pc(d))), None)
        return (pick["id"], pick["name"]) if pick else (None, None)

    def any_device(self):
        """The TV even when Spotify has dropped it as 'active' (paused a while): playing, remembered, or listed."""
        dev = self.preferred() or self.device() or self.last_dev
        if not dev:
            try:
                ds = self.api("GET", "/me/player/devices").get("devices", [])
                dev = next((d["id"] for d in ds if d.get("is_active")), ds[0]["id"] if ds else None)
                self.last_dev = dev or self.last_dev
            except Exception:
                dev = None
        return dev

    def play_now(self, req, auto=False):
        """Start a request straight away on the TV (instead of waiting in Spotify's queue). When the ticker does
        it by itself (auto), only on a TV that's already on."""
        dev = self.active_device() if auto else self.any_device()
        if auto and not dev:
            return False
        self.api("PUT", "/me/player/play", {"device_id": dev} if dev else None, body={"uris": [req["uri"]]})
        if req in self.requests:
            self.requests.remove(req)
        self.sent = dict(req, sent_at=time.time())
        return True

    def spotify_queue(self, n=5):
        """What Spotify itself will play next (songs added in the Spotify app, the rest of the mix). Kept 10 s."""
        hit = getattr(self, "_q_cache", None)
        if hit and time.time() - hit[0] < 10:
            return hit[1]
        out = []
        try:
            j = self.api("GET", "/me/player/queue")
            for t in (j.get("queue") or [])[:n]:
                if t and t.get("type") == "track":
                    out.append({"track": t.get("name", ""), "artist": ", ".join(a["name"] for a in t.get("artists", []))})
        except Exception:
            pass
        self._q_cache = (time.time(), out)
        return out

    def skip_soon(self):
        """Skip in the background, so the phone hears back right away (finding a new mix can take a few seconds)."""
        if getattr(self, "_skipping", False):
            return                                          # a second tap while it's still working: ignore
        self._skipping = True
        def go():
            try:
                self.skip()
            except Exception as e:
                self.note = ("Skip didn't work: " + str(e)[:60], time.time())
            finally:
                self._skipping = False
        threading.Thread(target=go, daemon=True).start()

    def skip(self):
        """Skip: if someone's waiting in line and their song isn't in Spotify's queue yet, play it right now;
        otherwise go to the next song in Spotify's queue."""
        if self.requests:
            self.play_now(self.fair(self.singer)[0])
            return
        before = self.playing()
        dev = self.any_device()
        try:
            self.api("POST", "/me/player/next", {"device_id": dev} if dev else None)
        except ValueError:
            pass
        time.sleep(1.5)
        after = self.playing()
        if not after or not after["playing"] or (before and after["id"] == before["id"]):
            self.fill(auto=False)                                # nothing after it: start the random mix

    def playing(self):
        """(track, artist, album, secs, position, is_playing) for what's on Spotify now, or None."""
        if not self.cfg.get("refresh"):
            return None
        if not self.token or time.time() > self.token_until:
            self._token_call({"grant_type": "refresh_token", "refresh_token": self.cfg["refresh"], "client_id": self.cfg.get("client_id", "")})
        t0 = time.time()
        req = urllib.request.Request("https://api.spotify.com/v1/me/player/currently-playing", headers={"Authorization": "Bearer " + self.token})
        try:
            with urllib.request.urlopen(req, timeout=8) as r:
                body = r.read()
                if r.status == 204 or not body.strip():
                    self.seen = "Spotify says nothing is playing on this account"
                    return None
                j = json.loads(body)
        except urllib.error.HTTPError as e:
            msg = {401: "Spotify login expired. Tap Connect again.",
                   403: "Spotify refused (the account needs Premium, and must be the one that made the app)",
                   429: "Spotify says slow down. Trying again shortly."}.get(e.code, f"Spotify error {e.code}")
            raise ValueError(msg)
        it = j.get("item") or {}
        if not it or it.get("type") != "track":
            self.seen = "Spotify is playing something that isn't a song (ad, podcast or private session)"
            return None
        self.seen = ""
        half = (time.time() - t0) / 2                      # the position was read about halfway through the call
        return {"id": it["id"], "track": it["name"], "artist": ", ".join(a["name"] for a in it.get("artists", [])),
                "album": (it.get("album") or {}).get("name", ""), "secs": it.get("duration_ms", 0) / 1000,
                "pos": (j.get("progress_ms") or 0) / 1000 + half, "playing": bool(j.get("is_playing")), "at": time.time(),
                "uri": it.get("uri", ""), "ctx": (j.get("context") or {}).get("uri", "")}

    def restart(self, p, dev=None):
        """Start the song that's on from 0:00 for real. A plain 'seek to 0' is ignored by some TV apps, which left
        the words seconds behind on songs that weren't requests. Playing it again (keeping its playlist or the
        rest of the random mix after it) always starts at the top."""
        body = {"position_ms": 0}
        if p.get("ctx") and not p["ctx"].startswith("spotify:artist"):
            body.update(context_uri=p["ctx"], offset={"uri": p["uri"]})
        elif p.get("uri") in self.mix:
            body["uris"] = self.mix[self.mix.index(p["uri"]):]
        else:
            body["uris"] = [p["uri"]]
        self.api("PUT", "/me/player/play", {"device_id": dev} if dev else None, body=body)


SPOTIFY = Spotify()
KARAOKE.start_delay = float(SPOTIFY.cfg.get("start_delay", 0))
KARAOKE.offset = max(-5.0, min(5.0, float(SPOTIFY.cfg.get("karaoke_offset", 0))))   # speaker delay, kept between restarts

# ---------------------------------------------------------------------------------------------------------------
# Mic sync: a little USB mic taped to the TV speaker hears when each song really starts, and the karaoke words
# line up with the sound instead of Spotify's clock (which runs a few seconds ahead at the start of a song).

try:
    import audioop                                     # fast loudness (Python 3.12 and older)
except ImportError:
    audioop = None
from collections import deque


def _voice(buf):
    """Loudness of the changes in the sound (cuts the bass thump, keeps voices): rms of sample-to-sample differences."""
    if audioop:
        return audioop.rms(audioop.add(buf[2:], audioop.mul(buf[:-2], 2, -1), 2), 2)
    import array
    a = array.array("h", buf)
    return int(math.sqrt(sum((a[i] - a[i - 1]) ** 2 for i in range(1, len(a))) / max(1, len(a) - 1)))


def _rms(buf):
    if audioop:
        return audioop.rms(buf, 2)
    import array
    a = array.array("h", buf)
    return int(math.sqrt(sum(x * x for x in a) / max(1, len(a))))


class Mic:
    RATE, FRAME = 16000, 320                           # 20 ms frames

    def __init__(self):
        self.ok, self.device, self.card, self.err = False, None, None, ""
        self.level, self.hist, self.onsets = -90.0, deque(maxlen=250), deque(maxlen=30)   # 5 s of loudness
        self.music = deque(maxlen=30)                   # the music's loudness, once a second, for the last 30 s
        self.env = deque(maxlen=2500)                   # (time, voice loudness in dB) every 20 ms, last 50 s
        self.wide = []                                  # music videos: big-shift reads waiting to agree
        self.drift = None                               # the last in-song nudge
        self.pending = None                             # a nudge it saw once, waiting to see it again
        self.last = None                                # the last sync: when, and how far Spotify was off
        self.state = "idle"                             # listening (for a song to start) / synced / missed

    @staticmethod
    def find():
        """The USB mic's ALSA card, from `arecord -l` ("card 2: Device [USB PnP Sound Device]...").
        On the Windows karaoke PC: the line-in box's name, from ffmpeg's list of recording devices."""
        if os.name == "nt":
            try:
                out = subprocess.run([ENGINE_FFMPEG, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                                     capture_output=True, text=True, errors="replace", timeout=15).stderr
            except (OSError, subprocess.SubprocessError):
                return None, None
            names = re.findall(r'"([^"]+)"\s*\(audio\)', out)
            for pat in (r"codec|uca|ufo|line", r"usb", r"."):
                for n in names:
                    if re.search(pat, n, re.I):
                        return n, None
            return None, None
        try:
            out = subprocess.run(["arecord", "-l"], capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            return None, None
        cards = re.findall(r"^card (\d+): (.+)$", out, re.M)
        for n, name in cards:                         # a line-in box wired to the TV beats the mic: prefer it
            if re.search(r"codec|uca|line|capture", name, re.I):
                return f"plughw:{n},0", n
        for n, name in cards:
            if re.search(r"usb|device|mic", name, re.I):
                return f"plughw:{n},0", n
        return (f"plughw:{cards[0][0]},0", cards[0][0]) if cards else (None, None)

    def set_gain(self, pct):
        if self.card is None or os.name == "nt":
            return
        for ctl_name in ("Mic", "Capture"):
            try:
                subprocess.run(["amixer", "-c", str(self.card), "sset", ctl_name, f"{int(pct)}%"], capture_output=True, timeout=5)
            except (OSError, subprocess.SubprocessError):
                pass

    def status(self):
        return {"ok": self.ok, "device": self.device, "level": round(self.level, 1), "err": self.err, "state": self.state,
                "drift": self.drift, "words": WORDS.status(), "memory": dict(SONGMEM.status, known=SONGMEM.known()),
                "offset": round(KARAOKE.offset, 1),
                "sync": bool(SPOTIFY.cfg.get("mic_sync", True)), "gain": int(SPOTIFY.cfg.get("mic_gain", 40)), "last": self.last}

    def run(self):
        while True:
            dev, card = self.find()
            if not dev:
                self.ok, self.err = False, "No mic plugged in"
                time.sleep(10)
                continue
            self.device, self.card = dev, card
            self.set_gain(SPOTIFY.cfg.get("mic_gain", 40))
            try:
                cmd = ([ENGINE_FFMPEG, "-hide_banner", "-loglevel", "error", "-f", "dshow", "-audio_buffer_size", "40",
                        "-i", "audio=" + dev, "-ac", "1", "-ar", str(self.RATE), "-f", "s16le", "-"] if os.name == "nt" else
                       ["arecord", "-q", "-D", dev, "-f", "S16_LE", "-r", str(self.RATE), "-c", "1", "-t", "raw"])
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            except OSError as e:
                self.ok, self.err = False, f"Can't open the mic ({e})"
                time.sleep(10)
                continue
            self.ok, self.err = True, ""
            quiet_t, loud_n, loud_at = 0.0, 0, 0.0
            while True:
                buf = proc.stdout.read(self.FRAME * 2)
                if not buf or len(buf) < self.FRAME * 2:
                    break
                t = time.time()
                if WORDS.want:
                    WORDS.feed(t, buf)
                r = _rms(buf)
                self.level = 20 * math.log10(max(r, 1) / 32768)
                vdb = 20 * math.log10(max(_voice(buf), 1))
                self.env.append((t, vdb))
                if KARAOKE.on:                                    # song memory: what this song sounds like
                    SONGMEM.add(t, self.level, vdb, 20 * math.log10(max(_band_low(buf), 1)))
                self.hist.append(r)
                if len(self.hist) % 50 == 0:                      # once a second: how loud the music runs
                    srt = sorted(self.hist)
                    self.music.append(srt[int(len(srt) * 0.8)])
                ref = max(self.music) if self.music else 3000     # loud parts of the songs, last 30 s
                quiet_thr, loud_thr = max(ref * 0.15, 60), max(ref * 0.4, 300)
                if r < quiet_thr:
                    quiet_t += 0.02
                    loud_n = 0
                elif r > loud_thr:
                    if loud_n == 0:
                        loud_at = t - 0.02
                    loud_n += 1
                    if loud_n == 3 and quiet_t >= 0.3:           # silence, then sound: a song just started
                        self.onsets.append(loud_at)
                        KARAOKE.mic_onset(loud_at)
                    if loud_n >= 3:
                        quiet_t = 0.0
                else:
                    loud_n = 0
            proc.kill()
            self.ok, self.err = False, (proc.stderr.read().decode(errors="ignore")[:120] or "The mic stopped")
            time.sleep(3)


MIC = Mic()


VOSK_URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
VOSK_DIR = os.path.join(HERE, "vosk-model")


def _wordlist(text):
    return re.findall(r"[a-z']+", text.lower().replace("’", "'"))


class Words:
    """Listens for the actual words through the mic (like auto closed captions), using Vosk, a free offline
    speech recognizer, limited to the words of the song that's on. When it hears a run of words from the lyrics,
    it knows which line is being sung right now and moves the ticker's words there: works for music videos,
    long intros, cuts and live versions."""

    def __init__(self):
        self.want = False                      # feed audio only while karaoke is following a song
        self.state = "off"                     # off / installing / downloading / ready / error
        self.err = ""
        self.q = deque(maxlen=600)             # (time, 20 ms of audio) waiting for the recognizer
        self.heard = deque(maxlen=80)          # (time, word) recognized
        self.model = None
        self.rec = None
        self.song = None                       # (title, number of lines) the recognizer is set up for
        self.samples = 0
        self.t_start = None                    # wall time of the first sample fed to this recognizer
        self.fix = None                        # the last move it made
        self.fixed_at = 0.0
        self.last_seen = ""                    # the last few words it heard, for the phone

    def feed(self, t, buf):
        self.q.append((t, buf))

    def status(self):
        return {"state": self.state, "err": self.err, "heard": self.last_seen, "fix": self.fix}

    # ---- getting Vosk and its English model onto the Pi (once, ~40 MB) ----
    def setup(self):
        try:
            import vosk                                                      # noqa: F401
        except ImportError:
            self.state = "installing"
            for extra in (["--user", "--break-system-packages"], ["--user"], ["--break-system-packages"], []):
                r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "vosk"] + extra, capture_output=True, text=True)
                if r.returncode == 0:
                    break
            import site, importlib
            try:
                sys.path.append(site.getusersitepackages())
            except Exception:
                pass
            importlib.invalidate_caches()
            import vosk                                                      # noqa: F401
        if not os.path.isdir(VOSK_DIR):
            self.state = "downloading"
            import zipfile
            tmp = VOSK_DIR + ".zip"
            urllib.request.urlretrieve(VOSK_URL, tmp)
            with zipfile.ZipFile(tmp) as z:
                top = z.namelist()[0].split("/")[0]
                z.extractall(HERE)
            os.rename(os.path.join(HERE, top), VOSK_DIR)
            os.remove(tmp)
        import vosk
        vosk.SetLogLevel(-1)
        self.model = vosk.Model(VOSK_DIR)
        self.state = "ready"

    def new_recognizer(self, lines):
        import vosk
        vocab = sorted({w for _, words in lines for w in _wordlist(words)})
        self.rec = vosk.KaldiRecognizer(self.model, Mic.RATE, json.dumps(vocab + ["[unk]"]))
        self.rec.SetWords(True)
        self.samples, self.t_start = 0, None
        self.heard.clear()
        self.q.clear()

    def take(self, res):
        try:
            j = json.loads(res)
        except ValueError:
            return
        got = [(self.t_start + w["start"], w["word"]) for w in j.get("result", [])
               if w.get("word") != "[unk]" and w.get("conf", 1) >= 0.5]
        if got:
            self.heard.extend(got)
            self.last_seen = " ".join(w for _, w in list(self.heard)[-6:])

    def step(self):
        """Run the waiting audio through the recognizer. Returns how many 20 ms frames it handled."""
        n = 0
        while self.q:
            t, buf = self.q.popleft()
            if self.t_start is None:
                self.t_start = t
            before = self.samples
            self.samples += len(buf) // 2
            if self.rec.AcceptWaveform(buf):
                self.take(self.rec.Result())
            elif self.samples // (Mic.RATE * 5) != before // (Mic.RATE * 5):   # music never goes quiet: close every 5 s
                self.take(self.rec.FinalResult())
            n += 1
        return n

    # ---- where are we? ----
    @staticmethod
    def positions(lines):
        """Every lyric word with roughly when in the song it's sung (album timing)."""
        out = []
        for i, (lt, words) in enumerate(lines):
            ws = _wordlist(words)
            if not ws:
                continue
            nxt = next((lines[j][0] for j in range(i + 1, len(lines))), lt + 4)
            span = min(max(nxt - lt, 1.0), 6.0) * 0.85
            for j, w in enumerate(ws):
                out.append((lt + span * j / len(ws), w, i, j))
        return out

    def locate(self, lines, t0, now):
        """Best guess at the shift (seconds to add to t0) that makes the words heard line up with the lyrics.
        Pairs of words heard in a row are matched to pairs in the lyrics; each match votes for a shift."""
        heard = [(t, w) for t, w in self.heard if now - 40 < t]
        if len(heard) < 4:
            return None
        pos = self.positions(lines)
        pairs = {}
        for k in range(len(pos) - 1):
            pairs.setdefault((pos[k][1], pos[k + 1][1]), []).append(pos[k][0])
        votes = {}
        for k in range(len(heard) - 1):
            (ta, wa), (tb, wb) = heard[k], heard[k + 1]
            if tb - ta > 2.5:
                continue
            cands = pairs.get((wa, wb), [])
            if not cands or len(cands) > 6:                                # "oh oh": too common to help
                continue
            weight = 1.0 / len(cands)
            for at in cands:
                shift = round(((ta - at) - t0) * 2) / 2                     # half-second bins
                for b, f in ((shift - 0.5, 0.5), (shift, 1.0), (shift + 0.5, 0.5)):
                    votes[b] = votes.get(b, 0) + weight * f
        if not votes:
            return None
        top = max(votes.values())
        if top < 2.5:                                                      # needs about three matched pairs
            return None
        near = [b for b, v in votes.items() if v >= top * 0.85]
        best = min(near, key=abs)                                          # chorus repeats: the smallest move
        rival = max([v for b, v in votes.items() if abs(b - best) > 3] or [0])
        if rival > votes[best] * 0.8 and abs(best) > 3:
            return None                                                    # two places fit about as well: wait
        tot = sum(votes.get(best + d, 0) for d in (-0.5, 0, 0.5))
        fine = sum((best + d) * votes.get(best + d, 0) for d in (-0.5, 0, 0.5)) / tot
        return fine, votes[best]

    def check(self, now=None):
        """Move the words if what it heard says they're off."""
        k = KARAOKE
        now = now or time.time()
        if now - self.fixed_at < 6 or time.time() < SONGMEM.locked_until:
            return                                       # (song memory has it: it's more exact than words)
        with k.lock:
            t0, lines, paused = k.t0, list(k.lines), k.paused
        if paused:
            return
        base = t0 if t0 is not None else now                               # still waiting for the start: words can start it
        found = self.locate(lines, base, now)
        if not found:
            return
        shift, score = found
        if abs(shift) < 0.6 and t0 is not None:
            return
        with k.lock:
            if k.t0 is None:
                k.t0, k.anchor, k.mic_wait = base + shift, now, False
                MIC.state = "synced"
            else:
                k.t0 += shift
                k.shift -= shift
        self.fixed_at = now
        self.fix = {"at": time.strftime("%H:%M:%S", time.localtime(now)), "secs": round(shift, 1)}
        SYNCLOG.event("words", -shift)
        self.heard.clear()                                                 # start fresh from the new timing

    def run(self):
        while True:
            try:
                self._run()
            except Exception as e:
                self.err, self.want, self.song = f"Word listening hiccup ({str(e)[:60]})", False, None
                print("words:", repr(e), flush=True)
                time.sleep(5)

    def _run(self):
        while True:
            k = KARAOKE
            self.want = bool(MIC.ok and SPOTIFY.cfg.get("words_sync", True) and SPOTIFY.follow and k.on and k.lines)
            if not self.want:
                self.q.clear()
                time.sleep(1)
                continue
            if self.model is None:
                try:
                    self.setup()
                except Exception as e:
                    self.state, self.err, self.want = "error", f"Couldn't set up word listening ({str(e)[:60]})", False
                    time.sleep(300)
                    continue
            key = (k.title, len(k.lines))
            if key != self.song:
                self.song = key
                self.new_recognizer(list(k.lines))
                self.fix, self.fixed_at = None, 0.0
            if not self.step():
                time.sleep(0.2)
            self.check()


WORDS = Words()


SONGMEM_DIR = os.path.join(HERE, "song_memory")      # what each song sounds like, learned on the TV line


def _band_low(buf):
    """Loudness of the low end (bass, kick, low voice): the 20 ms of sound squeezed down to 2 kHz."""
    try:
        low, _ = audioop.ratecv(buf, 2, 1, Mic.RATE, 2000, None)
        return _rms(low)
    except Exception:
        return 1


class SongMemory:
    """Learns what each song sounds like, then always knows where it is in it.

    The first time a song plays through the TV line, the ticker saves its sound pattern (overall loudness, the
    bright part where the singing is, and the bass) ten times a second, lined up with where the words were. If
    someone taps 👆 during that song, the pattern is lined up to the corrected spot before it's saved. Every time
    the song plays after that, the ticker compares the last ~12 seconds it heard against the saved pattern and
    finds exactly where in the song it is, the way a song-recognition app does, then puts the words there.
    Music videos and other versions get their own saved pattern."""

    WIN = 120          # 12 s of live sound to compare (10 slices a second)
    MIN = 80           # need at least 8 s

    def __init__(self):
        self.lock = threading.Lock()
        self.feat = deque(maxlen=4000)                  # (time, full dB, bright dB, low dB) every 20 ms, last 80 s
        self.rec = None                                 # the song being learned: {"key", "bins": {slot: [sums]}, "t0s": {slot: t0}}
        self.refs = {}                                  # loaded patterns, by song
        self.status = {"state": "idle"}
        self.locked_until = 0.0                         # matched: the other aligners stand back until then
        self.pending = []
        self.last_match = None

    # ---- sound in ----
    def add(self, t, full, bright, low):
        self.feat.append((t, full, bright, low))

    # ---- saving / loading patterns ----
    @staticmethod
    def _file(key):
        safe = re.sub(r"[^a-z0-9]+", "_", key.lower()).strip("_")[:80] or "song"
        return os.path.join(SONGMEM_DIR, safe + ".json")

    def load(self, key):
        if key in self.refs:
            return self.refs[key]
        try:
            self.refs[key] = json.load(open(self._file(key)))
        except (OSError, ValueError):
            self.refs[key] = None
        return self.refs[key]

    def save(self, key, variants):
        try:
            os.makedirs(SONGMEM_DIR, exist_ok=True)
            tmp = self._file(key) + ".tmp"
            json.dump(variants, open(tmp, "w"))
            os.replace(tmp, self._file(key))
            self.refs[key] = variants
        except OSError:
            pass

    # ---- learning ----
    def start_song(self, key):
        with self.lock:
            self._finish()
            self.rec = {"key": key, "start": time.time(), "bins": {}, "fixes": [], "matched": False}
            self.pending, self.last_match = [], None
            ref = self.load(key)
            self.status = {"state": "matching" if ref else "learning", "song": key.split("|")[0]}

    def note_fix(self, t0_change):
        """Someone (or something) moved the words while this song played: line the earlier part up the same way."""
        with self.lock:
            if self.rec:
                self.rec["fixes"].append((time.time(), t0_change))

    def record(self, k):
        """Every half second while a song plays: fold the new sound into 0.1 s slices, with where the words were."""
        with self.lock:
            if not self.rec or k.t0 is None or k.paused is not None or k.mic_wait:
                return
            last = self.rec.get("last_t", 0.0)
            for t, full, bright, low in list(self.feat):
                if t <= last:
                    continue
                slot = int(t * 10)
                b = self.rec["bins"].get(slot)
                if b is None:
                    b = self.rec["bins"][slot] = [0.0, 0.0, 0.0, 0, t - k.t0]   # sums, count, song position
                b[0] += full; b[1] += bright; b[2] += low; b[3] += 1
                self.rec["last_t"] = t

    def _finish(self):
        """The song ended: save its pattern (if it played long enough to be worth it)."""
        r, self.rec = self.rec, None
        if not r or len(r["bins"]) < 600:                # under a minute of sound: not enough
            return
        slots = sorted(r["bins"])
        pts = []
        for s in slots:
            full, bright, low, n, pos = r["bins"][s]
            if n < 3:
                continue
            t = s / 10.0
            # a fix later in the song means the words were off by that much before it, too
            pos -= sum(d for (tf, d) in r["fixes"] if tf > t)
            pts.append((round(pos, 2), round(full / n, 1), round(bright / n, 1), round(low / n, 1)))
        if len(pts) < 600:
            return
        pts.sort()
        variants = list(self.refs.get(r["key"]) or [])
        if r["matched"] and not r["fixes"]:
            return                                       # it already knew this one and nobody had to fix it
        if r["matched"] and r["fixes"]:
            variants = [v for v in variants if v.get("id") != r.get("matched_id")]   # it was wrong: relearn
        dur = pts[-1][0] - pts[0][0]
        variants.append({"id": os.urandom(3).hex(), "learned": time.strftime("%Y-%m-%d"), "secs": round(dur),
                         "hand_fixed": bool(r["fixes"]), "pts": pts})
        self.save(r["key"], variants[-3:])               # keep up to 3 versions (album, video, live…)

    def end_song(self):
        with self.lock:
            self._finish()
            self.status = {"state": "idle"}

    # ---- matching ----
    @staticmethod
    def _norm(xs):
        m = sum(xs) / len(xs)
        sd = (sum((x - m) ** 2 for x in xs) / len(xs)) ** 0.5 or 1.0
        return [(x - m) / sd for x in xs]

    def _live(self, now):
        """The last ~12 s of sound as 0.1 s slices: (slot time, full, bright, low)."""
        bins = {}
        for t, full, bright, low in self.feat:
            if t < now - self.WIN / 10.0 - 0.2:
                continue
            s = int(t * 10)
            b = bins.setdefault(s, [0.0, 0.0, 0.0, 0])
            b[0] += full; b[1] += bright; b[2] += low; b[3] += 1
        out = [(s / 10.0, b[0] / b[3], b[1] / b[3], b[2] / b[3]) for s, b in sorted(bins.items()) if b[3] >= 3]
        return out[-self.WIN:]

    def match(self, k, now=None):
        """Where are we in the song, by its sound? Returns (song position at time `at`, score, margin, at) or None."""
        now = now or time.time()
        with self.lock:
            rec = self.rec
            if not rec:
                return None
            variants = self.load(rec["key"]) or []
        live = self._live(now)
        if len(live) < self.MIN or not variants:
            return None
        lf = [self._norm([x[i] for x in live]) for i in (1, 2, 3)]
        n = len(live)
        best = None
        for v in variants:
            pts = v["pts"]
            if len(pts) < n + 10:
                continue
            ref = [self._norm([p[i] for p in pts]) for i in (1, 2, 3)]
            # the reference slices are 0.1 s apart (tiny gaps where it skipped slices are fine for a loudness match)
            expect = None
            if k.t0 is not None and not k.mic_wait:
                expect = live[-1][0] - k.t0
            def corr(j, idxs):
                sc = 0.0
                for f, w in ((0, 0.4), (1, 0.4), (2, 0.2)):
                    a, r = lf[f], ref[f]
                    sc += w * sum(a[i] * r[j + i] for i in idxs) / len(idxs)
                return sc
            # coarse pass (every other slice, every other position), then a fine pass around the best few
            half = range(0, n, 2)
            coarse = []
            for j in range(0, len(pts) - n, 2):
                end_pos = pts[j + n - 1][0]
                if expect is not None and abs(end_pos - expect) > 30:
                    continue                             # it's playing near where we think: look ±30 s
                coarse.append((corr(j, half), j))
            if not coarse:
                continue
            coarse.sort(reverse=True)
            full = range(n)
            fine = []
            for _, j0 in coarse[:3]:
                for j in range(max(0, j0 - 2), min(len(pts) - n, j0 + 3)):
                    fine.append((corr(j, full), pts[j + n - 1][0]))
            top = max(fine)
            top_coarse_pos = pts[coarse[0][1] + n - 1][0]
            rival = max([c for c, j in coarse if abs(pts[j + n - 1][0] - top_coarse_pos) > 1.5] or [0.0])
            if best is None or top[0] > best[0]:
                best = (top[0], top[1], top[0] - rival, v.get("id"))
        if not best:
            return None
        score, pos, margin, vid = best
        return {"pos": pos, "at": live[-1][0], "score": round(score, 2), "margin": round(margin, 2), "id": vid}

    def step(self, k):
        """Every 2 s while karaoke plays: learn, and if this song is known, lock the words to where it really is."""
        self.record(k)
        if time.time() < getattr(self, "_next", 0):
            return
        self._next = time.time() + 2.0
        if k.paused is not None:
            return
        m = self.match(k)
        if not m:
            return
        self.status = dict(self.status, score=m["score"], margin=m["margin"])
        if m["score"] < 0.45 or m["margin"] < 0.1:
            return                                       # not sure this time (a quiet bit, people talking…)
        new_t0 = m["at"] - m["pos"]
        now = time.time()
        # the sure reads from the last 20 s have to point to the same spot: 2 for a small nudge, 3 for a big jump.
        # A bit of a different version that happens to sound alike lands somewhere random, so it never agrees.
        self.pending = [(t, p) for t, p in (self.pending or []) if now - t < 20] + [(now, new_t0)]
        agree = sum(1 for _, p in self.pending if abs(p - new_t0) < 0.35)
        big = k.t0 is not None and not k.mic_wait and abs(new_t0 - k.t0) > 1.5
        if agree < (3 if big else 2):
            return
        self.pending = []
        with k.lock:
            if k.t0 is None or k.mic_wait:
                k.t0, k.anchor, k.mic_wait, k.hold = new_t0, time.time(), False, 0.0
                moved = None
            else:
                moved = new_t0 - k.t0
                if abs(moved) < 0.25:
                    moved = 0.0
                else:
                    k.t0 = new_t0
                    k.shift -= moved
        with self.lock:
            if self.rec:
                self.rec["matched"], self.rec["matched_id"] = True, m["id"]
        self.locked_until = time.time() + 15
        self.last_match = {"at": time.strftime("%H:%M:%S"), "moved": round(moved, 2) if moved is not None else None,
                           "score": m["score"]}
        self.status = dict(self.status, state="locked", score=m["score"], margin=m["margin"], last=self.last_match)
        if moved:
            SYNCLOG.event("memory", -moved)

    def known(self):
        try:
            return len([f for f in os.listdir(SONGMEM_DIR) if f.endswith(".json")])
        except OSError:
            return 0


SONGMEM = SongMemory()


def songmem_loop():
    """Feeds the song memory while karaoke follows a song."""
    cur = None
    while True:
        time.sleep(0.5)
        try:
            k = KARAOKE
            on = MIC.ok and k.on and bool(k.lines) and SPOTIFY.cfg.get("song_memory", True)
            key = f"{k.title}|{k.artist}".lower() if on and k.title else None
            if key != cur:
                if cur:
                    SONGMEM.end_song()
                if key:
                    SONGMEM.start_song(key)
                cur = key
            if key:
                SONGMEM.step(k)
        except Exception as e:
            print("song memory:", repr(e), flush=True)
            time.sleep(5)




def mic_align_loop():
    """During a song: compare when singing starts (what the mic hears) with when each line is due, and nudge the
    words a little sooner or later. Only when the match is clear; a steady beat with no clear vocals changes nothing."""
    while True:
        time.sleep(3)
        try:
            k = KARAOKE
            if not (MIC.ok and SPOTIFY.cfg.get("mic_sync", True) and k.on and k.t0 is not None and not k.paused and not k.mic_wait):
                continue
            if WORDS.state == "ready" and WORDS.want and (WORDS.heard or time.time() - WORDS.fixed_at < 60):
                continue                                   # hearing the actual words: they're the better guide
            if time.time() < SONGMEM.locked_until:
                continue                                   # song memory knows exactly where it is
            env = list(MIC.env)
            if len(env) < 500:
                continue
            t_first, fps = env[0][0], 50.0
            db = [e for _, e in env]
            # singers breathe between lines: a short dip right before each line starts. (Tested on a real recording
            # from the bar: the dips found the line starts; plain loudness rises mostly found the drums.)
            rise = [0.0] * len(db)
            for i in range(15, len(db) - 7):
                before = min(db[i - 8:i])
                around = (sum(db[i - 15:i - 8]) + sum(db[i:i + 7])) / 14
                rise[i] = max(0.0, around - before - 3)
            with k.lock:
                t0, lines, mism = k.t0, list(k.lines), k.mismatch
            now = time.time()
            # music video (a different length than the version the words are timed to): look much further either
            # way, over a longer stretch, and only move once three reads in a row agree
            if abs(mism) >= 4 and len(env) >= 1500:
                due_w = [t0 + lt for lt, words in lines if words and now - 45 < t0 + lt < now - 1]
                if len(due_w) >= 6:
                    W = int(min(abs(mism) + 3, 25) * 10)
                    def score_w(shift):
                        tot = 0.0
                        for w in due_w:
                            i = int((w + shift - t_first) * fps)
                            if 2 <= i < len(rise) - 2:
                                tot += max(rise[i - 2:i + 3])
                        return tot
                    sh_w = [x / 10 for x in range(-W, W + 1)]
                    sc_w = [score_w(x) for x in sh_w]
                    top = max(sc_w)
                    mean = sum(sc_w) / len(sc_w)
                    sd = (sum((x - mean) ** 2 for x in sc_w) / len(sc_w)) ** 0.5 or 1e-9
                    near = [i for i in range(len(sh_w)) if sc_w[i] >= top * 0.97]
                    bi = min(near, key=lambda i: abs(sh_w[i]))          # several almost as good: the smallest move
                    conf_w, s_w = (sc_w[bi] - mean) / sd, sh_w[bi]
                    if conf_w >= 3.0 and abs(s_w) > 1.5:
                        MIC.wide = [x for x in MIC.wide if abs(x - s_w) <= 0.4] + [s_w]
                        if len(MIC.wide) >= 3:
                            MIC.wide = []
                            with k.lock:
                                if k.t0 is not None:
                                    k.t0 += s_w
                                    k.shift -= s_w
                            MIC.drift = {"at": time.strftime("%H:%M:%S"), "secs": round(s_w, 1), "conf": round(conf_w, 1), "video": True}
                            SYNCLOG.event("video", -s_w)
                            continue
                    else:
                        MIC.wide = []
            due = [t0 + lt for lt, words in lines if words and now - 28 < t0 + lt < now - 1]   # lines sung in the last ~28 s
            if len(due) < 4:
                continue
            def score(shift):
                tot = 0.0
                for w in due:
                    i = int((w + shift - t_first) * fps)
                    if 2 <= i < len(rise) - 2:
                        tot += max(rise[i - 2:i + 3])
                return tot
            shifts = [x / 10 for x in range(-15, 16)]          # up to 1.5 s either way (wider finds false matches: songs repeat)
            scores = [score(x) for x in shifts]
            best = max(range(len(shifts)), key=lambda i: scores[i])
            mean = sum(scores) / len(scores)
            sd = (sum((x - mean) ** 2 for x in scores) / len(scores)) ** 0.5 or 1e-9
            conf = (scores[best] - mean) / sd
            shift = shifts[best]
            if conf < 2.2 or abs(shift) < 0.2:
                MIC.pending = None
                continue
            if MIC.pending is None or abs(MIC.pending - shift) > 0.3:   # it has to say the same thing twice in a row
                MIC.pending = shift
                continue
            MIC.pending = None
            step = shift * 0.5                                  # half way each time: smooth, no jumps
            with k.lock:
                if k.t0 is not None:
                    k.t0 += step                                # singing is later than the words -> words wait (and vice versa)
                    k.shift -= step                         # keep it there for the rest of this song
            MIC.drift = {"at": time.strftime("%H:%M:%S"), "secs": round(step, 1), "conf": round(conf, 1)}
            SYNCLOG.event("rhythm", -step)
        except Exception as e:
            MIC.err = "Mic align: " + str(e)[:60]


def lrclib_match(track, artist, album, secs):
    """The timed words for a song Spotify is playing."""
    q = urllib.parse.urlencode({"track_name": track, "artist_name": artist, "album_name": album, "duration": int(round(secs))})
    try:
        r = lrclib_get("/get?" + q)
        if r.get("syncedLyrics"):
            return r
    except Exception:
        pass
    rows = lrclib_get("/search?" + urllib.parse.urlencode({"track_name": track, "artist_name": artist}))
    rows = [r for r in rows if r.get("syncedLyrics")] or rows
    rows.sort(key=lambda r: abs((r.get("duration") or 0) - secs))
    return rows[0] if rows else None


# ---------------------------------------------------------------------------------------------------------------
# PiKaraoke: a second Pi plays karaoke videos on the bar TV. The ticker reads what it's playing (its /now_playing
# page: the song, how far in, paused or not), looks up the timed words for that song and shows them on the LEDs.

PK_HOST_OK = re.compile(r"^https?://(localhost|127\.0\.0\.1|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+|[a-z0-9-]+(\.local)?)(:\d{1,5})?$", re.I)
PK_NOISE = re.compile(r"[\(\[][^)\]]*(karaoke|instrumental|lyrics|backing|sing[- ]?along|in the style|originally|official)[^)\]]*[\)\]]", re.I)
PK_TRAIL = re.compile(r"\s*[-|:]?\s*(karaoke|instrumental)( version| track)?\s*$", re.I)


def pk_split(name):
    """'Journey - Don't Stop Believin' (Karaoke Version)' -> ("Don't Stop Believin'", 'Journey', whole name cleaned up)."""
    s = PK_NOISE.sub("", name or "")
    s = re.sub(r"\s+", " ", PK_TRAIL.sub("", s)).strip(" -|")
    parts = [x.strip() for x in re.split(r"\s+[-–—]\s+", s, maxsplit=1)]
    if len(parts) == 2 and all(parts):
        return parts[1], parts[0], s
    return s, "", s


def pk_find_words(name, secs):
    """Timed words for what PiKaraoke is playing. File names are usually 'Artist - Song', sometimes 'Song - Artist':
    try both ways round, then a plain search. Returns (record or None, song, artist)."""
    track, artist, whole = pk_split(name)
    pairs = [(track, artist), (artist, track)] if artist else []
    for t, a in pairs:
        try:
            r = lrclib_match(t, a, "", secs or 0)
        except Exception:
            r = None
        if r and (r.get("syncedLyrics") or r.get("plainLyrics")):
            return r, (r.get("trackName") or t), (r.get("artistName") or a)
    try:
        rows = [r for r in lrclib_get("/search?q=" + urllib.parse.quote(whole)) if r.get("syncedLyrics")]
        rows.sort(key=lambda r: abs((r.get("duration") or 0) - (secs or 0)))
        if rows:
            return rows[0], (rows[0].get("trackName") or track), (rows[0].get("artistName") or artist)
    except Exception:
        pass
    return None, track, artist


STANDIN = [False]                                        # True on the karaoke PC while it stands in for a ticker that's off
PLACE = {"at": 0.0, "name": "Basement", "traveller": False}


def standin_place():
    """Where these pages are running. On the ticker, or on the karaoke PC at home standing in for it: "Basement".
    On a travelling player (the PC's player has a travel.json: "Karaoke Go"): its own name, its own Top 10 (this
    copy's plays.json only ever holds what was played on this PC) and an admin page behind a PIN. Asked from the
    player on this same PC, once a minute."""
    if STANDIN[0] and time.time() - PLACE["at"] > 60:
        PLACE["at"] = time.time()
        try:
            t = json.loads(PIKARAOKE.call("/api/info", timeout=3) or b"{}").get("travel")
            if t:
                nm = re.sub(r"[-_ ]+", " ", str(t.get("name") or "")).strip().title()
                PLACE.update(name=nm or "Karaoke Go", traveller=True)
            else:
                PLACE.update(name="Basement", traveller=False)
        except Exception:
            PLACE["at"] = time.time() - 50                     # the player isn't answering yet: ask again in 10 s
    return PLACE


class Admin:
    """The admin page's PIN on a travelling player (Andrew, Dec 14: "an admin tab that I can log into with the
    password"). Guests get the song page; the phone app (volume, what plays when nobody sings, the PC's sound) opens
    only for a phone that gave the PIN, for 12 hours. Only a scrambled copy of the PIN is kept (here as the starting
    one Andrew chose, then in admin.json beside this file once he changes it). Forgotten: delete admin.json on that
    PC and the starting PIN is back. Five wrong tries from one phone: a minute's wait."""
    FILE = os.path.join(HERE, "admin.json")
    START = {"salt": "02fcba465b59719f", "hash": "da0722efc668e7a14163ef1b3b376f333a08c917103fa358681d5e1d0fdbcf02"}
    HOURS = 12

    def __init__(self):
        try:
            with open(self.FILE) as fh:
                self.d = json.load(fh)
        except (OSError, ValueError):
            self.d = {}
        self.bad = {}                                          # phone address -> [wrong tries, locked until]
        if not self.d.get("secret"):
            self.d["secret"] = os.urandom(16).hex()            # signs the "this phone is the admin" cookie
            self.save()

    def save(self):
        try:
            with open(self.FILE, "w") as fh:
                json.dump(self.d, fh)
        except OSError:
            pass

    @staticmethod
    def scramble(salt, pin):
        import hashlib
        return hashlib.sha256((salt + str(pin)).encode()).hexdigest()

    def check(self, pin, who=""):
        """True / False, or raises ValueError while this phone has to wait."""
        import hmac
        n, until = self.bad.get(who, [0, 0])
        if time.time() < until:
            raise ValueError("Too many wrong tries. Wait a minute and try again.")
        cur = self.d if self.d.get("hash") else self.START
        ok = hmac.compare_digest(self.scramble(cur["salt"], str(pin or "").strip()), cur["hash"])
        if ok:
            self.bad.pop(who, None)
        else:
            n += 1
            self.bad[who] = [0, time.time() + 60] if n >= 5 else [n, 0]
        return ok

    def change(self, new):
        new = str(new or "").strip()
        if not re.fullmatch(r"\d{4,8}", new):
            raise ValueError("The new PIN has to be 4 to 8 numbers")
        self.d["salt"] = os.urandom(8).hex()
        self.d["hash"] = self.scramble(self.d["salt"], new)
        self.d["secret"] = os.urandom(16).hex()                # every phone that was let in has to give the new PIN
        self.save()

    def _sig(self, exp):
        import hashlib, hmac
        return hmac.new(self.d["secret"].encode(), str(exp).encode(), hashlib.sha256).hexdigest()[:32]

    def token(self):
        exp = int(time.time()) + self.HOURS * 3600
        return "%d.%s" % (exp, self._sig(exp))

    def valid(self, token):
        import hmac
        try:
            exp, sig = str(token or "").split(".", 1)
            return int(exp) > time.time() and hmac.compare_digest(sig, self._sig(int(exp)))
        except ValueError:
            return False


ADMIN = None


def admin():
    global ADMIN
    if ADMIN is None:
        ADMIN = Admin()
    return ADMIN


def admin_gate():
    """Is the admin PIN in force here? Only on a travelling player."""
    return bool(STANDIN[0] and standin_place()["traveller"])


class PiKaraoke:
    FILE = os.path.join(HERE, "pikaraoke.json")          # the address and the words switch: kept between restarts and updates

    def __init__(self):
        try:
            with open(self.FILE) as fh:
                self.cfg = json.load(fh)
        except (OSError, ValueError):
            self.cfg = {}
        self.now, self.queue, self.up, self.err, self.note = None, [], False, "", ""
        self.seen_at, self.driving, self.source, self.app = 0.0, False, "", ""

    def active(self):
        return SPOTIFY.cfg.get("mode") == "pikaraoke"

    def named(self):
        """The karaoke PC's address as set (usually by name, http://karaoke.local:5555)."""
        u = str(self.cfg.get("url") or "http://karaoke.local:5555").strip().rstrip("/")
        return u if re.match(r"(?i)https?://", u) else "http://" + u

    FALLBACK_IP = "192.168.4.100"     # the karaoke PC's home address, used only if its name never worked here

    def base(self):
        """The address to talk to the PC at. Looking the name up ("karaoke.local") keeps failing on the Pi now and
        then, and every time it did the ticker lost the PC: words on the LEDs stopped and the open mic ended. So
        the name is looked up in the background every 2 minutes and the number it gave is used; when the lookup
        fails the last good number is kept (it's saved, so it survives restarts)."""
        u = self.named()
        m = re.match(r"(?i)(https?://)([^/:]+)(.*)$", u)
        if not m or re.match(r"^[\d.]+$", m.group(2)) or m.group(2).lower() == "localhost":
            return u
        self.watch_name()
        ip = getattr(self, "_ip", None) or self.cfg.get("ip")
        return m.group(1) + ip + m.group(3) if ip else u

    @staticmethod
    def is_home(ip, port):
        """Is the karaoke PC AT HOME answering at this address? True / False (nobody there, or a travelling player) /
        None (someone answers but couldn't say which they are, just now).
        A travelling player ("Karaoke Go", the old mini PC) runs the very same player, and on Andrew's network it
        still answers to the old PC's name, "karaoke". Dec 13 that name pointed the ticker at it while it was only
        switched on (nothing answered: "can't reach the karaoke PC"); Dec 14, with its player running, the ticker took
        it for the karaoke PC, and the app drove the wrong box and said it couldn't reach a PC that was playing. A
        player whose /api/info has "travel" is never the karaoke PC."""
        try:
            with urllib.request.urlopen("http://%s:%s/now_playing" % (ip, port), timeout=3) as r:
                json.loads(r.read() or b"null")
        except Exception:
            return False
        try:
            with urllib.request.urlopen("http://%s:%s/api/info" % (ip, port), timeout=5) as r:
                info = json.loads(r.read() or b"{}")
            return not (isinstance(info, dict) and info.get("travel"))
        except urllib.error.HTTPError:
            return True                                        # plain PiKaraoke: no such page, and it never travels
        except Exception:
            return None

    def watch_name(self):
        if getattr(self, "_namer", None):
            return
        self._namer = True
        self._look = threading.Event()                         # set = look again now (poll() found a traveller on the line)

        def loop():
            import socket
            while True:
                try:
                    m = re.match(r"(?i)https?://([^/:]+)", self.named())
                    host = m.group(1) if m else ""
                    if host and not re.match(r"^[\d.]+$", host):
                        # The address in use (no hopping about while it works), then every number the name gives,
                        # then the PC's home number: the first where the karaoke PC at home answers wins.
                        tries = []
                        try:
                            tries = [a[4][0] for a in socket.getaddrinfo(host, None, socket.AF_INET)]
                        except Exception:
                            pass
                        self._name_failed = not tries
                        port = (re.search(r":(\d+)$", re.sub(r"(?i)^https?://", "", self.named())) or [0, "5555"])[1]
                        seen = set()
                        for ip in [getattr(self, "_ip", None), self.cfg.get("ip")] + tries + [self.FALLBACK_IP]:
                            if not ip or ip in seen:
                                continue
                            seen.add(ip)
                            if self.is_home(ip, port) is not True:
                                continue
                            self._ip = ip
                            if self.cfg.get("ip") != ip:
                                self.cfg["ip"] = ip
                                self.save()
                            break
                except Exception as e:
                    print("karaoke PC address:", e, file=sys.stderr)
                self._look.wait(120)
                self._look.clear()
        threading.Thread(target=loop, daemon=True).start()

    def not_home(self):
        """poll() found a travelling player at the address in use: drop it, fall back to the karaoke PC's home number
        and have the address looked up again right away."""
        bad = getattr(self, "_ip", None) or self.cfg.get("ip")
        self._ip = self.FALLBACK_IP if bad != self.FALLBACK_IP else None
        if self.cfg.get("ip") == bad:
            self.cfg.pop("ip", None)
            self.save()
        if getattr(self, "_look", None):
            self._look.set()

    def where(self):
        """Where karaoke shows: the TV only (video, no ticker words), the TV and the ticker, or the ticker only."""
        w = self.cfg.get("show")
        if w in ("tv", "both", "ticker"):
            return w
        return "ticker" if self.cfg.get("where") == "ticker" else ("both" if self.cfg.get("words", True) is not False else "tv")

    def words_on(self):
        if STANDIN[0]:                                # a karaoke PC standing in has no LED sign: no words to line up
            return False                              # (Karaoke Go's Atom spent time on lyric lookups for nothing)
        return self.where() != "tv"

    def offset(self):
        return float(self.cfg.get("offset", 0.0))

    PC_LEAD = 0.0                                     # seconds the LED words run ahead of the PC's reported position.
                                                      # Dec 14: 0 was "spot on" (Love Story); the "behind" was another
                                                      # song getting the old +1.5 s by mistake (fixed); 0.75 then ran ahead.

    def pc_offset(self):
        """Hand timing for words the karaoke PC lined up itself. Those are spot on on the TV, but the ticker was about
        half a second to a second behind (Andrew, Dec 14): the PC's position reaches the Pi a moment late, and the
        LEDs take a moment to draw. So by default the ticker runs PC_LEAD ahead; Early / Late in the app moves this
        one (0.5 s a tap) while such a song is on."""
        return float(self.cfg.get("pc_offset", -self.PC_LEAD))

    def pc_timed(self):
        """Words the karaoke PC lined up to the video itself (pc-timed, pc-screen, pc-video, ...): its clock is
        right, only the ticker's small lead applies. (Dec 14: "pc-video" was missing here, so those songs got the old
        PiKaraoke-days offset of +1.5 s and the LEDs ran 1.3 s behind the TV.)"""
        return str(self.source or "").startswith("pc-")

    def save(self):
        try:
            with open(self.FILE, "w") as fh:
                json.dump(self.cfg, fh)
        except OSError:
            pass

    def send(self, path, data, ctype, timeout=20):
        req = urllib.request.Request(self.base() + path, data=data, method="POST",
                                     headers={"User-Agent": "bar-ticker", "content-type": ctype})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()

    def search(self, q, kind="video"):
        """Songs for a guest (or the owner). Our player: karaoke version or music video, songs already on the PC
        first. PiKaraoke: what's on the PC, then YouTube karaoke versions."""
        if self.app == "barkaoke":
            j = json.loads(self.call("/api/search?kind=%s&q=%s" % ("video" if kind == "video" else "karaoke", urllib.parse.quote(q)), timeout=60) or b"{}")
            return self.rows(j)
        return self.search_pk(q)

    def alts(self, qid):
        """The owner tapped "wrong version" on a song in line: the other uploads of it, from the karaoke PC."""
        if self.app != "barkaoke":
            raise ValueError("The karaoke PC isn't running our player")
        try:
            j = json.loads(self.call("/api/alts?id=" + urllib.parse.quote(str(qid or "")), timeout=75) or b"{}")
        except urllib.error.HTTPError as e:
            raise ValueError(json.loads(e.read() or b"{}").get("error") or "The karaoke PC said no")
        return {"song": j.get("song") or "", "kind": j.get("kind") or "", "alts": self.rows(j)}

    def rows(self, j):
        mmss = lambda d: "%d:%02d" % (d // 60, d % 60) if d else ""
        return [{"yt": r["yt"], "track": r.get("song") or r["title"], "title": r["title"], "artist": r.get("channel", ""),
                 "art": r.get("thumb", ""), "dur": mmss(int(r.get("dur") or 0)), "secs": int(r.get("dur") or 0),
                 "ready": bool(r.get("have")), "kind": r.get("kind"), "channel": r.get("channel", ""),
                 "ready_in": r.get("ready_in"), "score": r.get("score"), "words": r.get("words"), "other": bool(r.get("other")), "chosen": bool(r.get("chosen"))} for r in j.get("results", [])]

    def search_pk(self, q):
        out, seen = [], set()
        try:
            page = self.call("/browse?partial=1&q=" + urllib.parse.quote(q), timeout=8).decode("utf-8", "replace")
            for name, song in re.findall(r"title=\"Add '(.*?)' to queue\"[^>]*?data-song=\"([^\"]+)\"", page, re.S)[:8]:
                name = html.unescape(name)
                if song not in seen:
                    seen.add(song)
                    out.append({"pk_song": song, "track": name, "artist": "", "ready": True})
        except Exception:
            pass
        try:
            page = self.call("/search?search_string=" + urllib.parse.quote(q), timeout=30).decode("utf-8", "replace")
            for li in re.findall(r"<li data-ytID=.*?</li>", page, re.S)[:10]:
                vid = re.search(r'data-ytID="([^"]+)"', li)
                ttl = re.search(r'data-ytTitle="([^"]*)"', li)
                url = re.search(r'value="([^"]+)"', li)
                song = re.search(r'data-song="([^"]+)"', li)
                dur = re.search(r'duration-badge">([^<]+)<', li)
                if not (vid and url):
                    continue
                item = {"track": html.unescape(ttl.group(1)) if ttl else "", "artist": "", "art": "https://img.youtube.com/vi/%s/mqdefault.jpg" % vid.group(1),
                        "dur": dur.group(1).strip() if dur else ""}
                if song:
                    if song.group(1) in seen:
                        continue
                    seen.add(song.group(1))
                    item.update(pk_song=song.group(1), ready=True)
                else:
                    item.update(pk_url=html.unescape(url.group(1)), ready=False)
                out.append(item)
        except Exception as e:
            if not out:
                raise ValueError("Couldn't search the karaoke PC (" + str(e)[:60] + ")")
        return out

    def left(self, v):
        """A countdown from the PC (seconds when we last asked), counted down to now."""
        if v is None:
            return None
        return max(0, int(round(float(v) - (time.time() - (self.seen_at or time.time())))))

    def guest_line(self):
        """Who's up next on PiKaraoke, plus songs still downloading, for the guests' page."""
        if self.app == "barkaoke":                            # our player lists songs still downloading in its line
            return [{"who": str(q.get("user") or ""), "track": str(q.get("song") or q.get("title") or ""), "uri": "",
                     "id": q.get("id"), "getting": q.get("status") == "getting", "kind": q.get("kind"),
                     "ready_in": self.left(q.get("ready_in")), "starts_in": self.left(q.get("starts_in")),
                     "progress": q.get("progress") or 0, "words_in": self.left(q.get("words_in")), "failed": q.get("status") == "failed"}
                    for q in self.queue if isinstance(q, dict)]
        line = [{"who": str(q.get("user") or ""), "track": str(q.get("title") or os.path.basename(str(q.get("file", "")))), "uri": ""}
                for q in self.queue if isinstance(q, dict)]
        try:
            d = json.loads(self.call("/queue/downloads", timeout=3) or b"{}")
            for x in ([d.get("active")] if d.get("active") else []) + list(d.get("pending") or []):
                line.append({"who": str(x.get("user") or ""), "track": str(x.get("title") or "a new song"), "uri": "", "getting": True})
        except Exception:
            pass
        return line

    def request(self, who, j):
        who = str(who or "").strip()[:30]
        if not who:
            raise ValueError("Put your name in first")
        mine = sum(1 for r in self.guest_line() if r["who"].lower() == who.lower())
        if mine >= REQUESTS_EACH:
            raise ValueError(f"You already have {mine} songs in line. Wait till one comes up.")
        if self.app == "barkaoke" and j.get("yt"):            # our player: it fetches it if it doesn't have it yet
            body = {"who": who, "yt": j["yt"], "title": str(j.get("title") or j.get("track") or "")[:160],
                    "kind": "video" if j.get("kind") == "video" else "karaoke", "channel": j.get("channel", ""), "dur": int(j.get("secs") or 0)}
            try:
                self.send("/api/add", json.dumps(body).encode(), "application/json")
            except urllib.error.HTTPError as e:
                raise ValueError(json.loads(e.read() or b"{}").get("error") or "The karaoke PC said no")
        elif j.get("pk_song"):                               # already on the PC: straight into the line
            body = "song_to_add=" + str(j["pk_song"]) + "&song_added_by=" + urllib.parse.quote(who)
            self.send("/enqueue", body.encode(), "application/x-www-form-urlencoded")
        elif j.get("pk_url"):                                # new: the PC downloads it, then puts it in line
            body = {"song_url": j["pk_url"], "song_added_by": who, "song_title": str(j.get("track") or "")[:120], "queue": True}
            self.send("/download", json.dumps(body).encode(), "application/json")
        else:
            raise ValueError("Pick a song")

    def unpick(self, who, qid):
        """A guest takes back a song they put in line themselves (the Bar Night page's ✕ Remove)."""
        who = str(who or "").strip().lower()
        e = next((q for q in self.queue if isinstance(q, dict) and q.get("id") and q.get("id") == qid), None)
        if not e:
            raise ValueError("That song isn't in line any more")
        if not who or str(e.get("user") or "").strip().lower() != who:
            raise ValueError("You can only take out your own songs")
        try:
            self.send("/api/control", json.dumps({"do": "remove", "id": qid}).encode(), "application/json", timeout=5)
        except urllib.error.HTTPError as err:
            raise ValueError(json.loads(err.read() or b"{}").get("error") or "The karaoke PC said no")
        self.poll(with_queue=True)

    def pc_words(self, title):
        """Finished words from the karaoke PC's word finder (it reads them off the video and lines them up):
        a dict with "status" ("ready", "working", "queued", "unknown", "none"...), or None if it isn't running."""
        host = re.sub(r":\d+$", "", self.base())
        url = "%s:%d/words?title=%s" % (host, int(self.cfg.get("words_port", 5556)), urllib.parse.quote(title or ""))
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "bar-ticker"}), timeout=3) as r:
                j = json.loads(r.read() or b"null")
            return j if isinstance(j, dict) else None
        except Exception:
            return None

    def wf(self, q):
        """The karaoke PC's word finder, asked on the phone app's behalf: the phone then only has to reach the ticker,
        which it always can, not the PC itself. q = the request's own ?name=value pairs, values still as sent:
          redo=<file>      "words were off": the song goes on the PC's list and is done again
          reports=1        that list;   mark=ok|off|drop&file=<file>   a person's word on one of its songs
          (nothing)        the report cards
        Raises when the PC doesn't answer within 20 s."""
        host = re.sub(r":\d+$", "", self.base())
        if q.get("redo"):
            path = "/redo?file=" + q["redo"] + "&from=Basement"
        elif q.get("mark") and q.get("file"):
            path = "/reports?mark=%s&file=%s" % (re.sub(r"\W", "", q["mark"]), q["file"])
        elif q.get("reports"):
            path = "/reports"
        else:
            path = "/status?grades=1"
        url = "%s:%d%s" % (host, int(self.cfg.get("words_port", 5556)), path)
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "bar-ticker"}), timeout=20) as r:
            return json.loads(r.read() or b"null")

    def ready_songs(self):
        """{"karaoke": {name: 1/0}, "video": {...}} from our player on the karaoke PC (asked at most once a minute)."""
        c = getattr(self, "_ready", None)
        if not c or time.time() - c[0] > 60:
            try:
                c = (time.time(), json.loads(self.call("/api/ready", timeout=5) or b"{}"))
            except Exception:
                c = (time.time() - 45, c[1] if c else {})     # the PC didn't answer: keep what we had, ask again soon
            self._ready = c
        return c[1]

    def call(self, path, post=False, timeout=3):
        req = urllib.request.Request(self.base() + path, data=b"" if post else None, method="POST" if post else "GET",
                                     headers={"User-Agent": "bar-ticker"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()

    def push_hits(self):
        """Tell our player which songs get played most in the basement (its open mic has a "Basement hits" choice).
        In the background, at most every 10 minutes; a player too old to know about it just ignores the list."""
        if time.time() - getattr(self, "_hits_at", 0) < 600:
            return
        self._hits_at = time.time()

        def go():
            try:
                self.send("/api/open_mic", json.dumps({"hits": PLAYS.hits()}).encode(), "application/json", timeout=8)
            except Exception:
                self._hits_at = time.time() - 540                # didn't get through: again in a minute
        threading.Thread(target=go, daemon=True).start()

    def poll(self, with_queue=True):
        """Ask PiKaraoke what's playing (and what's next). None = can't reach it."""
        try:
            n = json.loads(self.call("/now_playing?from=ticker", timeout=2.5) or b"null")   # (tells our player karaoke is the mode: its open mic waits for that)
            if not isinstance(n, dict):
                raise ValueError("still starting up")
            if with_queue:
                try:
                    q = json.loads(self.call("/get_queue", timeout=2.5) or b"[]")
                    self.queue = q if isinstance(q, list) else []
                except Exception:
                    pass
            self.now, self.up, self.err, self.seen_at = n, True, "", time.time()
            # WHICH PLAYER IS IT (Dec 31, 2026). Our player's own answer above gives it away: only it sends
            # "holding_file" (nothing playing) or "alt_ready" (a song playing), so every answer says "barkaoke" again.
            # Before, the only way to know was /api/info once a minute with a 2 s limit, and ANY failure there was
            # taken for "a plain PiKaraoke" for the next minute. That page is heavy (it counts every song's file and
            # every browser's memory), so a busy PC missed the 2 s and the whole app fell back to the old PiKaraoke
            # view: the old white "Find & add songs" box, no Add a song / Karaoke-Sing along switch / Wrong version /
            # ⬆ 🔁 ✕, and the guests' page lost its karaoke / sing-along choice and its line. Now a slow or failed ask
            # changes nothing: only a real answer does (the player's own, or "no such page" = a plain PiKaraoke).
            ours = "holding_file" in n or "alt_ready" in n
            if ours:
                self.app = "barkaoke"
            if time.time() - getattr(self, "_app_at", 0) > 60:
                self._app_at = time.time()
                traveller = False
                try:
                    info = json.loads(self.call("/api/info", timeout=2) or b"{}")
                    self.app = info.get("app") or "pikaraoke"
                    traveller = bool(info.get("travel")) and not STANDIN[0] and self.base() != self.named()   # (found by name, not set by number)
                except Exception as e:
                    if isinstance(e, urllib.error.HTTPError) and e.code == 404 and not ours:
                        self.app = "pikaraoke"                  # no such page, and the answer above wasn't our player's: a plain PiKaraoke
                    elif not self.app:
                        self._app_at = time.time() - 55         # never heard which player it is: ask again in 5 s, not a minute
                if traveller:                                   # that's Karaoke Go answering to the karaoke PC's name
                    self.not_home()
                    raise ValueError("a travelling player answered")
            if self.app == "barkaoke":
                self.push_hits()
            return n
        except Exception as e:
            self.up = False
            self.err = "Can't reach the karaoke PC at " + self.base() + ". Is it on and the player running?"
            return None

    def status(self):
        n = self.now or {}
        return {"on": self.active(), "url": self.named(), "addr": self.base(), "up": self.up, "err": self.err if self.active() else "",
                "words": self.words_on(), "where": self.where(), "driving": self.driving, "note": self.note, "source": self.source, "offset": round(self.pc_offset() if self.pc_timed() else self.offset(), 2), "volume": round(float(self.cfg.get("vol", 0.8)) * 100),
                "app": self.app,
                "now": ({"title": n.get("now_playing"), "user": n.get("now_playing_user"), "pos": n.get("now_playing_position"),
                         "secs": n.get("now_playing_duration"), "paused": bool(n.get("is_paused")), "kind": n.get("kind") or "karaoke",
                         "alt_ready": bool(n.get("alt_ready")), "switching": bool(n.get("switching")), "id": n.get("id")} if n.get("now_playing") else None),
                "next_up": ({"title": n.get("up_next"), "user": n.get("next_user")} if n.get("up_next") and not n.get("now_playing") else None),
                "queue": [{"title": str(q.get("song") or q.get("title") or os.path.basename(str(q.get("file", "")))), "user": str(q.get("user", "")),
                           "id": q.get("id"), "kind": q.get("kind"), "status": q.get("status") or "ready", "progress": q.get("progress"),
                           "dur": q.get("dur"), "ready_in": self.left(q.get("ready_in")), "words_in": self.left(q.get("words_in")),
                           "starts_in": self.left(q.get("starts_in"))}
                          for q in self.queue if isinstance(q, dict)][:12]}

    def act(self, j):
        a = j.get("action")
        if a == "pk_url":
            u = str(j.get("url", "")).strip()
            if u and not re.match(r"(?i)https?://", u):
                u = "http://" + u
            u = re.sub(r"(?i)^(https?://[^/]+).*$", r"\1", u)          # just the address, no page
            if u and not PK_HOST_OK.match(u):
                raise ValueError("That doesn't look like an address on your home network (like http://karaoke.local:5555)")
            self.cfg["url"] = u
            self.cfg.pop("ip", None)                                    # a new address: look its name up afresh
            self._ip, self._name_failed = None, False
            self._app_at = 0                                            # ...and ask the player there which one it is at once
            self.save()
            self.now, self.queue, self.up = None, [], False
        elif a == "pk_words":
            self.cfg["words"] = bool(j.get("on"))
            self.cfg["show"] = "both" if self.cfg["words"] else "tv"        # the video always goes to the TV; this is just the ticker
            self.save()
        elif a == "pk_fave_hide":                                          # owner: take a song off the Basement Top 10
            if not PLAYS.hide(j.get("uri"), j.get("on", True)):
                raise ValueError("That song isn't on the list")
        elif a == "pk_prep":                                            # get popular songs ready on the karaoke PC now
            n = prep_popular()
            if n is None:
                raise ValueError("The karaoke PC isn't running our player")
            self.note = f"Getting {n} popular songs ready on the karaoke PC (both versions). It works in the background."
        elif a == "pk_swap":                                            # "wrong version": this upload takes the song's place in line
            body = {"do": "swap", "id": j.get("id"), "yt": j.get("yt"), "title": str(j.get("title") or "")[:160],
                    "channel": str(j.get("channel") or "")[:80], "dur": int(j.get("secs") or 0)}
            try:
                self.send("/api/control", json.dumps(body).encode(), "application/json", timeout=10)
            except urllib.error.HTTPError as e:
                raise ValueError(json.loads(e.read() or b"{}").get("error") or "The karaoke PC said no")
            self.poll(with_queue=True)
        elif a in ("pk_switch", "pk_restart", "pk_remove", "pk_up"):    # our player: music video <-> karaoke, start over, the line
            do = {"pk_switch": "switch", "pk_restart": "restart", "pk_remove": "remove", "pk_up": "up"}[a]
            try:
                self.send("/api/control", json.dumps({"do": do, "id": j.get("id")}).encode(), "application/json", timeout=5)
            except urllib.error.HTTPError as e:
                raise ValueError(json.loads(e.read() or b"{}").get("error") or "The karaoke PC said no")
            self.poll(with_queue=True)
        elif a == "pk_where":                                           # TV only / TV + ticker / ticker only
            w = j.get("where")
            self.cfg["show"] = w if w in ("tv", "both", "ticker") else "both"
            self.save()
        elif a == "pk_nudge":                                           # +0.5 = words sooner
            if self.pc_timed():                                         # the PC's own timing: only the ticker's lead moves
                self.cfg["pc_offset"] = max(-5.0, min(5.0, self.pc_offset() - float(j.get("by", 0))))
            else:
                self.cfg["offset"] = max(-5.0, min(5.0, self.offset() - float(j.get("by", 0))))
            self.save()
        elif a == "pk_offset":                                          # the app's slider: {"sooner": -3..3 s}, absolute
            v = max(-3.0, min(3.0, float(j.get("sooner", 0))))
            self.cfg["pc_offset" if self.pc_timed() else "offset"] = round(-v, 2)
            self.save()
        elif a == "pk_skip":
            self.call("/skip", post=True)
        elif a == "pk_pause":
            self.call("/pause", post=True)
        elif a == "pk_vol":
            if "level" in j:                                            # slider: 0 to 100 %
                v = max(0.0, min(1.0, float(j.get("level", 0)) / 100.0))
                self.call("/volume/%.2f" % v, post=True)
            else:
                up = j.get("cmd") == "up"
                self.call("/vol_up" if up else "/vol_down", post=True)
                v = max(0.0, min(1.0, float(self.cfg.get("vol", 0.8)) + (0.1 if up else -0.1)))
            self.cfg["vol"] = round(v, 2)
            self.save()
        else:
            raise ValueError("Unknown karaoke button")


PIKARAOKE = PiKaraoke()


# The songs bars sing most, by style. Each night the karaoke PC gets the next batch ready (karaoke version + sing along),
# so they start instantly with their words already lined up and graded. Order inside a style = most sung first.
KARAOKE_FAVES = {
    "newcountry": [("Morgan Wallen", "Last Night"), ("Luke Combs", "Fast Car"), ("Zach Bryan", "Something in the Orange"),
                   ("Chris Stapleton", "Tennessee Whiskey"), ("Morgan Wallen", "Whiskey Glasses"), ("Luke Combs", "Beautiful Crazy"),
                   ("Jelly Roll", "Save Me"), ("Bailey Zimmerman", "Rock and A Hard Place"), ("Lainey Wilson", "Watermelon Moonshine"),
                   ("Luke Combs", "When It Rains It Pours"), ("Morgan Wallen", "Wasted On You"), ("Zach Bryan", "I Remember Everything"),
                   ("Cody Johnson", "'Til You Can't"), ("Shaboozey", "A Bar Song (Tipsy)"), ("Post Malone", "I Had Some Help"),
                   ("Jason Aldean", "Try That In A Small Town"), ("Kane Brown", "Heaven"), ("Luke Bryan", "Country Girl (Shake It for Me)"),
                   ("Riley Green", "There Was This Girl"), ("Megan Moroney", "Tennessee Orange")],
    "country": [("Garth Brooks", "Friends in Low Places"), ("Shania Twain", "Man! I Feel Like a Woman!"), ("Carrie Underwood", "Before He Cheats"),
                ("Brooks & Dunn", "Boot Scootin' Boogie"), ("Toby Keith", "Should've Been a Cowboy"), ("Billy Ray Cyrus", "Achy Breaky Heart"),
                ("Tim McGraw", "Something Like That"), ("Kenny Chesney", "She Thinks My Tractor's Sexy"), ("Big & Rich", "Save a Horse (Ride a Cowboy)"),
                ("Alan Jackson", "Chattahoochee"), ("Dixie Chicks", "Goodbye Earl"), ("Rascal Flatts", "Life is a Highway"),
                ("Trace Adkins", "Honky Tonk Badonkadonk"), ("Brad Paisley", "Alcohol"), ("Montgomery Gentry", "Hell Yeah"),
                ("Gretchen Wilson", "Redneck Woman"), ("Joe Diffie", "Pickup Man"), ("Keith Urban", "Somebody Like You")],
    "oldcountry": [("John Denver", "Take Me Home, Country Roads"), ("Patsy Cline", "Crazy"), ("Dolly Parton", "Jolene"),
                   ("Johnny Cash", "Ring of Fire"), ("Kenny Rogers", "The Gambler"), ("Dolly Parton", "9 to 5"),
                   ("Willie Nelson", "On the Road Again"), ("Hank Williams Jr.", "A Country Boy Can Survive"), ("George Strait", "Amarillo by Morning"),
                   ("Tammy Wynette", "Stand by Your Man"), ("Alabama", "Mountain Music"), ("David Allan Coe", "You Never Even Called Me by My Name"),
                   ("Waylon Jennings", "Mammas Don't Let Your Babies Grow Up to Be Cowboys"), ("Charlie Daniels Band", "The Devil Went Down to Georgia"),
                   ("Randy Travis", "Forever and Ever, Amen")],
    "90s": [("Backstreet Boys", "I Want It That Way"), ("Spice Girls", "Wannabe"), ("Whitney Houston", "I Wanna Dance with Somebody"),
            ("TLC", "No Scrubs"), ("Celine Dion", "My Heart Will Go On"), ("Hootie & the Blowfish", "Only Wanna Be with You"),
            ("Sir Mix-a-Lot", "Baby Got Back"), ("Alanis Morissette", "You Oughta Know"), ("Third Eye Blind", "Semi-Charmed Life"),
            ("Sugar Ray", "Every Morning"), ("Goo Goo Dolls", "Iris"), ("No Doubt", "Don't Speak"), ("Britney Spears", "...Baby One More Time"),
            ("Natalie Imbruglia", "Torn"), ("Smash Mouth", "All Star"), ("Vanilla Ice", "Ice Ice Baby"), ("4 Non Blondes", "What's Up")],
    "grunge": [("Nirvana", "Smells Like Teen Spirit"), ("Pearl Jam", "Alive"), ("Stone Temple Pilots", "Plush"), ("Bush", "Glycerine"),
               ("Alice in Chains", "Man in the Box"), ("Soundgarden", "Black Hole Sun"), ("Live", "Lightning Crashes"),
               ("Nirvana", "Come as You Are"), ("Pearl Jam", "Black"), ("Collective Soul", "Shine"), ("Candlebox", "Far Behind"),
               ("Creed", "Higher"), ("Matchbox Twenty", "3AM"), ("Everclear", "Santa Monica"), ("Foo Fighters", "Everlong")],
    "rap": [("Eminem", "Lose Yourself"), ("Notorious B.I.G.", "Juicy"), ("Coolio", "Gangsta's Paradise"), ("Nelly", "Hot in Herre"),
            ("Outkast", "Hey Ya!"), ("Will Smith", "Gettin' Jiggy wit It"), ("Salt-N-Pepa", "Push It"), ("Beastie Boys", "(You Gotta) Fight for Your Right (To Party!)"),
            ("Kanye West", "Gold Digger"), ("50 Cent", "In Da Club"), ("House of Pain", "Jump Around"), ("Eminem", "The Real Slim Shady"),
            ("Missy Elliott", "Work It"), ("Run-D.M.C.", "It's Tricky"), ("Naughty by Nature", "Hip Hop Hooray"),
            ("Sir Mix-A-Lot", "Baby Got Back"), ("Vanilla Ice", "Ice Ice Baby"), ("MC Hammer", "U Can't Touch This"),
            ("Dr. Dre", "Nuthin' but a 'G' Thang"), ("2Pac", "California Love"), ("Snoop Dogg", "Gin and Juice"),
            ("Young MC", "Bust a Move"), ("Tone Loc", "Wild Thing"), ("Warren G", "Regulate"), ("DMX", "Party Up (Up in Here)")],
    "80s": [("Bon Jovi", "You Give Love a Bad Name"), ("Journey", "Any Way You Want It"), ("Poison", "Every Rose Has Its Thorn"),
            ("Guns N' Roses", "Paradise City"), ("Mötley Crüe", "Home Sweet Home"), ("Rick Springfield", "Jessie's Girl"),
            ("John Mellencamp", "Jack & Diane"), ("Tom Petty", "Free Fallin'"), ("AC/DC", "You Shook Me All Night Long"),
            ("Joan Jett & the Blackhearts", "I Love Rock 'n' Roll"), ("Prince", "Purple Rain"), ("Michael Jackson", "Billie Jean"),
            ("a-ha", "Take On Me"), ("Whitesnake", "Here I Go Again"), ("Twisted Sister", "We're Not Gonna Take It"),
            ("Bruce Springsteen", "Dancing in the Dark"), ("Eddie Money", "Take Me Home Tonight"), ("REO Speedwagon", "Can't Fight This Feeling"),
            ("Van Halen", "Jump"), ("George Michael", "Faith")],
    "2000s": [("Nickelback", "How You Remind Me"), ("3 Doors Down", "Kryptonite"), ("Blink-182", "All the Small Things"),
              ("Kid Rock", "All Summer Long"), ("Uncle Kracker", "Follow Me"), ("Lifehouse", "Hanging by a Moment"),
              ("Train", "Drops of Jupiter"), ("Maroon 5", "This Love"), ("Jimmy Eat World", "The Middle"),
              ("Linkin Park", "In the End"), ("Green Day", "Good Riddance (Time of Your Life)"), ("Usher", "Yeah!"),
              ("Smash Mouth", "All Star"), ("Sugar Ray", "Every Morning"), ("Third Eye Blind", "Semi-Charmed Life"),
              ("Goo Goo Dolls", "Iris"), ("Fuel", "Hemorrhage (In My Hands)"), ("Staind", "It's Been Awhile"),
              ("Puddle of Mudd", "Blurry"), ("Black Eyed Peas", "I Gotta Feeling")],
    "classics": [("Journey", "Don't Stop Believin'"), ("Bon Jovi", "Livin' on a Prayer"), ("Queen", "Bohemian Rhapsody"),
                 ("Neil Diamond", "Sweet Caroline"), ("Lynyrd Skynyrd", "Sweet Home Alabama"), ("Toto", "Africa"),
                 ("Billy Joel", "Piano Man"), ("Whitney Houston", "I Will Always Love You"), ("Cyndi Lauper", "Girls Just Want to Have Fun"),
                 ("Bryan Adams", "Summer of '69"), ("The Killers", "Mr. Brightside"), ("Gloria Gaynor", "I Will Survive"),
                 ("Bonnie Tyler", "Total Eclipse of the Heart"), ("Tina Turner", "What's Love Got to Do with It"), ("Creedence Clearwater Revival", "Proud Mary"),
                 ("Def Leppard", "Pour Some Sugar on Me"), ("Guns N' Roses", "Sweet Child O' Mine"), ("Bob Seger", "Old Time Rock and Roll"),
                 ("The Proclaimers", "I'm Gonna Be (500 Miles)"), ("Pat Benatar", "Hit Me with Your Best Shot")],
    "pop": [("Taylor Swift", "Shake It Off"), ("Adele", "Rolling in the Deep"), ("Lizzo", "Truth Hurts"), ("Miley Cyrus", "Party in the U.S.A."),
            ("Katy Perry", "Firework"), ("Bruno Mars", "Uptown Funk"), ("Dua Lipa", "Levitating"), ("Lady Gaga", "Shallow"),
            ("Sabrina Carpenter", "Espresso"), ("Chappell Roan", "Pink Pony Club"), ("Kelly Clarkson", "Since U Been Gone"),
            ("Olivia Rodrigo", "drivers license"), ("Pink", "So What"), ("Lady Gaga", "Bad Romance"), ("Harry Styles", "As It Was")],
}


PREP_MOST = 450                                          # songs in one "get popular songs ready" (the PC's own limit too)


def faves_batch(n):
    """The next n favorites, taking turns through the styles; remembers where it got to."""
    order = [g for g in ("newcountry", "country", "classics", "90s", "grunge", "rap", "80s", "2000s", "oldcountry", "pop") if g in KARAOKE_FAVES]
    flat = []
    for i in range(max(len(v) for v in KARAOKE_FAVES.values())):
        flat += [KARAOKE_FAVES[g][i] for g in order if i < len(KARAOKE_FAVES[g])]
    at = int(PIKARAOKE.cfg.get("faves_at", 0)) % len(flat)
    batch = (flat + flat)[at:at + n]
    PIKARAOKE.cfg["faves_at"] = (at + n) % len(flat)
    PIKARAOKE.save()
    return [{"artist": a, "track": t} for a, t in batch]


CHART_GENRES = {"country": 6, "hip-hop": 18, "pop": 14, "rock": 21, "alternative": 20,    # Apple's genre numbers
                "r&b": 15, "dance": 17, "singer-songwriter": 10, "soundtrack": 16, "holiday": 8}


def chart_feed(gid):
    """Apple's top songs for one style: 200 if it will give them, else 100, else 50."""
    for limit in (200, 100, 50):
        try:
            j = get_json(f"https://itunes.apple.com/us/rss/topsongs/limit={limit}/genre={gid}/json")
            e = (j.get("feed") or {}).get("entry") or []
            if e:
                return e if isinstance(e, list) else [e]
        except Exception:
            continue
    raise OSError("no chart")


NOT_THE_SONG = re.compile(r"\b(live|remix(ed)?|karaoke|instrumental|acoustic|demo|commentary|interlude|skit|intro|outro|a ?cappella|"
                          r"reprise|voice memo|mix|edit|sped up|slowed|stripped|session|version|medley|mono|bonus)\b", re.I)


SPOT_TAIL = re.compile(r"\s+[-–]\s+[^-–]*\b(remaster(ed)?|version|edit|mix|mono|stereo|single|bonus|from|feat\.?|with)\b.*$", re.I)
SPOT_LIB = {"at": 0.0, "songs": []}


def spot_clean(name):
    """ "Dreams - 2004 Remaster" / "Last Night (feat. X)" -> the song's own name; "" for one that isn't the song."""
    t = SPOT_TAIL.sub("", name or "")
    t = re.sub(r"\s*[\(\[][^)\]]*\b(feat|ft|with|remaster(ed)?|version|edit|mono|stereo|bonus|from)\b[^)\]]*[\)\]]", "", t, flags=re.I).strip()
    return "" if not t or re.search(r"\b(live|karaoke|instrumental|commentary|interlude|skit|remix|a ?cappella|acoustic|demo)\b", name or "", re.I) else t


def spotify_songs():
    """The owner's own music from Spotify, best guesses first: his most played songs, his liked songs, every song on
    his playlists, then the top ten of his most played artists. Read once a day. Needs the read permissions
    (SPOTIFY_READ: reconnect Spotify once from the app); [] without them or if Spotify can't be reached."""
    if SPOTIFY_READ not in SPOTIFY.cfg.get("scope", "") or not SPOTIFY.cfg.get("refresh"):
        return []
    if SPOT_LIB["songs"] and time.time() - SPOT_LIB["at"] < 86400:
        return SPOT_LIB["songs"]
    out, seen = [], set()

    def add(tr):
        if not isinstance(tr, dict) or tr.get("is_local") or tr.get("type", "track") != "track":
            return
        t, a = spot_clean(tr.get("name")), ((tr.get("artists") or [{}])[0].get("name") or "").strip()
        if t and a and (t.lower(), a.lower()) not in seen:
            seen.add((t.lower(), a.lower()))
            out.append({"artist": a, "track": t})

    def pages(path, params, most, pick):
        got, off = 0, 0
        while got < most:
            j = SPOTIFY.api("GET", path, dict(params, limit=50, offset=off))
            items = j.get("items") or []
            for it in items:
                pick(it)
            got, off = got + len(items), off + 50
            if len(items) < 50:
                break
            time.sleep(0.3)

    def step(what, fn):
        try:
            fn()
        except Exception as e:                               # one part failing (a playlist Spotify won't show) isn't the end
            print("spotify songs:", what, e, file=sys.stderr)

    for rng in ("short_term", "medium_term", "long_term"):
        step("top " + rng, lambda: pages("/me/top/tracks", {"time_range": rng}, 100, add))
    step("liked", lambda: pages("/me/tracks", {}, 2000, lambda it: add(it.get("track"))))
    lists = []
    step("playlists", lambda: pages("/me/playlists", {}, 200, lists.append))
    for pl in lists:
        if pl and pl.get("id"):
            step("playlist " + str(pl.get("name"))[:30],
                 lambda pl=pl: pages("/playlists/%s/tracks" % pl["id"], {"fields": "items(track(name,type,is_local,artists(name)))"},
                                     1000, lambda it: add(it.get("track"))))
    arts = []
    for rng in ("medium_term", "long_term"):
        step("top artists " + rng, lambda: pages("/me/top/artists", {"time_range": rng}, 50, arts.append))
    done = set()
    for ar in arts:
        if ar and ar.get("id") and ar["id"] not in done:
            done.add(ar["id"])
            step("artist " + str(ar.get("name"))[:30],
                 lambda ar=ar: [add(t) for t in (SPOTIFY.api("GET", "/artists/%s/top-tracks" % ar["id"], {"market": "US"}).get("tracks") or [])])
            time.sleep(0.3)
    if out:
        SPOT_LIB.update(at=time.time(), songs=out)
    print(f"spotify songs: {len(out)} of the owner's own ({len(lists)} playlists, {len(done)} artists)", file=sys.stderr)
    return out


def spotify_batch(n):
    """The next n of the owner's own Spotify songs that haven't been sent to the karaoke PC yet."""
    if n <= 0:
        return []
    sent = set(SPOTIFY.cfg.get("lib_sent", []))
    out = []
    for x in spotify_songs():
        k = f"{x['artist']}|{x['track']}".lower()
        if k not in sent:
            sent.add(k)
            out.append(x)
            if len(out) >= n:
                break
    if out:
        SPOTIFY.cfg["lib_sent"] = sorted(sent)[-20000:]
        SPOTIFY.save()
    return out


def artist_names():
    """Every artist the bar already knows: the favorites, the guests' page lists, and the charts sent so far. The first
    name only ("Post Malone" out of "Post Malone & Morgan Wallen")."""
    names, seen = [], set()
    raw = [a for v in KARAOKE_FAVES.values() for a, _ in v] + [x["artist"] for x in guest_lists()] \
        + [k.split("|")[0] for k in PIKARAOKE.cfg.get("chart_sent", [])]
    for a in raw:
        a = re.split(r"\s*(?:,|&| and | feat\.?| ft\.?| featuring | x | with )\s*", a.strip(), maxsplit=1, flags=re.I)[0].strip()
        if len(a) >= 2 and a.lower() not in seen:
            seen.add(a.lower())
            names.append(a)
    return names


def artist_batch(n, artists=10, each=15):
    """The best-known songs of artists the bar already plays, a few artists per batch, going round the list and
    remembering what was sent (Andrew, Dec 12: fill the drive; the charts and the lists alone run dry in a day or two).
    Apple's catalog, no key needed: find the artist, then its songs in the order Apple lists them (most popular first).
    Other takes of a song (live, remix, acoustic ...) are left out. [] if Apple can't be reached."""
    names = artist_names()
    if not names:
        return []
    sent = set(PIKARAOKE.cfg.get("artist_sent", []))
    at = int(PIKARAOKE.cfg.get("artist_at", 0)) % len(names)
    out, used = [], 0
    for name in (names + names)[at:at + len(names)]:
        if len(out) >= n or used >= artists:
            break
        used += 1
        try:
            time.sleep(3)                                     # Apple allows about 20 questions a minute
            r = get_json("https://itunes.apple.com/search?" + urllib.parse.urlencode(
                {"term": name, "entity": "musicArtist", "limit": 3, "country": "US"})).get("results") or []
            hit = next((x for x in r if (x.get("artistName") or "").lower() == name.lower()), r[0] if r else None)
            if not hit or not hit.get("artistId"):
                continue
            time.sleep(3)
            songs = get_json("https://itunes.apple.com/lookup?" + urllib.parse.urlencode(
                {"id": hit["artistId"], "entity": "song", "limit": 50, "country": "US"})).get("results") or []
        except Exception as e:
            print("artist songs:", name, e, file=sys.stderr)
            break                                             # Apple isn't answering: try again next batch, same place
        got, mine = 0, set()
        for x in songs:
            t = re.sub(r"\s*[\(\[](feat|ft|with)[^)\]]*[\)\]]", "", (x.get("trackName") or ""), flags=re.I).strip()
            a = (x.get("artistName") or "").strip()
            k = f"{name}|{t}".lower()
            if (x.get("wrapperType") != "track" or not t or not a or NOT_THE_SONG.search(t) or k in sent or t.lower() in mine
                    or name.lower() not in a.lower()):
                continue
            mine.add(t.lower())
            sent.add(k)
            out.append({"artist": name, "track": t})
            got += 1
            if got >= each:
                break
    else:
        used = len(names)
    PIKARAOKE.cfg["artist_sent"] = sorted(sent)[-20000:]
    PIKARAOKE.cfg["artist_at"] = (at + used) % len(names)
    PIKARAOKE.save()
    return out[:n]


def chart_batch(n):
    """New songs from this week's charts (Apple's top songs by style), taking turns through the styles, skipping ones
    already sent. Keeps the library growing with what people are hearing now. [] if the charts can't be reached."""
    sent = set(PIKARAOKE.cfg.get("chart_sent", []))
    out, gs = [], list(CHART_GENRES.items())
    start = int(PIKARAOKE.cfg.get("chart_at", 0)) % len(gs)
    gs = gs[start:] + gs[:start]
    per = max(2, n // len(gs) + 1)
    for name, gid in gs:
        try:
            entries = chart_feed(gid)
        except Exception as e:
            print("charts:", name, e, file=sys.stderr)
            continue
        got = 0
        for e in entries:
            track = ((e.get("im:name") or {}).get("label") or "").strip()
            artist = ((e.get("im:artist") or {}).get("label") or "").strip()
            k = f"{artist}|{track}".lower()
            if track and artist and k not in sent:
                out.append({"artist": artist, "track": track})
                sent.add(k)
                got += 1
                if got >= per:
                    break
        if len(out) >= n:
            break
    PIKARAOKE.cfg["chart_sent"] = sorted(sent)[-20000:]
    PIKARAOKE.cfg["chart_at"] = start + 1
    PIKARAOKE.save()
    return out                                            # (all of them: every one was just marked as sent)


def page_list(key, page=None):
    """One song list from the guests' page (play.html), as [{"track", "artist"}]: there is one copy of each list,
    and it lives in that page."""
    if page is None:
        try:
            with open(os.path.join(HERE, "play.html"), encoding="utf-8") as f:
                page = f.read()
        except OSError:
            return []
    m = re.search(r'\n\s*%s: \{label: "[^"]+".*?songs: \[(.*?)\]\]\}' % key, page, re.S)
    out = []
    for t, a in re.findall(r'\["((?:[^"\\]|\\.)+)",\s*"((?:[^"\\]|\\.)+)"\]', (m.group(1) + "]") if m else ""):
        out.append({"track": t.replace('\\"', '"').replace("\\'", "'"), "artist": a.replace('\\"', '"').replace("\\'", "'")})
    return out


def guest_lists():
    """The song lists on the guests' page (USA Top 100, Country, Duets, Everyone sings, Christmas, 90s & 2000s, Easy
    first song), read from play.html itself so there is one copy of them. These are what guests tap most.
    (The Taylor Swift list is not in here: it is every song she has, about 250, and goes out through taylor_batch.)"""
    try:
        with open(os.path.join(HERE, "play.html"), encoding="utf-8") as f:
            page = f.read()
    except OSError:
        return []
    out, seen = [], set()
    for key in ("top", "room", "easy", "country", "duets", "decades", "xmas"):
        for x in page_list(key, page):
            k = (x["track"].lower(), x["artist"].lower())
            if k not in seen:
                seen.add(k)
                out.append(x)
    return out


def taylor_batch(n):
    """Andrew, Dec 14: "I need a Taylor Swift genre ... and then start going through all Taylor Swift songs." The
    guests' page lists every one (about 250, the big ones first). This hands the karaoke PC the next ones each
    batch: up to 200 at a time until it has been through the whole list once, then 20 a batch, round and round, so
    a song that couldn't be found one day gets another go (the ones the PC already has cost it nothing)."""
    songs = page_list("taylor")
    if not songs or n <= 0:
        return []
    given = int(PIKARAOKE.cfg.get("taylor_given", 0))
    n = min(n, 200, len(songs) - given) if given < len(songs) else min(n, 20)   # first time through / topping up
    at = given % len(songs)
    out = (songs + songs)[at:at + n]
    PIKARAOKE.cfg["taylor_given"] = given + len(out)
    PIKARAOKE.save()
    return out


def prep_popular():
    """Send the karaoke PC the songs people sing most (Basement Top 10, guests' requests and everything played in
    the last week), every song on the guests' page lists, a batch of bar favorites and this week's charts, so it
    gets both versions ready. Songs it already has cost it nothing.
    Returns how many songs were sent, or None if our player isn't there."""
    try:
        info = json.loads(PIKARAOKE.call("/api/info", timeout=3) or b"{}")
    except Exception:
        return None
    if info.get("app") != "barkaoke":
        return None
    if (info.get("prep") or {}).get("running"):
        return 0                                             # still on the last batch: don't use up the next one
    seen, songs = set(), []
    for x in PLAYS.tonight() + PLAYS.asked(15) + PLAYS.recent(7) + PLAYS.faves(25):
        k = (x["track"].lower(), x["artist"].lower())
        if k not in seen:
            seen.add(k)
            songs.append({"track": x["track"], "artist": x["artist"]})
    songs = songs[:40]
    have = {(x["track"].lower(), x["artist"].lower()) for x in songs}
    songs += [x for x in guest_lists() if (x["track"].lower(), x["artist"].lower()) not in have]   # what guests can tap
    have |= {(x["track"].lower(), x["artist"].lower()) for x in songs}
    songs += [x for x in faves_batch(60) if (x["track"].lower(), x["artist"].lower()) not in have]   # the bar favorites, by style
    have |= {(x["track"].lower(), x["artist"].lower()) for x in songs}
    try:
        fresh = lambda got: [x for x in got if (x["track"].lower(), x["artist"].lower()) not in have]
        room = lambda: max(0, PREP_MOST - len(songs))         # each well gives only what still fits: what it hands over it marks as sent
        songs += fresh(taylor_batch(room()))                  # every Taylor Swift song, until they're all through
        have |= {(x["track"].lower(), x["artist"].lower()) for x in songs}
        mine = fresh(spotify_batch(min(120, room())))         # the owner's own music first
        songs += mine
        have |= {(x["track"].lower(), x["artist"].lower()) for x in songs}
        songs += fresh(chart_batch(min(40 if mine else 60, room())))
        have |= {(x["track"].lower(), x["artist"].lower()) for x in songs}
        songs += fresh(artist_batch(min(60 if mine else 100, room())))   # this week's charts
    except Exception as e:
        print("charts:", e, file=sys.stderr)
    PIKARAOKE.send("/api/prep", json.dumps({"songs": songs[:PREP_MOST]}).encode(), "application/json", timeout=5)
    return len(songs[:PREP_MOST])


def pc_singing():
    """Is somebody's song playing or waiting in line on the karaoke PC right now? The open mic's own songs (nobody
    picked them) don't count: Dec 13 it played all evening, so the 7 pm and 11 pm batches never started. (Can't
    tell: say yes, and leave it alone.)"""
    try:
        st = json.loads(PIKARAOKE.call("/api/state", timeout=3) or b"{}")
        now = st.get("now") or {}
        return bool((now and not now.get("open_mic")) or st.get("queue"))
    except Exception:
        return True


def pc_prep_running():
    """Is the karaoke PC still working through the last batch? (Can't tell: say yes.) A batch sent while one is
    running is thrown away by the PC, and its songs would count as sent."""
    try:
        return bool((json.loads(PIKARAOKE.call("/api/info", timeout=3) or b"{}").get("prep") or {}).get("running"))
    except Exception:
        return True


PC_VERSION_URL = "https://raw.githubusercontent.com/callis11/barkaoke/main/karaoke-pc/pc-version.txt"


def pc_update_due():
    """Is a newer karaoke PC version out than the one it's running? It installs it within 15 minutes and restarts the
    player, and a batch sent just before that is thrown away with its songs counted as sent. (Can't tell: say no.)"""
    try:
        have = str(json.loads(PIKARAOKE.call("/api/info", timeout=3) or b"{}").get("version") or "").strip()
        with urllib.request.urlopen(PC_VERSION_URL + "?t=%d" % time.time(), timeout=8) as r:
            latest = r.read().decode("utf-8", "replace").strip()
        return have.isdigit() and latest.isdigit() and int(latest) > int(have)
    except Exception:
        return False


def pc_update_ask():
    """The 🔄 Update button on the karaoke PC's own admin page (Andrew, Dec 31: "Add update button to admin tab"): what
    the Update Karaoke shortcut on its desktop does, from the phone. Looks up the newest version (from the exact
    commit GitHub's main is at: the plain address can be 5 minutes behind a push), and when the PC isn't on it, asks
    the PC to install it now. {"ok", "have", "latest", "same", "started", "error"}."""
    out = {"ok": False, "have": "", "latest": "", "same": False, "started": False, "error": ""}
    try:
        out["have"] = str(json.loads(PIKARAOKE.call("/api/info", timeout=6) or b"{}").get("version") or "").strip()
    except Exception:
        return dict(out, error="The karaoke PC's player didn't answer")
    url = PC_VERSION_URL
    try:
        req = urllib.request.Request("https://api.github.com/repos/callis11/barkaoke/git/ref/heads/main", headers={"User-Agent": "bar-ticker"})
        with urllib.request.urlopen(req, timeout=8) as r:
            sha = str((json.loads(r.read()).get("object") or {}).get("sha") or "")
        if re.fullmatch(r"[0-9a-f]{40}", sha):
            url = "https://raw.githubusercontent.com/callis11/barkaoke/%s/karaoke-pc/pc-version.txt" % sha
    except Exception:
        pass
    try:
        with urllib.request.urlopen(url + "?t=%d" % time.time(), timeout=8) as r:
            latest = r.read(32).decode("utf-8", "replace").strip()
        out["latest"] = latest if latest.isdigit() else ""
    except Exception:
        pass
    if out["latest"] and out["latest"] == out["have"]:
        return dict(out, ok=True, same=True)
    try:                                                   # not the newest, or the newest couldn't be looked up: ask anyway
        r = json.loads(PIKARAOKE.send("/api/update_now", b"{}", "application/json", timeout=40) or b"{}")
        out.update(ok=bool(r.get("ok")), started=bool(r.get("started")), error=str(r.get("error") or "")[:160])
    except Exception as e:
        out["error"] = "The karaoke PC didn't take it: " + str(e)[:80]
    return out


def prep_loop():
    """Keep the karaoke PC stocked so few songs ever have to be worked out on the spot (Andrew, Dec 12: the wait
    between songs is what matters). At 4 am, and at 9 am, 2 pm, 7 pm and 11 pm whenever nobody is singing: send it the
    next batch to get ready (the bar's songs, the guests' page lists, favorites by style, this week's charts). It
    fetches them quietly, lines them up carefully, and gives way to anyone who picks a song. A batch still running
    is left to finish.
    A time that went by while people were singing (or the PC was off) is made up: once the singing stops and the
    last batch is more than 5 hours old, the next one goes out, within 10 minutes. When the last batch went out is
    kept in pikaraoke.json ("prep_at"), so a ticker restart neither repeats a batch nor forgets one is due."""
    last = {}
    while True:
        time.sleep(600)
        try:
            PIKARAOKE.push_hits()                        # (the open mic's "Basement hits" list, whatever the music mode)
            now = datetime.now()
            since = time.time() - float(PIKARAOKE.cfg.get("prep_at") or 0)
            if since < 3.5 * 3600:                       # the times are 4 hours apart at the closest: never sooner
                continue                                 # (this also covers a ticker restart just after a batch)
            if now.hour == 4:
                slot = 4
            elif pc_singing():
                slot = None
            else:
                slot = now.hour if now.hour in (9, 14, 19, 23) else "made up" if since > 5 * 3600 else None
            if slot is None or (slot != "made up" and last.get(slot) == now.date()) or pc_prep_running() or pc_update_due():
                continue                                 # (busy, or about to restart for an update: ask again in 10 minutes)
            n = prep_popular()
            last[slot] = now.date()
            PIKARAOKE.cfg["prep_at"] = time.time()
            PIKARAOKE.save()
            print("karaoke PC prep (%s):" % slot, n, file=sys.stderr)
        except Exception as e:
            print("karaoke PC prep:", e, file=sys.stderr)


def pikaraoke_loop():
    """PiKaraoke night: follow the song on the second Pi and put its words on the ticker, lined up with its clock."""
    key, first_seen, lastpos, lastchg, tick = None, 0.0, None, 0.0, 0
    pc_wait, pc_next, secs, pc_retry = False, 0.0, 0, 0.0
    while True:
        try:
            if not PIKARAOKE.active():
                if PIKARAOKE.driving:
                    PIKARAOKE.driving, key = False, None
                    KARAOKE.act("stop")
                PIKARAOKE.note = ""
                time.sleep(2)
                continue
            n = PIKARAOKE.poll(with_queue=(tick % 3 == 0))
            tick += 1
            name = (n or {}).get("now_playing")
            if n and name and n.get("now_playing_position") is not None and not n.get("open_mic"):
                # count it for the Top 10 / faves (both versions = one song; the open mic's songs nobody picked don't
                # count). Before the words check: a stand-in (Karaoke Go) has no words to line up, and skipped this,
                # so its Top 10 never filled (Andrew, Dec 25).
                try:
                    tr, ar, _ = pk_split(name)
                    PLAYS.seen({"id": "pk:" + re.sub(r"\W+", "", (tr + "|" + ar).lower()), "track": tr, "artist": ar,
                                "playing": not n.get("is_paused"), "pos": float(n["now_playing_position"])}, n.get("now_playing_user"))
                except Exception:
                    pass
            if n is None or not name or not PIKARAOKE.words_on():
                gone = n is not None or time.time() - PIKARAOKE.seen_at > 15       # (a short wifi hiccup keeps the words up)
                if PIKARAOKE.driving and gone:
                    PIKARAOKE.driving = False
                    KARAOKE.act("stop")
                    key = None                                               # ...and when the song is seen again, load its words again
                if n is not None and not name:                              # (before: the words stayed off for the rest of that song)
                    key = None
                time.sleep((2.5 if STANDIN[0] else 1) if n is not None else 3)
                continue
            k = (name, n.get("now_playing_url"))
            if k != key:                                                     # a new song: ask the karaoke PC for its words
                key, first_seen, lastpos, PIKARAOKE.note, PIKARAOKE.source = k, time.time(), None, "", ""
                secs = n.get("now_playing_duration") or 0
                pc_wait, pc_next = True, 0.0
                if PIKARAOKE.driving:
                    KARAOKE.act("stop")
                PIKARAOKE.driving = False
            if pc_wait and time.time() >= pc_next:
                pc_next = time.time() + 3
                w = PIKARAOKE.pc_words(name)
                if w and w.get("status") == "ready" and w.get("lines"):
                    # the PC did all the work: words already timed to this video. The ticker just shows them.
                    lrc = "\n".join("[%02d:%05.2f]%s" % (int(max(0.0, t) // 60), max(0.0, t) % 60, x) for t, x in w["lines"])
                    KARAOKE.load_record({"syncedLyrics": lrc, "trackName": w.get("title") or name,
                                         "artistName": w.get("artist") or "", "duration": secs}, w.get("title") or name, w.get("artist") or "", secs)
                    with KARAOKE.lock:
                        KARAOKE.hold, KARAOKE.shift = 0.0, 0.0              # PiKaraoke's clock is the real one; no tap fixes needed
                    PIKARAOKE.driving, pc_wait = True, False
                    PIKARAOKE.source = "pc-" + str(w.get("source") or "timed")
                    PIKARAOKE.note = ("Words lined up to the video by the karaoke PC" if w.get("source") != "screen"
                                      else "Words read off the video by the karaoke PC")
                elif w and w.get("status") == "none":
                    pc_wait, PIKARAOKE.note, PIKARAOKE.source = False, "No words found for this one", "pc"
                elif w and (w.get("status") in ("working", "queued") or time.time() - first_seen < 20):
                    if not PIKARAOKE.source:                                 # words right away from the ticker's own lookup;
                        r, track, artist = pk_find_words(name, secs)         # the PC's lined-up words replace them when ready
                        if r:
                            KARAOKE.load_record(r, track, artist, secs)
                            with KARAOKE.lock:
                                KARAOKE.hold = 0.0
                            PIKARAOKE.driving, PIKARAOKE.source = True, "ticker-wait"
                        else:
                            PIKARAOKE.source = "none-yet"
                    PIKARAOKE.note = "Words now; the karaoke PC is lining them up exactly (a minute or two)…"
                else:                                                        # word finder not running (or doesn't know this song): backup
                    pc_wait, pc_retry = False, time.time() + 600            # ...but keep asking the PC: its words are better
                    r, track, artist = pk_find_words(name, secs)
                    if r:
                        KARAOKE.load_record(r, track, artist, secs)
                        with KARAOKE.lock:
                            KARAOKE.hold = 0.0
                        PIKARAOKE.driving, PIKARAOKE.source = True, "ticker"
                        PIKARAOKE.note = "Karaoke PC word finder not answering: using the ticker's own lookup"
                    else:
                        PIKARAOKE.note, PIKARAOKE.source = "No timed words found for this one", "ticker"
            elif not pc_wait and PIKARAOKE.source == "ticker" and time.time() < pc_retry and time.time() >= pc_next:
                pc_next = time.time() + 8                                    # the PC got to it after all: switch to its words
                w = PIKARAOKE.pc_words(name)
                if w and w.get("status") == "ready" and w.get("lines"):
                    pc_wait, pc_next = True, 0.0
            if PIKARAOKE.driving:
                now, playing, pos = time.time(), not n.get("is_paused"), n.get("now_playing_position")
                est = None
                if pos is not None:
                    pos = float(pos)
                    if lastpos is None or abs(pos - lastpos) > 1e-6:
                        lastpos, lastchg = pos, now
                    est = pos + (now - lastchg) if playing else pos          # it reports about once a second: fill in between
                elif playing:
                    est = now - first_seen                                   # no position yet: count from when we saw it start
                if est is None:
                    KARAOKE.sync(None, False)
                else:
                    # PiKaraoke has its own timing offset: take Spotify's speaker-delay offset back out, put this one in
                    # the PC lined the words up to this exact video: only the ticker's own small lead on top (pc_offset;
                    # the old Early/Late from PiKaraoke days, "offset", put the ticker 4.5 s behind: it stays out of it).
                    off = PIKARAOKE.pc_offset() if PIKARAOKE.pc_timed() else PIKARAOKE.offset()   # (pc: a small lead, see pc_offset)
                    KARAOKE.sync(est - KARAOKE.offset - off, playing)
            time.sleep(0.5 if PIKARAOKE.driving else 1.5)
        except Exception as e:
            print("PiKaraoke loop:", e, file=sys.stderr)
            time.sleep(3)


FILL_QUIET = 60          # seconds of no music (and no requests) before it starts random songs
FILL_WINDOW = 2 * 3600   # ...only if music was on within the last 2 hours (so it never starts by itself at 3 am)


def fill_loop():
    """Keep the music going: if the bar goes quiet for a minute with nothing requested, play random songs."""
    quiet_since, idle_since = None, None
    while True:
        juke = SPOTIFY.jukebox() and SPOTIFY.requests
        time.sleep(2 if juke else 10)
        try:
            if not SPOTIFY.cfg.get("refresh"):
                continue
            p = SPOTIFY.playing()
            if SPOTIFY.jukebox():                      # jukebox: the next request starts when a song ends, or after 15 s of quiet
                SPOTIFY.now = {k: p[k] for k in ("track", "artist", "playing")} if p else None
                if p and p["playing"]:
                    idle_since = None
                else:
                    idle_since = idle_since or time.time()
                SPOTIFY.singer = SPOTIFY.sent["who"] if SPOTIFY.sent and p and SPOTIFY.sent["id"] == p["id"] else None
                if SPOTIFY.music_on() and SPOTIFY.requests and ((p and p["playing"] and p["secs"] and p["secs"] - (p["pos"] + time.time() - p["at"]) < 3)
                                         or (idle_since and time.time() - idle_since > 15)):
                    SPOTIFY.play_now(SPOTIFY.fair(SPOTIFY.singer)[0], auto=True)
                    idle_since = None
                    continue
            if not SPOTIFY.follow:                       # (while following, the karaoke loop counts plays)
                PLAYS.seen(p, None)
            if not (SPOTIFY.cfg.get("fill", True) and SPOTIFY.music_on()):
                quiet_since = None
                continue
            now = time.time()
            if p and p["playing"]:
                SPOTIFY.last_music, quiet_since = now, None
                continue
            if now - SPOTIFY.last_music > FILL_WINDOW or SPOTIFY.requests or SPOTIFY.held or GAME.state != "off":
                quiet_since = None
                continue
            quiet_since = quiet_since or now
            wait = 6 if SPOTIFY.sent else FILL_QUIET         # a request just finished: go straight into the mix
            if now - quiet_since >= wait and now - SPOTIFY.filled_at > 20:
                if SPOTIFY.fill():
                    SPOTIFY.last_music = now
                quiet_since = None
        except Exception as e:
            SPOTIFY.note = ("Keep the music going: " + str(e)[:60], time.time())
            time.sleep(50)


def spotify_loop():
    """Runs the follow loop forever: if anything in it ever goes wrong, note it, make sure a song we paused
    gets started again, and carry on (before, one error stopped it for good, leaving the song paused)."""
    while True:
        try:
            _spotify_loop()
        except Exception as e:
            SPOTIFY.note = ("Karaoke hiccup: " + str(e)[:80], time.time())
            print("spotify_loop:", repr(e), flush=True)
        if SPOTIFY.held:
            try:
                SPOTIFY.resume(SPOTIFY.held)
            except Exception:
                pass
            SPOTIFY.held = None
        time.sleep(2)


def _spotify_loop():
    """While 'Sing along with Spotify' is on: keep the karaoke words on whatever's playing, in time."""
    last_id = None
    while True:
        if SPOTIFY.quiet() and SPOTIFY.follow:          # switched to jukebox: no words, back to the ticker
            SPOTIFY.follow, SPOTIFY.auto_on, SPOTIFY.singer = False, False, None
            KARAOKE.act("stop")
            last_id = None
        if not SPOTIFY.follow and SPOTIFY.cfg.get("auto") and SPOTIFY.cfg.get("refresh") and not SPOTIFY.quiet() and not PIKARAOKE.active():
            try:                                           # auto: start the words when Spotify starts playing
                p = SPOTIFY.playing()
                SPOTIFY.now = {k: p[k] for k in ("track", "artist", "playing")} if p else None
                SPOTIFY.err = ""
                if p and p["playing"]:
                    SPOTIFY.follow, SPOTIFY.auto_on, SPOTIFY.quiet_since = True, True, None
                    KARAOKE.load_record(None); KARAOKE.title = ""
                    continue
            except Exception as e:
                SPOTIFY.err = str(e)[:120]
            time.sleep(4)
            continue
        if not SPOTIFY.follow:
            last_id = None
            if time.time() < SPOTIFY.peek_until or SPOTIFY.shows_song():   # request page / crawl's "Now playing"
                try:
                    p = SPOTIFY.playing()
                    SPOTIFY.now = {k: p[k] for k in ("track", "artist", "playing")} if p else None
                    if p and SPOTIFY.jukebox():
                        PLAYS.seen(p, SPOTIFY.singer)          # jukebox songs count for the Basement Top 10 too
                    key = (SPOTIFY.now or {}).get("track"), (SPOTIFY.now or {}).get("playing"), SPOTIFY.singer
                    if key != NOWPLAY["last"]:
                        NOWPLAY["last"], NOWPLAY["dirty"] = key, True
                        tr = (SPOTIFY.now or {}).get("track")
                        if tr and tr != NOWPLAY.get("track") and (SPOTIFY.now or {}).get("playing") and np_how() == "new":
                            NOWPLAY["banner"] = {"text": np_text(), "t0": time.time()}
                        if tr:
                            NOWPLAY["track"] = tr
                except Exception:
                    pass
                time.sleep(5 if SPOTIFY.shows_song() and time.time() >= SPOTIFY.peek_until else 3)
            else:
                time.sleep(1)
            continue
        try:
            p = SPOTIFY.playing()
            SPOTIFY.err = ""
        except Exception as e:
            SPOTIFY.err, p = str(e)[:120], None
            time.sleep(5)
            continue
        SPOTIFY.last_p = p
        SPOTIFY.now = {k: p[k] for k in ("track", "artist", "playing")} if p else None
        if SPOTIFY.auto_on:                                 # started by itself: back to the ticker 30 s after the music stops
            if p and p["playing"]:
                SPOTIFY.quiet_since = None
            elif SPOTIFY.quiet_since is None:
                SPOTIFY.quiet_since = time.time()
            elif time.time() - SPOTIFY.quiet_since > 30 and not SPOTIFY.requests and not SPOTIFY.sent:
                SPOTIFY.follow, SPOTIFY.auto_on, SPOTIFY.quiet_since, SPOTIFY.singer = False, False, None, None
                KARAOKE.act("stop")
                last_id = None
                continue
        if p and p["id"] != last_id:
            had_song, last_id = last_id is not None, p["id"]
            # a short pause between songs: the TV catches up, the mic gets a clean start, the next singer gets ready
            gap = float(SPOTIFY.cfg.get("song_gap", 4))
            hit = SPOTIFY.sent if SPOTIFY.sent and SPOTIFY.sent["id"] == p["id"] else None
            if hit:
                gap = max(gap, INTRO_SECS)                 # someone's request: show who's up and count them in
            held = False
            if not SPOTIFY.last_dev:
                SPOTIFY.device()
            if gap > 0 and (had_song or hit) and p["playing"] and GAME.state == "off":
                try:
                    dev = SPOTIFY.device()
                    SPOTIFY.api("PUT", "/me/player/pause"); held = True
                    SPOTIFY.held = dev or "?"
                    gap_end = time.time() + gap
                except Exception:
                    held = False
            SPOTIFY.singer = hit["who"] if hit else None
            if hit:                                        # it's up: hand Spotify the next one so it plays right after
                SPOTIFY.sent = None
                k = hit["who"].lower(); SPOTIFY.sung[k] = SPOTIFY.sung.get(k, 0) + 1
            SPOTIFY.requests = [r for r in SPOTIFY.requests if time.time() - r["at"] < 3 * 3600]
            if ENGINE.live():                              # the karaoke PC finds this song's words and times them
                r = None
            else:
                try:                                       # a new song: get its words
                    r = lrclib_match(p["track"], p["artist"], p["album"], p["secs"])
                except Exception:
                    r = None
                KARAOKE.load_record(r, p["track"], p["artist"], p["secs"])
            SYNCLOG.note("source", "request" if hit else "mix" if p.get("uri") in SPOTIFY.mix else "other")
            if held and hit:
                KARAOKE.intro = {"who": hit["who"], "track": p["track"], "artist": p["artist"], "until": gap_end}
            if held:                                       # wait out the gap, then start the song from the very top
                time.sleep(max(0, gap_end - time.time()))
                try:
                    SPOTIFY.restart(p, dev)                # (plays it again from 0:00: TVs that ignore "seek" still start clean)
                    SYNCLOG.note("restart", "play")
                    time.sleep(1.0)
                    q = SPOTIFY.playing()
                    if not (q and q["playing"]):
                        SPOTIFY.resume(dev)
                    SPOTIFY.held = None
                    SPOTIFY.err = ""
                except Exception:
                    SYNCLOG.note("restart", "seek")
                    try:
                        SPOTIFY.api("PUT", "/me/player/seek", dict({"position_ms": 0}, **({"device_id": dev} if dev else {})))
                    except Exception:
                        pass
                try:
                    if SPOTIFY.held:
                        SPOTIFY.resume(dev)
                    SPOTIFY.held = None
                    SPOTIFY.err = ""
                except Exception as e:
                    SPOTIFY.note = ("Couldn't restart the song after the pause (" + str(e)[:60] + "). Press play, or set the pause to 0 s.", time.time())
                KARAOKE.intro = None
                if not ENGINE.live():
                    KARAOKE.rearm_mic()
                continue                                   # fresh look at Spotify before lining up the words
        SPOTIFY.save_requests()
        if SPOTIFY.sent and time.time() - SPOTIFY.sent["sent_at"] > 20 * 60:
            SPOTIFY.sent = None                            # never came up (skipped past it?): move on
        if p and p["playing"]:
            SPOTIFY.idle_since = None
        elif SPOTIFY.idle_since is None:
            SPOTIFY.idle_since = time.time()
        if SPOTIFY.music_on() and SPOTIFY.requests and SPOTIFY.idle_since and time.time() - SPOTIFY.idle_since > 15:
            try:                                           # nothing on: don't queue it behind silence, start it
                if SPOTIFY.play_now(SPOTIFY.fair(SPOTIFY.singer)[0], auto=True) is False:
                    SPOTIFY.idle_since = time.time()       # TV's off: try again later, don't wake it
            except Exception as e:
                SPOTIFY.note = ("Couldn't start the next request: " + str(e)[:60], time.time())
        if SPOTIFY.music_on() and SPOTIFY.requests and p and p["playing"] and p["secs"] and p["secs"] - (p["pos"] + time.time() - p["at"]) < 3:
            try:                                           # song's ending and someone's waiting: their song is next
                SPOTIFY.play_now(SPOTIFY.fair(SPOTIFY.singer)[0], auto=True)
            except Exception as e:
                SPOTIFY.note = ("Couldn't start the next request: " + str(e)[:60], time.time())
        if p:
            PLAYS.seen(p, SPOTIFY.singer)
            if not ENGINE.live():
                KARAOKE.sync(p["pos"] + (time.time() - p["at"]), p["playing"])
        elif KARAOKE.on and KARAOKE.title and not ENGINE.live():
            KARAOKE.sync(None, False)
        if KARAOKE.hold:                                   # watching for Spotify's catch-up at the start of a song
            time.sleep(1)
            continue
        time.sleep(2)


# ---------------------------------------------------------------------------------------------------------------
# Karaoke PC "words engine" for Spotify. The karaoke PC (same machine as PiKaraoke) hears the TV through the U-Phono
# and runs ALL of the Spotify word work: finding the words, following the song, and listening (start of the song,
# the singing, song memory) to keep them in time. The ticker sends it what Spotify says is playing and gets back the
# finished timeline (the words and when the song started), then just shows it. Same code as the ticker's own
# listening, run on the PC: `python ticker.py --engine`. If the PC doesn't answer, the ticker does it all itself.

ENGINE_PORT = 5557
ENGINE_FFMPEG = os.environ.get("KARAOKE_FFMPEG") or "ffmpeg"


class EngineLink:
    """The ticker's side: talk to the karaoke PC, and copy its timeline onto the ticker's own karaoke words."""

    def __init__(self):
        self.until, self.key, self.mic, self.err, self.rtt = 0.0, None, None, "", None

    def url(self):
        u = str(SPOTIFY.cfg.get("engine_url") or "").strip().rstrip("/")
        if not u:                                              # same PC as PiKaraoke, its own port
            u = re.sub(r":\d+$", "", PIKARAOKE.base()) + ":%d" % ENGINE_PORT
        return u if re.match(r"(?i)https?://", u) else "http://" + u

    def wanted(self):
        return (SPOTIFY.cfg.get("engine", True) is not False and SPOTIFY.follow and not PIKARAOKE.active()
                and not SPOTIFY.quiet())

    def live(self):
        return self.wanted() and time.time() < self.until

    def status(self):
        return {"live": self.live(), "url": self.url(), "err": self.err if self.wanted() else "",
                "rtt": None if self.rtt is None else round(self.rtt * 1000)}

    def act(self, action, val=0):
        try:
            data = json.dumps({"action": action, "by": val}).encode()
            urllib.request.urlopen(urllib.request.Request(self.url() + "/engine/act", data=data, method="POST",
                                   headers={"content-type": "application/json"}), timeout=2).read()
        except Exception as e:
            self.err = "Couldn't reach the karaoke PC: " + str(e)[:60]

    def takeover(self):
        """The PC stopped doing the words mid-song: the ticker picks this song up itself."""
        self.key = None
        p = getattr(SPOTIFY, "last_p", None)
        if p:
            try:
                r = lrclib_match(p["track"], p["artist"], p["album"], p["secs"])
            except Exception:
                r = None
            KARAOKE.load_record(r, p["track"], p["artist"], p["secs"])

    def step(self):
        p = getattr(SPOTIFY, "last_p", None)
        feed = {"now": time.time(), "key": self.key, "follow": True, "held": bool(SPOTIFY.held),
                "p": p, "cfg": {k: SPOTIFY.cfg.get(k) for k in ("mic_sync", "words_sync", "song_memory", "clean", "song_gap")}}
        t_send = time.time()
        req = urllib.request.Request(self.url() + "/engine/sync", data=json.dumps(feed).encode(), method="POST",
                                     headers={"content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=1.5) as r:
            st = json.loads(r.read())
        t_recv = time.time()
        self.rtt = t_recv - t_send
        d = (t_recv - self.rtt / 2) - float(st["now"])         # the PC's clock -> the ticker's clock
        if MIC.ok and not (st.get("mic") or {}).get("ok"):       # the ticker can hear the TV and the PC can't (yet): keep the ticker's
            was = self.until > time.time()
            self.mic, self.until = st.get("mic"), 0.0
            if was:
                self.takeover()
            self.err = "The karaoke PC can't hear the TV yet (plug the U-Phono into it): the ticker is doing the words"
            return
        with KARAOKE.lock:
            if st.get("lines") is not None:
                KARAOKE.lines = [tuple(x) for x in st["lines"]]
                self.key = st.get("key")
            KARAOKE.on = bool(st.get("on"))
            KARAOKE.title, KARAOKE.artist = st.get("title") or "", st.get("artist") or ""
            KARAOKE.secs, KARAOKE.mismatch = int(st.get("secs") or 0), int(st.get("mismatch") or 0)
            KARAOKE.t0 = None if st.get("t0") is None else float(st["t0"]) + d
            KARAOKE.paused = None if st.get("paused") is None else float(st["paused"]) + d
            KARAOKE.hold, KARAOKE.mic_wait = 0.0, bool(st.get("mic_wait"))
            if st.get("offset") is not None:
                KARAOKE.offset = float(st["offset"])             # so Early/Late on the phone shows the PC's timing
        self.mic, self.err, self.until = st.get("mic"), "", time.time() + 4


ENGINE = EngineLink()


def engine_mirror_loop():
    """The ticker: while Spotify karaoke is on, keep its words a copy of the karaoke PC's (about 3 times a second)."""
    was = False
    while True:
        if not ENGINE.wanted():
            ENGINE.key, was = None, False
            time.sleep(1)
            continue
        try:
            ENGINE.step()
            was = True
            time.sleep(0.3)
        except Exception as e:
            ENGINE.err = "Karaoke PC not answering (" + str(e)[:50] + "): the ticker is doing the words itself"
            if was and time.time() < ENGINE.until:             # one missed reply: try again shortly
                time.sleep(1)
                continue
            if was:                                            # gone for a few seconds: the ticker takes over this song
                was = False
                ENGINE.until = 0.0
                ENGINE.takeover()
            time.sleep(5)


# ---- the PC's side ----
EFEED = {"at": 0.0, "d": 0.0, "follow": False, "held": False, "p": None, "cfg": {}}


def engine_follow_loop():
    """The karaoke PC: follow what the ticker says Spotify is playing, with the PC's own ears on the TV."""
    last_id, was_held = None, False
    SPOTIFY.follow = False
    while True:
        time.sleep(0.5)
        try:
            fresh = time.time() - EFEED["at"] < 6
            SPOTIFY.follow = bool(fresh and EFEED["follow"])
            for k, v in (EFEED["cfg"] or {}).items():
                if v is not None:
                    SPOTIFY.cfg[k] = v
            if not SPOTIFY.follow:
                if KARAOKE.on or KARAOKE.title:
                    KARAOKE.act("stop")
                last_id = None
                continue
            p = EFEED["p"]
            if p and p.get("at") is not None:
                p = dict(p, at=float(p["at"]) + EFEED["d"])          # the ticker's clock -> this PC's clock
            if p and p.get("id") != last_id:
                last_id = p.get("id")
                try:
                    r = lrclib_match(p["track"], p["artist"], p.get("album", ""), p["secs"])
                except Exception:
                    r = None
                KARAOKE.load_record(r, p["track"], p["artist"], p["secs"])
            held = bool(EFEED["held"])
            if was_held and not held:                         # the pause between songs just ended: hear the real start
                KARAOKE.rearm_mic()
            was_held = held
            if held:
                continue
            if p:
                KARAOKE.sync(p["pos"] + (time.time() - p["at"]), p["playing"])
            elif KARAOKE.on and KARAOKE.title:
                KARAOKE.sync(None, False)
        except Exception as e:
            print("engine follow:", e, file=sys.stderr)


def engine_state(key):
    with KARAOKE.lock:
        k = KARAOKE
        mine = (k.title + "|" + k.artist + "|" + str(len(k.lines)) + "|" + str(k.lines[0][0] if k.lines else ""))
        st = {"now": time.time(), "on": k.on, "title": k.title, "artist": k.artist, "secs": k.secs, "mismatch": k.mismatch, "offset": k.offset,
              "t0": k.t0, "paused": k.paused, "mic_wait": k.mic_wait, "key": mine,
              "lines": None if key == mine else [list(x) for x in k.lines]}
    st["mic"] = MIC.status()
    return st


def start_engine_web(port):
    class EH(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, code, obj):
            data = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path.startswith("/engine/state"):
                return self.reply(200, engine_state(None))
            self.reply(404, {"error": "not here"})

        def do_POST(self):
            n = int(self.headers.get("content-length") or 0)
            try:
                j = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self.reply(400, {"error": "bad json"})
            if self.path.startswith("/engine/sync"):
                now = time.time()
                EFEED.update({"at": now, "d": now - float(j.get("now", now)), "follow": bool(j.get("follow")),
                              "held": bool(j.get("held")), "p": j.get("p"), "cfg": j.get("cfg") or {}})
                return self.reply(200, engine_state(j.get("key")))
            if self.path.startswith("/engine/act"):
                KARAOKE.act(j.get("action"), j.get("by", 0))
                return self.reply(200, engine_state(None))
            self.reply(404, {"error": "not here"})

    srv = ThreadingHTTPServer(("0.0.0.0", port), EH)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print("karaoke PC words engine on port %d (ffmpeg: %s)" % (port, ENGINE_FFMPEG))


def run_engine(port):
    """`python ticker.py --engine`: the karaoke PC's Spotify words. No LEDs, no control page."""
    SPOTIFY.save = lambda *a, **k: None                       # the ticker owns the Spotify settings
    start_engine_web(port)
    for fn in (engine_follow_loop, MIC.run, mic_align_loop, WORDS.run, songmem_loop):
        threading.Thread(target=fn, daemon=True).start()
    while True:
        time.sleep(3600)


# ---------------------------------------------------------------------------------------------------------------
# Bar night extras: keg tracker, countdowns, pick'em, goal horn, name that tune, now playing

PARTY_FILE = os.path.join(HERE, "party.json")
KEG_SIZES = {"half": ("Half barrel", 1984), "quarter": ("Quarter barrel", 992), "sixth": ("Sixth barrel", 661)}


class Party:
    """Small saved settings for the bar-night features (kept out of git)."""
    def __init__(self):
        self.lock = threading.Lock()
        try:
            self.d = json.load(open(PARTY_FILE))
        except (OSError, ValueError):
            self.d = {}

    def get(self, k, default=None):
        with self.lock:
            v = self.d.get(k, default)
            return json.loads(json.dumps(v))             # a copy

    def set(self, k, v):
        with self.lock:
            self.d[k] = v
            tmp = PARTY_FILE + ".tmp"
            json.dump(self.d, open(tmp, "w"))
            os.replace(tmp, PARTY_FILE)


PARTY = Party()


# ---- keg ----
def keg_view():
    k = PARTY.get("keg")
    if not k:
        return None
    left = max(0, k["oz"] - k["poured"])
    return dict(k, left_oz=left, pct=round(100 * left / max(1, k["oz"])), beers=int(left // 12), pints=int(left // 16))


def keg_new(size, beer):
    label, oz = KEG_SIZES.get(size, KEG_SIZES["quarter"])
    PARTY.set("keg", {"size": size, "label": label, "beer": (beer or "").strip()[:30] or "Beer", "oz": oz, "poured": 0,
                      "low": False, "show": True, "started": time.time()})


def keg_pour(oz, feed=None):
    k = PARTY.get("keg")
    if not k:
        return
    k["poured"] = max(0, min(k["oz"], k["poured"] + float(oz)))
    left = k["oz"] - k["poured"]
    if feed is not None and left <= k["oz"] * 0.1 and not k.get("low"):
        k["low"] = True                                   # one heads-up when it's nearly gone
        feed.notices.append(Notice("keg", "KEG ALMOST EMPTY", f"{k['beer']}: about {int(left // 12)} beers left", (180, 110, 0)))
    if left > k["oz"] * 0.1:
        k["low"] = False
    PARTY.set("keg", k)


def keg_frame(k):
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    pct = k["pct"]
    col = (0, 200, 90) if pct > 40 else (255, 190, 0) if pct > 15 else (255, 50, 50)
    d.text((W // 2, 8), f"KEG  ·  {k['beer'].upper()}", font=font(fit_size(f"KEG  ·  {k['beer'].upper()}", W - 10, 13)), fill=GOLD, anchor="mm")
    x0, x1, y0, y1 = 10, W - 10, 18, 40
    d.rounded_rectangle([x0, y0, x1, y1], radius=5, outline=(90, 90, 90), width=2)
    fill_to = x0 + 3 + int((x1 - x0 - 6) * pct / 100)
    if pct > 0:
        d.rounded_rectangle([x0 + 3, y0 + 3, max(x0 + 6, fill_to), y1 - 3], radius=3, fill=col)
    txt = f"{pct}% LEFT  ·  ABOUT {k['beers']} BEERS ({k['pints']} PINTS)"
    d.text((W // 2, 52), txt, font=font(fit_size(txt, W - 12, 17)), fill=WHITE, anchor="mm")
    return img


# ---- countdowns (New Year's, birthdays, game time...) ----
def countdowns():
    now, keep = time.time(), []
    for c in PARTY.get("countdowns", []):
        if c["at"] > now - 3600:                          # gone an hour after it hits zero
            keep.append(c)
    return sorted(keep, key=lambda c: c["at"])


def countdown_custom_frame(c):
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    secs = max(0, int(c["at"] - time.time()))
    dd, rem = divmod(secs, 86400)
    hh, rem = divmod(rem, 3600)
    mm, ss = divmod(rem, 60)
    clock = f"{dd}d {hh}h {mm:02d}m" if dd else f"{hh}:{mm:02d}:{ss:02d}"
    col = hex_rgb(c.get("color") or "#ffbe00")
    d.text((W // 2, 10), c["name"].upper(), font=font(fit_size(c["name"].upper(), W - 10, 17)), fill=col, anchor="mm")
    f = font(fit_size("IN  " + clock, W - 20, 34))
    centered(d, "IN  " + clock, f, WHITE, cy=42)
    return img


def countdown_takeover():
    """The last 60 seconds of a countdown, then 30 seconds of celebrating: whole screen, nothing else."""
    now = time.time()
    for c in countdowns():
        if -30 <= now - c["at"] <= 0 or 0 < now - c["at"] <= 30:
            if c["at"] - now <= 60:
                return c
    return None


def big_countdown_frame(c):
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    left = c["at"] - time.time()
    col = hex_rgb(c.get("color") or "#ffbe00")
    if left > 0:
        n = int(math.ceil(left))
        d.text((W // 2, 8), c["name"].upper(), font=font(13), fill=col, anchor="mm")
        pulse = 1 - (n - left)                            # each number pops in, then shrinks a little
        size = int(36 + 10 * max(0, pulse - 0.6))
        centered(d, str(n), font(size), RED if n <= 10 else WHITE, cy=38)
    else:
        t = -left
        msg = c.get("done") or ("HAPPY NEW YEAR!" if "new year" in c["name"].lower() else f"{c['name'].upper()}!")
        hue = (t * 0.4) % 1
        r, g, b = colorsys.hsv_to_rgb(hue, 1, 1)
        rnd = random.Random(int(t * 8))
        for _ in range(40):                               # confetti
            x, y = rnd.randrange(W), rnd.randrange(ROWS)
            cr, cg, cb = colorsys.hsv_to_rgb(rnd.random(), 1, 1)
            d.rectangle([x, y, x + 2, y + 2], fill=(int(cr * 255), int(cg * 255), int(cb * 255)))
        centered(d, msg, fit_font(msg, W - 20, 36), (int(r * 255), int(g * 255), int(b * 255)))
    return img


# ---- pick'em: everyone picks tonight's winners on their phone, scored as games end ----
def pickem_day():
    return (datetime.now() - timedelta(hours=5)).strftime("%Y%m%d")   # a "night" runs until 5am


def pickem_data():
    p = PARTY.get("pickem") or {}
    if p.get("day") != pickem_day():
        p = {"day": pickem_day(), "players": {}, "games": {}}
    return p


def pickem_games(feed):
    """Tonight's games to pick: your sports (my teams first), started today, up to 40."""
    ctl, day = feed.ctl, pickem_day()
    out = []
    for g in feed.games:
        st = g.get("start")
        if not st or datetime.fromtimestamp(st - 5 * 3600).strftime("%Y%m%d") != day:
            continue
        if ctl.leagues and g["league"] not in ctl.leagues and not mine(g)[0]:
            continue
        out.append(g)
    out.sort(key=lambda g: (g["state"] != "pre", not mine(g)[0], g["start"], g["league"]))   # still pickable first
    return out[:40]


def pickem_score(feed):
    """Record finals, then everyone's points."""
    p = pickem_data()
    changed = False
    for g in feed.games:
        gid = str(g["id"])
        if gid in p["games"] and g["state"] == "post" and not p["games"][gid].get("winner"):
            try:
                a, h = int(g["ascore"]), int(g["hscore"])
            except (TypeError, ValueError):
                continue
            p["games"][gid]["winner"] = g["away"] if a > h else g["home"] if h > a else "TIE"
            changed = True
    if changed:
        PARTY.set("pickem", p)
    board = []
    for key, pl in p["players"].items():
        pts = sum(1 for gid, pick in pl["picks"].items() if p["games"].get(gid, {}).get("winner") == pick)
        done = sum(1 for gid in pl["picks"] if p["games"].get(gid, {}).get("winner"))
        board.append({"name": pl["name"], "points": pts, "done": done, "picked": len(pl["picks"])})
    board.sort(key=lambda r: (-r["points"], -r["picked"], r["name"].lower()))
    return p, board


def pickem_pick(feed, name, gid, abbr):
    name = " ".join(str(name or "").split())[:14]
    if not name:
        raise ValueError("Put your name in first")
    g = next((g for g in feed.games if str(g["id"]) == str(gid)), None)
    if not g:
        raise ValueError("That game isn't on tonight's list")
    if g["state"] != "pre":
        raise ValueError("Too late, that game already started")
    if abbr not in (g["away"], g["home"]):
        raise ValueError("Pick one of the two teams")
    p = pickem_data()
    p["games"].setdefault(str(gid), {"away": g["away"], "home": g["home"], "league": g["league"]})
    pl = p["players"].setdefault(name.lower(), {"name": name, "picks": {}})
    pl["name"] = name
    pl["picks"][str(gid)] = abbr
    PARTY.set("pickem", p)


def pickem_frame(board):
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    d.text((W // 2, 8), "PICK'EM  ·  TONIGHT'S LEADERS", font=font(13), fill=GOLD, anchor="mm")
    top = board[:max(2, min(5, W // 130))]
    cw = W / max(1, len(top))
    for i, r in enumerate(top):
        cx = int(i * cw + cw / 2)
        d.text((cx, 30), f"{i + 1}. {r['name']}", font=font(fit_size(f"{i + 1}. {r['name']}", cw - 8, 19)),
               fill=GOLD if i == 0 else WHITE, anchor="mm")
        d.text((cx, 51), f"{r['points']} right", font=font(15), fill=(0, 200, 255), anchor="mm")
    return img


# ---- goal horn: your team scores, a song you picked plays on Spotify, then the music picks back up ----
HORN_KINDS = ("td", "goal", "run", "hr", "win")
_horn_busy = {"until": 0}


def horn_fire(al):
    h = PARTY.get("horn") or {}
    key = f"{al.game['league']}|{al.abbr}"
    song = (h.get("songs") or {}).get(key)
    if not (h.get("on") and song and al.kind in HORN_KINDS and (al.game["league"], al.abbr) in MY_TEAMS):
        return
    if KARAOKE.on or SPOTIFY.requests or SPOTIFY.sent or GAME.state != "off" or time.time() < _horn_busy["until"]:
        return                                            # don't cut into karaoke, a game, or a horn already playing
    secs = max(8, min(45, int(h.get("secs", 20))))
    _horn_busy["until"] = time.time() + secs + 5

    def run():
        try:
            cur = SPOTIFY.playing()
            SPOTIFY.api("PUT", "/me/player/play", body={"uris": [song["uri"]], "position_ms": int(song.get("start", 0)) * 1000})
            time.sleep(secs)
            if cur and cur["playing"]:                    # back to what was on, where it was
                SPOTIFY.api("PUT", "/me/player/play", body={"uris": ["spotify:track:" + cur["id"]], "position_ms": int(cur["pos"] * 1000)})
            else:
                SPOTIFY.api("PUT", "/me/player/pause")
        except Exception as e:
            SPOTIFY.err = "Goal horn: " + str(e)[:80]
    threading.Thread(target=run, daemon=True).start()


# ---- name that tune: Spotify plays a song, everyone picks the title on their phone ----
TUNE_DECADES = {"60s": (1960, 1969), "70s": (1970, 1979), "80s": (1980, 1989), "90s": (1990, 1999),
                "2000s": (2000, 2009), "2010s": (2010, 2019), "now": (2020, datetime.now().year)}


def tune_questions(n, decades):
    """n questions from Spotify's catalog: one song to play + 3 wrong titles from the same years."""
    decades = [x for x in (decades or []) if x in TUNE_DECADES] or list(TUNE_DECADES)
    out, seen = [], set()
    tries = 0
    while len(out) < n and tries < n * 4:
        tries += 1
        dec = random.choice(decades)
        y0, y1 = TUNE_DECADES[dec]
        j = SPOTIFY.api("GET", "/search", {"q": f"year:{y0}-{y1}", "type": "track", "limit": 10, "offset": random.randrange(0, 150)})
        items = [t for t in (j.get("tracks") or {}).get("items", []) if t.get("uri")]
        byname = {}
        for t in items:
            title = re.sub(r"\s*[\(\-].*(remaster|version|edit|mix|live|mono|stereo).*$", "", t["name"], flags=re.I).strip()
            if title.lower() not in byname and t["id"] not in seen:
                byname[title.lower()] = (title, t)
        if len(byname) < 4:
            continue
        picks = random.sample(list(byname.values()), 4)
        title, right = picks[0]
        seen.add(right["id"])
        artist = ", ".join(a["name"] for a in right.get("artists", [])[:2])
        label = lambda tt: (tt[0] + " · " + (tt[1].get("artists") or [{"name": ""}])[0]["name"])[:42]
        out.append({"cat": f"NAME THAT TUNE · {dec.upper()}", "q": "Name that tune! What song is playing?",
                    "choices": [label(p) for p in picks], "a": f"{title} · {artist}", "game": True,
                    "tune": right["uri"], "tune_ms": int(min(60000, max(0, (right.get("duration_ms", 180000)) * 0.3)))})
    return out


TUNE_OPT = {"dev": "auto", "sound": True}      # Name That Tune: which speaker ("tv" | "pc" | "auto") and whether it plays at all


def tune_loop():
    """Plays each Name That Tune song when its question comes up; pauses Spotify when the game ends."""
    played, active = None, False
    while True:
        time.sleep(0.3)
        try:
            GAME.tick()
            st = GAME.state
            if st == "question" and GAME.qs and GAME.n < len(GAME.qs):
                q = GAME.qs[GAME.n]
                if q.get("tune") and played != (id(GAME.qs), GAME.n):
                    played, active = (id(GAME.qs), GAME.n), True
                    if TUNE_OPT["sound"]:                         # sound ticked off: the host plays the song themselves
                        dev, _ = SPOTIFY.device_for(TUNE_OPT["dev"])
                        SPOTIFY.api("PUT", "/me/player/play", {"device_id": dev} if dev else None,
                                    body={"uris": [q["tune"]], "position_ms": q.get("tune_ms", 30000)})
            elif active and st in ("final", "off", "break"):
                active = False
                if TUNE_OPT["sound"]:
                    dev, _ = SPOTIFY.device_for(TUNE_OPT["dev"])
                    SPOTIFY.api("PUT", "/me/player/pause", {"device_id": dev} if dev else None)
        except Exception as e:
            SPOTIFY.err = "Name that tune: " + str(e)[:80]
            time.sleep(3)


# ---- now playing in the crawl ----
NOWPLAY = {"last": None}


def np_how():
    return "new" if PARTY.get("np_how") == "new" else "scroll"


def np_text():
    n = SPOTIFY.now
    if not n or not n.get("playing"):
        return ""
    who = f"  ·  {SPOTIFY.singer.upper()}'S PICK" if SPOTIFY.singer and SPOTIFY.jukebox() else ""
    return f"NOW PLAYING:  {n['track']}  ·  {n['artist']}{who}"


def nowplaying_banner_frame(b):
    """A new song: 'NOW PLAYING' slides across the whole ticker once. Returns the frame, or None when it's done."""
    f = font(FONT_SIZE)
    w = f.getlength(b["text"])
    x = W - (time.time() - b["t0"]) * SCROLL_PX
    if x < -w:
        return None
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    l, top, r, bt = f.getbbox("0A")
    d.text((x, ROWS / 2 - (bt - top) / 2 - top), b["text"], font=f, fill=(30, 215, 96))
    return img


TVCTL = {"msg": ""}


def tv_no_reach(out):
    """Plain words for why the Fire TV didn't take the connection (adb's own wording means little to Andrew)."""
    o = (out or "").strip()
    low = o.lower()
    if "authenticate" in low or "unauthorized" in low:      # reachable, ADB on, but this Pi isn't allowed yet
        return "The TV is asking \"Allow USB debugging?\" on its screen. Tick Always allow, press OK, then try again."
    if "refused" in low:
        return "The TV answered but won't take control: turn on ADB debugging (Settings, My Fire TV, Developer options)."
    if "no route" in low or "timed out" in low or "unreachable" in low:
        return "Nothing answered at the TV's address. It may be off, or it got a new address (Music tab, TV settings)."
    return "Couldn't reach the TV: " + o[:80]


STANDIN_MODE = os.path.join(HERE, "standin-mode.json")


def standin_mode_keep():
    """A karaoke PC standing in for the ticker: which music it was set to (Karaoke / Jukebox on the PC / No music),
    kept in a small file beside this one. The stand-in is restarted by every PC update, and it starts as karaoke:
    without this, "No music" came undone by itself and the open mic started playing (Andrew, Dec 29: the three
    buttons now show on the PC's version of the app). The player deletes the file when the real ticker is back."""
    if not STANDIN[0]:
        return
    try:
        with open(STANDIN_MODE, "w") as fh:
            json.dump({"mode": SPOTIFY.cfg.get("mode"), "music_on": bool(SPOTIFY.cfg.get("music_on", True)), "at": time.time()}, fh)
    except OSError:
        pass


def standin_mode_load():
    try:
        with open(STANDIN_MODE) as fh:
            d = json.load(fh)
        # No age limit (there was one of 24 h until Dec 31): the ticker can be off for days, and a choice older than a
        # day was dropped at the stand-in's next restart, so "No music" turned back into karaoke and the open mic
        # started in an empty basement at 1:45 am when an update restarted it. It is forgotten when the ticker is back.
        if d.get("mode") in ("pikaraoke", "jukebox", "karaoke"):
            SPOTIFY.cfg["mode"], SPOTIFY.cfg["music_on"] = d["mode"], bool(d.get("music_on", True))
    except (OSError, ValueError, TypeError):
        pass


def standin_mode_forget():
    try:
        os.remove(STANDIN_MODE)
    except OSError:
        pass


def tv_input(where):
    """Fire TV over Wi-Fi (ADB): 'pc' = the karaoke PC's HDMI port, 'home' = back to the Fire TV screen. Runs in the background."""
    addr = str(SPOTIFY.cfg.get("tv_addr", "")).strip()
    if not addr:
        TVCTL["msg"] = "Put the TV's address in first"
        return
    if ":" not in addr:
        addr += ":5555"
    port = max(1, min(4, int(SPOTIFY.cfg.get("tv_hdmi", 1))))
    key = 243 + port - 1 if where == "pc" else 3          # KEYCODE_TV_INPUT_HDMI_1..4 / HOME
    def go():
        try:
            TVCTL["msg"] = "Talking to the TV…"
            r = subprocess.run(["adb", "connect", addr], capture_output=True, text=True, timeout=10)
            if "connected" not in (r.stdout + r.stderr):
                TVCTL["msg"] = tv_no_reach(r.stdout + r.stderr)
                return
            r = subprocess.run(["adb", "-s", addr, "shell", "input", "keyevent", str(key)], capture_output=True, text=True, timeout=10)
            err = (r.stdout + r.stderr).strip()
            if "unauthorized" in err:
                TVCTL["msg"] = "The TV is waiting for you to tap Always allow on its screen, then try again."
            elif r.returncode:
                TVCTL["msg"] = "The TV said no: " + err[:80]
            else:
                TVCTL["msg"] = ("Sent: TV to HDMI %d" % port) if where == "pc" else "Sent: TV back to Fire TV"
        except FileNotFoundError:
            TVCTL["msg"] = "The ticker Pi doesn't have adb yet. It installs itself on the next update, give it a few minutes."
        except Exception as e:
            TVCTL["msg"] = "TV switch failed: " + str(e)[:80]
    threading.Thread(target=go, daemon=True).start()


def tv_volume(step):
    """Fire TV's own volume (the game sound, and what goes out its headphone jack to the amp): a few presses of the
    remote's volume key over Wi-Fi (ADB), one press a tap. Runs in the background; TVCTL["msg"] says how it went."""
    addr = str(SPOTIFY.cfg.get("tv_addr", "")).strip()
    if not addr:
        TVCTL["msg"] = "Put the TV's address in first (Music tab, TV settings)"
        return
    if ":" not in addr:
        addr += ":5555"
    key = "24" if step > 0 else "25"                     # KEYCODE_VOLUME_UP / _DOWN
    def go():
        try:
            r = subprocess.run(["adb", "connect", addr], capture_output=True, text=True, timeout=10)
            if "connected" not in (r.stdout + r.stderr):
                TVCTL["msg"] = tv_no_reach(r.stdout + r.stderr)
                return
            r = subprocess.run(["adb", "-s", addr, "shell", "input", "keyevent", key],
                               capture_output=True, text=True, timeout=10)
            err = (r.stdout + r.stderr).strip()
            if "unauthorized" in err:
                TVCTL["msg"] = "The TV is waiting for you to tap Always allow on its screen, then try again."
            elif r.returncode:
                TVCTL["msg"] = "The TV said no: " + err[:80]
            else:
                TVCTL["msg"] = "TV volume " + ("up" if step > 0 else "down")
        except FileNotFoundError:
            TVCTL["msg"] = "The ticker Pi doesn't have adb yet. It installs itself on the next update, give it a few minutes."
        except Exception as e:
            TVCTL["msg"] = "TV volume failed: " + str(e)[:80]
    threading.Thread(target=go, daemon=True).start()


def volume(what, step=0, level=None):
    """One volume control for the phone: what = "karaoke" (the karaoke PC's player), "spotify" (the jukebox, on the
    PC or the TV) or "tv" (the Fire TV itself). step +1/-1 = 1 % (one press for the TV), 0 = just read; level = 0-100.
    Returns {"what", "level" (None if unknown), "msg"}."""
    if what == "karaoke":
        # The karaoke PC's own (Windows) volume: it covers everything that PC plays (songs, open mic, its Spotify),
        # one knob instead of two (Andrew, Dec 14). The player's volume is set to 100% once and left there. A PC
        # without the sound controls (older version, plain PiKaraoke) falls back to the player's volume.
        try:
            body = {"volume": max(0, min(100, int(round(float(level)))))} if level is not None else ({"step": 1 if step > 0 else -1} if step else {})
            raw = PIKARAOKE.send("/api/audio", json.dumps(body).encode(), "application/json", timeout=8) if body \
                else PIKARAOKE.call("/api/audio", timeout=6)
            au = json.loads(raw or b"{}")
            if au.get("ok") and au.get("volume") is not None:
                if not PIKARAOKE.cfg.get("player_full"):
                    PIKARAOKE.act({"action": "pk_vol", "level": 100})
                    PIKARAOKE.cfg["player_full"] = True
                    PIKARAOKE.save()
                return {"what": what, "level": int(au["volume"]), "msg": au.get("error") or "", "pc": True}
        except Exception:
            pass
        cur = round(float(PIKARAOKE.cfg.get("vol", 0.8)) * 100)
        if level is None and step:
            level = cur + (1 if step > 0 else -1)
        if level is not None:
            level = max(0, min(100, int(round(float(level)))))
            PIKARAOKE.act({"action": "pk_vol", "level": level})
            cur = level
        return {"what": what, "level": cur, "msg": ""}
    if what == "spotify":
        try:
            dev = (SPOTIFY.api("GET", "/me/player") or {}).get("device") or {}
        except ValueError as e:
            return {"what": what, "level": None, "msg": str(e)}
        if not dev.get("id"):
            return {"what": what, "level": None, "msg": "Nothing's playing on Spotify right now"}
        cur = dev.get("volume_percent")
        if dev.get("supports_volume") is False or cur is None:
            return {"what": what, "level": None, "msg": "Spotify can't change the volume on " + (dev.get("name") or "that player") +
                    ". Use 📺 TV instead"}
        if level is None and step:
            level = int(cur) + (1 if step > 0 else -1)
        if level is not None:
            level = max(0, min(100, int(level)))
            try:
                SPOTIFY.api("PUT", "/me/player/volume", {"volume_percent": level, "device_id": dev["id"]})
            except ValueError as e:
                return {"what": what, "level": int(cur), "msg": str(e)}
            cur = level
        return {"what": what, "level": int(cur), "msg": ""}
    if step:
        tv_volume(step)
    return {"what": "tv", "level": None, "msg": TVCTL.get("msg", "")}


def to_karaoke_pc():
    """Switch the Music tab to Karaoke (PC): Spotify goes quiet, the player takes over."""
    SPOTIFY.cfg["mode"], SPOTIFY.cfg["music_on"] = "pikaraoke", True
    SPOTIFY.follow, SPOTIFY.auto_on, SPOTIFY.singer = False, False, None
    KARAOKE.act("stop")
    try:
        dev = SPOTIFY.device()
        if dev:
            SPOTIFY.api("PUT", "/me/player/pause", {"device_id": dev})
    except Exception:
        pass
    SPOTIFY.save()


def sing_this(track, artist):
    """Jukebox 'Sing this one': find the karaoke version of the song that's playing, put it FIRST in the karaoke line,
    and when it's ready switch to Karaoke. Spotify keeps playing until then."""
    q = (str(track) + " " + str(artist)).strip()
    if not q:
        raise ValueError("Nothing is playing right now")
    if PIKARAOKE.app != "barkaoke":
        PIKARAOKE.poll(with_queue=False)
    kind = "video" if PIKARAOKE.app == "barkaoke" else "karaoke"    # Sing along first; karaoke if there's no good one
    res = [r for r in PIKARAOKE.search(q, kind) if (r.get("yt") or r.get("pk_song") or r.get("pk_url")) and (kind == "karaoke" or (r.get("score") or 0) >= 1)]
    if not res and kind == "video":
        kind = "karaoke"
        res = [r for r in PIKARAOKE.search(q, kind) if r.get("yt") or r.get("pk_song") or r.get("pk_url")]
    if not res:
        raise ValueError("Couldn't find a version of that one to sing")
    pick = res[0]
    if PIKARAOKE.app == "barkaoke" and pick.get("yt"):
        body = {"who": "The bar", "yt": pick["yt"], "title": str(pick.get("title") or pick.get("track") or q)[:160],
                "kind": kind, "channel": pick.get("channel", ""), "dur": int(pick.get("secs") or 0)}
        out = json.loads(PIKARAOKE.send("/api/add", json.dumps(body).encode(), "application/json") or b"{}")
        eid = (out.get("entry") or {}).get("id")
    else:
        PIKARAOKE.request("The bar", pick)
        eid = None
    def go():
        try:
            if eid is not None:                                   # move it to the front of the line
                for _ in range(30):
                    PIKARAOKE.send("/api/control", json.dumps({"do": "up", "id": eid}).encode(), "application/json", timeout=5)
            PIKARAOKE.note = f"Getting the karaoke version of {track} ready. Spotify keeps playing until it is."
            t_end = time.time() + 300
            while time.time() < t_end:
                PIKARAOKE.poll(with_queue=True)
                e = next((x for x in PIKARAOKE.queue if isinstance(x, dict) and x.get("id") == eid), None) if eid is not None else {}
                if e is None or (e.get("status") or "ready") == "ready":
                    break
                time.sleep(3)
            to_karaoke_pc()
            PIKARAOKE.note = f"Karaoke is up: {track}."
        except Exception as ex:
            PIKARAOKE.note = "Couldn't line up the karaoke version: " + str(ex)[:80]
    threading.Thread(target=go, daemon=True).start()
    return pick.get("title") or pick.get("track") or q


def nowplaying_segments():
    if PIKARAOKE.active():                                 # karaoke PC night: "On the ticker: Song name"
        n = PIKARAOKE.now or {}
        if PARTY.get("nowplaying") and not PIKARAOKE.driving and n.get("now_playing"):
            tr, ar, _ = pk_split(n["now_playing"])
            who = f"  ·  {str(n.get('now_playing_user')).upper()} IS SINGING" if n.get("now_playing_user") else ""
            return [(f"   NOW SINGING:  {tr}{'  ·  ' + ar if ar else ''}{who}   ", (236, 72, 153)), DOT]
        return []
    if not SPOTIFY.shows_song() or KARAOKE.on:   # jukebox / Bluetooth: show what's on unless switched off
        return []
    if np_how() == "new":                                  # shown once when each song starts instead, not in the crawl
        return []
    n = SPOTIFY.now
    if not n or not n.get("playing"):
        return []
    who = f"  ·  {SPOTIFY.singer.upper()}'S PICK" if SPOTIFY.singer and SPOTIFY.jukebox() else ""
    return [(f"   NOW PLAYING:  {n['track']}  ·  {n['artist']}{who}   ", (30, 215, 96)), DOT]


def standings_frame(data):
    """A division / conference: each team in a box outlined in its color, with logo, record and rank."""
    title, rows = data[0], data[1]
    first = data[2] if len(data) > 2 else 0               # place number of the first team on this screen
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    d.text((W // 2, 8), title.upper(), font=font(13), fill=(0, 180, 255), anchor="mm")
    n = max(1, min(len(rows), max(2, W // 100)))
    rows = rows[:n]
    bw = W / n
    for i, r in enumerate(rows):
        x0, x1 = int(i * bw) + 3, int((i + 1) * bw) - 3
        y0, y1 = 17, ROWS - 2
        col = GOLD if r["mine"] else r["color"] if _lum(r["color"]) >= 45 else (120, 120, 120)   # too dark to see on LEDs
        d.rounded_rectangle([x0, y0, x1, y1], radius=4, outline=col, width=2)
        # the place number gets its own little column on the left, so it never sits on the logo (Andrew, Dec 18)
        place, fr = str(first + i + 1), font(10)
        d.text((x0 + 4, y0 + 4), place, font=fr, fill=GRAY)
        x = x0 + 4 + int(fr.getlength(place)) + 3
        sz = y1 - y0 - 8
        lg = team_logo({"league": r["league"], "alogo": r["logo"], "away": r["abbr"], "aid": r["id"]}, "away", sz) if r["logo"] else None
        if lg:
            paste_logo(img, lg, x, (y0 + y1) / 2, sz)
            x += sz + 4
        avail = x1 - 4 - x
        f1 = font(fit_size(r["abbr"], avail, 18))
        d.text((x + avail / 2, y0 + 12), r["abbr"], font=f1, fill=GOLD if r["mine"] else WHITE, anchor="mm")
        f2 = font(fit_size(r["rec"], avail, 20))
        d.text((x + avail / 2, y1 - 12), r["rec"], font=f2, fill=WHITE, anchor="mm")
    return img

def countdown_frame(g, t):
    """LIONS KICKOFF IN 2:14:05 (days when it's further out)."""
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    abbr, info = mine(g)
    name, c1, _ = info if info else (g["home"], GOLD, WHITE)
    secs = max(0, int((g.get("start") or time.time()) - time.time()))
    dd, rem = divmod(secs, 86400)
    hh, rem = divmod(rem, 3600)
    mm, ss = divmod(rem, 60)
    clock = (f"{dd}d {hh}h {mm:02d}m" if dd else f"{hh}:{mm:02d}:{ss:02d}")
    word = {"NFL": "KICKOFF", "CFB": "KICKOFF", "NHL": "PUCK DROP", "MLB": "FIRST PITCH"}.get(g["league"], "TIP-OFF")
    opp = g["home"] if g["away"] == abbr else g["away"]
    vs = ("@ " if g["away"] == abbr else "vs ") + opp
    d.text((W // 2, 9), f"{name} {vs}  ·  {when(g)}", font=font(fit_size(f"{name} {vs}  ·  {when(g)}", W - 10, 14)), fill=LIGHT, anchor="mm")
    head = f"{word} IN"
    f = font(fit_size(head + "  " + clock, W - 20, 34))
    tw = f.getlength(head + "  ")
    total = tw + f.getlength(clock)
    x = (W - total) / 2
    d.text((x, 41), head, font=f, fill=c1 if _lum(c1) >= 40 else WHITE, anchor="lm")
    d.text((x + tw, 41), clock, font=f, fill=WHITE, anchor="lm")
    return img

def results_frame(data):
    """Last night's finals, a few at a time: team logos, winner bright, loser dimmed."""
    title, games = data
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    d.text((W // 2, 8), title, font=font(13), fill=(0, 180, 255), anchor="mm")
    n = len(games)
    cw = min(W / max(1, n), 190)                       # a lone game stays together in the middle, not stretched end to end
    left = (W - cw * n) / 2
    lsz = 19                                           # logo size for each line
    for i, g in enumerate(games):
        x0 = left + i * cw
        win_a = g["ascore"] > g["hscore"]
        has_logo = logos_ready(g)
        tx = x0 + 6 + (lsz + 4 if has_logo else 0)
        f = font(fit_size(f"{g['away']} {max(g['ascore'], g['hscore'])}", x0 + cw - 6 - tx, 19))
        for row, (side, sc, win) in enumerate((("away", "ascore", win_a), ("home", "hscore", not win_a))):
            cy = 27 + row * 21
            if has_logo:
                lg = team_logo(g, side, lsz)
                if lg:
                    paste_logo(img, lg, x0 + 6, cy, lsz)
            col = (GOLD if mine(g)[0] == g[side] else WHITE) if win else (130, 130, 130)
            d.text((tx, cy), g[side], font=f, fill=col, anchor="lm")
            d.text((x0 + cw - 8, cy), str(g[sc]), font=f, fill=col, anchor="rm")
    return img

def leaders_frame(g):
    """Stat leaders for a game: PASS  Goff 22/30 245 YDS 2 TD ..."""
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    head = f"{g['away']} {g['ascore']}  {g['home']} {g['hscore']}  ·  {g['detail']}"
    d.text((W // 2, 8), head, font=font(fit_size(head, W - 10, 13)), fill=(0, 180, 255), anchor="mm")
    rows = g.get("leaders") or []
    n = len(rows)
    rh = (ROWS - 16) / max(1, n)
    for i, (cat, who, val) in enumerate(rows):
        cy = 16 + (i + 0.5) * rh
        runs = [(cat + "  ", (0, 200, 200)), (who + "  ", WHITE), (val, LIGHT)]
        f = font(fit_size("".join(r[0] for r in runs), W - 16, min(18, int(rh) - 2)))
        draw_runs(d, (W - runs_width(runs, f)) / 2, cy, runs, f)
    return img

SPORT_NAME = {"NFL": "NFL", "NBA": "NBA", "NHL": "NHL", "MLB": "MLB", "WNBA": "WNBA", "MLS": "MLS",
              "CFB": "COLLEGE FOOTBALL", "CBB": "COLLEGE BASKETBALL", "WCBB": "WOMEN'S COLLEGE BASKETBALL"}


# When each league's standings are worth showing (month, day) to (month, day); outside it the season is over
# and last season's table just sits there (college football in December, say). Wraps past New Year's.
STANDINGS_SEASON = {"NFL": ((9, 10), (1, 20)), "CFB": ((9, 1), (12, 10)), "NBA": ((10, 25), (4, 20)),
                    "CBB": ((11, 10), (3, 20)), "NHL": ((10, 10), (4, 20)), "MLB": ((3, 28), (10, 1))}

def standings_in_season(league, now=None):
    span = STANDINGS_SEASON.get(league)
    if not span:
        return True
    md = ((now or datetime.now()).month, (now or datetime.now()).day)
    a, b = span
    return a <= md <= b if a <= b else (md >= a or md <= b)

def fetch_standings(league, path, want):
    """The division (pro) or conference (college) of each team in `want` (abbrs): [(title, rows)]."""
    url = {"NFL": "level=3", "NBA": "level=3", "NHL": "level=3", "MLB": "level=3"}.get(league)
    base = f"https://site.api.espn.com/apis/v2/sports/{path}/standings"
    if url:
        data = get_json(f"{base}?{url}&seasontype=2")      # regular season (not bowls / playoffs)
    else:                                               # college: every conference (FBS / Division I)
        data = get_json(f"{base}?group={'80' if league == 'CFB' else '50'}&seasontype=2")
    out, seen = [], set()
    def walk(node):
        entries = (node.get("standings") or {}).get("entries") or []
        abbrs = {(e.get("team") or {}).get("abbreviation") for e in entries}
        if entries and abbrs & want and node.get("name") not in seen:
            seen.add(node.get("name"))
            rows = []
            for e in entries:
                tm, st = e.get("team") or {}, {}
                for s_ in e.get("stats") or []:           # the season totals, not the in-conference ones (2-0)
                    if s_.get("name") not in st or (s_.get("type") or "total") in ("total", "overall"):
                        st[s_.get("name")] = s_
                num = lambda k: float((st.get(k) or {}).get("value") or 0)
                w_, l_, t_ = int(num("wins")), int(num("losses")), int(num("ties"))
                m_ = re.match(r"(\d+)-(\d+)(?:-(\d+))?$", str((st.get("overall") or {}).get("displayValue")
                                                             or (st.get("overall") or {}).get("summary") or ""))
                if m_ and int(m_.group(1)) + int(m_.group(2)) >= w_ + l_:
                    w_, l_, t_ = int(m_.group(1)), int(m_.group(2)), int(m_.group(3) or 0)
                logos = tm.get("logos") or []
                rows.append({"abbr": tm.get("abbreviation", "?"), "id": str(tm.get("id") or ""), "league": league,
                             "rec": f"{w_}-{l_}" + (f"-{t_}" if t_ else ""), "pct": num("winPercent"), "wins": w_,
                             "color": _hexrgb(tm.get("color")) or GRAY, "logo": (logos[0].get("href") if logos else ""),
                             "mine": (league, tm.get("abbreviation")) in MY_TEAMS})
            rows.sort(key=lambda r: (-r["pct"], -r["wins"]))
            if not any(r["rec"] not in ("0-0", "0-0-0") for r in rows):
                return                                   # nobody has played yet (the new season's empty table): skip it
            name = re.sub(r"\s+(Conference|Division)$", "", node.get("name") or league)
            out.append((f"{SPORT_NAME.get(league, league)}  ·  {name}", rows))
        for c in node.get("children") or []:
            walk(c)
    walk(data)
    return out

def spread_num(g):
    """("DET", -3.5) from ESPN's "DET -3.5" (None for "EVEN" / missing)."""
    m = re.match(r"([A-Z]+)\s*([+-]?\d+(?:\.\d+)?)", g.get("spread") or "")
    return (m.group(1), float(m.group(2))) if m else None

def sched_active(m, now=None):
    now = now or datetime.now()
    hm = now.strftime("%H:%M")
    if now.weekday() not in m["days"]:
        return False
    return m["start"] <= hm < m["end"] if m["start"] <= m["end"] else (hm >= m["start"] or hm < m["end"])   # overnight

def sched_segments(ctl):
    """Your scheduled messages that are on right now, for the front of the crawl."""
    out = []
    for m in ctl.sched:
        if sched_active(m):
            out += [(f"   {m['text']}   ", hex_rgb(m["color"])), DOT]
    return out

WP_BAR = {"on": False}       # the phone's "Win probability bar" switch

def fetch_my_week():
    """Andrew, Dec 14: next to "Last night", my teams' most recent final from the past 7 days (the Lions' Sunday score
    all week, the Pistons' last game...). One scoreboard call per league that has one of my teams, over a date range;
    newest first, one game per team."""
    now = datetime.now()
    rng = f"{(now - timedelta(days=7)).strftime('%Y%m%d')}-{now.strftime('%Y%m%d')}"
    lo = time.time() - 7 * 86400
    best = {}
    for label, path, _ in LEAGUES:
        if not any(lg == label for lg, _ in MY_TEAMS):
            continue
        try:
            data = get_json(f"{ESPN}/{path}/scoreboard?dates={rng}" + ("&groups=50&limit=1000" if label == "CBB" else "&groups=80&limit=500" if label == "CFB" else "&limit=500"))
            for ev in data.get("events", []):
                try:
                    g = parse_game(label, ev)
                except (KeyError, IndexError, ValueError):
                    continue
                abbr, _ = mine(g)
                if g["state"] != "post" or not abbr or (g.get("start") or 0) < lo:
                    continue
                if (label, abbr) not in best or g["start"] > best[(label, abbr)]["start"]:
                    best[(label, abbr)] = g
        except Exception as e:
            print("my week", label, e)
    seen, out = set(), []
    for g in sorted(best.values(), key=lambda g: -g["start"]):
        if g["id"] not in seen:                        # (two of my teams in one game: once)
            seen.add(g["id"])
            out.append(g)
    return out


def fetch_last_night():
    """Yesterday's finals in every league (the whole slate), newest league order."""
    yday = datetime.now() - timedelta(days=1)
    day = yday.strftime("%Y%m%d")
    games = []
    # ESPN's football scoreboard answers a date with that whole WEEK (Thursday to Monday), so "last night" was showing
    # the Lions and every game of the past week (Andrew, Dec 14). Only games that started yesterday (from 6 am
    # yesterday to 6 am today, local: late West Coast finals count) are last night's.
    lo = yday.replace(hour=6, minute=0, second=0, microsecond=0).timestamp()
    hi = lo + 86400
    for label, path, _ in LEAGUES:
        try:
            data = get_json(f"{ESPN}/{path}/scoreboard?dates={day}" + ("&groups=50&limit=300" if label == "CBB" else "&groups=80" if label == "CFB" else ""))
            for ev in data.get("events", []):
                try:
                    g = parse_game(label, ev)
                    if g["state"] == "post" and (not g.get("start") or lo <= g["start"] < hi):
                        games.append(g)
                except (KeyError, IndexError, ValueError):
                    pass
        except Exception as e:
            print("last night", label, e)
    return games

def fetch_football_week():
    """Andrew, Dec 15: this week's football scores (every NFL final of the week, college: ranked, bowls and my teams).
    ESPN's football scoreboard answers a date with that whole week, so ask for today and 3 days ago (Tuesday still
    gets Thursday to Monday; once ESPN moves to next week, the week just played still comes back). My teams first,
    then newest first; only finals from the past 7 days."""
    now, lo = datetime.now(), time.time() - 7 * 86400
    found = {}
    for label, path, _ in LEAGUES:
        if label not in ("NFL", "CFB"):
            continue
        for d in (now, now - timedelta(days=3)):
            try:
                data = get_json(f"{ESPN}/{path}/scoreboard?dates={d.strftime('%Y%m%d')}" + ("&groups=80&limit=500" if label == "CFB" else "&limit=500"))
            except Exception as e:
                print("football week", label, e)
                continue
            for ev in data.get("events", []):
                try:
                    g = parse_game(label, ev)
                except (KeyError, IndexError, ValueError):
                    continue
                if g["state"] != "post" or (g.get("start") or 0) < lo:
                    continue
                if label == "CFB" and not (g.get("ranked") or mine(g)[0] or g.get("bowl") or g.get("tourney")):
                    continue                             # college: the games worth a look, not all 60
                found[g["id"]] = g
    return sorted(found.values(), key=lambda g: (not mine(g)[0], -(g.get("start") or 0)))

# ------------------------------------------------------------------ control page / API
STATIC_FILES = {"fonts/BarlowCondensed-Bold.ttf": "font/ttf", "fonts/Oswald-SemiBold.ttf": "font/ttf", "icon-32.png": "image/png", "icon-180.png": "image/png", "icon-192.png": "image/png",
                "icon-512.png": "image/png", "manifest.json": "application/manifest+json",
                "play-32.png": "image/png", "play-180.png": "image/png", "play-192.png": "image/png", "play-512.png": "image/png",
                "play-manifest.json": "application/manifest+json",
                "ipad-manifest.json": "application/manifest+json", "ipad-play-manifest.json": "application/manifest+json"}

# ---- the app's health line (Andrew, Dec 18: the iPad said "server stopped responding" and it felt slow): how busy the
# Pi is, how hot, memory, Wi-Fi, and how long the ticker takes to answer the app. Cheap reads from /proc only. ----
HEALTH = {"t0": time.time(), "req": [], "slow": [], "thr": (0, "")}
HEALTH_LOCK = threading.Lock()


def health_note(path, ms):
    with HEALTH_LOCK:
        now = time.time()
        HEALTH["req"] = [r for r in HEALTH["req"] if now - r[0] < 120][-400:] + [(now, ms)]
        if ms > 1500:
            HEALTH["slow"] = (HEALTH["slow"] + [(now, path.split("?")[0][:40], round(ms))])[-8:]


def _readf(p, default=""):
    try:
        with open(p) as f:
            return f.read()
    except Exception:
        return default


def health_view():
    out = {"ok": True}
    try:
        l1, l5, l15 = os.getloadavg()
        cpus = os.cpu_count() or 1
        out.update(load=[round(l1, 2), round(l5, 2), round(l15, 2)], cpus=cpus, busy_pct=min(100, round(l1 / cpus * 100)))
    except Exception:
        pass
    t = _readf("/sys/class/thermal/thermal_zone0/temp").strip()
    if t.isdigit():
        out["temp_c"] = round(int(t) / 1000)
    mem = {}
    for line in _readf("/proc/meminfo").splitlines():
        k, _, v = line.partition(":")
        if v.strip().split()[:1] and v.strip().split()[0].isdigit():
            mem[k] = int(v.split()[0]) // 1024
    if mem:
        out.update(mem_total_mb=mem.get("MemTotal"), mem_free_mb=mem.get("MemAvailable"),
                   swap_used_mb=(mem.get("SwapTotal", 0) - mem.get("SwapFree", 0)))
    rss = re.search(r"VmRSS:\s+(\d+)", _readf("/proc/self/status"))
    if rss:
        out["app_mb"] = int(rss.group(1)) // 1024
    out["threads"] = threading.active_count()
    out["app_up_min"] = round((time.time() - HEALTH["t0"]) / 60)
    up = _readf("/proc/uptime").split()
    if up:
        out["pi_up_min"] = round(float(up[0]) / 60)
    for line in _readf("/proc/net/wireless").splitlines()[2:]:
        parts = line.split()
        if len(parts) > 3:
            try:
                out["wifi_dbm"] = round(float(parts[3].rstrip(".")))
            except Exception:
                pass
            break
    now = time.time()
    if now - HEALTH["thr"][0] > 60:                     # the Pi slowing itself down (heat / weak power supply): once a minute
        try:
            r = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=3)
            HEALTH["thr"] = (now, (r.stdout or "").strip().split("=")[-1])
        except Exception:
            HEALTH["thr"] = (now, "")
    thr = HEALTH["thr"][1]
    if thr:
        try:
            v = int(thr, 16)
            out["power_low_now"], out["slowed_now"] = bool(v & 0x1), bool(v & 0x4 or v & 0x2)
            out["power_low_since_boot"] = bool(v & 0x10000)
        except Exception:
            pass
    with HEALTH_LOCK:
        reqs = [r[1] for r in HEALTH["req"] if now - r[0] < 60]
        slow = [s for s in HEALTH["slow"] if now - s[0] < 600]
    if reqs:
        reqs.sort()
        out.update(answers_min=len(reqs), answer_ms=round(reqs[len(reqs) // 2]), answer_max_ms=round(reqs[-1]))
    out["slow"] = [{"ago_s": round(now - a), "what": w, "ms": m} for a, w, m in slow]
    return out



def make_handler(ctl, feed):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def handle_one_request(self):                     # how long each answer took, for the health line
            t = time.time()
            try:
                BaseHTTPRequestHandler.handle_one_request(self)
            finally:
                p = getattr(self, "path", "") or ""
                if p and not p.startswith("/api/health"):
                    health_note(p, (time.time() - t) * 1000)

        def is_admin(self):
            """Did this phone give the admin PIN (a travelling player's admin page)?"""
            m = re.search(r"(?:^|;\s*)adm=([\w.]+)", self.headers.get("Cookie") or "")
            return bool(m) and admin().valid(m.group(1))

        def page_body(self, page):
            """A stand-in's pages say where they are: <body class="standin [traveller]" data-place="Karaoke Go">."""
            pl = standin_place()
            tag = '<body class="standin%s" data-place="%s">' % (" traveller" if pl["traveller"] else "", html.escape(pl["name"], quote=True))
            return page.replace(b"<body>", tag.encode(), 1)

        def send(self, code, body, ctype="application/json", extra=None):
            if isinstance(body, (dict, list)):
                body = json.dumps(body).encode()
            elif isinstance(body, str):
                body = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            if self.path.startswith("/api/tvteams"):
                self.send_header("Access-Control-Allow-Origin", "*")      # the karaoke PC page reads this
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?")[0]
            if path in ("/", "/index.html"):
                if admin_gate() and not self.is_admin():        # a travelling player: the app is the admin page, PIN first
                    return self.send(302, b"", "text/plain", {"Location": "/play?admin=1"})
                # the Pi's copy says "Bar Ticker Pi" on the home screen and tab; the shared demo page keeps "Bar Ticker"
                page = open(os.path.join(HERE, "index.html"), "rb").read()
                for tag in (b'apple-mobile-web-app-title" content="Bar Ticker"', b'application-name" content="Bar Ticker"', b"<title>Bar Ticker</title>"):
                    page = page.replace(tag, tag.replace(b"Bar Ticker", b"Bar Ticker Pi"))
                if STANDIN[0]:                             # the karaoke PC standing in: the app shows its Music part only
                    page = self.page_body(page)
                self.send(200, page, "text/html; charset=utf-8")
            elif path.lstrip("/") in STATIC_FILES:                # icon + home-screen bookmark files
                name = path.lstrip("/")
                body = open(os.path.join(HERE, name), "rb").read()
                if name == "manifest.json":
                    body = body.replace(b'"Bar Ticker"', b'"Bar Ticker Pi"')
                self.send(200, body, STATIC_FILES[name])
            elif path == "/remote" and STANDIN[0]:        # Karaoke Go: its PC remote, only past the admin PIN (the PC
                if admin_gate() and not self.is_admin():      # itself now refuses it from anyone but this app)
                    return self.send(302, b"", "text/plain", {"Location": "/play?admin=1"})
                try:
                    self.send(200, PIKARAOKE.call("/remote", timeout=8), "text/html; charset=utf-8")
                except Exception as e:
                    self.send(502, ("The karaoke PC's remote didn't answer: %s" % e).encode(), "text/plain")
            elif path in ("/ipad", "/ipad-play"):         # old-iPad copies (iOS 12), made by tools/ipad/build.py
                if path == "/ipad" and admin_gate() and not self.is_admin():
                    return self.send(302, b"", "text/plain", {"Location": "/ipad-play?admin=1"})
                try:
                    page = open(os.path.join(HERE, path.lstrip("/") + ".html"), "rb").read()
                except OSError:
                    return self.send(404, b"The iPad pages aren't built yet (tools/ipad/build.py)", "text/plain")
                if STANDIN[0]:
                    page = self.page_body(page)
                self.send(200, page, "text/html; charset=utf-8")
            elif path == "/play":                         # the trivia game page for everyone's phones
                page = open(os.path.join(HERE, "play.html"), "rb").read()
                if STANDIN[0]:                             # the karaoke PC standing in: guests get the Music part only
                    page = self.page_body(page)
                self.send(200, page, "text/html; charset=utf-8")
            elif path == "/spotify/callback":            # back from Spotify's login (via the GitHub Pages hop)
                q = dict(kv.split("=", 1) for kv in self.path.split("?", 1)[1].split("&") if "=" in kv) if "?" in self.path else {}
                try:
                    if q.get("error"):
                        raise ValueError(urllib.parse.unquote(q["error"]))
                    SPOTIFY.callback(urllib.parse.unquote(q.get("code", "")), urllib.parse.unquote(q.get("state", "")))
                    msg = "spotify=ok"
                except Exception as e:
                    SPOTIFY.err, msg = "Spotify login: " + str(e)[:80], "spotify=fail"
                self.send_response(302); self.send_header("Location", "/?" + msg); self.end_headers()
            elif path == "/api/health":                  # the app's health line (health_view)
                self.send(200, health_view())
            elif path == "/api/party":                   # keg, countdowns, goal horn, now playing
                h = PARTY.get("horn") or {}
                self.send(200, {"keg": keg_view(), "sizes": {k: v[0] for k, v in KEG_SIZES.items()},
                                "countdowns": countdowns(), "nowplaying": SPOTIFY.shows_song(), "np_how": np_how(),
                                "horn": {"on": bool(h.get("on")), "secs": h.get("secs", 20), "songs": h.get("songs") or {},
                                         "teams": [{"key": f"{lg}|{ab}", "name": v[0].title(), "league": lg} for (lg, ab), v in MY_TEAMS.items()]},
                                "spotify": SPOTIFY.status()["connected"] and SPOTIFY.status()["can_queue"]})
            elif path == "/api/pickem":
                q = dict(kv.split("=", 1) for kv in self.path.split("?", 1)[1].split("&") if "=" in kv) if "?" in self.path else {}
                me = urllib.parse.unquote_plus(q.get("name", "")).strip().lower()
                p, board = pickem_score(feed)
                mine_ = (p["players"].get(me) or {}).get("picks", {})
                games = [{"id": str(g["id"]), "league": g["league"], "away": g["away"], "home": g["home"],
                          "alogo": g.get("alogo"), "hlogo": g.get("hlogo"), "state": g["state"], "when": when(g),
                          "ascore": g.get("ascore"), "hscore": g.get("hscore"), "detail": g.get("detail"),
                          "pick": mine_.get(str(g["id"])), "winner": p["games"].get(str(g["id"]), {}).get("winner")}
                         for g in pickem_games(feed)]
                self.send(200, {"games": games, "board": board})
            elif path == "/api/songs":                   # song requests: search Spotify / see the line
                q = dict(kv.split("=", 1) for kv in self.path.split("?", 1)[1].split("&") if "=" in kv) if "?" in self.path else {}
                if q.get("ready"):                       # which songs are on the karaoke PC with their words checked
                    return self.send(200, PIKARAOKE.ready_songs() if PIKARAOKE.active() else {})
                if q.get("genre"):
                    try:
                        return self.send(200, {"results": SPOTIFY.genre(q["genre"])})
                    except Exception as e:
                        return self.send(400, {"error": str(e)})
                if PIKARAOKE.active():                   # PiKaraoke is the music: requests go to it
                    if q.get("q"):
                        try:
                            return self.send(200, {"results": PIKARAOKE.search(urllib.parse.unquote_plus(q["q"]), q.get("kind", "video")),
                                                   "pk": True, "app": PIKARAOKE.app})
                        except Exception as e:
                            return self.send(400, {"error": str(e)})
                    n = (PIKARAOKE.now or {}) if PIKARAOKE.up else {}
                    return self.send(200, {"ok": PIKARAOKE.up, "pk": True, "app": PIKARAOKE.app, "mode": "pikaraoke", "music_on": True,
                                           "requests": PIKARAOKE.guest_line() if PIKARAOKE.up else [],
                                           "now": {"track": n.get("now_playing"), "artist": "", "playing": not n.get("is_paused")} if n.get("now_playing") else None,
                                           "singer": n.get("now_playing_user") or None, "each": REQUESTS_EACH, "spq": [],
                                           "faves": PLAYS.faves(), "tonight": PLAYS.tonight(), "asked": PLAYS.asked()})
                if q.get("q"):
                    try:
                        return self.send(200, {"results": SPOTIFY.search(urllib.parse.unquote_plus(q["q"]))})
                    except Exception as e:
                        return self.send(400, {"error": str(e)})
                if STANDIN[0]:                           # a karaoke PC on its own, set to Jukebox on the PC or No music: there is
                    juke = SPOTIFY.cfg.get("mode") == "jukebox" and SPOTIFY.cfg.get("music_on", True)   # no Spotify here to take requests
                    return self.send(200, {"ok": False, "requests": [], "now": None, "singer": None, "each": REQUESTS_EACH, "spq": [],
                                           "mode": "jukebox" if juke else "off", "music_on": bool(juke),
                                           "off": ["The jukebox is playing tonight", "Karaoke is off right now. Ask the host to turn it on."] if juke
                                           else ["The music is off right now", "Ask the host to turn karaoke on."]})
                SPOTIFY.peek_until = time.time() + 30
                st = SPOTIFY.status()
                self.send(200, {"ok": st["connected"] and st["can_queue"], "requests": st["requests"],
                                "now": st["now"], "singer": st["singer"], "each": REQUESTS_EACH, "mode": st["mode"], "music_on": st["music_on"], "skip_votes": st["skip_votes"], "skip_need": st["skip_need"], "spq": SPOTIFY.spotify_queue() if st["connected"] else [],
                                "faves": PLAYS.faves(), "tonight": PLAYS.tonight(), "asked": PLAYS.asked()})
            elif path == "/api/mic":                     # mic check, for Setup → Advanced
                info = MIC.status()
                try:
                    info["cards"] = subprocess.run(["arecord", "-l"], capture_output=True, text=True, timeout=5).stdout.strip() or "(no recording devices)"
                except Exception as e:
                    info["cards"] = f"arecord isn't installed ({e}). Fix: sudo apt install -y alsa-utils"
                try:
                    import shutil
                    info["usb"] = subprocess.run(["lsusb"], capture_output=True, text=True, timeout=5).stdout.strip() if shutil.which("lsusb") else ""
                except Exception:
                    info["usb"] = ""
                info["user"] = os.environ.get("USER") or os.environ.get("USERNAME") or (str(os.getuid()) if hasattr(os, "getuid") else "")
                self.send(200, info)
            elif path == "/api/wf":                       # the karaoke PC's report cards, fetched for the phone
                q = dict(kv.split("=", 1) for kv in self.path.split("?", 1)[1].split("&") if "=" in kv) if "?" in self.path else {}
                try:
                    self.send(200, PIKARAOKE.wf(q))
                except Exception as e:
                    self.send(502, {"error": "the karaoke PC's word finder didn't answer: %s" % str(e)[:160]})
            elif path == "/api/synclog":                  # how well karaoke lined up (Music tab report)
                q = dict(kv.split("=", 1) for kv in self.path.split("?", 1)[1].split("&") if "=" in kv) if "?" in self.path else {}
                days = max(1, min(60, int(q.get("days", "7") or 7)))
                self.send(200, {"now": SYNCLOG.report(days), "weekly": SYNCLOG.d.get("reports", [])[-4:],
                                "recent": SYNCLOG.d["songs"][-15:]})
            elif path == "/api/karaoke":
                q = dict(kv.split("=", 1) for kv in self.path.split("?", 1)[1].split("&") if "=" in kv) if "?" in self.path else {}
                if q.get("q"):
                    try:
                        return self.send(200, {"results": lrclib_search(urllib.parse.unquote_plus(q["q"]))})
                    except Exception as e:
                        return self.send(502, {"error": "Couldn't reach the lyrics site: " + str(e)})
                SPOTIFY.peek_until = time.time() + 30          # the Karaoke tab is open: keep "now playing" fresh
                v = KARAOKE.view()
                if v.get("spotify", {}).get("connected"):
                    v["spotify"]["spq"] = SPOTIFY.spotify_queue()
                self.send(200, v)
            elif path == "/api/admin":                    # is there an admin PIN here, and has this phone given it?
                self.send(200, {"gate": admin_gate(), "in": admin_gate() and self.is_admin(), "place": standin_place()["name"]})
            elif path == "/api/game":
                q = dict(kv.split("=", 1) for kv in self.path.split("?", 1)[1].split("&") if "=" in kv) if "?" in self.path else {}
                self.send(200, GAME.view(q.get("pid")))
            elif path == "/api/extras":                   # what the Extras screens have right now (for checking)
                self.send(200, {"standings": [t for t, _ in feed.standings], "last_night": len(feed.last_night),
                                "trivia": len(feed.trivia), "halftime": bool(feed.halftime()),
                                "round": [x[0] for x in feed.extra_items()]})
            elif path == "/api/wiring":
                rows = [[o, sp + 1, on] for o, sp, _, on in WIRING] or [[o, sp + 1, True] for o, sp, _ in PANEL_MAP]
                for o, sp in [(2, 1), (2, 2), (1, 1), (1, 2), (3, 1), (3, 2)]:      # always 5 spots: fill in the rest, off
                    if len(rows) >= 5:
                        break
                    if not any(r[0] == o and r[1] == sp for r in rows):
                        rows.append([o, sp, False])
                self.send(200, {"map": rows[:5], "flip": PANELS_FLIPPED})
            elif path == "/api/tvteams":                 # the karaoke PC's TV screen: my teams' scores, alerts and next game
                seen, out = set(), []
                for g in list(feed.games) + list(feed.my_games()):
                    ab, info = mine(g)
                    if not ab or g["id"] in seen:
                        continue
                    seen.add(g["id"])
                    out.append({"id": g["id"], "league": g["league"], "away": g["away"], "home": g["home"], "ascore": g.get("ascore"),
                                "hscore": g.get("hscore"), "state": g.get("state"), "detail": g.get("detail"), "start": g.get("start"),
                                "team": ab, "name": info[0], "c1": rgb_hex(info[1]), "close": bool(is_close(g))})
                # the LEDs are busy with karaoke words: send live games so the TV can carry the scores instead
                words_on = bool(PIKARAOKE.cfg.get("words")) and bool(PIKARAOKE.now)
                live = []
                if words_on:                             # same games as the top row (My teams / Live / Close, sports, picks) + big moments
                    pool, have = [], set()
                    shown = feed.held_games("top") if ctl.pin != "off" else \
                        [g for g in feed.games if lg_ok(g, set(ctl.leagues))]   # no split: the ticker runs every game in your sports
                    for g in list(shown) + list(feed.taken_games()):
                        if g["id"] not in have:
                            have.add(g["id"]); pool.append(g)
                    for g in pool:
                        if g.get("state") not in ("in", "post"):
                            continue
                        tag = "OT" if is_ot(g) else "UPSET" if is_upset(g) else "CLOSE" if is_close(g) else ""
                        tag = "FINAL" if g.get("state") == "post" and not tag else tag
                        live.append({"id": g["id"], "league": g["league"], "away": g["away"], "home": g["home"],
                                     "ascore": g.get("ascore"), "hscore": g.get("hscore"), "detail": g.get("detail"),
                                     "tv": g.get("tv") or "", "tag": tag, "mine": bool(mine(g)[0])})
                    live.sort(key=lambda x: (not x["mine"], not x["tag"]))
                return self.send(200, {"on": bool(ctl.tv_teams), "now": time.time(), "games": out, "words_on": words_on, "live": live[:20],
                                       "alerts": [a for a in TV_FEED if time.time() - a["at"] < 60]})
            elif path == "/api/state":
                games = [dict(g, mine=bool(mine(g)[0]), close=is_close(g), linger=feed.linger_left(g))
                         for g in feed.games]
                ids = {g["id"] for g in games}
                games += [dict(g, mine=True, close=False, linger=0) for g in feed.my_games()
                          if g["id"] not in ids]    # my teams' next games further out
                stale = time.time() - feed.last_ok           # nothing from ESPN for a while = likely blocked
                feed_ok = feed.demo or stale < max(90, 6 * ctl.refresh)
                teams = [{"key": f"{lg}|{ab}", "league": lg, "abbr": ab, "name": nm, "c1": rgb_hex(c1), "c2": rgb_hex(c2),
                          "kinds": ALERT_KINDS[lg],
                          "themes": {k: ctl.theme(f"{lg}|{ab}|{k}") for k in ALERT_KINDS[lg]}}
                         for (lg, ab), (nm, c1, c2) in MY_TEAMS.items()]
                teams.insert(0, {"key": "ANY|ALL", "league": "ANY", "abbr": "ALL", "name": "EVERY GAME", "c1": "#ffaa00",
                                 "c2": "#ffffff", "kinds": ["close"], "themes": {"close": ctl.theme(ANY_CLOSE)}})
                self.send(200, dict(ctl.as_dict(), games=games, has_image=bool(ctl.lib.ready_ids()), alert_teams=teams,
                                    pictures=ctl.lib.list(), pic_version=ctl.lib.version,
                                    feed_ok=feed_ok, feed_error=feed.last_error,
                                    wx_status=feed.wx_status, wx_statuses=feed.wx_statuses, stock_bad=feed.stock_bad,
                                    wxa_status=feed.wxa_status, wxa_now=[a["event"] for a in feed.alerts_now()],
                                    last_ok=int(stale)))
            elif path == "/api/frame.png":
                buf = io.BytesIO(); ctl.last_frame.save(buf, "PNG")
                self.send(200, buf.getvalue(), "image/png")
            elif path == "/api/pictures":
                self.send(200, ctl.lib.list())
            elif path == "/api/teams":                       # every team in a league, for "Add a team"
                lg = (self.path.split("league=", 1)[1].split("&")[0] if "league=" in self.path else "NFL").upper()
                try:
                    self.send(200, league_teams(lg))
                except Exception as e:
                    self.send(502, {"error": f"couldn't get the {lg} teams from ESPN ({e})"})
            elif path.startswith("/api/pictures/") and path.endswith("/file"):
                # the picture itself (GIF / photo / shrunk video), for "Save my alerts" on a laptop
                it = ctl.lib.get(path[len("/api/pictures/"):-len("/file")])
                if not it or it.get("status") != "ready":
                    return self.send(404, {"error": "not found"})
                ext = os.path.splitext(it["file"])[1].lower()
                ctype = {".gif": "image/gif", ".png": "image/png", ".jpg": "image/jpeg", ".mp4": "video/mp4"}.get(ext, "application/octet-stream")
                with open(ctl.lib.path(it), "rb") as fh:
                    self.send(200, fh.read(), ctype)
            elif path.startswith("/api/pictures/") and path.endswith(".png"):
                # a 640 x 64 preview of one picture as the ticker shows it; ?fit=&zoom=&fx=&fy=&t= try settings without saving
                q = dict(kv.split("=", 1) for kv in self.path.split("?", 1)[1].split("&") if "=" in kv) if "?" in self.path else {}
                pid = path[len("/api/pictures/"):-4]
                try:
                    it = ctl.lib.get(pid)
                    view = None
                    if it and any(k in q for k in ("zoom", "fx", "fy")):
                        z, fx, fy = pictures.view_of(it)
                        view = (q.get("zoom", z), q.get("fx", fx), q.get("fy", fy))
                    r = ctl.lib.rendered(pid, ctl.pic_boost, q.get("fit"), view)
                except Exception as e:
                    return self.send(400, {"error": str(e)})
                if r is None:
                    return self.send(404, {"error": "not ready"})
                t = float(q.get("t", 0) or 0)
                img = r.frame(t if r.pan is None else 0, W, ROWS) if r.pan is None else pictures.pan_window(r.pan, t or 5, 10, W, ROWS)
                buf = io.BytesIO(); img.save(buf, "PNG")
                self.send(200, buf.getvalue(), "image/png")
            else:
                self.send(404, {"error": "not found"})

        def upload(self, n):
            """Saves an uploaded file straight to disk in pieces (videos can be 100+ MB)."""
            if n > pictures.MAX_UPLOAD:
                self.rfile.read(n)
                raise ValueError("that file is too big (250 MB max)")
            fd, tmp = tempfile.mkstemp(dir=PIC_DIR, suffix=".upload")
            with os.fdopen(fd, "wb") as f:
                left = n
                while left > 0:
                    chunk = self.rfile.read(min(1 << 20, left))
                    if not chunk:
                        break
                    f.write(chunk); left -= len(chunk)
            return tmp

        def do_POST(self):
            path = self.path.split("?")[0]
            n = int(self.headers.get("Content-Length") or 0)
            q = dict(kv.split("=", 1) for kv in self.path.split("?", 1)[1].split("&") if "=" in kv) if "?" in self.path else {}
            if path in ("/api/pictures", "/api/image"):     # add a picture, GIF or video to the library
                try:
                    tmp = self.upload(n)
                    name = urllib.parse.unquote(q.get("name", "")) or "Picture"
                    fit = q.get("fit") if q.get("fit") in pictures.FITS else "fill"
                    it = ctl.lib.add_file(tmp, name, self.headers.get("Content-Type", ""), fit)
                    if path == "/api/image" or q.get("show") == "1":      # show it right away
                        ctl.update({"mode": "image", "pic_solo": it["id"]})
                    else:
                        ctl.update({})
                except Exception as e:
                    return self.send(400, {"error": str(e)})
                return self.send(200, it)
            if n > 2_000_000:
                return self.send(413, {"error": "too big"})
            body = self.rfile.read(n)
            if path == "/api/admin":                          # {"pin"} let this phone in / {"pin", "new"} change it / {"lock": true}
                try:
                    j = json.loads(body or b"{}")
                except ValueError:
                    j = {}
                if j.get("lock"):
                    return self.send(200, {"ok": True}, extra={"Set-Cookie": "adm=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"})
                try:
                    if not admin().check(j.get("pin"), self.client_address[0]):
                        return self.send(403, {"error": "That's not the PIN"})
                    if "new" in j:
                        admin().change(j.get("new"))
                except ValueError as e:
                    return self.send(429 if "wait" in str(e).lower() else 400, {"error": str(e)})
                return self.send(200, {"ok": True}, extra={"Set-Cookie": "adm=%s; Path=/; Max-Age=%d; HttpOnly; SameSite=Lax"
                                                                         % (admin().token(), Admin.HOURS * 3600)})
            if admin_gate() and not self.is_admin():          # a travelling player: guests pick songs and play trivia, the
                guest = path in ("/api/songs", "/api/pickem")  # rest (volume, the line, settings, the game's host buttons) is the admin's
                if path == "/api/game":
                    try:
                        guest = json.loads(body or b"{}").get("action") in ("join", "answer", "team")
                    except ValueError:
                        guest = False
                if not guest:
                    return self.send(403, {"error": "Admin PIN needed", "admin": True})
            if path == "/api/input" and STANDIN[0]:           # the PC remote's mouse / keys / typing (admin, see above)
                try:
                    return self.send(200, json.loads(PIKARAOKE.send("/api/input", body or b"{}", "application/json", timeout=6) or b"{}"))
                except Exception as e:
                    return self.send(200, {"ok": False, "error": str(e)[:80]})
            try:
                if path == "/api/state":
                    ctl.update(json.loads(body or b"{}"))
                elif path == "/api/party":
                    j = json.loads(body or b"{}")
                    a = j.get("action")
                    if a == "keg_new":
                        keg_new(j.get("size"), j.get("beer"))
                    elif a == "keg_pour":
                        keg_pour(float(j.get("oz", 12)), feed)
                    elif a == "keg_show":
                        k = PARTY.get("keg")
                        if k:
                            k["show"] = bool(j.get("on")); PARTY.set("keg", k)
                    elif a == "keg_clear":
                        PARTY.set("keg", None)
                    elif a == "cd_add":
                        cds = PARTY.get("countdowns", [])
                        cds.append({"id": os.urandom(4).hex(), "name": str(j.get("name") or "Countdown")[:40],
                                    "at": float(j["at"]), "color": j.get("color") or "#ffbe00"})
                        PARTY.set("countdowns", cds)
                    elif a == "cd_del":
                        PARTY.set("countdowns", [c for c in PARTY.get("countdowns", []) if c["id"] != j.get("id")])
                    elif a in ("horn_set", "horn_song", "horn_clear"):
                        h = PARTY.get("horn") or {"on": False, "secs": 20, "songs": {}}
                        if a == "horn_set":
                            if "on" in j: h["on"] = bool(j["on"])
                            if "secs" in j: h["secs"] = max(8, min(45, int(j["secs"])))
                        elif a == "horn_song":
                            h.setdefault("songs", {})[j["key"]] = {"uri": j["uri"], "track": j.get("track", "")[:60],
                                                                     "artist": j.get("artist", "")[:60], "start": int(j.get("start", 0))}
                        else:
                            h.get("songs", {}).pop(j.get("key"), None)
                        PARTY.set("horn", h)
                    elif a == "horn_test":
                        lg, ab = j["key"].split("|")
                        al = Alert("td", fake(lg, ab, "OPP", 7, 0, "in", "1st 10:00"), ab, MY_TEAMS.get((lg, ab), (ab, GOLD, WHITE)))
                        h = PARTY.get("horn") or {}
                        if not h.get("on"):
                            return self.send(400, {"error": "Turn the goal horn on first"})
                        _horn_busy["until"] = 0
                        horn_fire(al)
                    elif a == "nowplaying":
                        PARTY.set("nowplaying", bool(j.get("on"))); NOWPLAY["dirty"] = True
                    elif a == "np_how":                      # each new song / once per scroll (never both)
                        PARTY.set("np_how", "new" if j.get("how") == "new" else "scroll"); NOWPLAY["dirty"] = True
                    return self.send(200, {"ok": True})              # (no restart of the scroll for these)
                elif path == "/api/pickem":
                    j = json.loads(body or b"{}")
                    try:
                        pickem_pick(feed, j.get("name"), j.get("id"), j.get("pick"))
                    except ValueError as e:
                        return self.send(400, {"error": str(e)})
                    return self.send(200, {"ok": True})
                elif path == "/api/songs":                   # add a request to the bar's Spotify queue / skip
                    j = json.loads(body or b"{}")
                    try:
                        a = j.get("action")
                        if a == "skip":
                            SPOTIFY.skip_soon()
                        elif a in ("remove", "next"):        # the owner's ✕ / ⬆ on the Music tab
                            SPOTIFY.host_edit(j.get("uri"), a)
                        elif a == "unpick":                  # a guest takes their own song back out of the line
                            if PIKARAOKE.active():
                                PIKARAOKE.unpick(j.get("who"), j.get("id"))
                                return self.send(200, {"ok": True, "pk": True, "requests": PIKARAOKE.guest_line()})
                            SPOTIFY.unpick(j.get("who"), j.get("uri"))
                        elif a == "vote":                    # jukebox 👍 on Bar Night
                            SPOTIFY.vote(j.get("who"), j.get("uri"))
                        elif a == "vote_skip":               # jukebox 👎 on what's playing
                            skipped = SPOTIFY.vote_skip(j.get("who"))
                            left = 0 if skipped else SPOTIFY.SKIP_VOTES - len(SPOTIFY._skip_votes)
                            return self.send(200, {"ok": True, "skipped": skipped, "left": left})
                        elif PIKARAOKE.active():             # PiKaraoke is the music: the song goes in its line
                            PIKARAOKE.request(j.get("who"), j)
                            PIKARAOKE.poll(with_queue=True)
                            return self.send(200, {"ok": True, "pk": True, "requests": PIKARAOKE.guest_line()})
                        else:
                            SPOTIFY.request(j.get("who"), j.get("uri"), j.get("track", ""), j.get("artist", ""), host=bool(j.get("host")))
                    except ValueError as e:
                        return self.send(400, {"error": str(e)})
                    except OSError as e:
                        return self.send(502, {"error": "Couldn't reach the karaoke PC: " + str(e)[:60]})
                    ctl.update({})
                    return self.send(200, {"ok": True, "requests": SPOTIFY.status()["requests"]})
                elif path == "/api/karaoke":                 # load a song / go / pause / resume / nudge / stop
                    j = json.loads(body or b"{}")
                    if str(j.get("action", "")).startswith("pk_"):      # PiKaraoke: address, words, skip, pause, volume, timing
                        try:
                            if j.get("action") == "pk_alts":            # the other uploads of a song in line
                                return self.send(200, PIKARAOKE.alts(j.get("id")))
                            PIKARAOKE.act(j)
                        except ValueError as e:
                            return self.send(400, {"error": str(e)})
                        except Exception as e:
                            return self.send(502, {"error": "Couldn't reach the karaoke PC: " + str(e)[:80]})
                        return self.send(200, KARAOKE.view())
                    if j.get("action") == "spotify_login":
                        return self.send(200, {"url": SPOTIFY.login_url(j.get("client_id", ""), j.get("home", "http://ticker.local"))})
                    if j.get("action") == "player":            # pause / play / next / previous on the bar's Spotify
                        cmd = j.get("cmd")
                        call = {"pause": ("PUT", "/me/player/pause"), "play": ("PUT", "/me/player/play"),
                                "next": ("POST", "/me/player/next"), "prev": ("POST", "/me/player/previous")}.get(cmd)
                        if not call:
                            return self.send(400, {"error": "Unknown button"})
                        if cmd in ("play", "next"):
                            SPOTIFY.cfg["music_on"] = True; SPOTIFY.save()   # pressing play means music's back on
                        try:
                            if cmd == "next":
                                SPOTIFY.skip_soon()
                            else:
                                dev = SPOTIFY.any_device()
                                SPOTIFY.api(*call, params={"device_id": dev} if dev else None)
                        except ValueError as e:
                            return self.send(400, {"error": str(e)})
                        if SPOTIFY.now:
                            SPOTIFY.now["playing"] = cmd != "pause"
                        SPOTIFY.peek_until = time.time() + 30          # refresh "now playing" right away
                        return self.send(200, KARAOKE.view())
                    if j.get("action") == "song_memory":     # 🧠 learn each song on/off, or forget the song that's on
                        if "on" in j:
                            SPOTIFY.cfg["song_memory"] = bool(j["on"]); SPOTIFY.save()
                        if j.get("forget") and KARAOKE.title:
                            key = f"{KARAOKE.title}|{KARAOKE.artist}".lower()
                            try:
                                os.remove(SONGMEM._file(key))
                            except OSError:
                                pass
                            SONGMEM.refs.pop(key, None)
                            SONGMEM.start_song(key)                # start learning it fresh
                        return self.send(200, KARAOKE.view())
                    if j.get("action") == "music":           # ⏹ Stop the music / ▶️ Start the music
                        on = bool(j.get("on"))
                        SPOTIFY.cfg["music_on"] = on
                        SPOTIFY.save()
                        try:
                            if not on:
                                dev = SPOTIFY.device()
                                if dev:
                                    SPOTIFY.api("PUT", "/me/player/pause", {"device_id": dev})
                            else:
                                p = SPOTIFY.playing()
                                if SPOTIFY.requests:
                                    SPOTIFY.play_now(SPOTIFY.fair(SPOTIFY.singer)[0])
                                elif p and not p["playing"]:
                                    SPOTIFY.resume(SPOTIFY.any_device())
                                elif not p:
                                    SPOTIFY.fill(auto=False)
                                SPOTIFY.last_music = time.time()
                        except Exception as e:
                            return self.send(400, {"error": str(e)[:100]})
                        SPOTIFY.peek_until = time.time() + 30
                        return self.send(200, KARAOKE.view())
                    if j.get("action") == "mode":                # 🔇 Off / 🎵 Jukebox / 🎤 Karaoke
                        m = j.get("mode")
                        if m == "off":
                            SPOTIFY.cfg["music_on"] = False
                            if SPOTIFY.cfg.get("mode") == "pikaraoke":
                                SPOTIFY.cfg["mode"] = "karaoke"               # Off: the ticker stops following PiKaraoke too
                            SPOTIFY.follow, SPOTIFY.auto_on = False, False
                            KARAOKE.act("stop")
                            # Pause only if Spotify is actually playing. Sending "pause" to the Fire TV while Spotify sits
                            # idle there wakes the Spotify app on the TV and pulls it off the game (Andrew, Dec 15: "No music
                            # also changes back fire tv home even if I am on it").
                            def _pause_now():
                                try:
                                    pl = SPOTIFY.api("GET", "/me/player") or {}
                                    dev = (pl.get("device") or {}).get("id")
                                    if dev and pl.get("is_playing"):
                                        SPOTIFY.api("PUT", "/me/player/pause", {"device_id": dev})
                                except Exception:
                                    pass
                            # (on its own: when Spotify says "slow down" these calls wait, and the app's tap waited with
                            #  them. Andrew, Dec 16 9:26 pm: No music "worked, just slow")
                            threading.Thread(target=_pause_now, daemon=True).start()
                        else:
                            was = SPOTIFY.cfg.get("mode")
                            SPOTIFY.cfg["mode"] = m if m in ("jukebox", "pikaraoke", "bluetooth") else "karaoke"
                            SPOTIFY.cfg["music_on"] = True
                            if m == "bluetooth":                              # the phone plays: the ticker reads it, starts nothing
                                SPOTIFY.follow, SPOTIFY.auto_on, SPOTIFY.singer = False, False, None
                                KARAOKE.act("stop")
                            if m == "pikaraoke" and was != "pikaraoke":       # PiKaraoke plays the music now: Spotify goes quiet
                                # (only when COMING from another mode. Karaoke on the TV -> Karaoke on the ticker is
                                #  pikaraoke -> pikaraoke: stopping here took the song's words off the LEDs and the
                                #  follow loop never put them back until the next song. Andrew, Dec 15: "karaoke TV to
                                #  karaoke ticker not working ... it's just its normal cycle")
                                SPOTIFY.follow, SPOTIFY.auto_on, SPOTIFY.singer = False, False, None
                                KARAOKE.act("stop")
                                # Pause whatever Spotify is playing on: the account's ACTIVE player first (no device
                                # named). Before, only the saved jukebox device was paused, so with the jukebox on the
                                # PC's Spotify app the music played on under the karaoke (Andrew, Dec 16 8:25 pm).
                                def _pause_all():
                                    try:
                                        SPOTIFY.api("PUT", "/me/player/pause")
                                    except Exception:
                                        pass
                                    try:
                                        dev = SPOTIFY.device()
                                        if dev:
                                            SPOTIFY.api("PUT", "/me/player/pause", {"device_id": dev})
                                    except Exception:
                                        pass
                                threading.Thread(target=_pause_all, daemon=True).start()   # (the tap doesn't wait for Spotify)
                            if m == "karaoke":
                                SPOTIFY.cfg["auto"] = True           # words come up whenever music plays
                                p = SPOTIFY.now
                                if p and p.get("playing"):
                                    SPOTIFY.follow = True
                        SPOTIFY.save()
                        standin_mode_keep()                          # (a stand-in keeps nothing else: see SPOTIFY.save there)
                        return self.send(200, KARAOKE.view())
                    if j.get("action") == "fill":
                        if "on" in j:
                            SPOTIFY.cfg["fill"] = bool(j["on"])
                        if "kinds" in j:
                            SPOTIFY.cfg["fill_kinds"] = [k for k in j["kinds"] if k in Spotify.FILL]
                        SPOTIFY.save()
                        return self.send(200, KARAOKE.view())
                    if j.get("action") == "spotify_device":          # the karaoke PC's name in Spotify
                        SPOTIFY.cfg["pc_name"] = str(j.get("name", ""))[:60].strip(); SPOTIFY.cfg.pop("device_name", None)
                        SPOTIFY._pref_at = 0; SPOTIFY.save()
                    if j.get("action") == "sing_this":               # jukebox: turn the song that's playing into the first karaoke song
                        try:
                            n = SPOTIFY.now or {}
                            t = sing_this(n.get("track", ""), n.get("artist", ""))
                        except ValueError as e:
                            return self.send(400, {"error": str(e)})
                        except Exception as e:
                            return self.send(502, {"error": "Couldn't reach the karaoke PC: " + str(e)[:80]})
                        v = KARAOKE.view(); v["warn"] = "Lining up karaoke: " + str(t)[:60] + ". Spotify keeps playing until it's ready."
                        return self.send(200, v)
                    if j.get("action") == "tv_set":                  # Fire TV address / HDMI port / switch it automatically
                        if "addr" in j: SPOTIFY.cfg["tv_addr"] = re.sub(r"[^0-9A-Za-z.:\-]", "", str(j["addr"]))[:60]
                        if "hdmi" in j: SPOTIFY.cfg["tv_hdmi"] = max(1, min(4, int(j["hdmi"])))
                        SPOTIFY.save()
                        return self.send(200, KARAOKE.view())
                    if j.get("action") == "pc_out":                  # {"kind": "hdmi" | "jack"}: send the PC's sound that way
                        try:                                         # (the music tiles: TV on the game = out the jack)
                            au = json.loads(PIKARAOKE.call("/api/audio", timeout=8) or b"{}")
                            dev = next((d for d in au.get("devices") or [] if d.get("kind") == j.get("kind") and d.get("plugged", True)), None)
                            if dev and not dev.get("on"):
                                au = json.loads(PIKARAOKE.send("/api/audio", json.dumps({"device": dev["id"]}).encode(), "application/json", timeout=10) or b"{}")
                        except Exception as e:
                            au = {"ok": False, "error": str(e)[:80]}
                        v = KARAOKE.view(); v["audio"] = au
                        return self.send(200, v)
                    if j.get("action") == "pc_audio":                # the karaoke PC's own sound: which output, how loud, its sound tune
                        try:
                            body2 = {k: j[k] for k in ("device", "volume", "step", "mute", "eq") if k in j}   # eq: the sound tune (PC 124+)
                            raw = PIKARAOKE.send("/api/audio", json.dumps(body2).encode(), "application/json", timeout=10) \
                                if body2 else PIKARAOKE.call("/api/audio", timeout=8)
                            au = json.loads(raw or b"{}")
                        except Exception as e:
                            au = {"ok": False, "error": "This PC's player is too old for this (it needs version 120): " + str(e)[:60], "devices": []}
                        v = KARAOKE.view(); v["audio"] = au
                        return self.send(200, v)
                    if j.get("action") == "pc_info":                 # the karaoke PC's /api/info (Karaoke Go's health line)
                        try:
                            return self.send(200, {"info": json.loads(PIKARAOKE.call("/api/info", timeout=6) or b"{}")})
                        except Exception as e:
                            return self.send(200, {"info": {}, "error": str(e)[:80]})
                    if j.get("action") == "pc_update":               # the 🔄 Update button: install the PC's newest version now
                        return self.send(200, {"update": pc_update_ask()})
                    if j.get("action") == "pc_quiet":                # music off: the karaoke PC's open mic stops now (PC 151+)
                        try:
                            raw = PIKARAOKE.send("/api/quiet", b"{}", "application/json", timeout=10)
                            return self.send(200, json.loads(raw or b"{}"))
                        except Exception as e:
                            return self.send(200, {"ok": False, "error": str(e)[:80]})
                    if j.get("action") == "pc_jukebox":              # jukebox on the karaoke PC: open mic off + Spotify in front / TV page back (PC 132+)
                        try:
                            raw = PIKARAOKE.send("/api/jukebox", json.dumps({"on": bool(j.get("on"))}).encode(), "application/json", timeout=30)
                            return self.send(200, json.loads(raw or b"{}"))
                        except Exception as e:
                            return self.send(200, {"ok": False, "error": str(e)[:80]})
                    if j.get("action") == "pc_mouse":                # the phone as the karaoke PC's mouse, while the game window is big (PC 127+)
                        try:
                            body2 = {k: j[k] for k in ("dx", "dy", "click", "scroll", "key") if k in j}
                            raw = PIKARAOKE.send("/api/corner/input", json.dumps(body2).encode(), "application/json", timeout=4)
                            return self.send(200, json.loads(raw or b"{}"))
                        except Exception as e:
                            return self.send(200, {"ok": False, "error": str(e)[:80]})
                    if j.get("action") == "pc_wifi":                 # Karaoke Go's Wi-Fi: look, scan, join (barkaoke 142+; admin PIN on a traveller)
                        try:
                            body2 = {k: j[k] for k in ("join", "password", "scan") if k in j}
                            raw = PIKARAOKE.send("/api/wifi", json.dumps(body2).encode(), "application/json", timeout=25)
                            return self.send(200, json.loads(raw or b"{}"))
                        except Exception as e:
                            msg = str(e)
                            if "404" in msg:
                                msg = "Karaoke Go needs its update for this (version 142)"
                            return self.send(200, {"ok": False, "error": msg[:120]})
                    if j.get("action") == "pc_corner":               # the game in a corner of the karaoke PC's screen (PC 126+)
                        try:
                            body2 = {k: j[k] for k in ("on", "site", "url", "spot", "size", "sound", "big", "fav_add", "fav_del") if k in j}
                            raw = PIKARAOKE.send("/api/corner", json.dumps(body2).encode(), "application/json", timeout=30) \
                                if body2 else PIKARAOKE.call("/api/corner", timeout=8)
                            co = json.loads(raw or b"{}")
                        except Exception as e:
                            msg = str(e)
                            if isinstance(e, urllib.error.HTTPError) and e.code == 400:   # the PC said no to a link or a name: its own words
                                try:
                                    msg = json.loads(e.read() or b"{}").get("error") or msg
                                except Exception:
                                    pass
                            elif "404" in msg:
                                msg = "The karaoke PC needs its update for this (version 129)"
                            co = {"ok": False, "error": msg[:120]}
                            try:                                     # (keep the card painted: what it's set to now)
                                cur = json.loads(PIKARAOKE.call("/api/corner", timeout=6) or b"{}")
                                if cur.get("ok"):
                                    co = dict(cur, msg=msg[:120])
                            except Exception:
                                pass
                        v = KARAOKE.view(); v["corner"] = co
                        return self.send(200, v)
                    if j.get("action") == "om":                      # the karaoke PC's open mic: on/off and genres
                        try:
                            body = {k: j[k] for k in ("on", "genres", "trivia_video") if k in j}
                            body["hits"] = PLAYS.hits()              # the basement's most played, for "Basement hits"
                            raw = PIKARAOKE.send("/api/open_mic", json.dumps(body).encode(), "application/json", timeout=8)
                            om = json.loads(raw or b"{}")
                        except Exception as e:
                            om = {"err": "The karaoke PC didn't answer (it needs version 114 or newer): " + str(e)[:60]}
                        v = KARAOKE.view(); v["om"] = om
                        return self.send(200, v)
                    if j.get("action") == "vol":                     # the one volume control on the Music tab
                        w = j.get("what") or ("karaoke" if SPOTIFY.cfg.get("mode") == "pikaraoke" or STANDIN[0] else "spotify")
                        try:
                            res = volume(w if w in ("karaoke", "spotify", "tv") else "karaoke", int(j.get("step") or 0),
                                         j.get("level"))
                        except Exception as e:
                            res = {"what": w, "level": None, "msg": "Couldn't change it: " + str(e)[:80]}
                        v = KARAOKE.view(); v["vol"] = res
                        return self.send(200, v)
                    if j.get("action") == "tv_test":
                        tv_input("pc" if j.get("to") != "home" else "home")
                        return self.send(200, KARAOKE.view())
                    if j.get("action") == "juke_on":                 # jukebox plays on the TV / the karaoke PC
                        msg = SPOTIFY.move_to(j.get("where"))
                        if msg:
                            v = KARAOKE.view(); v["warn"] = msg
                            return self.send(200, v)
                    if j.get("action") == "song_gap":
                        SPOTIFY.cfg["song_gap"] = max(0.0, min(10.0, float(j.get("secs", 4)))); SPOTIFY.save()
                        return self.send(200, KARAOKE.view())
                    if j.get("action") == "reset_timing":
                        with KARAOKE.lock:
                            if KARAOKE.t0 is not None:
                                KARAOKE.t0 += KARAOKE.offset + KARAOKE.shift
                            KARAOKE.offset, KARAOKE.shift = 0.0, 0.0
                            SPOTIFY.cfg["karaoke_offset"] = 0.0; SPOTIFY.save()
                            KARAOKE.save_fix()               # forget this song's remembered tap fix too
                        return self.send(200, KARAOKE.view())
                    if j.get("action") == "mic_sync":
                        SPOTIFY.cfg["mic_sync"] = bool(j.get("on")); SPOTIFY.save()
                        return self.send(200, KARAOKE.view())
                    if j.get("action") == "mic_gain":
                        SPOTIFY.cfg["mic_gain"] = max(5, min(100, int(j.get("pct", 40)))); SPOTIFY.save()
                        MIC.set_gain(SPOTIFY.cfg["mic_gain"])
                        return self.send(200, KARAOKE.view())
                    if j.get("action") == "start_delay":
                        KARAOKE.start_delay = SPOTIFY.cfg["start_delay"] = max(0.0, min(10.0, float(j.get("secs", 5))))
                        SPOTIFY.save()
                        return self.send(200, KARAOKE.view())
                    if j.get("action") == "clean":
                        SPOTIFY.cfg["clean"] = bool(j.get("on")); SPOTIFY.save()
                        return self.send(200, KARAOKE.view())
                    if j.get("action") == "spotify_auto":
                        SPOTIFY.cfg["auto"] = bool(j.get("on")); SPOTIFY.save()
                        if not SPOTIFY.cfg["auto"] and SPOTIFY.auto_on:
                            SPOTIFY.follow, SPOTIFY.auto_on = False, False
                            KARAOKE.act("stop")
                        ctl.update({})
                        return self.send(200, KARAOKE.view())
                    if j.get("action") == "spotify_follow":
                        SPOTIFY.follow = bool(j.get("on"))
                        SPOTIFY.auto_on = False                  # a tap on the button: stays until tapped again
                        if SPOTIFY.follow:
                            KARAOKE.load_record(None); KARAOKE.title = ""
                        else:
                            KARAOKE.act("stop")
                            SPOTIFY.sung, SPOTIFY.singer = {}, None      # karaoke's over: fresh order next time
                        ctl.update({})
                        return self.send(200, KARAOKE.view())
                    if j.get("action") == "spotify_disconnect":
                        SPOTIFY.disconnect(); KARAOKE.act("stop")
                        return self.send(200, KARAOKE.view())
                    if j.get("action") == "stop":
                        SPOTIFY.follow = False
                    if j.get("action") == "load":
                        try:
                            KARAOKE.load(j.get("id"))
                        except Exception as e:
                            return self.send(502, {"error": "Couldn't get those words: " + str(e)})
                    elif ENGINE.live() and j.get("action") in ("nudge", "tapsync", "go"):
                        ENGINE.act(j.get("action"), j.get("by", 0))   # the karaoke PC owns the timing: tell it
                    else:
                        KARAOKE.act(j.get("action"), j.get("by", 0))
                    ctl.update({})
                    return self.send(200, KARAOKE.view())
                elif path == "/api/game":                    # players: join / answer.  host: open / start / end
                    j = json.loads(body or b"{}")
                    act = j.get("action")
                    if act == "join":
                        try:
                            return self.send(200, {"pid": GAME.join(j.get("name"), j.get("pid"))})
                        except ValueError as e:
                            return self.send(400, {"error": str(e)})
                    if act == "devices":                     # which speakers Name That Tune can use right now
                        try:
                            return self.send(200, {"tv": SPOTIFY.device_for("tv")[1], "pc": SPOTIFY.device_for("pc")[1]})
                        except Exception:
                            return self.send(200, {"tv": None, "pc": None})
                    if act == "answer":
                        return self.send(200, {"ok": GAME.answer(j.get("pid"), j.get("choice", -1))})
                    if act == "team":                        # a player picks their team
                        GAME.pick_team(j.get("pid"), j.get("team", 0))
                        return self.send(200, GAME.view(j.get("pid")))
                    if act == "teams":                       # host: solo or 2-4 teams
                        GAME.set_teams(j.get("n", 0))
                        return self.send(200, GAME.view())
                    if act == "open":
                        GAME.open()
                    elif act == "start" and j.get("tune"):    # Name That Tune: songs from Spotify
                        TUNE_OPT["dev"] = j.get("tune_dev") if j.get("tune_dev") in ("tv", "pc") else "auto"
                        TUNE_OPT["sound"] = j.get("tune_sound") is not False
                        need = max(3, min(30, int(j.get("rounds") or 10))) * max(1, min(5, int(j.get("sets") or 1)))
                        try:
                            pool = tune_questions(need, j.get("decades"))
                        except ValueError as e:
                            return self.send(400, {"error": str(e)})
                        if len(pool) < 3:
                            return self.send(400, {"error": "Couldn't get songs from Spotify. Is it connected on the Music tab?"})
                        GAME.start(pool, j.get("rounds"), j.get("secs"), j.get("sets"))
                    elif act == "start":
                        need = max(3, min(30, int(j.get("rounds") or 10))) * max(1, min(5, int(j.get("sets") or 1)))
                        GAME.start(feed.game_pool(j.get("kinds"), j.get("level", "mix"), bool(j.get("kids")), need),
                                   j.get("rounds"), j.get("secs"), j.get("sets"))
                    elif act == "next":
                        GAME.next_round()
                    elif act == "clear":
                        GAME.clear_players()
                    elif act == "end":
                        GAME.end()
                    ctl.update({})
                    return self.send(200, GAME.view())
                elif path == "/api/refresh":                 # the phone's refresh button: pull everything now
                    feed.force = True
                elif path in ("/api/update", "/api/restart"):   # the phone's Update / Restart buttons
                    here, msg = os.path.dirname(os.path.abspath(__file__)), "Restarting"
                    if path == "/api/update":
                        before = subprocess.run(["git", "-c", "safe.directory=*", "rev-parse", "HEAD"], cwd=here, capture_output=True, text=True).stdout.strip()
                        r = subprocess.run(["git", "-c", "safe.directory=*", "pull", "--ff-only", "-q"], cwd=here, capture_output=True, text=True, timeout=90)
                        if r.returncode:
                            return self.send(500, {"error": "Update failed: " + ((r.stderr or r.stdout).strip()[-160:] or "git pull")})
                        after = subprocess.run(["git", "-c", "safe.directory=*", "rev-parse", "HEAD"], cwd=here, capture_output=True, text=True).stdout.strip()
                        msg = "Updated, restarting" if before != after else "Already up to date, restarting"
                    def restart():
                        time.sleep(1.0)                       # let the answer reach the phone first
                        if subprocess.run(["systemctl", "restart", "ticker"], capture_output=True).returncode:
                            os.execv(sys.executable, [sys.executable] + sys.argv)      # not running as a service: restart in place
                    threading.Thread(target=restart, daemon=True).start()
                    return self.send(200, {"restarting": True, "msg": msg})
                elif path == "/api/wiring":                  # Wiring on the phone page: save panels.txt, restart
                    d = json.loads(body or b"{}")
                    rows = [(int(r[0]), int(r[1]), bool(r[2]) if len(r) > 2 else True) for r in d["map"]][:5]
                    on = [(o, sp) for o, sp, o_n in rows if o_n]
                    if not on:
                        return self.send(400, {"error": "Turn at least one panel on"})
                    if any(not (1 <= o <= 3 and 1 <= sp <= 2) for o, sp, _ in rows) or len(set(on)) != len(on):
                        return self.send(400, {"error": "Each panel that's on needs its own port + place (port 1-3, 1st or 2nd)"})
                    with open(os.path.join(HERE, "panels.txt"), "w") as f:
                        f.write(f"{len(on)} map " + " ".join(f"{o}:{sp}" + ("" if o_n else "x") for o, sp, o_n in rows)
                                + (" flip" if d.get("flip") else "") + "\n")
                    def restart_w():
                        time.sleep(1.0)
                        if subprocess.run(["systemctl", "restart", "ticker"], capture_output=True).returncode:
                            os.execv(sys.executable, [sys.executable] + sys.argv)
                    threading.Thread(target=restart_w, daemon=True).start()
                    return self.send(200, {"restarting": True, "msg": "Wiring saved, restarting"})
                elif path == "/api/panel-check":             # label every panel with its Bonnet port for 60 s
                    ctl.port_test_until = 0 if getattr(ctl, "port_test_until", 0) > time.time() else time.time() + 60
                    return self.send(200, {"on": ctl.port_test_until > time.time(),
                                           "panels_txt": f"{PANELS}{' right' if PI_AT_RIGHT else ''}{' flip' if PANELS_FLIPPED else ''}",
                                           "map": PANEL_MAP})
                elif path == "/api/test-alert":              # preview an alert theme on the ticker
                    d = json.loads(body or b"{}")
                    feed.test_alert(d["team"], d["kind"])
                elif path == "/api/load-github":             # "Load from GitHub": get alerts/alerts.ticker right now
                    try:
                        data = urllib.request.urlopen(ALERTS_URL + f"?t={int(time.time())}", timeout=30).read()
                    except Exception as e:
                        return self.send(502, {"error": f"couldn't get it from GitHub ({e})"})
                    n, p = load_alerts_pack(ctl, data)
                    return self.send(200, {"themes": n, "pictures": p})
                elif path == "/api/theme":                   # save one alert theme: {"key": "NFL|DET|td", "theme": {...}}
                    d = json.loads(body or b"{}")
                    themes = dict(ctl.themes)
                    themes[d["key"]] = dict(themes.get(d["key"], {}), **(d.get("theme") or {}))
                    if d.get("reset"):
                        themes.pop(d["key"], None)
                    ctl.update({"themes": themes})
                    ctl.warm_themes()
                elif path.startswith("/api/pictures/") and path.endswith("/delete"):
                    pid = path.split("/")[3]
                    ctl.lib.delete(pid)
                    ctl.update({"pic_ids": [i for i in ctl.pic_ids if i != pid],
                                "pic_solo": "" if ctl.pic_solo == pid else ctl.pic_solo,
                                "mode": "scroll" if ctl.mode == "image" and not ctl.lib.ready_ids() else ctl.mode})
                elif path.startswith("/api/pictures/"):      # change a picture's fit / zoom / position / name
                    ctl.lib.edit(path.split("/")[3], json.loads(body or b"{}"))
                    ctl.update({})
                else:
                    return self.send(404, {"error": "not found"})
            except Exception as e:
                return self.send(400, {"error": str(e)})
            self.send(200, ctl.as_dict())
    return H

def start_web(ctl, feed, port):
    srv = ThreadingHTTPServer(("0.0.0.0", port), make_handler(ctl, feed))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"control page on port {port}")

# ------------------------------------------------------------------ display loop
class Pacer:
    """Whole pixels to move since the last frame, from the real clock. Sleeping a fixed time per frame drifts and
    jitters (the loop's own work isn't counted), which shows up as stutter; this never loses time, so the crawl
    moves exactly `speed` pixels per second, one pixel at a time."""
    def __init__(self):
        self.t, self.frac = time.monotonic(), 0.0
    def step(self, speed):
        now = time.monotonic()
        dt, self.t = now - self.t, now
        if dt > 0.25:                      # the scroll wasn't running (alert, picture, ...): start again smoothly
            self.frac = 0.0
            return 0
        self.frac += dt * speed
        n = int(self.frac)
        self.frac -= n
        return n

def speed_step(speed):
    """Pixels to move per frame: 1 at slow speeds (smoothest), more when fast so the Pi keeps up."""
    return 1 if speed <= 60 else 2 if speed <= 130 else 3

class SimMatrix:
    """Stands in for the LED panels when testing on a computer."""
    brightness = 60
    def CreateFrameCanvas(self): return self
    def SetImage(self, img, x=0, y=0): self.img, self.x = img, x
    def Clear(self): pass
    def SwapOnVSync(self, c): return c

# Smooth motion: faster panel refresh (fewer color steps, shorter pulses) shrinks the one-pixel step between the
# top and bottom halves while things scroll. (bits, shortest pulse in ns)
SMOOTH = {"normal": (8, 130), "smooth": (7, 130), "smoothest": (6, 130)}   # same pulse length = same sharpness; only fewer shades

def open_matrix(ctl):
    try:
        from rgbmatrix import RGBMatrix, RGBMatrixOptions
    except ImportError:                                  # LED library not installed yet: run anyway, the page preview still works
        print("LED library (rgbmatrix) not found; running without the LEDs. Install it with README step 3.")
        return SimMatrix()
    o = RGBMatrixOptions()
    o.rows, o.cols = ROWS, COLS
    o.chain_length = max(spot for _, spot, _ in PANEL_MAP) + 1
    o.parallel = max(out for out, _, _ in PANEL_MAP)
    # Triple Bonnet: the library's standard pinout, 3 outputs in parallel.
    # Single Bonnet: "adafruit-hat" pinout (solder its "E" jumper for 64-tall panels).
    o.hardware_mapping = "regular" if BONNET == "triple" else "adafruit-hat"
    o.brightness = ctl.brightness
    o.gpio_slowdown = ctl.slowdown        # stops glitches/sparkle/shifted halves on the panels (Setup: Signal timing)
    o.pwm_bits, lsb = SMOOTH.get(ctl.smooth, SMOOTH["normal"])   # fewer color steps = much faster refresh
    try:
        o.pwm_lsb_nanoseconds = lsb
    except AttributeError:
        pass
    try:                                  # interlaced: even rows then odd rows, which spreads out the scrolling step
        o.scan_mode = 1 if ctl.scan == "interlaced" else 0
    except AttributeError:
        pass
    try:
        o.pwm_dither_bits = 1             # a bit more refresh, the eye can't see the difference
    except AttributeError:                # older LED library: skip it
        pass
    o.drop_privileges = False
    try:
        return RGBMatrix(options=o)
    except Exception as e:                # a setting the LED library didn't like: fall back to safe defaults
        print("LED setup failed with tuned settings:", e, "- retrying with defaults")
        try:
            o2 = RGBMatrixOptions()
            o2.rows, o2.cols, o2.chain_length, o2.parallel = o.rows, o.cols, o.chain_length, o.parallel
            o2.hardware_mapping, o2.brightness, o2.gpio_slowdown = o.hardware_mapping, ctl.brightness, 4
            o2.drop_privileges = False
            return RGBMatrix(options=o2)
        except Exception as e2:           # still no LEDs: keep the control page running anyway
            print("LED setup failed:", e2, "- running without the LEDs")
            return SimMatrix()

def to_panels(frame):
    """The 640x64 picture cut up for the LED library: each output's chain is one 64-row band,
    stacked top to bottom (output 1, 2, 3), with each panel's slice placed where PANEL_MAP says."""
    chain = max(spot for _, spot, _ in PANEL_MAP) + 1
    outs = max(out for out, _, _ in PANEL_MAP)
    if outs == 1 and chain == PANELS and not any(f for _, _, f in PANEL_MAP) and \
            [spot for _, spot, _ in PANEL_MAP] == list(range(PANELS)):
        return frame                                         # simple single chain: nothing to move
    out = Image.new("RGB", (COLS * chain, ROWS * outs))
    for i, (o, spot, flip) in enumerate(PANEL_MAP):
        piece = frame.crop((i * COLS, 0, (i + 1) * COLS, ROWS))
        if flip:
            piece = piece.rotate(180)
        out.paste(piece, (spot * COLS, (o - 1) * ROWS))
    return out

def test_panels_frame():
    """Big number on each panel (1 = far left) in its own color, with a frame around it."""
    img = Image.new("RGB", (W, ROWS))
    d = ImageDraw.Draw(img)
    cols = [(255, 40, 40), (255, 190, 0), (0, 230, 80), (0, 180, 255), (200, 80, 255)]
    for i in range(PANELS):
        c = cols[i % len(cols)]
        d.rectangle([i * COLS, 0, (i + 1) * COLS - 1, ROWS - 1], outline=c, width=2)
        d.polygon([(i * COLS + 4, 4), (i * COLS + 20, 4), (i * COLS + 4, 20)], fill=c)   # top-left corner mark
        centered(d, str(i + 1), font(52), c, cx=i * COLS + COLS // 2, cy=ROWS // 2)
    return img

def port_test_image():
    """Panel check: skips the panel order completely. Every spot on every Bonnet output gets its own label
    ("PORT 2" + "1st" / "2nd" in the chain), so whatever each panel shows is exactly where its ribbon goes.
    A panel that stays dark here has no signal (ribbon, IN/OUT, power) - it's not the panel order."""
    chain = max(spot for _, spot, _ in PANEL_MAP) + 1
    outs = max(out for out, _, _ in PANEL_MAP)
    img = Image.new("RGB", (COLS * chain, ROWS * outs))
    d = ImageDraw.Draw(img)
    cols = [(255, 60, 60), (0, 220, 90), (60, 160, 255)]
    for o in range(outs):
        for sp in range(chain):
            c, x0, y0 = cols[o % 3], sp * COLS, o * ROWS
            d.rectangle([x0, y0, x0 + COLS - 1, y0 + ROWS - 1], outline=c, width=2)
            centered(d, f"PORT {o + 1}", font(30), c, cx=x0 + COLS // 2, cy=y0 + 22)
            # the LED library sends a chain's first stretch to the panel at the far end, so the last spot is the
            # panel whose ribbon plugs into the Bonnet
            centered(d, "AT BONNET" if sp == chain - 1 else "CHAINED", font(18), (255, 255, 255),
                     cx=x0 + COLS // 2, cy=y0 + 48)
    return img

def run_test_panels(ctl):
    """Shows the panel numbers until Ctrl-C (stop the ticker service first)."""
    matrix = open_matrix(ctl)
    canvas = matrix.CreateFrameCanvas()
    canvas.SetImage(to_panels(test_panels_frame()))
    matrix.SwapOnVSync(canvas)
    print("Each panel should show 1-5 from left to right, upright, with the corner mark at top left. Ctrl-C to stop.")
    while True:
        time.sleep(1)

def run_display(ctl, feed, matrix):
    canvas = matrix.CreateFrameCanvas()
    frame = Image.new("RGB", (W, ROWS))

    def show(img, x=0):
        nonlocal canvas
        if matrix.brightness != ctl.brightness:
            matrix.brightness = ctl.brightness
        frame.paste((0, 0, 0), (0, 0, W, ROWS))
        frame.paste(img, (x, 0))
        if time.time() < getattr(ctl, "port_test_until", 0):   # "Panel check" button on the phone page
            canvas.SetImage(port_test_image())
        else:
            canvas.SetImage(to_panels(frame))
        canvas = matrix.SwapOnVSync(canvas)
        now_ = time.monotonic()
        if now_ - show.last_copy >= 0.25:           # the phone's live preview only needs a few frames a second
            show.last_copy, ctl.last_frame = now_, frame.copy()

    show.last_copy = 0.0
    x, seen, img_i = W, -1, 0
    card_i, card_t0 = 0, time.time()
    player = pictures.Player(ctl.lib, W, ROWS)          # Picture mode: one picture or the slideshow
    inter, lap, last_pic, pic_n = None, False, time.time(), 0   # pictures popping up in the ticker
    inter_last = None
    show_t0, show_n, show_inter = time.time(), 0, None
    ht_t0 = None                                       # halftime trivia started (my team held on top)
    bot_card = (0, time.time())                        # split screen: which bottom-row game is showing, since when  # Shows: on their own, or popping up in the ticker
    pacer = Pacer()
    scr_inter = None                                    # weather / stock screens held on the strip for a few seconds
    KINDS = ("sports", "pl", "stock", "wx", "extra")
    scr_state = {k: {"last": time.time(), "lap": False} for k in KINDS}

    def item_len(kind, data):
        if kind == "extra":
            return ctl.trivia_secs + 6 if data[0] == "trivia" else 8
        return ctl.stock_secs if kind == "stock" else ctl.wx_secs if kind == "wx" else card_length(data, ctl)

    def item_frame(kind, data, t):
        if kind == "stock": return stock_screen_frame(data)
        if kind == "wx": return wx_screen_frame(data[0], data[1], ctl.wx_days, data[2])
        if kind == "extra":
            sub, x = data
            if sub == "trivia": return trivia_frame(x, t, ctl.trivia_secs)
            if sub == "standings": return standings_frame(x)
            if sub == "countdown": return countdown_frame(x, t)
            if sub == "lastnight": return results_frame(x)
            if sub == "leaders": return leaders_frame(x)
            if sub == "keg": return keg_frame(x)
            if sub == "cd": return countdown_custom_frame(x)
            if sub == "pickem": return pickem_frame(x)
        return card_frame(data, t, ctl)

    def split_on():
        """A game is held on the top row right now (nothing but alerts may cover it)."""
        return bool(GAME.state == "off" and not KARAOKE.on and ctl.mode == "scroll" and ctl.bottom_on
                    and feed.bottom is not None and feed.pinned)

    rows_st = {"top": {"i": 0, "t0": time.time()}, "bot": {"i": 0, "t0": time.time()}}
    rows_cache = {}

    def row_src(which):
        return ctl.top_src if which == "top" else (ctl.bot_src if ctl.bottom_on else "off")

    def row_active(which):
        s_ = row_src(which)
        return not (s_ == "off" or (which == "top" and s_ == "games" and ctl.pin == "off"))

    def row_plan():
        """None: the older screens. Else the rows to draw: [(which, src)] (two = split screen, one = that row full height)."""
        if mode_now() != "scroll" or ctl.chill:          # Chill is full screen: no split, whatever the rows were set to
            return None
        tA, bA = row_active("top"), row_active("bot")
        ts, bs = ctl.top_src, row_src("bot")
        tk = bool(feed.taken_games())
        if tk and not tA:                               # no top row: a big moment gets one, the ticker goes below
            return [("top", "take"), ("bot", bs if bA else "mix")]
        if tA and bA:
            return None if (ts == "games" and bs == "crawl" and not tk) else [("top", ts), ("bot", bs)]
        if tA:
            return None if ts == "games" else [("top", ts)]
        if bA:
            return None if bs in ("mix", "crawl") else [("bot", bs)]
        return None

    def mode_now():
        return "game" if GAME.state != "off" else "karaoke" if KARAOKE.on else ctl.mode

    def row_empty(src, h):
        msg = {"games": "NO GAMES RIGHT NOW", "others": "NO OTHER GAMES RIGHT NOW", "weather": "NO WEATHER YET", "stocks": "NO STOCKS ON", "standings": "NOTHING TO SHOW YET",
               "parlay": "NO PARLAYLABS PICKS YET"}.get(src, "NOTHING ON RIGHT NOW")
        img = Image.new("RGB", (W, h))
        f = font(max(10, min(20, h - 12)))
        ImageDraw.Draw(img).text((W // 2, h // 2), msg, font=f, fill=(110, 110, 110), anchor="mm")
        return img

    def on_top(src):
        """Ids of the games the top row is showing right now. They stay off the bottom row: one game, one row."""
        gs = feed.taken_games() if src == "take" else feed.held_games("top") if src == "games" else []
        return frozenset(g["id"] for g in gs)

    def row_frame(which, src, h, skip=frozenset()):
        """One row's picture. skip: the games on the top row (only passed for the bottom row of a split screen)."""
        now = time.time()
        if src == "take" or (which == "bot" and ctl.take_where == "bot" and feed.taken_games()):
            tk = [g for g in feed.taken_games() if g["id"] not in skip]   # a big moment in another game owns this row for now
            if tk:
                return pinned_frame(tk, now, ctl, h)
            src = "mix" if src == "take" else src
        if src == "games":
            gs = feed.held_games(which, skip)
            if gs:
                return pinned_frame(gs, now, ctl, h)
            return row_empty("others" if skip and feed.held_games(which) else src, h)   # they're all on the top row already
        key = (which, src)
        c = rows_cache.get(key)
        if c is None or now - c[0] > 2 or c[2] != skip:
            c = rows_cache[key] = (now, feed.row_items(src, skip), skip)
        items = c[1]
        if not items:
            return row_empty(src, h)
        st = rows_st[which]
        for _ in range(2):
            kind, data = items[st["i"] % len(items)]
            t = now - st["t0"]
            if kind == "games":
                info = {}
                pinned_frame(data, 0, ctl, h, info)
                length = max(2, ctl.hold) * info.get("pages", 1)
            elif kind == "msg":
                length = 6
            else:
                length = item_len(kind, data)
            if t < length:
                break
            st["i"] += 1
            st["t0"], t = now, 0
        if kind == "games":
            return pinned_frame(data, t, ctl, h)
        card, ct, cl = bottom_item(kind, data, t, length, ctl, h)
        style = ctl.style(kind) if kind in ("stock", "wx", "extra", "pl") else "fade"
        return bottom_motion(card, ct, cl, "fade" if style == "scroll" else style, h)

    def under_game(row):
        img = Image.new("RGB", (W, ROWS))
        img.paste(pinned_frame(feed.pinned, time.time(), ctl), (0, 0))
        img.paste(row, (0, ROWS - BOTTOM_H))
        return img

    def shrunk(full):
        """A full-height picture, show or banner at half size on the bottom row."""
        row = Image.new("RGB", (W, BOTTOM_H))
        row.paste(full.resize((W // 2, BOTTOM_H), Image.LANCZOS), (W // 4, 0))
        return under_game(row)

    def mark_lap():
        for st in scr_state.values():
            st["lap"] = True
        if any("laps" in m for m in ctl.sched):        # "in the crawl N times" messages: one lap done
            left = []
            for m in ctl.sched:
                if "laps" in m:
                    m = dict(m, laps=m["laps"] - 1)
                    if m["laps"] <= 0:
                        continue
                left.append(m)
            ctl.update({"sched": left})

    while True:
        # a trivia game, karaoke or Trivia only stays on track: only my favorite teams' alerts may cut in
        locked = GAME.state != "off" or KARAOKE.on or ctl.mode == "trivia"
        nt = feed.next_notice()
        if nt and locked:
            nt = None                             # no weather / stock / line-move takeovers during them
        if nt:                                    # severe weather / big stock move: takeover, then back to what was showing
            start = time.time()
            while (t := time.time() - start) < nt.secs:
                show(notice_frame(nt, t)); time.sleep(1 / 30)
            x, inter, last_pic = W, None, time.time()
            if scr_inter is not None:                   # the trivia / weather screen picks up where it was
                scr_inter["start"] += time.time() - start
            show_t0 += time.time() - start
            ht_t0 = ht_t0 + time.time() - start if ht_t0 is not None else None
        al = feed.next_alert()
        if al and locked and not mine(al.game)[0]:
            al = None                             # not one of my teams' games: skip it
        if al:
            horn_fire(al)                         # your goal horn song on Spotify (if you set one)
        th = ctl.theme(al.key) if al and (al.key == ANY_CLOSE or (al.game["league"], al.abbr) in MY_TEAMS) else None
        if al and (th is None or th["on"]):       # takeover, then go back to whatever was showing
            start, secs = time.time(), alert_len(th) if th else (getattr(al, "secs", None) or ALERT_SECONDS)
            while (t := time.time() - start) < secs:
                show(alert_frame(al, t, th, ctl.lib, ctl.pic_boost)); time.sleep(1 / 30)
            x, inter, last_pic = W, None, time.time()
            if scr_inter is not None:
                scr_inter["start"] += time.time() - start
            show_t0 += time.time() - start             # Trivia only: the question picks up where it was
            ht_t0 = ht_t0 + time.time() - start if ht_t0 is not None else None
            GAME.pause_for(time.time() - start)        # a game question gets that time back
        if ctl.version != seen:                   # something changed on the phone
            seen, x, img_i = ctl.version, W, 0
            card_i, card_t0 = 0, time.time()
            inter, lap, last_pic = None, False, time.time()
            show_t0, show_inter, scr_inter = time.time(), None, None
            feed.build_strip()                    # league picks may have changed

        cdt = countdown_takeover()
        if cdt:                                   # the last minute of a countdown, then the celebration: whole screen
            show(big_countdown_frame(cdt)); time.sleep(1 / 30)
            continue
        bn = NOWPLAY.get("banner")
        if bn and not KARAOKE.on and GAME.state == "off":   # a new song started: NOW PLAYING slides across once
            fr = nowplaying_banner_frame(bn)
            if fr is None:
                NOWPLAY["banner"] = None
            else:
                show(shrunk(fr) if split_on() else fr); time.sleep(1 / 30)
                continue
        if NOWPLAY.get("dirty"):                  # a new song on Spotify: refresh "now playing" in the crawl
            NOWPLAY["dirty"] = False
            feed.build_strip()

        mode = ctl.mode
        if GAME.state != "off":
            mode = "game"                        # a trivia game is on: it takes the whole screen
        elif KARAOKE.on:
            mode = "karaoke"                     # karaoke words take the whole screen until Stop
        shuffle = ctl.pic_order == "shuffle"

        # ---- halftime with my team held on top: trivia, nothing else, until the game starts again
        ht = feed.halftime_top() if mode == "scroll" and not split_on() else None
        if ht:
            if ht_t0 is None:
                ht_t0, scr_inter, show_inter, inter = time.time(), None, None, None
            pool = feed.trivia_pool()
            L = ctl.trivia_secs + 6
            t = time.time() - ht_t0
            n = int(t // L)
            q = pool[(n + int(ht_t0) // 7) % len(pool)]
            name = (mine(ht)[1] or (ht["home"],))[0]
            show(trivia_frame(dict(q, cat=f"HALFTIME TRIVIA  ·  {name}"), t - n * L, ctl.trivia_secs)); time.sleep(1 / 20)
            continue
        ht_t0 = None

        # ---- weather / stock screens: held for a few seconds, then back to the ticker (or they just stay if nothing else is on)
        if mode == "scroll" and ctl.bottom_on and show_inter is None and inter is None and not row_plan():
            if scr_inter is None:
                if feed.screens_alone:
                    scr_inter = {"alone": True, "i": 0, "start": time.time(), "from": frame.copy(), "queue": []}
                else:
                    for kind in KINDS:
                        queue = feed.screen_list(kind)
                        every, st = getattr(ctl, kind + "_every"), scr_state[kind]
                        if kind == "extra" and feed.halftime():       # halftime: trivia every minute
                            every = 1
                        elif kind == "extra" and ctl.extra_times:     # each extra has its own clock: look every lap
                            every = -1
                        if queue and (st["lap"] if every < 0 else time.time() - st["last"] >= every * 60):
                            st["lap"] = False
                            scr_inter = {"alone": False, "i": 0, "start": time.time(), "from": frame.copy(), "queue": queue, "kind": kind}
                            break
            if scr_inter is not None:
                if scr_inter["alone"]:
                    scr_inter["queue"] = feed.screen_list()
                queue = scr_inter["queue"]
                if not queue or (scr_inter["alone"] and not feed.screens_alone) or (not scr_inter["alone"] and scr_inter["i"] >= len(queue)):
                    # only the section that just ran waits for its next turn; the others (e.g. Extras after the
                    # weather) keep theirs, so every section gets its go instead of the first one hogging each lap
                    for k_, st in scr_state.items():
                        if scr_inter["alone"] or k_ == scr_inter.get("kind"):
                            st["last"], st["lap"] = time.time(), False
                    scr_inter = None
                else:
                    kind, data = queue[scr_inter["i"] % len(queue)]
                    t = time.time() - scr_inter["start"]
                    length = item_len(kind, data)
                    if t >= length:
                        if kind == "extra":
                            feed.extra_shown(data[0])
                            if data[0] == "trivia":
                                feed.trivia_done()
                        scr_inter["i"] += 1
                        scr_inter["start"], scr_inter["from"] = time.time(), frame.copy()
                        continue
                    style = ctl.style(kind)
                    if split_on():                     # game held on top: this goes on the bottom row only
                        card, ct, cl = bottom_item(kind, data, t, length, ctl)
                        show(under_game(bottom_motion(card, ct, cl, style)))
                    else:
                        show(with_motion(item_frame(kind, data, t), t, length, style))
                    time.sleep(1 / 40)
                    continue

        # ---- a show popping up in the ticker (after each lap, or every few minutes); they take turns
        tick_shows = [sh for sh in ctl.shows if sh["in_ticker"] and sh["steps"]]
        if mode == "scroll" and ctl.bottom_on and show_inter is None and inter is None and ctl.show_every and tick_shows and not row_plan():
            due = lap if ctl.show_every < 0 else time.time() - last_pic >= ctl.show_every * 60
            if due:
                show_inter = {"show": tick_shows[show_n % len(tick_shows)], "start": time.time(), "from": frame.copy()}
                show_n += 1
                lap = False
        if show_inter is not None:
            t = time.time() - show_inter["start"]
            sh = show_inter["show"]
            if t >= show_len(sh):
                show_inter, last_pic = None, time.time()
            else:
                img = show_frame(sh, t, ctl.lib, ctl.pic_boost)
                if split_on():
                    img = shrunk(img)
                elif t < 0.4:                     # fade in from the ticker
                    img = Image.blend(show_inter["from"], img, t / 0.4)
                show(img); time.sleep(1 / 30)
                continue
        if mode == "show":                        # a show on its own, looping
            sh = next((z for z in ctl.shows if z["id"] == ctl.show_id), None)
            if sh:
                show(show_frame(sh, time.time() - show_t0, ctl.lib, ctl.pic_boost)); time.sleep(1 / 30)
                continue

        # ---- a picture popping up in the ticker (after each lap, or every few minutes)
        if mode == "scroll" and ctl.bottom_on and inter is None and ctl.pic_every and ctl.lib.ready_ids() and not row_plan():
            due = lap if ctl.pic_every < 0 else time.time() - last_pic >= ctl.pic_every * 60
            if due:
                ids = ctl.playlist()
                pid = random.choice([i for i in ids if i != inter_last] or ids) if shuffle and len(ids) > 1 \
                    else ids[pic_n % len(ids)]
                pic_n += 1
                inter = {"id": pid, "start": time.time(), "from": frame.copy()}
            lap = False
        if inter is not None:
            r = ctl.lib.rendered_async(inter["id"], ctl.pic_boost)
            now = time.time()
            if r is None:                         # still being prepared: keep the ticker going meanwhile
                if now - inter["start"] > 20:
                    inter, last_pic = None, now
            else:
                if "t0" not in inter:
                    inter["t0"] = now
                t = now - inter["t0"]
                dur = player.duration(r, ctl.pic_secs)
                if t >= dur:
                    inter_last, inter, last_pic, x = inter["id"], None, now, x
                else:
                    img = r.frame(t, W, ROWS, period=max(6, ctl.pic_secs))
                    if split_on():
                        img = shrunk(img)
                    elif t < 0.5:                 # fade in from the ticker
                        img = Image.blend(inter["from"], img, t / 0.5)
                    elif dur - t < 0.4:           # fade out to black, then the ticker picks up where it was
                        img = Image.blend(img, Image.new("RGB", (W, ROWS)), 1 - (dur - t) / 0.4)
                    show(img)
                    time.sleep(1 / 30)
                    continue

        if mode == "image" and ctl.lib.ready_ids():
            player.set_playlist(ctl.playlist(), shuffle)
            img = player.frame(ctl.pic_secs, ctl.pic_fx, ctl.pic_boost, shuffle) or Image.new("RGB", (W, ROWS))
            if ctl.msg_on_image and (ctl.message or "").strip():   # message over the picture
                img, scrolling, w = message_frame(ctl, time.time(), x, background=img)
                step = speed_step(ctl.speed)
                if scrolling:
                    x = W if x < -w else x - step
                show(img); time.sleep(step / ctl.speed)
            else:
                show(img); time.sleep(1 / 30)
        elif mode == "game":
            show(trivia_game_frame()); time.sleep(1 / 15)
        elif mode == "karaoke":
            show(karaoke_frame()); time.sleep(1 / 25)
        elif mode == "trivia":                    # Trivia only: one question after another, nothing else
            pool = feed.trivia_pool()
            L = ctl.trivia_secs + 6
            t = time.time() - show_t0
            n = int(t // L)
            q = pool[(n + int(show_t0) // 7) % len(pool)]
            show(trivia_frame(q, t - n * L, ctl.trivia_secs)); time.sleep(1 / 20)
        elif mode == "message":
            img, scrolling, w = message_frame(ctl, time.time(), x)
            show(img)
            step = speed_step(ctl.speed)
            if scrolling:
                x = W if x < -w else x - step
            time.sleep(step / ctl.speed)
        elif mode == "scroll" and row_plan():       # the two rows each show what you picked: games, weather, standings...
            plan = row_plan()
            if len(plan) == 2:
                img = Image.new("RGB", (W, ROWS))
                img.paste(row_frame("top", plan[0][1], TOP_H), (0, 0))
                img.paste(row_frame("bot", plan[1][1], BOTTOM_H, on_top(plan[0][1])), (0, ROWS - BOTTOM_H))
                ImageDraw.Draw(img).line([(0, TOP_H), (W, TOP_H)], fill=(35, 35, 35))
            else:
                img = row_frame(plan[0][0], plan[0][1], ROWS)
            show(img); time.sleep(1 / 25)
        elif mode == "scroll" and not ctl.bottom_on:   # top row only: the held games fill the whole screen
            t = time.time()
            held = feed.pinned_games() if ctl.pin != "off" else []
            if held:
                g = held[int(t // max(3, ctl.hold)) % len(held)]
                lp = last_play(g) if ctl.play_on else ""
                if lp and PLAY_SEEN.get(g["id"], ("",))[0] != lp:
                    PLAY_SEEN[g["id"]] = (lp, t)
                if lp and t - PLAY_SEEN[g["id"]][1] < PLAY_SECS:
                    show(play_frame(g, ctl.show_odds()))
                else:
                    show(game_frame(g, odds=ctl.show_odds()))
            else:
                msg = ("PICK A GAME FOR THE TOP ROW" if ctl.pin == "picked" else
                       "NO CLOSE GAMES RIGHT NOW" if ctl.pin == "close" else
                       "NO GAMES ON RIGHT NOW" if ctl.pin != "off" else "TOP + BOTTOM ROW BOTH OFF")
                show(quiet_frame(msg))
            time.sleep(1 / 20)
        elif feed.bottom is not None and feed.pinned:  # split: held scores on top, the rest crawls underneath
            t = time.time()
            bottom = feed.bottom
            if feed.bottom_off is not None and blink_off(t) and feed.bottom_off.width == bottom.width:
                bottom = feed.bottom_off
            n = pacer.step(ctl.speed)
            if n == 0:
                time.sleep(0.002)
                continue
            x -= n
            img = Image.new("RGB", (W, ROWS))
            img.paste(pinned_frame(feed.pinned, t, ctl), (0, 0))
            cards = getattr(feed, "bottom_cards", [])
            hold = max(3, ctl.hold)
            if cards and bot_card is not None:            # the other games, one at a time, in the sports style
                i_, t0_ = bot_card
                ct = t - t0_
                if ct >= hold:
                    i_ += 1
                    if i_ >= len(cards):                   # done with the games: crawl the rest (ParlayLabs, stocks...) once
                        bot_card, x = None, W
                        if not segs_after_cards(feed):
                            bot_card = (0, t); lap = True; mark_lap()
                    else:
                        bot_card = (i_, t)
                    i_, ct = (bot_card or (0, 0))[0], 0
                if bot_card is not None:
                    c = cards[i_ % len(cards)]
                    img.paste(bottom_motion(c, ct, hold, ctl.sports_style), (0, ROWS - BOTTOM_H))
                    show(img)
                    continue
            if x < -bottom.width or x > W:
                x, lap = W, True
                mark_lap()
                if cards:
                    bot_card = (0, t)
            img.paste(bottom, (x, ROWS - BOTTOM_H))
            show(img)
        else:                                     # scroll everything
            n = pacer.step(ctl.speed)
            if n == 0:
                time.sleep(0.002)
                continue
            x -= n
            if x < -feed.strip.width:
                x, lap = W, True
                mark_lap()
            strip, t = feed.strip, time.time()
            if feed.strip_off is not None and blink_off(t) and feed.strip_off.width == strip.width:
                strip = feed.strip_off
            mask = feed.strip_mask
            on_screen = [(a + x, b + x) for a, b in strip.info.get("spans", []) if a + x < W and b + x > 0]
            if mask is not None and on_screen and mask.size == strip.size:
                layer = Image.new("RGB", (W, ROWS))
                dl = ImageDraw.Draw(layer)
                for a, b in on_screen:
                    fireworks(dl, t, a, b)
                layer.paste(strip, (x, 0), mask)
                show(layer)
            else:
                show(strip, x)

# ------------------------------------------------------------------ test helpers
def save_gif(frames, name, ms):
    big = [f.resize((W * 2, ROWS * 2), Image.NEAREST) for f in frames]
    big[0].save(name, save_all=True, append_images=big[1:], duration=ms, loop=0)
    print("wrote", name)

def run_preview(feed, seconds=45):
    time.sleep(1)
    strip, frames = feed.strip, []
    for x in range(W, W - SCROLL_SPEED * seconds, -4):
        f = Image.new("RGB", (W, ROWS)); f.paste(strip, (x, 0)); frames.append(f)
    save_gif(frames, "preview.gif", 50)          # 4 px every 50 ms = 80 px/s

def run_test_alert(kind):
    if kind in ("wx", "stock"):                   # severe-weather and stock-mover takeovers
        soon = (datetime.now().astimezone() + timedelta(minutes=45)).isoformat()
        nt = wx_notice({"id": "t", "event": "Tornado Warning", "area": "Hillsdale; Lenawee", "ends": soon}) if kind == "wx"             else stock_notice({"sym": "NVDA", "name": "NVDA", "price": 181.23, "pct": -4.2})
        save_gif([notice_frame(nt, i / 20) for i in range(int(nt.secs * 20))], f"alert-{kind}.gif", 50)
        return
    games = {"td":    fake("NFL", "MIN", "DET", 17, 24, "in", "4th 3:12"),
             "win":   fake("NFL", "MIN", "DET", 17, 31, "post", "Final"),
             "close": fake("NBA", "DET", "BOS", 101, 99, "in", "4th 2:31")}
    g = games[kind]
    al = Alert(kind, g, "DET", MY_TEAMS[(g["league"], "DET")])
    save_gif([alert_frame(al, i / 20) for i in range(ALERT_SECONDS * 20)], f"alert-{kind}.gif", 50)

# ---- alerts made on the laptop: "Send to GitHub" puts alerts/alerts.ticker in the repo, the Pi loads it
def load_alerts_pack(ctl, data):
    """Adds the teams, pictures and alert looks from an alerts file. Safe to run again: pictures it
    already brought over are reused, looks are replaced with the file's."""
    import base64, hashlib
    pack = json.loads(data)
    if pack.get("kind") != "bar-ticker-alerts":
        raise ValueError("not a Bar Ticker alerts file")
    try:
        done = json.load(open(ALERTS_LOADED))
    except Exception:
        done = {}
    favs = list(ctl.favorites)
    for t in pack.get("favorites") or []:
        if not any(f["league"] == t.get("league") and f["abbr"] == t.get("abbr") for f in favs):
            favs.append(t)
    ctl.update({"favorites": favs})
    pmap, have = done.get("map", {}), set(i["id"] for i in ctl.lib.list())
    exts = {"image/gif": ".gif", "image/png": ".png", "image/jpeg": ".jpg", "video/mp4": ".mp4", "video/quicktime": ".mov"}
    for m in pack.get("pictures") or []:
        if pmap.get(m["id"]) in have:
            continue
        head, _, b64 = m["data"].partition(",")
        mime = head[5:].split(";")[0]
        tmp = tempfile.mkstemp(dir=PIC_DIR, suffix=".upload")[1]
        with open(tmp, "wb") as fh:
            fh.write(base64.b64decode(b64))
        try:
            it = ctl.lib.add_file(tmp, (m.get("name") or "Picture") + exts.get(mime, ""), mime, m.get("fit") if m.get("fit") in pictures.FITS else "fill")
            ctl.lib.edit(it["id"], {k: m[k] for k in ("fit", "zoom", "fx", "fy") if m.get(k) is not None})
            pmap[m["id"]] = it["id"]
        except Exception as e:
            print("alerts file: skipped a picture:", e)
    themes = dict(ctl.themes)
    for key, th in (pack.get("themes") or {}).items():
        themes[key] = dict(th, pics=[pmap[i] for i in th.get("pics") or [] if i in pmap])
    ctl.update({"themes": themes})
    ctl.warm_themes()
    done.update(map=pmap, hash=hashlib.sha1(data if isinstance(data, bytes) else data.encode()).hexdigest(), saved=pack.get("saved"))
    with open(ALERTS_LOADED, "w") as fh:
        json.dump(done, fh)
    return len(pack.get("themes") or {}), len(pack.get("pictures") or [])

def watch_alerts_file(ctl):
    """Loads alerts/alerts.ticker whenever a new one shows up (the Pi pulls from GitHub every 2 minutes)."""
    import hashlib
    while True:
        try:
            if os.path.exists(ALERTS_FILE):
                data = open(ALERTS_FILE, "rb").read()
                try:
                    old = json.load(open(ALERTS_LOADED)).get("hash")
                except Exception:
                    old = None
                if hashlib.sha1(data).hexdigest() != old:
                    n, p = load_alerts_pack(ctl, data)
                    print(f"loaded {n} alert looks and {p} pictures from GitHub")
        except Exception as e:
            print("alerts file:", e)
        time.sleep(30)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", action="store_true", help="no LED panels: run the control page and a pretend display")
    ap.add_argument("--demo", action="store_true", help="use local picks.json + fake games")
    ap.add_argument("--port", type=int, help="control page port (default 80, or 8080 with --sim)")
    ap.add_argument("--preview", action="store_true", help="write preview.gif")
    ap.add_argument("--test-alert", choices=["td", "win", "close", "wx", "stock"], help="write an alert GIF")
    ap.add_argument("--test-panels", action="store_true", help="number each panel 1-5 to check the wiring")
    ap.add_argument("--engine", action="store_true", help="karaoke PC: run the Spotify words engine (hears the TV), no LEDs")
    ap.add_argument("--ffmpeg", help="karaoke PC: path to ffmpeg.exe")
    ap.add_argument("--standin", action="store_true", help="karaoke PC: stand in for a ticker that's switched off (the apps and karaoke only, no LEDs)")
    args = ap.parse_args()
    if args.ffmpeg:
        ENGINE_FFMPEG = args.ffmpeg
    if args.engine:
        run_engine(args.port or ENGINE_PORT)
    elif args.standin:
        # The ticker is unplugged or off: the karaoke PC serves the phone app and the guest page itself, so karaoke
        # carries on. Started and stopped by the PC's player (barkaoke.py) as the real ticker goes away and comes back.
        STANDIN[0] = True
        PIKARAOKE.cfg["url"] = "http://127.0.0.1:5555"         # the player on this same PC
        PIKARAOKE.app = "barkaoke"                             # ...which is always ours: it is the one that started this
        SPOTIFY.cfg["mode"], SPOTIFY.cfg["music_on"], SPOTIFY.cfg["juke_on"] = "pikaraoke", True, "pc"
        standin_mode_load()                                    # ...or Jukebox on the PC / No music, if that was picked here
        SPOTIFY.save = lambda *a, **k: None                    # nothing of the real ticker's setup is kept or changed here
        ctl = Control()
        feed = Feed(ctl, demo=True)
        threading.Thread(target=pikaraoke_loop, daemon=True).start()
        start_web(ctl, feed, args.port or 8080)
        quiet = 0
        while True:                                            # bow out by itself once the real ticker is back, or the player is gone
            time.sleep(30)
            try:
                with urllib.request.urlopen("http://127.0.0.1:5555/api/standin", timeout=5) as r:
                    quiet = 0
                    if json.loads(r.read() or b"{}").get("ticker_up"):
                        standin_mode_forget()                  # the ticker decides again; next time starts as karaoke
                        os._exit(0)
            except Exception:
                quiet += 1
                if quiet >= 6:
                    os._exit(0)
    elif args.test_panels:
        run_test_panels(Control())
    elif args.test_alert:
        run_test_alert(args.test_alert)
    else:
        ctl = Control()
        if args.demo and not ctl.lib.items:          # sample pictures, GIFs and a video to try the Picture tab
            folder = os.path.join(HERE, "demo", "pics")
            for name in sorted(os.listdir(folder)):
                tmp = tempfile.mkstemp(dir=PIC_DIR, suffix=".upload")[1]
                import shutil; shutil.copy(os.path.join(folder, name), tmp)
                ctl.lib.add_file(tmp, name, "video/mp4" if name.endswith(".mp4") else "")
        feed = Feed(ctl, demo=args.demo or args.preview)
        if args.preview:
            run_preview(feed)
        else:
            threading.Thread(target=watch_alerts_file, args=(ctl,), daemon=True).start()
            threading.Thread(target=spotify_loop, daemon=True).start()
            threading.Thread(target=fill_loop, daemon=True).start()
            threading.Thread(target=pikaraoke_loop, daemon=True).start()
            threading.Thread(target=tune_loop, daemon=True).start()
            threading.Thread(target=MIC.run, daemon=True).start()
            threading.Thread(target=mic_align_loop, daemon=True).start()
            threading.Thread(target=WORDS.run, daemon=True).start()
            threading.Thread(target=synclog_loop, daemon=True).start()
            threading.Thread(target=songmem_loop, daemon=True).start()
            threading.Thread(target=engine_mirror_loop, daemon=True).start()
            threading.Thread(target=prep_loop, daemon=True).start()
            start_web(ctl, feed, args.port or (8080 if args.sim else WEB_PORT))
            run_display(ctl, feed, SimMatrix() if args.sim else open_matrix(ctl))
