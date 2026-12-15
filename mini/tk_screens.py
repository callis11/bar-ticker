# Ticker Mini - what each screen looks like.  Every function draws one full picture.
import time
import tk_data
from tk_gfx import W, H, WHITE, GREY, DIM, RED, GREEN, GOLD, BLUE, ICE

MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")


def local(app):
    return time.gmtime(time.time() + app.off)


def logo_path(lg, s):
    key = s.id if tk_data.LOGO_DIR[lg] == "ncaa" else s.abbr.lower()
    return "logos/%s_%s.png" % (tk_data.LOGO_DIR[lg], key)


# ---------------------------------------------------------------- sports
def _row(g, app, game, s, y, lose):
    col = tk_data.team_rgb(s.color, s.alt)
    x = 2
    if app.cfg["logos"] and g.logo(logo_path(game.lg, s), 2, y):
        x = 26
    else:
        g.rect(2, y + 1, 4, 18, col)
        x = 10
    g.text(s.abbr[:4], x, y + 2, WHITE if not lose else GREY, 2)
    ax = x + g.width(s.abbr[:4], 2) + 4
    sc = s.score if game.state != "pre" else ""
    sx = W - 2 - g.width(sc, 2) if sc else W
    if sc:
        g.text(sc, sx, y + 2, GREY if lose else WHITE, 2)
    small = ("#%d " % s.rank if s.rank <= 25 else "") + s.rec
    if small and ax + g.width(small, 1, True) < sx - 3:
        g.text(small, ax, y + 11, col, 1, True)


def sports(g, app, game):
    g.clear()
    g.text(game.lg, 2, 0, GOLD)
    if game.state == "in":
        txt = game.detail.upper().replace(" - ", " ")
        g.rtext(txt, W - 2, 0, GREEN)
        if (time.ticks_ms() // 600) & 1:
            g.rect(W - 8 - g.width(txt), 2, 3, 3, RED)
    elif game.state == "post":
        g.rtext(game.detail.upper() or "FINAL", W - 2, 0, GREY)
    else:
        g.rtext(tk_data.when_text(game.when, app.off, time.time()) or game.detail.upper(), W - 2, 0, GOLD)
    a = game.a
    h = game.h
    la = lh = False
    if game.state == "post":
        try:
            la = int(a.score) < int(h.score)
            lh = int(h.score) < int(a.score)
        except ValueError:
            pass
    _row(g, app, game, a, 9, la)
    _row(g, app, game, h, 31, lh)
    strip(g, app)


def strip(g, app):
    """The line of other scores that slides along the bottom."""
    g.rect(0, 53, W, 1, (40, 40, 40))
    segs = app.segs
    if not segs:
        t = local(app)
        g.ctext("%s %s %d  %s" % (tk_data.DAYS[t[6]], MONTHS[t[1] - 1], t[2], tk_data.clock_text(t)), 56, GREY)
        return
    total = app.seg_w
    x = W - (app.scroll % (total + W))
    for txt, w, c in segs:
        if x + w > 0 and x < W:
            g.text(txt, x, 56, c)
        x += w
        if x >= W:
            break


def build_strip(g, app, skip_id=None):
    """Work out the bottom line once, whenever new scores arrive."""
    segs = []
    total = 0
    now = time.time()
    for lg in tk_data.LEAGUE_ORDER:
        games = app.boards.get(lg)
        if not games:
            continue
        first = True
        for gm in games:
            if gm.id == skip_id:
                continue
            if gm.state == "pre":
                if gm.when and not (-3600 < gm.when - now < 86400):
                    continue
                txt = "%s @ %s %s" % (gm.a.abbr, gm.h.abbr, tk_data.when_text(gm.when, app.off, now))
                c = GREY
            else:
                tail = "F" if gm.state == "post" else gm.detail.upper().replace(" - ", " ")
                txt = "%s %s  %s %s  %s" % (gm.a.abbr, gm.a.score, gm.h.abbr, gm.h.score, tail)
                c = WHITE if gm.state == "in" else GREY
            if first:
                w = g.width(lg) + 6
                segs.append((lg, w, GOLD))
                total += w
                first = False
            w = g.width(txt) + 12
            segs.append((txt, w, c))
            total += w
            if len(segs) > 60:
                break
    app.segs = segs
    app.seg_w = total


# ---------------------------------------------------------------- clock (shown when there is nothing else)
def clock(g, app, note=""):
    g.clear()
    t = local(app)
    g.ctext(tk_data.clock_text(t), 12, WHITE, 3)
    g.ctext("%s %s %d" % (tk_data.DAYS[t[6]], MONTHS[t[1] - 1], t[2]), 42, GOLD)
    if note:
        g.ctext(note, 55, GREY)


# ---------------------------------------------------------------- weather
def _cloud(g, x, y, c):
    g.circle(x + 6, y + 6, 4, c)
    g.circle(x + 12, y + 4, 5, c)
    g.circle(x + 17, y + 7, 3, c)
    g.rect(x + 4, y + 6, 15, 5, c)


def icon(g, kind, x, y, tick=0):
    if kind == "sun" or kind == "part":
        sx, sy = (x + 11, y + 11) if kind == "sun" else (x + 7, y + 7)
        r = 6 if kind == "sun" else 4
        g.circle(sx, sy, r, GOLD)
        for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
            g.line(sx + dx * (r + 2), sy + dy * (r + 2), sx + dx * (r + 4), sy + dy * (r + 4), GOLD)
        for dx, dy in ((1, -1), (1, 1), (-1, 1), (-1, -1)):
            g.rect(sx + dx * (r + 1), sy + dy * (r + 1), 1, 1, GOLD)
            g.rect(sx + dx * (r + 2), sy + dy * (r + 2), 1, 1, GOLD)
    if kind == "part":
        _cloud(g, x + 1, y + 8, (210, 210, 210))
    elif kind != "sun":
        _cloud(g, x, y + 2, (210, 210, 210) if kind == "cloud" else GREY)
        if kind == "rain":
            for i in range(3):
                g.line(x + 6 + i * 5, y + 15, x + 4 + i * 5, y + 20, BLUE)
        elif kind == "snow":
            for i in range(3):
                g.rect(x + 5 + i * 5, y + 15 + (i & 1) * 2, 2, 2, WHITE)
                g.rect(x + 3 + i * 5, y + 19 - (i & 1) * 2, 1, 1, ICE)
        elif kind == "storm":
            g.line(x + 12, y + 13, x + 8, y + 18, GOLD)
            g.line(x + 8, y + 18, x + 13, y + 18, GOLD)
            g.line(x + 13, y + 18, x + 9, y + 23, GOLD)


def weather(g, app):
    g.clear()
    wx = app.wx
    now = tk_data.clock_text(local(app))
    g.rtext(now, W - 2, 0, GREY)
    town = app.cfg.get("town", "").upper()
    room = W - 10 - g.width(now)
    while town and g.width(town) > room:
        town = town[:-1]
    g.text(town, 2, 0, GOLD)
    if not wx:
        g.ctext("GETTING WEATHER" if app.cfg.get("place") else "SET YOUR TOWN", 24, GREY)
        if not app.cfg.get("place"):
            g.ctext("ON THE PHONE PAGE", 35, GREY)
        return
    kind = tk_data.wx_kind(wx["code"])
    icon(g, kind, 3, 11)
    temp = str(wx["temp"])
    tc = ICE if wx["temp"] <= 32 else WHITE if wx["temp"] < 85 else (255, 170, 60)
    g.text(temp, 31, 10, tc, 3)
    dx = 31 + g.width(temp, 3) + 3
    g.circle(dx + 2, 12, 2, tc)
    g.circle(dx + 2, 12, 1, (0, 0, 0))
    days = wx["days"]
    if days:
        g.rtext("HI %d" % days[0][2], W - 2, 9, (255, 170, 60))
        g.rtext("LO %d" % days[0][3], W - 2, 18, BLUE)
    g.rtext("FEELS %d" % wx["feels"], W - 2, 27, GREY)
    g.text(tk_data.WX.get(wx["code"], ""), 3, 36, WHITE)
    g.rect(0, 45, W, 1, (40, 40, 40))
    n = min(4, len(days) - 1)
    for i in range(n):
        d = days[i + 1]
        k = tk_data.wx_kind(d[1])
        c = GOLD if k in ("sun", "part") else BLUE if k == "rain" else ICE if k == "snow" else GREY
        x0 = i * 32
        g.ctext(d[0], 47, c, 1, False, x0, x0 + 32)
        g.ctext("%d/%d" % (d[2], d[3]), 56, WHITE, 1, False, x0, x0 + 32)


# ---------------------------------------------------------------- trivia
def trivia(g, app, q, elapsed, ask_ms, show_answer):
    g.clear()
    g.text(q[0][:24], 2, 0, BLUE)
    if not show_answer:
        y = 9
        for ln in g.lines(q[1], 124)[:5]:
            g.text(ln, 2, y, WHITE)
            y += 9
        left = max(0, ask_ms - elapsed)
        g.rect(0, 61, W * left // ask_ms, 3, GOLD)
    else:
        g.text("ANSWER", 2, 11, GREY)
        ans = q[2]
        if g.width(ans, 2) <= 124:
            g.ctext(ans, 26, GREEN, 2)
        else:
            lines = g.lines(ans, 124)[:4]
            y = 34 - len(lines) * 5
            for ln in lines:
                g.ctext(ln, y, GREEN)
                y += 10


# ---------------------------------------------------------------- score alert
def alert(g, app, al, elapsed):
    """al = (big word, team name, score line, colour)"""
    g.clear()
    on = elapsed > 1500 or (elapsed // 250) & 1 == 0
    col = al[3]
    if on:
        g.frame(col, 2)
        sc = 2 if g.width(al[0], 2) <= 118 else 1
        g.ctext(al[0], 7 if sc == 2 else 11, WHITE, sc)
    sc = 2 if g.width(al[1], 2) <= 118 else 1
    g.ctext(al[1], 27 if sc == 2 else 31, col, sc)
    g.ctext(al[2], 49, WHITE)


# ---------------------------------------------------------------- setup and messages
def message(g, lines):
    """lines = [(text, colour, small)] drawn top to bottom."""
    g.clear()
    y = 3
    for txt, c, small in lines:
        g.ctext(txt, y, c, 1, small)
        y += 9 if small else 11


def setup(g, name, ip, pw=""):
    message(g, [("WI-FI SETUP", GOLD, False), ("PHONE: JOIN THIS WI-FI", GREY, False), (name, WHITE, False),
                ("PASSWORD " + pw if pw else "THEN OPEN", GREY, False), (ip, WHITE, False)])


def link(g, ip):
    """How to reach the control page: the address, plus a code to scan when the board can draw one."""
    g.clear()
    url = "http://" + ip
    drew = False
    try:
        import qrcode
        code = qrcode.QRCode()
        code.set_text(url)
        n = code.get_size()[0]
        px = 2 if n * 2 <= 58 else 1
        x0 = W - n * px - 4
        y0 = (H - n * px) // 2
        g.rect(x0 - 2, y0 - 2, n * px + 4, n * px + 4, WHITE)
        for yy in range(n):
            for xx in range(n):
                if code.get_module(xx, yy):
                    g.rect(x0 + xx * px, y0 + yy * px, px, px, (0, 0, 0))
        drew = True
    except Exception:
        pass
    if drew:
        g.text("PHONE", 3, 6, GOLD)
        g.text("CONTROL", 3, 16, GOLD)
        g.text("SCAN OR OPEN", 3, 30, GREY)
        cut = ip.find(".", ip.find(".") + 1) + 1
        g.text(ip[:cut], 3, 42, WHITE)
        g.text(ip[cut:], 3, 52, WHITE)
    else:
        message(g, [("PHONE CONTROL", GOLD, False), ("ON YOUR PHONE OPEN", GREY, False), (ip, WHITE, False),
                    ("(SAME WI-FI AS TICKER)", GREY, False)])
