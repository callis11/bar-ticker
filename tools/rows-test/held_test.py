"""The bottom row's list of games with the top row's left out (Feed.held_games(which, skip)).

    python3 tools/rows-test/held_test.py /path/to/a/scratch/copy/of/bar-ticker

Thirty pretend games: the bottom row leaves out the top row's, still shows a full ten, keeps the order, honors exact
picks, and is unchanged when nothing is held on top. ON A SCRATCH COPY ONLY (it saves its own settings.json)."""
import sys, os, time
repo = sys.argv[1]
os.chdir(repo); sys.path.insert(0, repo)
import ticker as T
ctl = T.Control()
feed = T.Feed(ctl, demo=True)
time.sleep(1.5)
ok_all = True
def check(what, cond):
    global ok_all
    ok_all &= bool(cond)
    print(("OK   " if cond else "FAIL ") + what)

# 30 pretend games in one sport, all live, none of them my teams
teams = ["AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG", "HHH", "JJJ", "KKK", "LLL", "MMM", "NNN", "PPP", "QQQ", "RRR"]
many = [T.fake("NHL", teams[i % 16] + str(i), "Z" + str(i), 1, 2, "in", "2nd 5:00", hours=-1) for i in range(30)]
for i, g in enumerate(many):
    g["id"] = "t%d" % i
feed.demo = False                                   # keep the feed's own loop from putting the demo games back
time.sleep(1.2)
feed.games = many
ctl.update(dict(pin="live", top_src="games", bot_src="games", bot_pin="all", pin_leagues=[], bot_leagues=[], top_ids=["t0", "t1"], bot_ids=[],
                top_more=False, bot_more=False, leagues=[], game_ids=[], sports_on=True, take_on=False))
top = feed.held_games("top")
check("top row: the two games picked for it", [g["id"] for g in top] == ["t0", "t1"])
skip = {g["id"] for g in top}
plain, bot = feed.held_games("bot"), feed.held_games("bot", skip)
check("bottom row without the rule: ten games, two of them the top row's", len(plain) == T.TOP_N and skip <= {g["id"] for g in plain})
check("bottom row with the rule: none of the top row's games", not skip & {g["id"] for g in bot})
check("bottom row still shows a full ten (the next two move up)", len(bot) == T.TOP_N)
check("the other eight are the same games in the same order", [g["id"] for g in plain if g["id"] not in skip] == [g["id"] for g in bot][:8])
ctl.update(dict(bot_ids=["t0", "t5", "t6"]))
check("exact games picked for the bottom row, one of them on top: just the other two", [g["id"] for g in feed.held_games("bot", skip)] == ["t5", "t6"])
ctl.update(dict(bot_ids=["t0", "t1"]))
check("both of the bottom row's picked games are on top: nothing left for it", feed.held_games("bot", skip) == [])
ctl.update(dict(bot_ids=[], bot_more=True))
check("expanded (all 30): 28 underneath", len(feed.held_games("bot", skip)) == 28)
check("nothing held on top: the bottom row's list is what it always was", feed.held_games("bot", ()) == feed.held_games("bot"))
check("the top row's own list ignores the rule", feed.held_games("top") == top)
items = feed.row_items("mix", skip)
gm = [d for k, d in items if k == "games"]
check("Everything on the bottom row: its games leave out the top row's too", gm and not skip & {g["id"] for g in gm[0]})
os._exit(0 if ok_all else 1)
