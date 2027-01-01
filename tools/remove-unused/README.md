# How the unused code was taken out (Jan 1, 2027)

**One-time tools, kept as the record of what was done. Don't rerun them:** `ticker.py`, `index.html` and
`play.html` are the source, edited by hand as always.

Andrew, Jan 1: "Any unused code can be remove." Three things in this project had no user left:

1. **The stand-in mode** (`ticker.py --standin`, with its admin PIN, place name, PC health / Update / Wi-Fi boxes).
   Until karaoke PC version 186 a PC's phone app was this program run on the PC. The PCs have their own app now
   (`callis11/barkaoke`, `karaoke-pc/app/`).
2. **Support for a plain PiKaraoke** as the player (its search page in a frame, its own enqueue and download
   calls). Both karaoke PCs run our player, and mistaking a slow answer for "a plain PiKaraoke" is what broke the
   app on New Year's Eve. The ticker no longer asks which player it is.
3. **Names nothing refers to.**

Every edit is exact and asserted (a script stops if a text isn't found the stated number of times), and the three
files in the repository are exactly what these steps produce from commit `55b484f`:

    # ticker.py  (10,847 -> 10,446 lines)
    python3 cut_ticker.py ticker.py OUT.py

    # index.html  (6,162 -> 5,885 lines)
    node fold.js index.html i1.html fold-ticker.json         # checks that are always true / false here
    python3 ticker_page.py i1.html i2.html                   # markup only a PC or a travelling player showed
    python3 drop_parts.py i2.html i3.html 'id="standinBar"' 'class="hint standinOnly"' 'class="switch standinOnly"' \
        '<div class="standinOnly">' 'id="pcAudio"' 'id="wifiBox"' 'id="pkFind"' 'id="pkFrameBox"' 'id="pkHttps"' 'id="pkOpen"'
    node drop_unused2.js i3.html i4.html                     # what that left with nothing reading it (16 names)
    python3 ticker_page2.py i4.html i5.html                  # what tools can't judge, by hand
    node css_prune.js i5.html i6.html '!standin' '!traveller'        # style rules that can't match any more (51)
    python3 ticker_page3.py i6.html index.html               # six older leftovers the page checker still pointed at

    # play.html  (928 -> 879 lines)
    python3 ticker_play.py play.html p1.html
    node fold.js p1.html p2.html fold-ticker.json
    node drop_unused2.js p2.html p3.html
    node css_prune.js p3.html play.html

The general tools (`fold.js`, `drop_unused2.js`, `css_prune.js`, `drop_parts.py` with `cut_inner.js`, and
`srv/cutlib.py`, which `cut_ticker.py` imports) are in the karaoke project, `tools/app-cut/`; they expect to be
copied to `/tmp/cut` with `npm install` run there. Then `tools/ipad/build.py` rebuilt the iPad copies.

## What was kept on purpose
- **Everything that puts the karaoke PC's words or the song's name on the LEDs** (`pikaraoke_loop`, `Karaoke`,
  `nowplaying_segments`, `pk_next_segments`). One change there, a new behaviour and not a removal: with "Words"
  picked, a song that has no words now shows NOW SINGING and the song instead of nothing.
- `karaoke-pc/` (the frozen hand-over files): a PC still on a version before 186 downloads from here.
- `--engine`, the demo scores, pick'em, `--preview`, `--test-alert`: all still used.
- `"app": "barkaoke"` in the ticker's answers: a page left open on a phone since before this change reads it.
- The once-a-minute look at the player's `/api/info`: only to notice a TRAVELLING player answering to the PC's name.

## How it was checked
`tools/ticker-karaoke-test/` (the sign still shows the words or the song: 14 of 14) and HANDOFF.md, Jan 1, "unused
code removed", for the before-against-after comparisons.
