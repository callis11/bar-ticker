# While the karaoke PC plays: the words, or what song is on (Jan 1, 2027)

Andrew, Jan 1: "Ticker needs to play words or what song is on". `words_or_song_test.py` proves it by READING THE
SIGN: it runs the ticker's real program with its pretend display (`--sim`), against the real karaoke player and the
real word finder's list code, and reads the picture of the LEDs (`/api/frame.png`) with tesseract.

The app's three choices under "On the ticker while they sing" (Music tab), 14 checks:

| Choice | What the sign must show |
|---|---|
| Words | the song's words, lined up by the karaoke PC, with the song's name and time left above them |
| Words, and the song has no words | "NOW SINGING: song · WHO IS SINGING" in the scrolling line (new on Jan 1: it used to show neither) |
| Song name | the same NOW SINGING line, and no words |
| Just scores | neither |
| back to Words | the words come back by themselves |

## Running it
It needs the karaoke project's test rig (`callis11/barkaoke`, `tools/app-test/setup.sh`: the pretend yt-dlp, the
test videos, the word finder stand-in in `/tmp/wf`, the TV page in `/tmp/cut`), Pillow, and tesseract.

    mkdir -p /tmp/bt && cp -r tools/ticker-karaoke-test/rig/. /tmp/bt/ && chmod +x /tmp/bt/*.sh
    cd /tmp/bt && (bash ./run_ticker_rig.sh now /path/to/this/repository > rig.out 2>&1 < /dev/null)
    python3 tools/ticker-karaoke-test/words_or_song_test.py        # about 8 minutes: it waits for real songs to play

`run_ticker_rig.sh` starts the player on 5555, the word finder stand-in on 5556 and a scratch copy of this
repository's ticker on 8201 (pretend display, demo scores). **It stops programs by name**, so run it on a command
line that doesn't contain those names (as above), or it stops its own shell. The test refuses any address that
isn't this computer: it adds, moves and skips songs.

The word finder stand-in has no words for any song with "Dance, Dance" in its name (`NOWORDS` in the karaoke
project's `tools/app-test/wf_stub.py`): that is the "song with no words".

## The other tools in `rig/` (used to check the Jan 1 clean-up, before against after)
- `run_ticker_side.sh NAME SRC`: the karaoke project's 85-step evening (`scenario.py`) through a copy of the
  ticker's program; compare two runs with its `cmp_evening.py`.
- `tabs_snap.py BASE OUT.json` + `tabs_cmp.py A B`: every tab of the app in both views (Simple, Everything): each
  element on screen, its box and colours, the text, the buttons.
- `ticker_replay.py run BASE OUT.json`, then `ticker_replay.py cmp A B`: presses every control on every tab. What the
  page would SEND is written down and not sent on, so no setting changes.
- `up_ticker.sh SRC PORT`: a scratch copy of a ticker folder on a port, pointed at the player on 5555.
- `fakergb/rgbmatrix.py`: a pretend LED library, to run the REAL start-up path (no `--sim`) here:
  `PYTHONPATH=/tmp/bt/fakergb python3 ticker.py --port 8203` in a scratch copy prints the panel options it opened
  with.

## Results, Jan 1, 2027
- The ticker as it was: 12 of 14. The two misses were the gap: Words picked and a song with no words showed
  neither the words nor the song.
- After the change: 14 of 14.
- Not tested on the Pi or the real LEDs, nor with a real karaoke PC or the real word finder.
