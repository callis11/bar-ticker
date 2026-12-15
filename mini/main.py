# Ticker Mini - a small sports / weather / trivia ticker for a gift.
# Board: Pimoroni Interstate 75 W (RP2350).  Screen: two 64x64 panels side by side (128 x 64).
# No music, no games.  Everything is set from a phone on the same Wi-Fi.
import asyncio
import gc
import json
import os
import time

import tk_net
import tk_data
import tk_gfx
import tk_screens as scr
import tk_web
from tk_gfx import WHITE, GREY, GOLD, exists

VERSION = "1.0"
CFG = "config.json"
AP_NAME = "Ticker-Setup"
MODES = ("mix", "sports", "weather", "trivia")
DEFAULT = {"ssid": "", "pw": "", "name": "ticker", "place": "", "town": "", "lat": None, "lon": None, "off": 0,
           "mode": "mix", "bright": 60, "logos": True, "alerts": True, "teams": [],
           "leagues": ["NFL", "NBA", "NHL", "MLB", "CFB", "CBB"], "cats_off": [], "sleep": None,
           "order": "RGB", "panel": "generic"}


def load_cfg():
    c = dict(DEFAULT)
    try:
        with open(CFG) as f:
            c.update(json.load(f))
    except (OSError, ValueError):
        pass
    return c


def save_cfg(c):
    with open(CFG + ".new", "w") as f:
        json.dump(c, f)
    try:
        os.remove(CFG)
    except OSError:
        pass
    os.rename(CFG + ".new", CFG)


def reset():
    import machine
    machine.reset()


class App:
    def __init__(self):
        self.cfg = c = load_cfg()
        self.g = tk_gfx.Gfx(c["panel"], c["order"])
        self.set_bright()
        self.boards = {}            # league -> list of games from its score page
        self.team_games = {}        # "NFL8" -> that team's current/next game from its own page
        self.wx = None
        self.off = c.get("off", 0)  # hours from UTC, in seconds (comes with the weather)
        self.segs = []
        self.seg_w = 0
        self.scroll = 0
        self.alerts = []
        self.seen = {}
        self.trivia = tk_data.Trivia()
        self.ip = None
        self.setup = False
        self.ap_pw = ""
        self.nets = []
        self.msg = [("TICKER MINI", GOLD, False), ("STARTING", GREY, False)]
        self.link_until = 0
        self.plan = []
        self.replan = False
        self.rot = 0
        self.due = {}
        self.lists = set()
        self.fails = 0
        self.gen = 0                # goes up each time fresh scores arrive
        self.logo_tried = set()
        self.dirty = 0
        self.port = 80
        self.web = tk_web.Web(self)
        gc.collect()
        gc.threshold(gc.mem_free() // 4 + gc.mem_alloc())     # tidy memory early and often
        for d in ("logos", "teams"):
            try:
                os.mkdir(d)
            except OSError:
                pass

    # ------------------------------------------------------------ settings
    def set_bright(self):
        self.g.level = max(12, min(256, int(self.cfg["bright"] * 2.56)))

    def league_names(self):
        return tk_data.LEAGUE_ORDER

    def state(self):
        c = self.cfg
        return {"v": VERSION, "name": c["name"], "mode": c["mode"], "bright": c["bright"], "logos": c["logos"],
                "alerts": c["alerts"], "place": c["place"], "town": c["town"], "teams": c["teams"],
                "leagues": c["leagues"], "all": list(tk_data.LEAGUE_ORDER), "cats": self.trivia.cats,
                "cats_off": c["cats_off"], "sleep": c["sleep"], "order": c["order"], "ip": self.ip,
                "busy": list(self.lists)}

    def apply(self, d):
        """Take changes sent from the phone page. Anything odd is ignored."""
        c = self.cfg
        try:
            if d.get("mode") in MODES:
                c["mode"] = d["mode"]
                self.replan = True
            if "bright" in d:
                c["bright"] = max(5, min(100, int(d["bright"])))
                self.set_bright()
            for k in ("logos", "alerts"):
                if k in d:
                    c[k] = bool(d[k])
            if "place" in d:
                p = str(d["place"]).strip()[:40]
                if p != c["place"]:
                    c["place"] = p
                    c["town"] = ""
                    c["lat"] = c["lon"] = None
                    self.wx = None
                    self.due.pop("loc", None)
                    self.due.pop("wx", None)
            if "teams" in d and isinstance(d["teams"], list):
                teams = []
                for t in d["teams"][:6]:
                    if isinstance(t, list) and len(t) >= 6 and t[0] in tk_data.LEAGUES and str(t[1]).isdigit():
                        teams.append([t[0], str(t[1]), str(t[2])[:6], str(t[3])[:16], str(t[4])[:6], str(t[5])[:6]])
                c["teams"] = teams
                self.replan = True
            if "leagues" in d and isinstance(d["leagues"], list):
                c["leagues"] = [x for x in tk_data.LEAGUE_ORDER if x in d["leagues"]]
                scr.build_strip(self.g, self)
            if "cats_off" in d and isinstance(d["cats_off"], list):
                c["cats_off"] = [str(x)[:24] for x in d["cats_off"][:40]]
                self.trivia.bag = []
            if "sleep" in d:
                s = d["sleep"]
                c["sleep"] = [int(s[0]) % 24, int(s[1]) % 24] if isinstance(s, list) and len(s) == 2 else None
            if d.get("order") in tk_gfx.ORDERS:
                c["order"] = d["order"]
            if "name" in d:
                nm = "".join(ch for ch in str(d["name"]).lower() if ch.isalpha() or ch.isdigit() or ch == "-")[:20]
                c["name"] = nm or "ticker"
        except (ValueError, TypeError, IndexError) as e:
            print("bad setting", repr(e))
        self.dirty = time.time() + 2

    def action(self, a):
        if a == "alert":
            t = self.cfg["teams"][0] if self.cfg["teams"] else ["NFL", "0", "TEAM", "YOUR TEAM", "ffb81c", ""]
            self.alerts.append(("TOUCHDOWN" if t[0] in ("NFL", "CFB") else "SCORE", t[3].upper(), "TEST ALERT",
                                tk_data.team_rgb(t[4], t[5])))
        elif a == "link":
            self.link_until = time.ticks_add(time.ticks_ms(), 15000)
        elif a == "restart":
            save_cfg(self.cfg)
            asyncio.create_task(self.restart_soon())
        elif a == "forget":
            self.cfg["ssid"] = self.cfg["pw"] = ""
            save_cfg(self.cfg)
            asyncio.create_task(self.restart_soon())
        else:
            return False
        return True

    async def restart_soon(self):
        await asyncio.sleep(2)
        reset()

    def save_wifi(self, d):
        ssid = str(d.get("ssid", "")).strip()[:32]
        if not ssid:
            return False
        self.cfg["ssid"] = ssid
        self.cfg["pw"] = str(d.get("pw", ""))[:64]
        place = str(d.get("place", "")).strip()[:40]
        if place:
            self.apply({"place": place})
        save_cfg(self.cfg)
        asyncio.create_task(self.restart_soon())
        return True

    def want_list(self, lg):
        if lg not in self.lists:
            self.lists.add(lg)
            asyncio.create_task(self.get_list(lg))

    async def get_list(self, lg):
        try:
            n = await tk_data.fetch_team_list(lg, "teams/%s.txt" % lg)
            print("team list", lg, n)
        except Exception as e:
            print("team list failed", repr(e))
        self.lists.discard(lg)
        gc.collect()

    # ------------------------------------------------------------ which games matter
    def my_game(self, t):
        """The game to show for one of 'my' teams: from the league page when it is there, else the team's own page."""
        for gm in self.boards.get(t[0]) or ():
            if gm.side(t[1]) is not None:
                return gm
        return self.team_games.get(t[0] + t[1])

    def relevant(self, gm, now, mine):
        if gm.state == "in" or not gm.when:
            return True
        if gm.state == "pre":
            return -7200 < gm.when - now < (7 * 86400 if mine else 18 * 3600)
        return now - gm.when < 20 * 3600

    def find(self, gid):
        for games in self.boards.values():
            for gm in games:
                if gm.id == gid:
                    return gm
        for gm in self.team_games.values():
            if gm is not None and gm.id == gid:
                return gm
        return None

    def featured(self):
        now = time.time()
        mine = []
        rest = []
        ids = set()
        for t in self.cfg["teams"]:
            gm = self.my_game(t)
            if gm is not None and gm.id not in ids and self.relevant(gm, now, True):
                mine.append(gm)
                ids.add(gm.id)
        late = []
        for lg in tk_data.LEAGUE_ORDER:
            if lg in self.cfg["leagues"]:
                for gm in self.boards.get(lg) or ():
                    if gm.id in ids:
                        continue
                    if gm.state == "in":
                        rest.append(gm)
                    elif self.relevant(gm, now, False):
                        late.append(gm)
        return mine, (rest + late)[:14]

    def check_alerts(self):
        """Pop a big alert when one of 'my' teams scores, and when their game ends."""
        for t in self.cfg["teams"]:
            gm = self.my_game(t)
            if gm is None:
                continue
            s = gm.side(t[1])
            if s is None:
                continue
            o = gm.h if s is gm.a else gm.a
            try:
                sc = int(s.score)
            except ValueError:
                sc = 0
            key = gm.id + ":" + t[1]
            old = self.seen.get(key)
            self.seen[key] = (max(sc, old[0]) if old else sc, gm.state)
            if old is None or not self.cfg["alerts"]:
                continue
            col = tk_data.team_rgb(t[4], t[5])
            name = t[3].upper()
            line = "%s %s  %s %s" % (s.abbr, s.score, o.abbr, o.score)
            if gm.state == "in" and sc > old[0]:
                d = sc - old[0]
                lg = t[0]
                word = None
                if lg in ("NFL", "CFB"):
                    word = "TOUCHDOWN" if d >= 6 else "FIELD GOAL" if d == 3 else "2 POINTS" if d == 2 else None
                elif lg == "NHL":
                    word = "GOAL"
                elif lg == "MLB":
                    word = "RUN SCORES" if d == 1 else "%d RUNS" % d
                if word:
                    self.alerts.append((word, name, line, col))
            elif old[1] == "in" and gm.state == "post":
                try:
                    won = sc > int(o.score)
                except ValueError:
                    won = False
                self.alerts.append(("FINAL", name + " WIN" if won else name, line, col if won else GREY))
        if len(self.seen) > 40:
            self.seen = {}
        if len(self.alerts) > 4:
            self.alerts = self.alerts[-4:]

    # ------------------------------------------------------------ what goes on the screen next
    def build_plan(self):
        m = self.cfg["mode"]
        plan = []
        if m in ("sports", "mix"):
            mine, rest = self.featured()
            if m == "sports":
                for gm in mine + rest:
                    plan.append(("sports", gm, 7000))
                if not plan:
                    plan.append(("clock", "NO GAMES RIGHT NOW", 8000))
            else:
                for gm in mine:
                    plan.append(("sports", gm, 6000))
                n = min(2, len(rest))
                for i in range(n):
                    plan.append(("sports", rest[(self.rot + i) % len(rest)], 5000))
                self.rot += n
        if m == "weather" or (m == "mix" and self.cfg["place"]):
            plan.append(("weather", None, 8000))
        if m in ("trivia", "mix"):
            q = self.trivia.pick(self.cfg["cats_off"])
            if q:
                plan.append(("trivia", q, 9000))
                plan.append(("answer", q, 4000))
        if not plan:
            plan.append(("clock", "", 6000))
        return plan

    def asleep(self):
        s = self.cfg["sleep"]
        if not s or s[0] == s[1]:
            return False
        h = scr.local(self)[3]
        return (s[0] <= h < s[1]) if s[0] < s[1] else (h >= s[0] or h < s[1])

    async def render(self):
        g = self.g
        kind = None
        data = None
        dur = 0
        t0 = 0
        btn = [False, False]
        gen = 0
        while True:
            now = time.ticks_ms()
            a = g.button(0)
            b = g.button(1) or g.button(2)
            if a and not btn[0]:                       # button A on the board: next mode
                self.apply({"mode": MODES[(MODES.index(self.cfg["mode"]) + 1) % len(MODES)]})
            if b and not btn[1]:                       # the other buttons: show the phone address
                self.link_until = time.ticks_add(now, 15000)
            btn[0] = a
            btn[1] = b
            wait = 30
            if self.setup:
                scr.setup(g, AP_NAME, self.ip or "192.168.4.1", self.ap_pw)
                wait = 250
            elif self.msg:
                scr.message(g, self.msg)
                wait = 250
            elif self.ip and time.ticks_diff(self.link_until, now) > 0:
                scr.link(g, self.ip)
                wait = 250
            elif self.asleep():
                g.clear()
                wait = 1000
                kind = None
            else:
                if self.alerts and kind != "alert":
                    kind, data, dur, t0 = "alert", self.alerts.pop(0), 5000, now
                el = time.ticks_diff(now, t0)
                if kind is None or el >= dur or (self.replan and kind != "alert"):
                    if self.replan or not self.plan:
                        self.plan = self.build_plan()
                        self.replan = False
                    kind, data, dur = self.plan.pop(0)
                    t0 = now
                    el = 0
                if kind == "sports":
                    if gen != self.gen:                # fresh scores came in: show the newest numbers
                        gen = self.gen
                        data = self.find(data.id) or data
                    scr.sports(g, self, data)
                    self.scroll += 1
                elif kind == "weather":
                    scr.weather(g, self)
                elif kind == "trivia":
                    scr.trivia(g, self, data, el, dur, False)
                elif kind == "answer":
                    scr.trivia(g, self, data, el, dur, True)
                elif kind == "alert":
                    scr.alert(g, self, data, el)
                else:
                    scr.clock(g, self, data or "")
                    wait = 250
            g.show()
            await asyncio.sleep_ms(wait)

    # ------------------------------------------------------------ getting online
    async def setup_mode(self, retry):
        """No Wi-Fi yet (or it would not join): the ticker makes its own network with a setup page."""
        self.nets = tk_net.wifi_scan()
        self.ip, self.ap_pw = tk_net.ap_start(AP_NAME)
        self.setup = True
        self.msg = None
        await asyncio.start_server(self.web.handle, "0.0.0.0", self.port)
        asyncio.create_task(tk_net.captive_dns(self.ip))
        t = 0
        while True:
            await asyncio.sleep(5)
            t += 5
            if retry and t >= 300:      # the router may just have been slow to start: try again
                reset()

    async def data(self):
        c = self.cfg
        if not c["ssid"]:
            await self.setup_mode(False)
        ip = None
        for i in range(3):
            self.msg = [("JOINING WI-FI", GOLD, False), (c["ssid"][:22], WHITE, False)]
            ip = await tk_net.wifi_connect(c["ssid"], c["pw"], c["name"])
            if ip:
                break
        if not ip:
            await self.setup_mode(True)
        self.ip = ip
        await asyncio.start_server(self.web.handle, "0.0.0.0", self.port)
        tk_net.set_clock()
        self.msg = None
        self.link_until = time.ticks_add(time.ticks_ms(), 12000)
        while True:
            try:
                await self.tick()
            except Exception as e:
                print("data", repr(e))
            gc.collect()
            await asyncio.sleep_ms(1000)

    def _due(self, key, now):
        return now >= self.due.get(key, 0)

    async def tick(self):
        c = self.cfg
        now = time.time()
        if self.dirty and now >= self.dirty:
            self.dirty = 0
            save_cfg(c)
        if c["place"] and c["lat"] is None and self._due("loc", now):
            loc = await tk_data.locate(c["place"])
            if loc:
                c["lat"], c["lon"], c["town"] = loc["lat"], loc["lon"], loc["title"]
                self.dirty = now
            else:
                self.due["loc"] = now + 120
        if c["lat"] is not None and self._due("wx", now):
            wx = await tk_data.fetch_weather(c["lat"], c["lon"])
            self.due["wx"] = now + (900 if wx else 90)
            if wx:
                self.wx = wx
                self.off = wx["off"]
                if c["off"] != wx["off"]:
                    c["off"] = wx["off"]
                    self.dirty = now
        if self._due("clock", now):
            self.due["clock"] = now + 86400
            tk_net.set_clock()
        # each of "my" teams has its own small page (works for any team, ranked or not)
        for t in c["teams"]:
            key = t[0] + t[1]
            if not self._due(key, now):
                continue
            on_board = False
            for gm in self.boards.get(t[0]) or ():
                if gm.side(t[1]) is not None:
                    on_board = True
            r = await tk_data.fetch_team(t[0], t[1])
            gap = 90
            if r:
                gm = r[0]
                self.team_games[key] = gm
                self.gen += 1
                gap = 600
                if gm is not None and not on_board:
                    if gm.state == "in":
                        gap = 20
                    elif gm.state == "pre" and -600 < gm.when - now < 7200:
                        gap = 60
                self.check_alerts()
                self.replan_if_idle()
            self.due[key] = now + gap
            return
        # then one league's full score page per pass
        wanted = [lg for lg in tk_data.LEAGUE_ORDER if lg in c["leagues"] or any(t[0] == lg for t in c["teams"])]
        best = None
        for lg in wanted:
            d = self.due.get("b" + lg, 0)
            if now >= d and (best is None or d < self.due.get("b" + best, 0)):
                best = lg
        if best:
            games = await tk_data.fetch_board(best)
            gap = 60
            if games is not None:
                self.fails = 0
                self.boards[best] = games
                self.gen += 1
                live = any(gm.state == "in" for gm in games)
                soon = any(gm.state == "pre" and -600 < gm.when - now < 3 * 3600 for gm in games)
                gap = 30 if live else 120 if soon else 600 if games else 1800
                self.check_alerts()
                scr.build_strip(self.g, self)
                self.replan_if_idle()
            else:
                self.fails += 1
                if self.fails >= 3:             # maybe the secure connection is the problem: try the other way
                    tk_data.TLS = not tk_data.TLS
                    self.fails = 0
            self.due["b" + best] = now + gap
            return
        if c["logos"] and self._due("logo", now):
            self.due["logo"] = now + 3
            await self.fetch_one_logo()

    def replan_if_idle(self):
        # when the screen was only showing the clock for lack of anything else, move on right away
        if not self.plan:
            self.replan = True

    async def fetch_one_logo(self):
        """Team pictures come from ESPN the first time a team shows up, then stay on the board."""
        mine, rest = self.featured()
        for gm in mine + rest:
            for s in (gm.a, gm.h):
                path = scr.logo_path(gm.lg, s)
                if path in self.logo_tried or exists(path):
                    continue
                self.logo_tried.add(path)           # one try per team each time the ticker is switched on
                d = tk_data.LOGO_DIR[gm.lg]
                key = path[len("logos/") + len(d) + 1:-4]
                tries = ["%s/500-dark/%s.png" % (d, key)]
                if s.logo:
                    tries.append(s.logo)
                tries.append("%s/500/%s.png" % (d, key))
                for src in tries:
                    with open("logo.part", "wb") as f:
                        st = await tk_net.get("a.espncdn.com", "/combiner/i?img=/i/teamlogos/%s&h=20&w=20" % src,
                                              f.write, tk_data.TLS, timeout=20)
                    ok = False
                    if st == 200:
                        with open("logo.part", "rb") as f:
                            ok = f.read(8) == b"\x89PNG\r\n\x1a\n"
                    if ok:
                        os.rename("logo.part", path)
                        self.g.no_logo.discard(path)
                        return
                try:
                    os.remove("logo.part")
                except OSError:
                    pass
                return

    async def run(self):
        asyncio.create_task(self.render())
        try:
            await self.data()
        except Exception as e:
            print("stopped", repr(e))
            self.msg = [("RESTARTING", GOLD, False), (repr(e)[:24], GREY, False)]
            await asyncio.sleep(8)
            reset()


if __name__ == "__main__":
    asyncio.run(App().run())
