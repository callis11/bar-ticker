"""Do the two rows of the split screen ever show the same game at the same moment?

    python3 tools/rows-test/rows_test.py /path/to/a/scratch/copy/of/bar-ticker

Runs the real display loop (run_display) with the pretend panels and the demo games, sets twelve row setups one
after another (Game day, Live games, picked games, big moments on either row...) and notes which games each row
draws in every frame. Prints one line per setup and ends with how many put a game on both rows (want 0).
ON A SCRATCH COPY ONLY, never in the folder the ticker runs from: it saves its own settings.json.
  SECS=7   how long each setup is watched      SHOTS=/some/folder   also save a picture of each setup
Before the Dec 13, 2026 fix this said 9 of 12. The crawl under a held game is text, so for that one setup it
checks the list of games the crawl was built from instead."""
import sys, os, time, threading
repo = sys.argv[1]
os.chdir(repo); sys.path.insert(0, repo)
import ticker as T

calls = []                                           # (frame number, "top"|"bot", ids)
frame_no = [0]
real_pinned = T.pinned_frame
def spy(games, t, ctl, TOP_H=T.TOP_H, info=None):
    if info is None:                                 # info= is only a measuring call, nothing is drawn
        calls.append((frame_no[0], "top" if TOP_H == T.TOP_H else "bot" if TOP_H == T.BOTTOM_H else "full", tuple(g["id"] for g in games)))
    return real_pinned(games, t, ctl, TOP_H, info)
T.pinned_frame = spy

class Panels(T.SimMatrix):
    def SwapOnVSync(self, c):
        frame_no[0] += 1
        return c

ctl = T.Control()
feed = T.Feed(ctl, demo=True)
time.sleep(1.5)
threading.Thread(target=T.run_display, args=(ctl, feed, Panels()), daemon=True).start()
name = lambda i: next((f'{g["away"]}-{g["home"]}' for g in feed.games if g["id"] == i), i)
live = [g for g in T.DEMO_GAMES if g["state"] == "in"]
chi = next(g for g in live if g["away"] == "CHI")
det = next(g for g in live if g["home"] == "DET")

BASE = dict(mode="scroll", chill=False, sports_on=True, bottom_on=True, top_src="games", bot_src="mix", bot_pin="all",
            pin="off", pin_leagues=[], bot_leagues=[], top_ids=[], bot_ids=[], game_ids=[], take_on=True, take_where="bot",
            wx_on=False, stocks_on=False, extra_on=False, pl_on=False, sports_style="scroll", hold=3)
CASES = [
    ("Game day (my teams on top, all games below)", dict(pin="mine", bot_src="games", bot_pin="all"), None),
    ("Live games on top, everything below",          dict(pin="live", bot_src="mix"), None),
    ("Live games on top, live games below",          dict(pin="live", bot_src="games", bot_pin="live"), None),
    ("One picked game on top, all games below",      dict(pin="picked", game_ids=[det["id"]], bot_src="games", bot_pin="all"), None),
    ("My teams on top, close games below",           dict(pin="mine", bot_src="games", bot_pin="close"), None),
    ("My teams on top, the crawl below",             dict(pin="mine", bot_src="crawl"), None),
    ("No top row, big moment (shown on bottom row)", dict(pin="off", bot_src="mix", take_where="bot"), chi),
    ("No top row, big moment (shown on top row)",    dict(pin="off", bot_src="games", bot_pin="all", take_where="top"), chi),
    ("Live on top, big moment set to bottom row",    dict(pin="live", bot_src="mix", take_where="bot"), chi),
    ("Live on top, big moment set to top row",       dict(pin="live", bot_src="games", bot_pin="all", take_where="top"), chi),
    ("My teams on top, big moment set to bottom",    dict(pin="mine", bot_src="games", bot_pin="all", take_where="bot"), chi),
    ("My teams on top, big moment set to top",       dict(pin="mine", bot_src="games", bot_pin="all", take_where="top"), chi),
]
bad = 0
for label, s, take in CASES:
    feed.watcher.taking.clear()
    ctl.update(dict(BASE, **s))
    if take:
        feed.watcher.taking[take["id"]] = time.time()
    time.sleep(1.6)                                  # the feed rebuilds once a second
    calls.clear()
    time.sleep(float(os.environ.get("SECS", 7)))
    by = {}
    for n, row, ids in list(calls):
        by.setdefault(n, {}).setdefault(row, set()).update(ids)
    both = set()
    tops, bots = set(), set()
    for n, rows in by.items():
        both |= rows.get("top", set()) & rows.get("bot", set())
        tops |= rows.get("top", set()); bots |= rows.get("bot", set())
    # the crawl under a held game is text, not game cards: check what it was built from
    crawl = ""
    if s.get("bot_src") == "crawl":
        ids = {g["id"] for g in feed.pinned}
        games, raw = feed.shown_games()
        rest = [g for g in games if g["id"] not in ids] or [g for g in T.visible_games(feed.games, ctl.leagues, ctl.days) if g["id"] not in ids]
        both |= ids & {g["id"] for g in rest}
        crawl = "  crawl: " + ", ".join(name(g["id"]) for g in rest)
    ok = not both
    bad += not ok
    print(("OK   " if ok else "SAME ") + label)
    print("       top: " + (", ".join(sorted(map(name, tops))) or "-") + "   bottom: " + (", ".join(sorted(map(name, bots))) or "-") + crawl)
    if both:
        print("       on both rows at once: " + ", ".join(sorted(map(name, both))))
    if os.environ.get("SHOTS"):
        ctl.last_frame.resize((T.W * 2, T.ROWS * 2), T.Image.NEAREST).save(os.path.join(os.environ["SHOTS"], f"{CASES.index((label, s, take)):02d}.png"))
print("\n%d of %d cases put a game on both rows" % (bad, len(CASES)))
os._exit(1 if bad else 0)
