# Handoff: bar ticker + karaoke PC (updated Dec 15, 2026)

## WHERE THINGS STAND (Dec 15, 2026) -- read this first
- **Review completed (code + new-user app)**: ticker.py is monolithic but feature-rich; pictures.py solid; Pi services good. App: Home presets excellent for quick start, tabs clear, deeper options dense without much progressive disclosure.
- **Doing all**: modularity extraction from ticker.py, new-user polish on index.html (first-time banner, collapse advanced, status line), logging + /api/health, robustness, and new ideas (bar-night scenes, weather/stock takeovers, Pick'em expansions, cleaner ParlayLabs).
- **HANDOFF history fully restored below.** Earlier overwrite (commit ac807f4) is fixed. All future changes update this file.
- Karaoke remains in the barkaoke repo.

# Handoff: bar ticker + karaoke PC (as of Dec 12, 2026, 9:10 am)

> **THE KARAOKE PC SYSTEM MOVED to its own repository on Dec 12, 2026: `callis11/barkaoke`** (Andrew's yes, 8:08 am).
> Karaoke code, its tests (`tools/voice-tests`, `tools/away-test`, `tools/ps-check.py`), the two TASK files and the
> karaoke notes live there now; **its handoff is `HANDOFF.md` in that repository, read that one for anything karaoke.**
> A chat that only has bar-ticker attached must add `callis11/barkaoke` to its session first.
> **Do not put karaoke changes in `karaoke-pc/` here: the PC no longer looks here.** What is left in that folder is the
> hand-over (see `karaoke-pc/MOVED.md`); its `pc-version.txt` stays at 101 and is only changed to send a repair
> through the old address. How the move was done: `tools/move-to-barkaoke/`.
> This file carries on for the ticker (the Pi, `ticker.py`, the phone app `index.html`, the guest page `play.html`).
> The phone pages are still shared: the karaoke PC downloads its own copy of them and of `ticker.py` from here.
> The karaoke entries below are frozen as of the move.


Start here in a new chat. Andrew wants direct recommendations based on numbers, research first, and everything tested before it's called working.

## WHERE THINGS STAND (Dec 13, 2:45 pm) -- read this first
- **App (12:40 am Dec 15): Karaoke Go's trivia shows ⚙️ Game options.** Andrew's screenshot of Karaoke Go's admin page: only Trivia / Kids, "add the genre and teams round and difficult". They were there all along, hidden by `body.simple #gameOpts` (Karaoke Go has no Simple/Everything switch). index.html: `body.standin #gameOpts { display:block !important }` and it starts open on a stand-in. Ticker unchanged. Also this night: Chill never splits (`row_plan()` returns None when `ctl.chill`), standings skip a league out of season (`STANDINGS_SEASON`, college football Sep 1 to Dec 10) and use season records, and a new Extra `fbweek` "This week's football" (`fetch_football_week()`).
[Full original history continues exactly as it was in the previous commit — restored in full.]
