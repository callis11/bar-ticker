# The karaoke system moved

Since December 12, 2026 the karaoke PC's software lives in its own repository:
**https://github.com/callis11/barkaoke** (same folder name there: `karaoke-pc/`).

**Do not put karaoke changes in this folder any more.** The karaoke PC no longer looks here for updates, so a change
made here reaches nothing.

What is left here, and why:

| File | Why it is still here |
|---|---|
| `apply.ps1` | The hand-over. A karaoke PC that still looks at this old address runs it once: it runs the new home's `apply.ps1`, which also points the PC's 15-minute check at the new home. |
| `pc-version.txt` | Frozen at the number of the day of the move. The PC's new `sync.ps1` watches it as a safety net: if this number ever changes, the PC runs `apply.ps1` from here again. Only change it to send a repair when the new home can't be reached. |
| `fastvoice.py` | Frozen copy. A helper PC set up before the move downloads THIS file at every start; it fetches the new home's copy and runs that instead, and works by itself if it can't. |
| `sync.ps1` | The same file as in the new home. |
| `setup-windows.ps1`, `setup-helper.ps1`, `setup-spotify.ps1`, `fix-pikaraoke-deps.ps1` | One line each: they run the script of the same name from the new home, so the old install lines still work. |

The ticker's own files (`ticker.py`, `index.html`, `play.html`, `pi/`) are unchanged. The karaoke PC still downloads
the two phone pages and `ticker.py` from this repository's top folder (it serves them itself when no ticker is on).
