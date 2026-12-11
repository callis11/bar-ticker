# Handoff: bar ticker + karaoke PC (as of Dec 11, 2026, 12:20 am)

Start here in a new chat. Andrew wants direct recommendations based on numbers, research first, and everything tested before it's called working.

## The setup
- **Ticker** (Pi 4, 5 LED panels, 192.168.5.0 / ticker.local): `ticker.py`, phone app `index.html` (Home / Ticker / Music / Setup), guest page `play.html` (ticker.local/play). Pulls GitHub every 2 minutes on its own.
- **Karaoke PC** (wo-we P7, Windows 11, karaoke.local): `karaoke-pc/barkaoke.py` (player :5555, TV page `tv.html`) and `karaoke-pc/wordfinder.py` (words + report cards :5556). Updates when `karaoke-pc/pc-version.txt` changes (checks every 15 min), or right away in admin PowerShell:
  `Set-ExecutionPolicy -Scope Process Bypass -Force; irm https://raw.githubusercontent.com/callis11/bar-ticker/main/karaoke-pc/apply.ps1 | iex`
  The TV shows the installed version in its bottom-right corner.
- **PC version: 57.** Andrew had 54 at last check; 55 to 57 not confirmed.

## Done Dec 10-11 (all pushed)
- Sing along picks: official music video, then album version (YouTube "Topic"), then the artist's own uploads. Stranger, lyric and stock-footage uploads rejected; junk already downloaded moved to `songs\retired` every 10 min.
- Guest page: tap twice to confirm (no pop-ups); results show which version and who posted it; reloads itself when the ticker has a newer page; moving progress bar for songs getting ready.
- TV: countdown ring while words line up; score crawl at the bottom while the LEDs show karaoke words, matching the bar ticker's games plus close/OT/upset and finals; version label.
- One tap: Game day / Live / Chill take the LEDs back from karaoke words (PC keeps playing); Karaoke PC puts them back.
- Phone app Music tab: "Basement Top 10: remove songs" (hidden, not deleted).
- Word finder: sing-alongs checked against the music video's own singing (one overall shift: moved if off, graded C "not checked" if unclear). Before, sing-alongs were graded on their karaoke twin, which is how "Zach Bryan - Plastic Cigarette" played way off while graded A.

- v57: sing-alongs use the music video's own YouTube captions first (label captions as they are; auto captions to place the real lyrics), karaoke-version timing only when there are none. Not yet tested on a real video. Caption-timed songs have no measured color fill.

## Next (recommended to Andrew)
1. **Line-by-line listening for sing-alongs.** Vosk is installed on the PC but unused. Isolate the singer (middle of the mix, voice range), recognize sung words with times, match to the lyrics, place every line where it's sung, grade on-time from that, run overnight on every sing-along, redo failures. Tonight's check only catches a constant offset.
2. Confirm on real hardware: v56 installed; Plastic Cigarette redone ("words are off" on its Music tab report card); TV crawl, countdown and version label look right.
3. Still open: karaoke PC's real address in eero + reservation; PC time zone to Eastern (was Pacific); Autologon after restart.

## Testing notes
- Sim: `python3 ticker.py --sim --demo --port 8099`; guest demo `play.html#demo-pc`; Playwright with `/usr/bin/google-chrome`.
- Live checks via the built-in browser on Andrew's laptop (karaoke.local:5555 / :5556, 192.168.5.0); karaoke.local asks approval each time.
- No force-push (blocked). Andrew types passwords himself. Never forward router ports.
- The claude.ai project is full: put new notes here in the repo.
