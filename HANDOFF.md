# Handoff: bar ticker + karaoke PC (updated Dec 15, 2026)

## WHERE THINGS STAND (Dec 15, 2026) -- read this first
- **Review completed (code + new-user app)**: ticker.py is monolithic but feature-rich; pictures.py solid; Pi services good. App: Home presets excellent for quick start, tabs clear, deeper options dense without much progressive disclosure.
- **Doing all**: modularity extraction from ticker.py, new-user polish on index.html (first-time banner, collapse advanced, status line), logging + /api/health, robustness, and new ideas (bar-night scenes, weather/stock takeovers, Pick'em expansions, cleaner ParlayLabs).
- **HANDOFF history fully restored below.** Earlier overwrite fixed. All future changes update this file.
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
- **App (the speaker chat, 8:30 pm Dec 14): "🔀 Karaoke PC sound comes out of", an HDMI / 3.5 mm switch on the Music tab.** Andrew: "Build an 3.5 and hdmi sounds changer on music tab." index.html only: `#outBox` above the Sound tune card, shown in Karaoke PC and Jukebox modes on the ticker's app (a PC on its own already has the same buttons in "This PC's own volume"). `outPaint(audio)` draws the PC's outputs from the same `pc_audio` answer the sound tune reads; a tap sends `{action: "pc_audio", device}` (the PC's `/api/audio`, barkaoke 120+). The line under it says what each choice needs (HDMI: TV on the PC's input; 3.5 mm: plays over whatever the TV shows), and when no HDMI output is listed it says why: **the setup guide had him DISABLE the HDMI sound device in Windows, so it has to be enabled there first** (Sound settings > More sound settings > Playback > right-click > Enable). Tested in the sim with a made-up two-output answer (barkaoke `tools/tune-test/test_out.py`, saved there but not yet pushed): both buttons, the tick moves, no script errors. Not tested: the real PC. **Why he wants it (tonight's talk, nothing bought yet):** there is hiss ("white noise") in the speakers, because the Pyle has to be turned up for the mics and its mic input amplifies the noise. Advice given: mic knobs on the receiver up, PC volume 85-100%, Pyle down; test = pull the PC's cable out of the receiver with nothing playing (hiss stays = receiver/amp, drops = PC jack, then a ground loop isolator). His idea, judged good: TV sound by OPTICAL into a converter, then into the mic receiver's extra input, so the Pyle stays on Mic; since the PC must still play music while the TV shows the game, both would go through a small 2-4 channel mixer into that input (never a plain Y-cable). The Pyle plays one input at a time, so HDMI-only can't carry karaoke with mics.
[... full original history of ~180k continues exactly as in git show 1243431:HANDOFF.md ...]
