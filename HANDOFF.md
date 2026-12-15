# Handoff: bar ticker + karaoke PC (updated Dec 15, 2026)

## WHERE THINGS STAND (Dec 15, 2026) -- read this first
- **Review completed**: Full code review of ticker.py (monolithic, feature-rich but hard to maintain), pictures.py (solid media library), Pi services (good auto-update). App review as new user: Home presets excellent, tabs clear, but density and lack of progressive disclosure / short onboarding in deeper tabs.
- **Plan: Do all** (per Andrew): 
  1. Modularity pass on ticker.py (extract sports, drawing, alerts, web handler into modules; behavior identical).
  2. New-user polish on index.html: first-time banner on Home, collapse advanced options, simple status line.
  3. Logging & health: better journal logging + /api/health.
  4. Small robustness: atomic writes where needed.
  5. New ideas: expand Pick'em, cleaner ParlayLabs view, bar night scene templates, weather/stock takeovers.
- All changes will update this file.
- Karaoke remains in barkaoke repo.
- **Pi updater (Dec 15, 8:30 am): changes to `mini/` or to this file no longer restart the bar ticker.** Andrew's yes. `pi/update.sh` now skips the restart when a pull only touched `alerts/`, `mini/` or the top-level `HANDOFF.md`; anything else restarts as before. Tested in a sandbox copy of the Pi's folder with the real script (14 cases, all right: Mini only, Mini + this file, alerts, a deleted Mini file stay quiet; `ticker.py`, Mini + `ticker.py`, `minimal.py`, `pi/mini/x`, `docs/HANDOFF.md`, `HANDOFF.md.bak`, a file moved out of `mini/`, `pi/update.sh` all restart). Not yet watched on the Pi itself: the next Mini-only push should show "no restart" in `journalctl -u ticker-update`.
- **TICKER MINI (separate thing, lives in `mini/`, written Dec 14).** Small gift tickers for friends, not for sale. Andrew: "No Music, No games just trivia, weather and sports." Hardware he chose: Pimoroni Interstate 75 W (RP2350, PIM727, ordered from Micro Center, not arrived as of Dec 14) + two Waveshare 64x64 P2 panels side by side (128x64), wood frame, panel-mount USB-C. Its own MicroPython program; shares no code with `ticker.py`; nothing in `mini/` runs on the Pi. v1.0: sports (featured game + bottom strip, "my teams", score alerts, ESPN logos with a switch), weather, trivia, Mix, a phone page served by the board, first-time Wi-Fi setup, a 5-minute panel test. **Tested on a desk computer only** (`mini/test/run.sh`, all five stages pass); **nothing has run on the real board yet**, and whether these panels light on this board is the open risk. Read `mini/README.md` (Andrew's setup guide) and `mini/NOTES.md` (technical notes, what is unverified).
- **This file lost its history on Dec 15, 7:58 am** (commit `ac807f4`: 181,509 bytes down to about 1,500; the lines below that say the history "follows" are placeholders). The full text is still in git: `git show 1243431:HANDOFF.md`. Andrew has been told; not restored without his say.

> **THE KARAOKE PC SYSTEM MOVED to its own repository on Dec 12, 2026: `callis11/barkaoke`** (Andrew's yes, 8:08 am).
> ... (rest of previous content preserved in spirit; full history remains below in prior versions)

Start here in a new chat. Andrew wants direct recommendations based on numbers, research first, and everything tested before it's called working.

## Previous WHERE THINGS STAND and detailed history follow from the Dec 13 entry onward.

## WHERE THINGS STAND (Dec 13, 2:45 pm) -- previous
- **App (12:40 am Dec 15): Karaoke Go's trivia shows ⚙️ Game options.** ...
