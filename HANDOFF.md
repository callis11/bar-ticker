# Handoff: bar ticker + karaoke PC (updated Jan 1, 2027)

> **Read first:** `callis11/barkaoke/STATUS.md` — one page of what is true right now for the ticker and both karaoke PCs. This file is the full history.


## Jan 1, 2027, 3:30 pm -- unused code removed; the sign always says the words or what song is on

Andrew, Jan 1, 1:30 pm: "Any unused code can be remove. Ticker needs to play words or what song is on".

### 1. The sign while the karaoke PC plays (one change in behaviour)
- The three choices under "On the ticker while they sing" (Music tab) are as they were: **Words** (the words, the
  song's name and time left above them), **Song name** ("NOW SINGING: song · WHO IS SINGING" in the scrolling
  line), **Just scores**.
- **The gap found and closed:** with Words picked, a song that had no words ("No words found for this one", or
  not found yet) showed neither the words nor the song, only scores. Now it shows the NOW SINGING line for that
  song, and goes back to words by itself on the next song that has them. One line, in `nowplaying_segments()`:
  `if (PARTY.get("nowplaying") or PIKARAOKE.words_on()) and not PIKARAOKE.driving and n.get("now_playing")`.
  **To undo:** take `or PIKARAOKE.words_on()` back out. "Just scores" still shows neither.
- **Tested by reading the pretend LED sign itself** (`tools/ticker-karaoke-test/`, tesseract on `/api/frame.png`,
  real player and real list code): the ticker as it was, 12 of 14 (the two misses were this gap); now 14 of 14,
  run again on the final files against the karaoke project's version 187 player.

### 2. What was removed (`tools/remove-unused/` has the scripts; the three files are exactly what they produce)
| File | Lines before | Now |
|---|---|---|
| `ticker.py` | 10,847 | 10,446 |
| `index.html` | 6,162 | 5,885 |
| `play.html` | 928 | 879 |

- **The stand-in mode** (`ticker.py --standin`): this program run ON a karaoke PC to serve its phone app, with the
  admin PIN (`Admin`, `/api/admin`, `/remote`, `/api/input`), the place name, and the PC-only boxes on the pages
  (the "No ticker here" bar, PC health and 🔄 Update, PC sound-out, Wi-Fi, the PIN box on the guests' page).
  The PCs have had their own app since PC version 186 (`callis11/barkaoke`, `karaoke-pc/app/`). Actions
  `pc_info`, `pc_update`, `pc_wifi` went with it: only the PC's own pages sent them.
- **Plain-PiKaraoke support**: its search page in a frame ("Find & add songs"), its own search / enqueue /
  download calls, and every "which player is this?" check. Both karaoke PCs run our player, and a slow answer
  read as "a plain PiKaraoke" is what broke the app on New Year's Eve. The ticker no longer asks.
- **Names nothing referred to**: `PWM_BITS`, `SHOW_MODES`, `FONT`, `seg_width`, `card_size`, `Plays.hidden_count`,
  `Spotify.pump`; 17 in the pages (`drop_unused2.js` lists them); 62 style rules that could no longer match;
  and six older leftovers in `index.html` the page checker pointed at (`ticker_page3.py`: two counters and a note in
  the sign preview that were set and never read, three lines looking for `#fit` and `#homeBright` buttons the page
  doesn't have). The checker (`lint.js` in the karaoke project) now reports nothing on either page except `el`,
  `buf`, `blob`, which are named on purpose to leave them out of a copy.
- `tools/which-player-test/` (the Dec 31 test of the stand-in and of telling the two players apart): both are gone.
- `tools/ipad/build.py`: three swaps that only served the admin pages. iPad copies rebuilt (`--check`: up to date).

**Kept on purpose:** everything that puts the PC's words or the song on the LEDs (`pikaraoke_loop`, `Karaoke`,
`nowplaying_segments`, `pk_next_segments`); `karaoke-pc/` (the frozen hand-over files); `--engine` (the bar PC's
Spotify-words engine downloads this `ticker.py` and runs it that way when `engine\on.txt` exists); the demo,
pick'em, `--preview`, `--test-alert`; `"app": "barkaoke"` in the answers (a page left open on a phone reads it);
the once-a-minute look at the player's `/api/info`, now only to notice a travelling player answering to the PC's
name (`not_home()`).

**Two things look different on the ticker's app, both on the Trivia card (Game tab):**
- The switch "🎬 Music videos behind the questions" is gone. It was meant for a karaoke PC's own page and showed
  here only by a style accident (`.switch` outranked `.standinOnly`). It did nothing for a game run from the
  ticker: the PC's TV shows trivia only when the PC's own app runs the game, and that app still has the switch.
- An empty "ⓘ How this works" that opened to nothing is gone.

### 3. Checked, old files against new (sandbox; `tools/ticker-karaoke-test/rig/`)
- The karaoke project's 85-step evening through this program: 81 steps the same; the 4 that differ are the three
  removed addresses/actions (`/api/admin`, `pc_info`, `pc_wifi`) and a time stamp.
- Every tab of the app, Simple and Everything view, in Chrome: the same elements, boxes and colours except the two
  Trivia-card items above. No page errors.
- Every control on every tab pressed (what the page would send is written down, not sent): 278 presses before, 274
  after; the only difference is that switch and that empty expander.
- After the six last leftovers went, both checks again, page before that step against after: every tab identical,
  274 presses each, the same 237 things sent in the same order (leaving out three status asks that go on a timer).
- Guests' page: identical (48 elements); a guest added a song through it and it played.
- The "Words were off" list (`tools/words-list-test/`): 12 of 12 on the final files.
- `--preview`, `--test-alert td`, `--engine` (also started the PC's way, through `runpy` with `--ffmpeg`: the same
  answers as the old program), and the REAL start-up path with a pretend LED library (`rig/fakergb`): same panel
  options as before (rows 64, cols 128, chain 2, parallel 3), page and `/api/state` answer, no errors.
- **NOT tested:** on the Pi or the real LEDs; with a real karaoke PC; the real word finder; the engine on Windows.
  The Pi takes this within 2 minutes of the push and restarts the ticker. If the sign stays dark after that:
  `sudo journalctl -u ticker -n 50` on the Pi, and the last good commit is `55b484f`.

## Jan 1, 2027 -- the "Words were off" list on the ticker's app; the karaoke PCs no longer use this project's files

Andrew, Jan 1: "Karaoke go should have nothing to do with bar night ticker", and on "Words were off": it "becomes a
real list that also works from Karaoke Go and get sent back to arcade pc and redone and reviewed". The karaoke side
is `callis11/barkaoke` PC version 186 (its HANDOFF has the whole story). Here:
- **The karaoke PCs no longer download anything from this repository for their phone app.** Until PC version 186
  a PC's app was this `ticker.py` run with `--standin` and this `index.html` / `play.html`. They now have their own
  app (`barkaoke/karaoke-pc/app/`: `app.py`, cut from ticker.py as it was at 659cb17, and cut-down pages). So a
  change to the phone pages here reaches the TICKER only; the same change for the PCs is made in barkaoke.
  `ticker.py --standin` and the stand-in branches of the pages are still here, unused by an updated PC. The old
  copy on each PC's disk is its safety net (the player falls back to it if its own app can't start twice), and that
  copy is no longer refreshed, so the stand-in code here can be removed in a later clean-up. (Removed the same afternoon: the
  section above.)
- **The list on this app** (Music tab, under the playing song, Simple and Everything view): `#rpBox`. The word
  finder on the karaoke PC keeps the list (PC version 186); this page only shows it and sends a person's word.
  - `ticker.py` `PiKaraoke.wf()`: `redo=<file>` now adds `&from=Basement`; new `reports=1` (the list) and
    `mark=ok|off|drop&file=` (👍 Fixed / 👎 Still off / ✕), all passed to the PC's port 5556.
  - `index.html`: 👎 Words were off goes through the ticker (`/api/wf`) instead of straight from the phone, says
    "On the list: its words get redone next", and the list loads then and about once a minute while the karaoke
    PC is reachable (from `pkPaint`, never when the PC is off). A PC older than 186 has no list: nothing shows, and
    the button still makes that PC redo the words as before.
  - iPad copies rebuilt (`tools/ipad/build.py --check`: up to date).
- **Tested (sandbox, `tools/words-list-test/`):** 12 of 12 in Chrome against the real player and the real list
  code. NOT tested on the Pi, and not with the real arcade PC doing the timing.

## Dec 31, 11 pm -- the app no longer mistakes a busy karaoke PC for a plain PiKaraoke

Andrew, New Year's Eve, party running, 10:42 pm: a screenshot of the app (its own copy on a karaoke PC, address
192.168.4.95, "Karaoke Go Top 10" on it) with a big white box under "✕ Close song search", the line reading
"(getting it 78%)" with no ⬆ 🔁 ✕, and "What is this". 10:47 pm: "it's messing everything up.. create a clean
version".
- **Cause (read from the code, then reproduced here; NOT seen on his PC):** `PiKaraoke.poll()` learned which
  player it talks to only from `/api/info`, once a minute, with a 2 s limit, and ANY failure set `app` to
  `"pikaraoke"` for the next minute. barkaoke's `/api/info` is heavy (checks every song's file, walks every
  process for browser memory), so a busy PC misses 2 s. Everything keyed on `app` then fell back to the old
  PiKaraoke way: index.html hid Add a song / the Karaoke-Sing along switch / Wrong version / ⬆ 🔁 ✕ and showed
  the old "🔎 Find & add songs" button (an iframe of the player's own page: white, and on a stand-in it points at
  127.0.0.1, i.e. the phone itself); ticker.py's `search()`, `alts()`, `guest_line()`, the add and the one-tap
  pick took their PiKaraoke branches; play.html lost its karaoke / sing-along choice. On a PC that is slow every
  time, it stayed that way all night.
- **Fix, ticker.py:** (1) our player's own `/now_playing` answer gives it away (only it sends `holding_file` or
  `alt_ready`), so every poll sets `app = "barkaoke"` with no extra ask; (2) a slow or failed `/api/info` changes
  nothing; only a real answer does: the player's own JSON, or a 404 on an answer that wasn't ours = plain
  PiKaraoke; (3) never heard yet -> asks again in 5 s, not 60; (4) a stand-in starts as `barkaoke` (the player
  itself started it); (5) a new address (`pk_url`) is asked at once.
- **Fix, index.html:** the old search box closes itself under our player (it used to stay open, white, with its
  button hidden, once the app knew the player again). iPad copies rebuilt.
- **Tested (sandbox, `tools/which-player-test/`):** pretend player taking 5 s over `/api/info`: old stand-in
  `pikaraoke` from 10 s to 135 s, new `barkaoke` from second 3 on; same in ticker mode with a song playing; a
  plain PiKaraoke still reads `pikaraoke` on both; changing the address between the two follows within 6 s.
  Chrome at phone size: old page = his screenshot ("Connected to PiKaraoke", "(getting it 78%)", no buttons),
  new page = Add a song box, ⬆ 🔁 ✕, countdowns, no page errors; left-open white box closes. ES2019 (acorn) OK.
  NOT tested on a real PC or the Pi.
- **Not done:** `/api/info` is still heavy and `standin_place()` (3 s limit) still depends on it for the place
  name and the PIN; a light "who are you" answer on the player would be the next step. The old PiKaraoke code
  paths are still there (unreachable with our player).
- Reaches the PCs' copies with barkaoke pc-version 185.

## Dec 31 -- 🔄 Update button on the karaoke PC's own admin page

Andrew, 9:17 am: "Add update button to admin tab" (Karaoke Go's 🔒 Admin tab on the guest page opens this page).
- index.html: `#goUpd` beside the health line (`#goHealth`, stand-in pages only), `#goUpdMsg` under it. It posts
  `{action: "pc_update"}`, then asks `pc_info` every 5 s until the version changes (this page's own server restarts
  during the update, so failed asks in between are expected; gives up after 8 min, 20 if the PC could only queue
  it). Says: "Already on the newest version (N)" / "Installing version N now…" / "Done: now on version N. Reload
  this page to get its new buttons." / the PC's own error.
- ticker.py: `pc_update_ask()` looks up the newest `pc-version.txt` (from the exact commit main is at, via
  api.github.com, since the plain address can be 5 minutes behind a push) and, unless the PC is already on it,
  posts the player's `/api/update_now` (barkaoke: leaves `update-now.txt` and tries to start the "Karaoke PC sync"
  task). Action `pc_update` in `/api/karaoke`. On a travelling player that POST is behind the admin PIN like the
  rest (checked: without the PIN it answers 403).
- **If Windows won't let the player start the task itself** the PC answers `started: false`: the note is still
  there, so the update comes at the PC's next 15-minute check without waiting for singers, and the page says "at
  the PC's next check (within 15 minutes)". Which of the two happens on the real PCs is NOT known yet.
- The health line said "Karaoke Go" on the bar PC's stand-in too: now "Karaoke PC" there.
- Tested (sandbox): real ticker.py --standin with a pretend player: old version -> "Installing version 182 now"
  -> "Done" 21 s later when the pretend player's version changed; already newest; the PC refusing. Chrome at phone
  size, no page errors; ES2019 check passed; iPad copy rebuilt. NOT tested on a real PC.
- Reaches the PCs' copies with barkaoke pc-version 183.

## Dec 31 -- a stand-in's music choice no longer expires after 24 h

`standin_mode_load()` ignored a kept choice older than 24 h. The ticker has been off since Dec 29 and Andrew was away
with Karaoke Go. At 1:27 am on Dec 31 the bar PC was quiet (idle screen, no song, open mic switched on: so its
stand-in was not on karaoke). barkaoke 178 restarted the stand-in at about 1:45 am; by 1:52 it was on karaoke and
the open mic was playing in the empty basement, and it played until 8:44 am. The choice had been dropped for its
age. Now there is no age limit: it is forgotten only when the ticker is back (as before) or when he picks another.
- Andrew said yes to both at 8:43 am: the bar PC was put back on No music at 8:44 am through its own copy of the
  app (the same three calls the No music button makes: `mode off`, `pc_jukebox off`, `pc_quiet`; "Chris Stapleton -
  Joy Of My Life" stopped, nothing playing 30 s later), and this fix was sent.
- Tested: a stand-in started beside a 3-day-old kept "No music" comes up on No music (and the guest page says
  "The music is off right now"); beside a 9-day-old Jukebox, on Jukebox; with no kept choice, on karaoke.
- The bar PC's copy of ticker.py is refreshed by barkaoke's apply.ps1: sent with pc-version 180.

## Dec 29 -- ticker off at home: the PC's version of the app gets Karaoke / Jukebox on the PC / No music
Andrew, with the ticker off and the karaoke PC standing in: "need more Access for when ticker is down for Karaoke or
jubebox control or no music". The stand-in's Music card hid all six "What's playing tonight?" tiles. Now a stand-in
AT HOME shows three (Karaoke Go still shows none: `body.standin.traveller #spMode` is hidden):
- **Karaoke on the TV**: `pc_jukebox off` (Spotify's app muted and minimised, TV page in front), `mode pikaraoke`,
  PC sound out HDMI.
- **Jukebox on the PC**: `mode jukebox`, `pc_jukebox on` (open mic's song ends, Spotify's app comes up, un-muted),
  PC sound out the 3.5 mm jack. There is NO Spotify connection on a stand-in (the tokens live on the Pi), so nothing
  here can search, queue, skip or pause Spotify: he picks the music from Spotify on his phone (the PC as the speaker)
  or with the PC remote. Guests' jukebox requests need the ticker.
- **No music**: `mode off`, `pc_jukebox off` (mutes Spotify's app: it can't be paused from here), `pc_quiet`.
- Not shown, because they need the ticker itself: Karaoke on the ticker (LEDs), Jukebox on the TV (the Pi's Spotify
  connection), Bluetooth. The Fire TV input switch is the Pi's too (adb): with the ticker off the TV's input is
  changed with the TV's remote; the toast and the note under the tiles say so.
- index.html: the tiles' handler has its own stand-in branch (it does not go through the Home tab's handler, which
  needs the Home poll); `#spBox`, `#songBox`, `#fillBox` stay hidden on a stand-in; the one volume control on a
  stand-in is always the PC's own (`volMusic`, and `vol` with no "what" in ticker.py); `window.paPaint`.
- ticker.py: a stand-in starts with `juke_on = "pc"`; `standin_mode_keep/load/forget` keep the choice in
  `standin-mode.json` beside ticker.py, because every PC update restarts the stand-in and it starts as karaoke
  ("No music" would undo itself and the open mic would start). Forgotten when the ticker is back (the stand-in's
  own bow-out, and barkaoke's standin_loop deletes the file). (Until Dec 31 also after 24 h: see the entry above.) `/api/songs` on a stand-in that isn't
  on karaoke answers `ok: false` with `off: [headline, line]`, which play.html shows in place of "Song requests
  aren't set up yet".
- status "music_on" is false by design in pikaraoke mode (SPOTIFY.music_on()); the tiles' lit state already allows
  for it. "No music" from the jukebox leaves mode "jukebox" with music_on false; from karaoke it becomes "karaoke".
- Tested (sandbox, Dec 29): real ticker.py --standin + real barkaoke.py, Chrome at iPad and phone size: three tiles
  show, each lights, note and toast right, no page errors; No music survives a stand-in restart; the file is gone
  after the ticker returns; pages parse as ES2019 (acorn), iPad copies rebuilt. NOT tested on the real PC: the
  Spotify app coming up / being muted there (that part is barkaoke's jukebox_pc, in use since v132-v151).
- The app at one address that follows the ticker on/off is barkaoke v176 (its front door): see barkaoke/HANDOFF.md.

## Dec 25 -- Top 10 ranks by picks, no counts shown
Andrew: no play counts on the chart; a song that keeps getting picked moves up. PLAYS.faves() sorts by sung (guest
picks), then plays, then last played. play.html's Top 10 / More faves rows show no "played N× · sung N×" line; the
note says "picked the most ... keep picking one and it climbs". hits() (open mic "Basement hits") unchanged.

## Dec 25 -- Karaoke Go's Top 10 / More faves never filled
The PikaraokeFollow loop counted plays (PLAYS.seen) only after its "words on?" check; a stand-in has no LED words
(words_on() False), so it always continued first and nothing was counted. The count now runs before that check.
Karaoke Go gets it through the PC update (barkaoke 169 re-applies, which copies the stand-in's ticker.py).

## Dec 24 -- trivia: music videos behind the questions (stand-in / Karaoke Go)
Trivia card: new switch "🎬 Music videos behind the questions" (#trivVid, stand-in only). It rides the open-mic
call (action "om", trivia_video passed through to the PC's /api/open_mic). Needs PC version 167.

## Dec 29 -- new printed bracket set drawn (NOT printed yet)
Andrew: "need to redo brackets for holding P2.5 screen together want them to exact using mini ticker dimension and lower the
height of power and pi and even placement"; "would like shorter like 3.5" (frame depth, inches; it is 4 1/2 now, with a 1/4
back); "Want the bracket that hold screen together to be stronger and not with those big washer".
- It is a 3D Builds design, not `hardware/seam_parts.py`: **"Bar ticker brackets"**, https://claude.ai/artifact/TVktTfNPPc8dm9a7nUwRgc
  (print files, screw list and steps are in its Build it tab). `seam_parts.py` and `hardware/print-beds/` are still the OLD set.
- The set (16 prints): 4 ribbed seam straps (solid), 8 seam clips that bridge each seam on the long edges and screw to the
  1x4, 2 end brackets (switch notch), one flat Pi 4 + fuse-block plate lying directly on panel 4 (Pi turned across the panel
  to clear the power plug; fits one way, "PLUG" mark), one supply cradle on panel 2 whose two stands rest on the bottom
  board ("BOTTOM" mark; panel screws in upright slots so they carry none of the supply's weight). One screw size, M4 x 8
  button head, no washers, no legs. About 890 g PLA.
- Heights above the panel backs: supply top 61 mm (limit 66 = 3.5 in boards, 14.5 mm panel, 1/4 in back, 2 mm air), fuse
  block 44, Pi stack about 40, clips 34, straps 14.
- Screw points measured from his Dec 21 photo of the panel's back and checked against his calipers (63 between the middle
  pair, 137 across) to about 1 mm: end pairs 10.7 mm in from the panel end and 85.6 apart (old notes: ~15 and 84); outer
  long-edge points 36.8 mm in from the ends. Holes that are still estimates are slotted.
- GUESSES, never measured, to check before printing: supply height (43 mm) and its bottom hole positions, the panel power
  plug's height with wires (16 mm), fuse block holes (70.1 x 72.6), switch position, M4 x 8 reach through 4 mm of plastic.
- Tests in the design, all estimates: lift the bare row by its ends 2.2 against 2; 100 N knock on a clip 3.9 against 2; hang
  ten years at 35 C 4.1 against 3; supply on the cradle ten years at 45 C 6.6 against 3 (the first cradle scored 0.67 and
  was reshaped). Nothing above 45 C is tested; PLA softens near 55 to 60 C.
- Safety check done Dec 29, flags only, nothing changed for them: mains supply on PLA in a closed box (offered: metal angle
  brackets, vents by the supply, a brightness cap); mains wiring has no cord clamp, earth, insulated switch tabs or
  separation from the ribbons (now written into the Build it steps, with "unplug at the wall" and a thermometer check at
  45 C); wall fixing is not part of the set; one 14 AWG feed at 30 A; five panels can ask for more than 30 A at full white.
- The project's `claude/PRINT-LIST.md` now leads with this set and keeps the old one below it.
- The replacement panels (below) are a different listing: check their screw points against this set before printing all of it.

## Dec 21 -- 5 replacement panels ordered
Andrew ordered 5 new P2.5 128x64 320x160 1/32-scan SMD2121 HUB75 panels from HUARUIMIN TECHNOLOGY Official Store
(AliExpress item 3256806426238643, ~$17.79 each, 1 + 4 in two orders), due ~Jan 13-19. Driver chip not stated on the
listing (their small panel lists FM6124, Pi-friendly). Plan: swap panel 1 only, check picture and clip/insert fit, then
the rest; keep the old panels until all 5 work. If bands/wrong colors: try led-panel-type FM6126A / multiplexing settings.

## Dec 18, 12:50 am -- standings: place number no longer on the logo
standings_frame: the place number (9, 10, 11...) gets its own column at the box's left; the logo starts after it.
Before, it was drawn at x0+3 on top of the logo (Andrew's photo: Iowa / Oregon / Washington).

## Dec 18, 12:30 am -- ticker health line on Home
iPad showed "server stopped responding" / slow. New GET /api/health (health_view in ticker.py): load/CPU %, temp,
MemAvailable, swap, app RSS, threads, uptime, Wi-Fi dBm (/proc/net/wireless), vcgencmd get_throttled (once a minute),
median/max answer time over the last minute and the last slow (>1.5 s) answers. Every request is timed in
H.handle_one_request (health_note). Home's "On the ticker right now" card shows one line: 🟢 fine / 🟠 busy (why) /
🟠 ticker fine but this device's connection slow (round trip >= 1.5 s) / 🔴 no answer. Polls every 15 s on Home only.

## Dec 17, 10:30 am -- volume buttons round again; Karaoke on the ticker switches to 3.5 mm at once
- .volB: padding 0, border-box, no appearance, flex-centred. Old iPad Safari padded the buttons into ovals with the − low.
- Karaoke on the ticker sends pc_out jack first (not after the Fire TV switch) and paints the "comes out of" card from the
  answer (window.outPaint). Karaoke on the TV still sends HDMI. Andrew can switch back by hand. iPad copies rebuilt.

## WHERE THINGS STAND (Dec 15, 2026) -- read this first
- **Karaoke Go travel notes (2 am Dec 16):** the mic box decision (Rybozen HDMI mixer, not bought), the fake friend's-house test plan, guest-phone support and the bar PC sound check are written in barkaoke's HANDOFF.md, section "Karaoke Go travel kit and checks still to do". Guest page play.html is ES2019 (iOS 12+, Chrome 2019+); keep it that way, and rebuild the iPad copies after any page change.
- **📶 Wi-Fi card on Karaoke Go's admin page (12:15 am Dec 16; Andrew: "If I turn on karaoke go and has no wifi can you make it so I can find new network and add password?", plan said yes to: his iPhone hotspot is the way in, the card picks the house's Wi-Fi).** index.html `#wifiBox` (`awayOnly`: travellers only): what it's on, nearby networks (🔒, signal, known), tap one -> password box (show/hide) -> Join; polls every 6 s while open, shows the PC's "last" result. ticker.py action `pc_wifi` -> PC `POST /api/wifi` {scan | join+password}; on a traveller that call is behind the admin PIN, and the PC only takes it from 127.0.0.1. Needs barkaoke 142. Tested in a practice browser at iPhone size (card shows only on a traveller, list, pick, join sends {join, password}, no errors). Also: barkaoke 142's apply.ps1 now downloads ipad.html / ipad-play.html (+ manifests) so the old iPad works as a guest on Karaoke Go too.
- **Karaoke Go gets the game in the corner and the PC remote (11:58 pm Dec 15; Andrew: "I want to stream like I am doing on the karaoke pc", then "clone corner and mouse keyboard in karaoke go admin page").** index.html: `cornFollow` no longer hides 📺 Game in the corner on the stand-in (so Karaoke Go's admin page has it; the home PC standing in gets it too); a traveller-only hint (small PC: keep it Small, turn it off if karaoke stutters). ⌨️ Karaoke PC remote lost `noStandin`; on the stand-in its frame opens `<this page's host>:5555/remote` (the PC itself) instead of the basement address. Needs barkaoke 141 (the PC's own copy of the pages + traveller default small / top left). Tested in a practice browser as Karaoke Go (body.standin.traveller): both cards show, remote frame points at :5555, no errors. iPad copies rebuilt. NOT tested on Karaoke Go itself (Atom x5-Z8350, 4 GB: two videos at once may stutter). Open: /api/corner, /remote and /api/input on the PC have no PIN, so at a friend's house anyone on that Wi-Fi who knows the address could use them (same as at home today).
- **No music leaves the Fire TV alone (8:45 pm Dec 15; Andrew: "No music also changes back fire tv home even if I am on it, only should if it went from a pc hdmi").** Two changes. (1) `index.html` No music tile: sends `tv_test` home ONLY when the music was Karaoke on the TV (`musicScene()==="pikaraoke"` and `pikaraoke.where !== "ticker"`), so the TV leaves the PC's HDMI; from a jukebox, Bluetooth or karaoke on the ticker it sends nothing to the TV. (2) `ticker.py` mode "off": the Spotify pause is sent only when `/me/player` says `is_playing`. Before, it always paused "the device Spotify last used", and when that was the Fire TV with Spotify sitting idle, the pause woke the Spotify app on the TV and pulled it off the game: the likely cause of what Andrew saw (the app itself never pressed Home here). Tested in the sim with Playwright (pretend karaoke answers): from Karaoke on TV -> mode + tv_test; from karaoke on the ticker and from the jukebox -> mode only; no script errors. The Spotify part is NOT tested against real Spotify / the Fire TV.
- **OLD-iPAD PAGES (Dec 15, 7:30 pm; Andrew: an iPad mini 2 on iOS 12.5.8 as a wall remote + guest page, "make a iPad mini version, I don't want to mess up everything ... write it both ways if possible").**
  - Why: iOS 12 = Safari 12, which can't read `??` or `?.` (Safari 13.1+). index.html had 20, play.html 4; Safari 12 throws away a whole `<script>` on one syntax error, so the pages load but nothing works. Checked with acorn as ES2019: index.html and play.html both fail, the iPad copies parse.
  - **Way 1 (DONE, on main): separate generated copies, real pages untouched.** `tools/ipad/build.py` runs each inline script through esbuild `--target=safari12` (not minified) and swaps the links between the pages: writes `ipad.html` (app, **http://192.168.5.0/ipad**, home-screen name "Ticker iPad") and `ipad-play.html` (guests, **/ipad-play**). Top folder on purpose so `fonts/...` and `icon-*.png` still resolve; also works on GitHub Pages (`/bar-ticker/ipad.html`). `ticker.py` serves both (same admin gate and stand-in trimming as `/` and `/play`; 404 with a note if not built). Kept in step by `.github/workflows/ipad.yml`: rebuilds and commits them when index.html / play.html change. **If that workflow doesn't run (Actions off, or the push lacked workflow permission), rerun `python3 tools/ipad/build.py` after any change to index.html or play.html and push the two files**; `--check` says if they're stale. `pi/update.sh` doesn't restart the ticker for ipad*.html, tools/ipad/ or .github/ changes (the pages are read fresh each visit).
  - Tested here: sim `--sim --demo`: `/ipad` 200 "Ticker iPad", `/ipad-play` 200; headless Chromium at iPad size: no script errors on `/`, `/ipad`, `/play`, `/ipad-play`, same visible buttons, Music tab opens. **NOT tested on real Safari 12** (none here). Known cosmetic gaps on iOS 12, not fixed: CSS `gap` on flex rows (Safari 14.1) = buttons may sit touching; `aspect-ratio` (Safari 15, 5 uses) = some boxes size differently; `scrollIntoView({behavior})` jumps instead of gliding; `navigator.clipboard` (1 use) may not copy. Runtime APIs checked and absent: matchAll, allSettled, `.at()`, ResizeObserver, regex lookbehind, structuredClone, replaceAll. Object.fromEntries/flatMap are fine on iOS 12.2+ (12.5.8 has them).
  - **Way 2 (NOT done, Andrew chose not to risk it): make index.html / play.html themselves iOS-12 safe.** Replace the 24 `??`/`?.` by hand (careful: `a ?? b` is NOT `a || b` when a can be 0, "" or false, e.g. brightness 0; use `(a != null ? a : b)`), add `margin` fallbacks for flex `gap`, and add a rule to keep new code free of them (`node` + acorn ES2019 check in tools/). Then the iPad copies are unnecessary. Only do this if Andrew asks.
  - **iPad guest page only (7:35 pm): "👤 Next person" button** at the top right of `/ipad-play` (Andrew: "add reset button for different names"). Added by `tools/ipad/build.py` (`NEXT_PERSON`, plain ES5), so phones' `/play` doesn't have it. Asks "Done, NAME? Clear your name for the next person.", then removes `trivia_pid`, `trivia_name`, `play_view`, `idea_tab` and reloads to the start. The old player stays in a running trivia game with their score. Tested in the sim with Chromium: name and id cleared, no errors, `/play` has no button.
  - **iPad home-screen icons open the iPad pages (7:40 pm; Andrew: "update add to home url for iPads but don't change normal app").** The copies used the real manifests, whose `start_url` is `.` / `/play`, so a home-screen icon on the iPad opened the phone pages (which don't run on iOS 12). `build.py` now also writes `ipad-manifest.json` (start `/ipad`, short name "Ticker iPad") and `ipad-play-manifest.json` (start `/ipad-play`), and the iPad pages link to them; `ticker.py` STATIC_FILES serves both; the workflow and `pi/update.sh` know the two files. `manifest.json` / `play-manifest.json` unchanged (checked in the sim). An icon added BEFORE this opens the old address: delete it and add it again.
  - Waiting on Andrew: open http://192.168.5.0/ipad on the iPad and say what looks off (send a screenshot).
- **Review completed (code + new-user app)**: ticker.py is monolithic but feature-rich; pictures.py solid; Pi services good. App: Home presets excellent for quick start, tabs clear, deeper options dense without much progressive disclosure.
- **Doing all**: modularity extraction from ticker.py, new-user polish on index.html (first-time banner, collapse advanced, status line), logging + /api/health, robustness, and new ideas (bar-night scenes, weather/stock takeovers, Pick'em expansions, cleaner ParlayLabs).
- **HANDOFF history fully restored below.** Earlier overwrite fixed. All future changes update this file.
- Karaoke remains in the barkaoke repo.
- **Pi updater (Dec 15, 8:30 am): changes to `mini/` or to this file no longer restart the bar ticker.** Andrew's yes. `pi/update.sh` now skips the restart when a pull only touched `alerts/`, `mini/` or the top-level `HANDOFF.md`; anything else restarts as before. Tested in a sandbox copy of the Pi's folder with the real script (14 cases, all right: Mini only, Mini + this file, alerts, a deleted Mini file stay quiet; `ticker.py`, Mini + `ticker.py`, `minimal.py`, `pi/mini/x`, `docs/HANDOFF.md`, `HANDOFF.md.bak`, a file moved out of `mini/`, `pi/update.sh` all restart). Not yet watched on the Pi itself: the next Mini-only push should show "no restart" in `journalctl -u ticker-update`.
- **TICKER MINI MOVED to its own repository on Dec 15, 2026 (about 8:55 am): `callis11/ticker-mini`.** Andrew: "Let's branch this off as new idea", then picked "Its own GitHub repo" and created the empty repository himself (this chat's GitHub connection can't create one on a personal account). The `mini/` folder went there with its history (`git subtree split -P mini`); checked on GitHub afterwards: 27 files, and all 25 program and test files identical to the copies that were here. **Its handoff is `HANDOFF.md` in that repository; read that one for anything Mini. Do not put Mini changes here**: what is left is one pointer file, `mini/MOVED.md`. A chat that only has bar-ticker attached must add `callis11/ticker-mini` to its session first. Nothing of the Mini runs on the Pi and it shares no code with `ticker.py`; the one link is that its `board/trivia.txt` was made from `trivia.json` here. (`pi/update.sh` still skips the restart for changes under `mini/`; with the folder down to the pointer that rule no longer matters and can come out the next time that script is changed.)
- **The history below was put back from git on Dec 15, about 8:35 am (Andrew's yes).** Three commits that morning (`ac807f4` at 7:58, `62c6570` at 8:19, `5bbf935` at 8:22) had each replaced this file with a short version: 181,509 bytes down to about 1,500, then 2,900, then 4,700. The last two were called restores, and each ended with a line saying the history continued below when it did not. From "THE KARAOKE PC SYSTEM MOVED" down, this is the text as of commit `1243431` (12:37 am Dec 15), 1,046 lines, unchanged except two lines: the old Dec 13 heading no longer says "read this first", and the Dec 14 Ticker Mini entry points up here. **Whoever edits this file: add lines at the top and leave the rest alone. Never write the whole file out again from memory.** Check after a change: it should be over 180,000 bytes (`wc -c HANDOFF.md`).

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

## WHERE THINGS STAND (Dec 13, 2:45 pm) -- earlier entries, newest first
- **App (12:40 am Dec 15): Karaoke Go's trivia shows ⚙️ Game options.** Andrew's screenshot of Karaoke Go's admin page: only Trivia / Kids, "add the genre and teams round and difficult". They were there all along, hidden by `body.simple #gameOpts` (Karaoke Go has no Simple/Everything switch). index.html: `body.standin #gameOpts { display:block !important }` and it starts open on a stand-in. Ticker unchanged. Also this night: Chill never splits (`row_plan()` returns None when `ctl.chill`), standings skip a league out of season (`STANDINGS_SEASON`, college football Sep 1 to Dec 10) and use season records, and a new Extra `fbweek` "This week's football" (`fetch_football_week()`).
- **App (the speaker chat, 8:30 pm Dec 14): "🔀 Karaoke PC sound comes out of", an HDMI / 3.5 mm switch on the Music tab.** Andrew: "Build an 3.5 and hdmi sounds changer on music tab." index.html only: `#outBox` above the Sound tune card, shown in Karaoke PC and Jukebox modes on the ticker's app (a PC on its own already has the same buttons in "This PC's own volume"). `outPaint(audio)` draws the PC's outputs from the same `pc_audio` answer the sound tune reads; a tap sends `{action: "pc_audio", device}` (the PC's `/api/audio`, barkaoke 120+). The line under it says what each choice needs (HDMI: TV on the PC's input; 3.5 mm: plays over whatever the TV shows), and when no HDMI output is listed it says why: **the setup guide had him DISABLE the HDMI sound device in Windows, so it has to be enabled there first** (Sound settings > More sound settings > Playback > right-click > Enable). Tested in the sim with a made-up two-output answer (barkaoke `tools/tune-test/test_out.py`, saved there but not yet pushed): both buttons, the tick moves, no script errors. Not tested: the real PC. **Why he wants it (tonight's talk, nothing bought yet):** there is hiss ("white noise") in the speakers, because the Pyle has to be turned up for the mics and its mic input amplifies the noise. Advice given: mic knobs on the receiver up, PC volume 85-100%, Pyle down; test = pull the PC's cable out of the receiver with nothing playing (hiss stays = receiver/amp, drops = PC jack, then a ground loop isolator). His idea, judged good: TV sound by OPTICAL into a converter, then into the mic receiver's extra input, so the Pyle stays on Mic; since the PC must still play music while the TV shows the game, both would go through a small 2-4 channel mixer into that input (never a plain Y-cable). The Pyle plays one input at a time, so HDMI-only can't carry karaoke with mics.
- **NEW, separate thing (Dec 14, 7:50 pm): TICKER MINI, small gift tickers, lives in `mini/`.** Andrew: "Want to make 1 or 2 panel tickers for friends.. No Music, No games just trivia, weather and sports." Not for sale. Hardware he chose: Pimoroni Interstate 75 W (RP2350, PIM727, ordered from Micro Center, not arrived) + two Waveshare 64x64 P2 panels side by side (128x64), wood frame, panel-mount USB-C. It is its own MicroPython program and shares no code with `ticker.py`; nothing in `mini/` runs on the Pi. v1.0 is written: sports (featured game + bottom strip, "my teams", score alerts, ESPN logos with a switch), weather, trivia, Mix, a phone page served by the board, first-time Wi-Fi setup, a 5-minute panel test. **Tested on a desk computer only** (`mini/test/run.sh`, all five stages pass); **nothing has run on the real board yet**, and whether these panels light on this board is still the open risk. (Dec 15: being moved to its own repository; see the Ticker Mini entry at the top of this file. `mini/NOTES.md` is now `mini/HANDOFF.md`, and pushes that only touch `mini/` no longer restart the bar ticker.)
- **App + ticker (the speaker chat, a third chat on Andrew's phone, 7:55 pm Dec 14): a "🎚️ Sound tune" card for the karaoke PC's new equalizer (barkaoke 124). The full story, the front speaker's static and the capacitors he ordered, is in barkaoke's HANDOFF.md under "Version 124": read it there.** Short version: the small Polk speaker under the TV (tied into the right speaker on the Pyle amp) breaks up when the karaoke is loud; the hardware fix is capacitors in its red wire (ordered, not in yet; he unplugged that speaker meanwhile); and he asked for an equalizer on the PC with the settings worked out for him. index.html: `#tuneBox`, a fold-down card in the Music tab right under the volume cards, shown with the Karaoke PC controls and always on a PC running on its own: On / Off (plain), Bass / Voice / Treble a dB a tap (sent when the tapping stops), the rumble cut (Off, 60, 80, 100, 120), "↩️ Back to the settings worked out for the bar", and a line saying what it does and doesn't cover (`tunePaint`, `tuneGo`, `window.tuneFollow(mode)` called next to `volFollow`). It reads and writes through the existing `pc_audio` action; ticker.py only lets `eq` through to the PC's `/api/audio`. A karaoke PC older than 124 answers without `eq`: the card says it needs the PC's update and greys out. Tested in the sim against the real player (barkaoke's `tools/tune-test/test_app.py`): every button, the limits (bass stops at +6), no script errors, phone size. Not tested: the real ticker and PC.
- **Guest page + ticker (first chat, 12:15 pm Dec 14): a TAYLOR SWIFT list, and the lists shown as a grid.** Andrew: "On the guest app, I need a Taylor Swift genre same as like Basement top 10 and US top 100 and then start going through all Taylor Swift songs", then "instead of a scroll all of them, can you put them like in a group so you can kind of see them all right there ... and then the songs go below it". play.html: `IDEAS.taylor` ("✨ Taylor Swift", 249 songs: the 55 best-known first, then album by album from the debut to The Life of a Showgirl, plain titles without "(Taylor's Version)"), third in `TABS.karaoke` and in `TABS.jukebox`; `#sgTabs` is now a 3-across grid (all 12 lists in sight, no sideways sliding; the songs and their Next/Back pages under it as before). ticker.py: `page_list(key)` reads one list out of play.html; `guest_lists()` is unchanged (still 151, Taylor is NOT in it: it would fill every batch); `taylor_batch(n)` hands the PC up to 200 a batch until the list has been through once (`pikaraoke.json` `taylor_given`), then 20 a batch round and round so misses get another go; `prep_popular()` puts it ahead of the Spotify / chart / artist wells. The whole list was also sent to the basement PC by hand at 12:15 (`/api/prep`), so it starts now instead of at the 2 pm batch. Tested: the list parser (249, odd titles like "Wi$h Li$t" and "...Ready for It?" intact), batch sizes (200, 49, then 20s; little room first), the page in the sim at phone size (4 rows x 3, Taylor tab pages 10 then 20, no script errors). Karaoke Go and a PC standing in get the new page with the next PC version (they serve their own copy).
- **App + ticker (first chat, 12:10 am Dec 15): the Music tab's picker IS the Home tab's "Music tonight".** Andrew: "Can this be simplified now with new mixer that matches home tab ... not sure if it all working or if they work together". `#spMode` now has the same six tiles (Karaoke on the TV, Karaoke on the ticker, Jukebox on the PC, Jukebox on the TV, Bluetooth, No music; `data-sc`) and a tap clicks the matching `#scenes` button, so both tabs run one piece of code and light the same tile (lit from mode / `juke_on` / `pikaraoke.where`). The separate "Jukebox plays on TV / PC" choice and the Karaoke on TV / Game on TV / Karaoke controls row are hidden (the tiles do it). New action `pc_out {"kind": "hdmi"|"jack"}` picks the karaoke PC's output of that kind: Karaoke on the TV -> HDMI; Karaoke on the ticker and Jukebox on the PC -> the jack (the TV is on the game, so HDMI sound would go nowhere). The output box stays as a manual override. Karaoke Go doesn't show this picker (stand-in). Sim: each tile sends the right calls and lights up, no script errors. KNOWN BROKEN, not fixed: the Fire TV link, "Couldn't reach the TV: failed to connect to '192.168.4.29:5555': No route to host" (his screenshot) — so the TV input switch in these tiles does nothing until the Fire TV's address / ADB debugging is sorted.
- **Ticker (first chat, 12:00 am Dec 15): "Last night" is only last night.** Andrew: "Last night score but shows lions and games this last week. Different name or another category?" ESPN's NFL / college football scoreboard answers `?dates=<yesterday>` with that whole week, so `fetch_last_night()` showed every game of the week. Now it keeps only games whose `start` falls from 6 am yesterday to 6 am today (local). Also Dec 14 11:50 pm, on the live ticker: stocks were switched off in the settings (`stocks_on` false, quotes fine) and were turned back on; "DOW" (Dow Inc.) in his list was swapped for ^DJI (Dow Jones) at his OK. He said yes to a week's view: built as the "📅 My teams' last game" extra (`myweek`): `fetch_my_week()` asks each league that has one of his teams for the last 7 days (`?dates=YYYYMMDD-YYYYMMDD`, one call a league, refreshed with Last night every 30 min), keeps finals with one of his teams, the newest per team, newest first; shown with `results_frame` as "MY TEAMS · LAST GAME" (up to 2 screens). In `EXTRAS` and the app's extras lists; switched on once for existing settings (`myweek_added`), stays off if he turns it off. Tested with made-up scoreboards (Lions' latest of two games, Pistons' latest, another team's game left out), the frame drawn, and the switch-on / turn-off / restart path.
- **App + ticker (first chat, 12:00 am Dec 15): THE AMP SWITCH STAYS ON STEREO.** Andrew: "No mic now only stereo for everything." Everything (TV, karaoke PC, mics) comes into the Pyle's STEREO input now (see the speaker chat's notes), so the app no longer tells him to set the switch to MIC / INPUT: `#ampNote` shows only for Bluetooth ("Set the amp switch to BT ... back on STEREO afterwards"); the Home tab and Music tab toasts lost their amp lines; ticker.py's "Karaoke is up ... Set the amp switch to MIC" note is just "Karaoke is up: <song>." Any new message must not mention MIC or INPUT.
- **App (first chat, 11:55 pm Dec 14): the Karaoke PC volume box only shows when its sound goes out the 3.5 mm jack.** Andrew: "If karaoke and 3.5 give pc volume on music tab otherwise I think tv will take care of it". `outPaint()` (the HDMI / 3.5 mm switch, from the pc_audio answer) sets `window.pcOut` to the output in use; `volShow()` hides `#volBox` in karaoke mode when that is "hdmi" (the TV's remote does the volume then), shows it for the jack; jukebox, TV-sound mode and a PC on its own (stand-in) unchanged. Sim with a stand-in answer: HDMI -> hidden, tap 3.5 mm -> "🖥️ Karaoke PC volume" shows, no script errors.
- **App (first chat, 11:45 pm Dec 14): two karaoke tiles on the Home tab.** Andrew: "to make it easy for home tab. Adding karaoke PC on TV and another one for karaoke PC audio and ticker". "🎵 Music tonight": `pikaraoke` is now "🎤 Karaoke on the TV" (mode pikaraoke, `pk_where` both, `tv_test` pc = TV switched to the karaoke PC) and new `karatick` "🎙️ Karaoke on the ticker" (mode pikaraoke, `pk_where` ticker, `tv_test` home = TV stays on the game, PC sound through the amp on MIC, words on the LEDs). `musicScene()` lights `karatick` when `pikaraoke.where` is "ticker"; a sports scene picked during either sends words back to `tv` as before. No music no longer spans the row (6 tiles, 3 rows). Sim: both tiles send the right calls and light up, no script errors. The TV switch needs the Fire TV link (it showed "Couldn't reach the TV" on Dec 13); if it fails the toast still says what to set.
- **App (first chat, 11:05 pm Dec 14): Karaoke Go's sound list.** Andrew's screenshot of Karaoke Go's admin page: "Sound comes out of" listed only "✅ 🎧 3.5 mm jack / speakers · Speakers (Intel SST Audio Device (WDM))" while the sound was really going out HDMI; also two volume sliders (37% and 40%). The old mini PC's Atom audio ("Intel SST") is one Windows output for both, so calling it "3.5 mm jack" was a wrong guess. Now (with barkaoke v125): Intel SST / Smart Sound outputs are labelled plain "🔊 Sound output"; outputs Windows knows but sees as unplugged are listed greyed with "Windows sees nothing plugged in here"; with only one usable output the note says there's nothing to switch and the sound goes wherever it's plugged in. The PC volume slider inside that box is hidden: the big box above already turns the PC's own volume (its hint says so on a stand-in).
- **Ticker (first chat, 7:25 pm Dec 14): default lead back to 0.** Andrew: "the tv is on point but ticker is like doing its own thing". Going back over the day: at noon Love Story (pc-timed, lead 0) was "spot on"; the "behind" after it was a pc-video song wrongly getting the old +1.5 s (fixed 12:40). So the real delay is small, and the 0.75 s (then 0.4 s) lead I added made it run ahead. `PC_LEAD = 0.0`. How the timing works, for the next chat: the TV page posts `v.currentTime` to the PC every 0.5 s, the PC extrapolates (`player_pos()`), the ticker asks `/now_playing` and extrapolates from when the answer arrived (`est = pos + (now - lastchg)`). What's left is the TV's own picture delay and the poll timing, a few tenths at most; the slider handles that.
- **App + ticker (first chat, 7:20 pm Dec 14): a slider for the LED words' timing; default lead 0.4 s.** Andrew, evening: the ticker is "now ahead" of the TV; asked for a slider. Found that the app's Early / Late buttons (`#pkSync`) were always hidden for PC-timed songs ("the karaoke PC does the timing"), so there was nothing to adjust with. New `#pkLed` box under the karaoke note, shown while words are on the LEDs and the ticker is driving them: "⏱️ Ticker words vs the TV", slider 🐢 Later ... Sooner 🐇 (-3 to +3 s, 0.1 s steps). Action `pk_offset {"sooner": v}` sets the value outright (`pc_offset = -v` for PC-timed songs, else `offset`); remembered in pikaraoke.json. `PC_LEAD` 0.75 -> 0.4 (used only until he moves the slider). Tried in the sim with a stand-in answer: shows, sends, label follows, no script errors.
- **App + ticker (first chat, 4:25 pm Dec 14): the big karaoke − / + now turn the karaoke PC's own volume.** Andrew agreed the computer's volume is the one knob to use. `volume("karaoke", ...)` now goes to the PC's `/api/audio` (Windows master volume, barkaoke v120+); the first time it works it sets the player's volume to 100% (`pk_vol` 100, `pikaraoke.json` `player_full`) and leaves it there. A PC without the sound controls falls back to the player's volume as before. App label "🖥️ Karaoke PC volume". Tested with a stand-in PC both ways.
- **Ticker (first chat, 12:45 pm Dec 14): the karaoke top line starts with the time left.** Andrew (photo of the LEDs showing "♪ □□ : TAYLOR S..."): "put the song count down on ticker so we know how much time's left ... instead of the boxes". `karaoke_frame()`: top line = "M:SS LEFT · TITLE · ARTIST" (from `KARAOKE.secs`, which the PC's `now_playing_duration` fills, minus `pos()`; left out when the length isn't known); characters the LED font can't draw (emoji, symbols) are dropped from title / artist / singer (`led`), which is where the boxes came from. Checked by drawing a frame with an emoji title in the sim.
- **Ticker (first chat, 12:30 pm Dec 14): LED words run 0.75 s ahead on songs the PC timed.** Andrew: TV words "spot on", the ticker "behind a second maybe a half a second ... pretty consistent so maybe you send ahead the words so it has time to process". Songs with `source` pc-timed / pc-screen used no hand timing at all (`off = 0`), so the delay from the PC's position reaching the Pi plus the LEDs drawing showed. Now `PiKaraoke.pc_offset()` (`pikaraoke.json` `pc_offset`, default `-PC_LEAD` = -0.75 s = words sooner) is used for those songs; the app's Early / Late (`pk_nudge`) moves `pc_offset` while such a song is on (and the old `offset` otherwise), and the app's shown value follows. 12:40 pm fix: Andrew said Love Story was spot on but the next song (Shania Twain, open mic) was off again: its words came from the PC with `source` "pc-video", which wasn't in the list, so the old `offset` (1.5) applied; live reading showed the ticker 1.3 s behind the PC (155.8 vs 157.1). `pc_timed()` is now any source starting "pc-". Not measured on the LEDs: 0.75 is the middle of his "half a second to a second"; tell him to tap Early/Late if it's still off.
- **App (first chat, 12:25 pm Dec 14): the open mic has a ✨ Taylor Swift chip** (`data-k="taylor"`, next to the hits chip; needs barkaoke v121 on the PC, which counts a sing-along as Taylor's when its title or channel says "Taylor Swift").
- **Reading, 12:05 pm Dec 14 (after the morning's trouble):** the ticker is on `9d1fa5d`, talking to the basement PC at 192.168.4.100 (`up: true`); the PC is on v120, every rebuilt song has its details back (`mend_left` 0), all 952 sing-alongs have a genre again, the spare copy of the list is fresh; `/api/audio` works on real Windows there ("2 - INSIGNIA-TV (AMD High Definition Audio Device)" = HDMI, "Headphones (Senary Audio)" = the jack and the one in use, volume 46; setting the same output and the same volume again returned no error). Andrew also said the LED words are "probably a second off of the TV": the app already has the fix under the song that's playing ("Words are: Early (wait) / Late (hurry)", 0.5 s a tap, `pk_nudge`; the saved offset was 1.5); asked him which way they're off.
- **Ticker (first chat, 10:30 am Dec 14): THE TICKER NEVER TAKES KARAOKE GO FOR THE KARAOKE PC.** Andrew, with Karaoke Go switched on at home: "It says can't reach PC karaoke but it's playing", then "we just did a bunch of work on the karaoke go that somehow ruined my ticker admin". Most likely cause (not seen live: the link to the basement PC was down at the time): the old mini PC still answers to the name `karaoke` on his network (Dec 13 the Pi resolved `karaoke.local` to 192.168.4.90, where nothing answered then), and `watch_name()` took "the first address where a player answers /now_playing". With Karaoke Go's player running that is Karaoke Go, so the ticker app drove the wrong box and said "can't reach" whenever that box was restarted. Fix: `PiKaraoke.is_home(ip, port)` = `/now_playing` answers AND `/api/info` has no `travel` (a plain PiKaraoke, 404 on `/api/info`, counts as home; "couldn't say" is not adopted); `watch_name()` tries the address in use first (no hopping), then the name's addresses, the saved one, `FALLBACK_IP`, and takes only a home PC; `poll()`'s once-a-minute `/api/info` look refuses a traveller at once (`not_home()`: drops that address, falls back to 192.168.4.100, wakes the look-up). An address typed as a number in the app is never second-guessed. Tested with a pretend home PC, a pretend Karaoke Go and a pretend PiKaraoke on three addresses, name look-up faked (7 situations, including the state the Pi is in now: the saved address is Karaoke Go's). If the two ever get mixed up again: set the karaoke PC's address by number in the app (Music, Karaoke PC settings), e.g. http://192.168.4.100:5555.
- **Pages (first chat, 10:10 am Dec 14): KARAOKE GO gets its own name, its own Top 10, an Admin tab behind a PIN, and the PC's sound controls.** Andrew, working on the travelling player: "anything that's karaoke go don't say basement top 10 ... say karaoke go top 10 and it only remembers the ones that were played on this"; "trivia and music up top ... center it or make them fit the whole length"; "add a third tab that is the admin tab that I can log into with the password"; "sometimes it will be playing from the 3.5 audio jack and sometimes it'll be HDMI". These are the pages a karaoke PC serves itself (`ticker.py --standin`); the real ticker's pages are unchanged.
  - **Who am I:** `standin_place()` asks the PC's player (`/api/info` -> `travel`, with `name` from travel.json since barkaoke v120) once a minute: a traveller is `{"name": "Karaoke Go", "traveller": True}`, anything else "Basement". `page_body()` writes it into both pages: `<body class="standin traveller" data-place="Karaoke Go">`. `PLACE` in play.html and index.html names the Top 10, "More faves", "Most requested", the open mic's "hits" chip and the app's title. The Top 10 was already separate: this copy's plays.json only holds what was played on that PC.
  - **Tabs:** play.html `.sw` is `grid-auto-flow:column; grid-auto-columns:1fr`, so the tabs that show share the whole width (two on a home PC standing in, three on Karaoke Go, three on the ticker as before); no wrapping.
  - **Admin (travellers only, `admin_gate()`):** play.html has a 🔒 Admin tab (`#swAdmin`, shown by `body.traveller`) and a PIN box; `POST /api/admin {"pin"}` sets a signed cookie (`adm`, 12 hours, HttpOnly) and the phone goes to `/`, the phone app. Without the cookie `GET /` answers 302 to `/play?admin=1`, and every POST is refused with 403 `{"admin": true}` except `/api/songs`, `/api/pickem` and the game's join / answer / team (so guests pick songs and play trivia, nothing else). `class Admin`: only a salted scramble of the PIN is in the code (`START`, the PIN Andrew chose on Dec 14: ask him, it is not written anywhere here on purpose because this repo is public); `{"pin", "new"}` changes it (kept scrambled in `admin.json` beside ticker.py on that PC, and every phone has to log in again); 5 wrong tries from one phone = 1 minute wait; `{"lock": true}` logs out. Forgotten PIN: delete `admin.json` on that PC. The app on a traveller shows "Karaoke Go admin" with ← Guest page, 🔒 Lock and "Change the admin PIN"; `kcall` sends a phone whose 12 hours are up back to the PIN box.
  - **The PC's sound:** action `pc_audio` passes `{device | volume | step | mute}` to the player's `/api/audio` (barkaoke v120). index.html `#pcAudio` (any stand-in): "This PC's own volume" (− / + 1 %, hold to repeat, slider) and "Sound comes out of" (one button per output Windows has plugged in: 📺 HDMI, 🎧 3.5 mm jack / speakers, Bluetooth, USB). `#volBox` (the karaoke volume) now shows on a stand-in too, without the TV switch; the amp-switch note and the "back to ticker" bar are hidden where they don't apply.
  - Tested here with the real player and the real `ticker.py --standin` side by side: as a traveller (doors: 302 without the PIN, 403 for a guest's volume / settings / game-host calls, 200 for a guest's songs and trivia join, wrong PIN, right PIN, lock, the 5-tries wait), the PIN keeper on its own (cookie forged / altered / expired, PIN change, restart, admin.json deleted), a phone-size walk-through with screenshots (tabs, Karaoke Go Top 10, PIN box, admin page, output switch and volume against a pretend Windows answer), then the same PC as a home PC standing in (no PIN, two full-width tabs, "Basement") and the ordinary ticker (unchanged, no gate). NOT tested: on the real Karaoke Go, and the sound switch on real Windows (see barkaoke HANDOFF v120).
- **ticker.py on the karaoke PC (first chat, 9:25 am Dec 14): no more black window + taskbar flashing on the TV.** Andrew: "things happening in the background and then it pops up like the window bar below and a screen and then it hides it real quick". Cause: on the PC this file runs as the Spotify words engine (and the stand-in) under pythonw in the logged-in desktop; the engine had "No mic plugged in" (`http://localhost:5557/engine/state`), so `Mic.run()` ran `ffmpeg -list_devices` every 10 s through `subprocess.run` with no hidden-window flag: a console window in front of the kiosk page every 10 seconds. Fix: right after the imports, on Windows only, `subprocess.Popen.__init__` is wrapped so every child gets `CREATE_NO_WINDOW` (0x08000000, OR-ed into any flags given); nothing changes on the Pi. The PC takes this file at its next version (barkaoke v117/118). Checked with stand-ins for both systems; not yet confirmed on the TV. (The word finder and the 15-minute sync run as SYSTEM, out of sight; the player's own calls already hid their windows.)
- **Ticker (first chat, 8:45 am Dec 14): song-loading batches no longer lose their turn to the open mic.** Andrew: "Are we still loading music??" The PC's player.log showed batches at 4:54 am and 9:58 am Dec 13, then nothing until 4:13 am Dec 14: 2 pm was skipped because the ticker couldn't reach the PC then (the karaoke.local problem), 7 pm and 11 pm because `pc_singing()` counted the open mic's song as someone singing. Now: `pc_singing()` ignores a `now` with `open_mic` (a guest's song playing or waiting still counts); `prep_loop()` makes a missed time up (nobody singing and the last batch over 5 h old -> send, checked every 10 min), never sends within 3.5 h of the last one, never while the PC says a batch is still running (`pc_prep_running()`, `/api/info` prep.running), and keeps when the last one went out in pikaraoke.json `prep_at` so restarts don't repeat or forget one. First run after this update has no `prep_at`, so one batch goes out about 10 minutes after the ticker restarts (that also makes up for the 4:13 am batch, which crashed on the PC: barkaoke v116). Tested with made-up situations (11 cases: open mic, guest singing, guest waiting, restart, PC busy, PC unreachable, first run). Also `pc_update_due()`: no batch while a newer karaoke PC version is out than the one it runs (ticker reads `pc-version.txt` from GitHub and the PC's `/api/info` version); the PC would restart for the update within 15 minutes and throw the batch away.
- **App + ticker (first chat, 8:30 am Dec 14): open mic "🏠 Basement hits".** Andrew: "add to the genre basement played hits as well". `Plays.hits(n=75, least=30)`: the most-played songs from plays.json (copies merged, hidden ones left out) that played at least twice or that somebody asked for; one-offs (mostly the jukebox's random picks) only top the list up to 30. `PiKaraoke.push_hits()` posts it to the PC's `/api/open_mic` in the background every 10 minutes while our player is up (from `poll()`), and the app's `om` action now always posts it too. App: new chip 🏠 Basement hits (multi-select with the genres); note "Not enough of those on the karaoke PC yet, so it's playing anything for now" when the PC says `few`. Needs barkaoke v115 on the PC (older versions ignore the list and the chip does nothing). 9:05 am: the PC (v116) still showed 0 hits because `poll()` only runs in karaoke mode, so `prep_loop()` now calls `push_hits()` every 10 minutes too, whatever the music mode. Tested: `Plays.hits()` with made-up counts; a practice ticker to a practice player end to end; app screenshot.
- **App + ticker (first chat, 11:40 pm Dec 13): open mic genres.** Action `om` ({on}, {genres: [...]}, or nothing = read) → karaoke PC `/api/open_mic` (barkaoke v114). Music tab, karaoke section: `#omBox` (🎲 Open mic switch, chips Random / Today's country / Country / Rock / Rap / Pop / R&B, several at once, counts per genre, "still sorting N of M"). Loaded when Karaoke mode shows, then every minute. See barkaoke HANDOFF v114. 11:40 pm: while the PC was still on 113 the chips did nothing (Andrew: "nothing highlights"), so the app now greys them out with "The karaoke PC needs its update first" when the PC doesn't answer `/api/open_mic` (8f2c775). 11:50 pm: PC on 114, genres working live.
- **App + ticker (first chat, 10:45 pm Dec 13): volume moves 1 % a tap** (Andrew: "by 1 % and not five"). − / + = 1 %, hold to keep going (every 90 ms after 0.45 s; the number moves on the phone at once and the level is sent 0.35 s after you stop); slider step 1; ticker `volume()` no longer rounds to 5 and Spotify steps 1; TV = one key press a tap (hold repeats every 0.4 s). Tested in the sim with a stand-in answer: 3 taps 80→83, a 1.5 s hold to 95, no errors.
- **App (first chat, 10:40 pm Dec 13): Music tab de-duplicated.** Andrew: "a lot of duplication on this tab now". The 🎤/🎵/📺 picker on the volume box is gone (it repeated the Jukebox/Karaoke tiles): `#volBox` now sits under the music choice + amp note, follows the mode by itself ("🎤 Karaoke volume" / "🎵 Spotify volume"), with one small `#volSw` "📺 TV sound instead" / "🎵 Back to the music"; hidden in Bluetooth mode. The old karaoke slider (`#pkVol`, in the karaoke controls) is hidden (display:none, kept for its code). Sim screenshot OK, no script errors.
- **App + ticker (first chat, 9:50 pm Dec 13): one big volume control on the Music tab.** Andrew: "make it easier to turn up and down the sound ... set the Pyle and use my phone". `#volBox` at the top of the Music card (shows in the simple view too): pick 🎤 Karaoke / 🎵 Spotify / 📺 TV (follows the music mode until he picks one), big − / + (10 a tap) and a slider. Ticker: action `vol` {what, step, level} → `volume()`: karaoke = the PC player (same as `pk_vol`, level from `PIKARAOKE.cfg["vol"]`), spotify = Web API `PUT /me/player/volume` on the playing device (says so if the device doesn't support it), tv = `tv_volume()` sends ADB volume key 3x (no level known; needs the Fire TV ADB link, which was failing earlier: "Couldn't reach the TV"). Bluetooth mode: hint to use the phone's own buttons. Sim + Playwright: no script errors, screenshot OK; not tried on the real PC/TV/Spotify. Whether the TV's headphone jack follows the TV volume is untested.
- **App (first chat, 5:20 pm Dec 13): TV buttons are icon tiles + 🎛️ Karaoke controls.** Andrew asked for a button next to "Show karaoke PC on the TV" / "Back to the game", more icon based. Music card `#tvBtns` is now `.tvRow` with `.tvI` tiles: 📺 Karaoke on TV (`#tvTestPc`), 🏈 Game on TV (`#tvTestHome`), 🎛️ Karaoke controls (`#pkJump`: switches to the full view if needed and scrolls to `#pkNow`, else `#pkBox`; toast if Karaoke isn't picked). Screenshot-checked in the sim, no script errors. Note: his screenshot showed "Couldn't reach the TV: failed to connect to..." (Fire TV control), not looked into.
- **Ticker (first chat, 4 pm Dec 13): reach the karaoke PC by number, not only by name.** Andrew: "why doesn't it continue to play sing along if nothing is in the queue". The open mic played twice (3:07, 3:08 pm) then stopped, because the ticker's `/api/karaoke` said `"up": false, "err": "Can't reach the karaoke PC at http://karaoke.local:5555"` -- the Pi's name lookup for `karaoke.local` keeps failing, so it stopped asking `/now_playing?from=ticker` and the open mic (needs the ticker asking within 30 s) ended. Same cause as the LED words dropping. Fix: `PiKaraoke.named()` = the address as set; `base()` now swaps the name for the number found by a background lookup every 2 min (`watch_name()`), saved as `cfg["ip"]` in pikaraoke.json, kept when a lookup fails; if the name never worked, `FALLBACK_IP = 192.168.4.100`. Status shows `url` (as set) and `addr` (what's used). Setting a new address clears the saved number. UPDATE 3:25 pm: live check showed the name gives **192.168.4.90**, where nothing answers (player is at .100), so the first version made it worse. Now `watch_name()` tries every number the name gives, then the saved one, then 192.168.4.100, and keeps the first where `/now_playing` answers. If the PC's number ever changes while its name is also failing, set the address by number in the app (or reserve 192.168.4.100 for it in the router).
- **Ticker (first chat, 3:05 pm Dec 13), for the karaoke PC's new OPEN MIC (barkaoke version 111):** `PiKaraoke.poll()` now asks `/now_playing?from=ticker` (our player plays the open mic only while the ticker, or its stand-in, is asking, i.e. the mode is Karaoke PC); `pikaraoke_loop()` doesn't count an open-mic song (`n["open_mic"]`) for the Basement Top 10. Its words still go on the LEDs.
- **Ticker (first chat, 3:00 pm Dec 13): jukebox random music can be "this week's top" lists.** Andrew asked for Spotify ready-made lists (Top Country etc.). Spotify closed its own editorial playlists to new apps in Nov 2024, so `Spotify.CHARTS` reads Apple's weekly top-songs chart per style (country 6, pop 14, hip-hop 18, rock 21 + alternative 20) and finds each song on Spotify (`chart_uris`: random picks from the top 60, each match cached, the chart kept 6 hours, explicit ones skipped when Clean is on). New style keys `topcountry`, `toppop`, `tophiphop`, `toprock` in `FILL`; four new buttons under "Keep the music going" in the app. Tested with stand-ins only. He also asked to "force" Spotify's own music-video mode: the Web API has no control for it (Spotify: Settings > Content and display turns videos on; "Switch to video" in Now Playing; no API), so not built.
- **Ticker (a new chat from Andrew's phone, 2:45 pm Dec 13; Andrew: "If you have a game pinned to the top, I don't think it should be showing on the bottom as well"): A GAME ON THE TOP ROW NEVER SHOWS ON THE BOTTOM ROW AT THE SAME TIME.** The rule was only kept in two of the places the bottom row gets its games (the crawl under a held game, `build_split()`, and "Everything" on the bottom, `row_items("mix")`). It was missing where the bottom row is set to games (My teams / Live / Close / All games: `row_frame()` called `feed.held_games("bot")` as it was), which is what the **Game day** scene uses (`pin: "mine"`, `bot_src: "games"`, `bot_pin: "all"`), and around big moments (a game taken over onto the top row was still in the bottom row's list; with no top row on and "After the flash, show it on: Bottom row" the same game filled both rows). `tools/rows-test/rows_test.py` on the old code: 9 of 12 row setups put a game on both rows.
  - The change (`ticker.py` only): `Feed.held_games(which, skip=())` / `_held_games()` leave out the ids in `skip` BEFORE the best-ten cut, so the bottom row still shows a full ten (exact games picked for the bottom row: the picked ones minus the top row's). In `run_display()`, new `on_top(src)` gives the ids the top row is showing (held games, plus big moments when they share the top row, or the taken-over game when it has the top row to itself); the two-row draw passes them to `row_frame("bot", ..., skip)`, which uses them for a games row, for "Everything", and for a big moment that would land on the bottom row (if that game is on top already, the bottom row carries on with its own things). The 2-second list kept for the bottom row is thrown away as soon as the top row's games change.
  - If every game the bottom row would show is on top already (say Live games on both rows), it says **NO OTHER GAMES RIGHT NOW** in gray instead of repeating them. It does not swap in other games by itself: that row shows what was picked for it or says so, the same as an empty row always has.
  - "On the top row" means held there, also while the top row is taking turns and that game's page isn't the one showing.
  - Tested here: `tools/rows-test/rows_test.py` (the real `run_display` with the pretend panels, 12 setups, every frame checked): 0 of 12; `tools/rows-test/held_test.py` (the list itself, 30 pretend games): 11 of 11; the whole program in `--sim --demo` set to Game day, three frames looked at: MIN-DET / MSU-IOWA taking turns on top, only other games underneath. Cost: 0.06 + 0.17 ms a frame with 169 games (a frame is 40 ms). NOT seen on the real LEDs. The app's own preview (`index.html`) needed no change: it only draws the crawl under a held game, which already left those games out.
- **Ticker (first chat, 2:40 pm Dec 13). Two fixes in `ticker.py`.** (1) **"Words on LED not working" (Andrew, 2:23 pm).** Read `http://192.168.5.0/api/karaoke` once (he approved): `pikaraoke`: on true, up true, words true, where "both", source "pc-video", note "Words lined up to the video by the karaoke PC", but **`driving` false** with the song at 338 of 348 s. In `pikaraoke_loop()` the only way to that state is the "gone" branch: the PC didn't answer for over 15 s (or words were switched off), `driving` was dropped, and when the same song was seen again nothing loaded its words again (`k == key`, `pc_wait` False), so the LEDs stayed without words for the rest of the song. Now that branch also clears `key`, so the words load again as soon as the song is seen. NOT known: why the PC went unanswered (the link is `http://karaoke.local:5555`, a name lookup on every call; the player also restarts on each PC update: 107 at 12:53 pm). If it keeps happening, look there. The PC had the words (39 lines) and its firewall is open (firewall.txt: all five rules Any / LocalSubnet, network Private). (2) **The stand-in pages have still never started on Windows:** the PC's own test (`/api/standin?test=1`) shows `ValueError: Invalid format string` at `f"{datetime.now():%-I:%M}"`: "%-I" is Linux-only. New `tfmt()` (uses "%#I" on Windows) in all six places. The PC copies ticker.py at each update: barkaoke version 109 makes it take this one. Run the test again after it; more Windows-only stops may be behind this one. This matters for the travelling player and for trivia on the TV (versions 106-107), which both rely on these pages.
- **Phone pages (extra-effort chat, ~1:35 pm Dec 13; Andrew: "Add trivia to it as well", about the travelling karaoke player): TRIVIA WHEN THE KARAOKE PC SERVES THE PAGES ITSELF.** Nothing changes on the ticker: every change is behind `body.standin`, the class the pages get only from `ticker.py --standin` on a karaoke PC (checked by the styles: with the class off, the tabs, the "Name that tune" tile and the "on ticker" wording are as before). With it: `play.html` keeps its 🧠 Trivia button next to 🎵 Music (Pick'em stays hidden, it needs the ticker's scores) and a first-time guest still lands on Music; `index.html` shows the Trivia game card above the Music card (there are no tabs), without "Name that tune" (Spotify), saying "on the TV" where it said "on ticker". The game itself (`TriviaGame` in `ticker.py`) needed no change: it runs off the clock and already sends phones the question and choices. Where the questions show without LEDs: on the karaoke PC's TV, barkaoke PC version 107 (`tv.html`, see barkaoke's HANDOFF). The PC takes the new pages at its next update, which 107 triggers.
- **Ticker (first chat, 6:10 pm Dec 12, Andrew's "Yes"): THE OWNER'S OWN SPOTIFY MUSIC AS A SONG SOURCE.** `SPOTIFY_SCOPE` gains four read-only permissions (user-top-read, user-library-read, playlist-read-private, playlist-read-collaborative). They only apply after Andrew signs in to Spotify again: Music tab, new box "🎧 Get my music ready" -> "Allow it in Spotify (one tap)" (`#spLearn`, the same `spotify_login` action; shown while connected and `status().can_read` is false). `spotify_songs()` (read once a day): his most played songs (3 time ranges), liked songs (up to 2,000), every song on his playlists (up to 1,000 each; a playlist Spotify won't show is skipped), then the top ten of his most played artists; names cleaned by `spot_clean()` ("Dreams - 2004 Remaster" -> "Dreams"; live / remix / acoustic left out). `spotify_batch(n)` hands out the next unsent ones (`lib_sent` in the Spotify settings file). `prep_popular()` now takes 120 of his own first, then charts (40), then artists (60), each only what still fits under `PREP_MOST` 450. Tested with a stand-in for Spotify (63 songs through paging, a failing playlist, local files, an episode). NOT tested against real Spotify: he has to tap the button first. After he does: the ticker's log prints "spotify songs: N of the owner's own (P playlists, A artists)" at the next batch, and the app shows "N songs sent so far".
- **Ticker (first chat, 5:45 pm Dec 12; Andrew: "I want to fill up that hard drive and I will buy a second one").** At 5:23 pm the PC had 1,162 songs and 160 GB free; a song file is about 19 MB, so the drive holds roughly 4,000 more songs (both versions). The lists and five chart styles run dry in a day, so `prep_popular()` has two bigger wells now: (1) `chart_batch(60)`: ten chart styles (added r&b, dance, singer-songwriter, soundtrack, holiday), 200 deep each when Apple gives them (`chart_feed`, falls back to 100 / 50); (2) NEW `artist_batch(100)`: the best-known songs of artists the bar already plays (`artist_names()`: favorites, guest lists, charts sent), 10 artists a batch, 15 songs each, from Apple's catalog search (no key), other takes left out (`NOT_THE_SONG`), remembered in `artist_sent` / `artist_at`. `PREP_MOST` 300 -> 450 (the PC's own limit is raised to match in barkaoke version 104). Tested with stand-in answers only: Apple's site can't be reached from the chat's workspace, so the real answers' shape is from memory of that service. FIRST REAL RUN is the 7 pm batch: read the PC's `/api/info` `prep` (asked should be well over 300) and the ticker's log for "artist songs:" errors.
- **Version 100 (extra-effort chat, merged 8:38 am Dec 12): A WAY TO SEE, ON THE REAL PC, THAT IT CAN RUN WITHOUT THE TICKER.** Nobody has a PowerShell window on the PC from afar and `update.log` only holds "applying version N / done", so neither version 91's nor 99's firewall change could be confirmed, and the PC's own pages had crashed 174 times on Dec 11 before anyone saw it. Two small things:
  1. `barkaoke.py` `standin_test()`, at **`/api/standin?test=1`**: starts the PC's own copy of the phone pages on a spare port (8081) exactly as `standin_loop` would, waits up to 25 s for `/play` and `/` to answer, stops them, and returns `ok`, `secs`, `guest_page` / `app` (`bytes`, `music_only`), `why` when not ok, the last 12 lines the pages printed (`log`, also in `standin\standin-test.log`), `firewall` (the file below), `front_door`, `ticker_up`, `ticker`, `addresses`, `tv_code`. The ticker stays on and nothing guests use changes (the test pages only read from the player).
  2. `apply.ps1` writes `C:\ProgramData\karaoke\firewall.txt` after setting the rules: one line per rule found for the five names (port, network setting, from, on), or "NO RULE", plus what each network is set to and the time.
  - Tested here with the real player and the real `ticker.py`: healthy pages -> `ok` true in 1 s, both pages `music_only`; pages that crash at start (the Dec 11 font error, made on purpose) -> `ok` false, "the pages stopped by themselves (exit 1)", the error in `log`; pages not installed -> `installed` false; the plain `/api/standin` unchanged. `apply.ps1` and every other `*.ps1` pass `tools/ps-check.py` (new: a syntax check with the tree-sitter PowerShell grammar, with its two known false alarms; NOT PowerShell's own parser).
  - NOT tested: Windows (the firewall.txt lines are proofread only: `Get-NetFirewallAddressFilter` / `Get-NetFirewallPortFilter` per rule), and two tests at the same moment (the second should answer "a test is already running").
- **Version 99 (extra-effort chat, merged 8:29 am Dec 12; Andrew's yes to the firewall change at 8:15 am): THE KARAOKE PC CAN GO TO A FRIEND'S HOUSE.** Andrew, 8:10 am: "For my personal set up the ticker is fine to host everything, if I take the karaoke pc to a friend's I want to be able to work without ticker app." Nothing changes at home. Two things stood in the way away from home:
  1. `apply.ps1`: the firewall rules "Karaoke front door" (80) and "Karaoke stand-in apps" (8080) were Private/Domain only. Windows sets a new Wi-Fi to Public, so no phone could have reached the PC. They are now made with the other three at the top of the file: `-Profile Any -RemoteAddress LocalSubnet`, new rule first, old one removed after. (This is the firewall question left open since Dec 11: answered yes.)
  2. `barkaoke.py` `is_ticker(ip)` + `ticker_answers()`: the PC decided "the ticker is on" when ANYTHING answered on port 80 at 192.168.5.0 or ticker.local. On someone else's network (another eero uses the same range) a printer or TV can have that address: the PC then never took over and sent every guest to that device. Now the device must serve the ticker's own `/manifest.json` ("Bar Ticker"). A clear "something else" (a page, a 3xx/4xx) = not the ticker; can't tell (slow, cut off, 5xx) still counts as the ticker, as before. The check goes straight to the device (no Windows proxy) and is one tiny fixed page every 15 s, no side effects on the Pi.
  - Tested here (`tools/away-test/`: `device.py` is the pretend device; two extra addresses on the loopback): `is_ticker` against seven kinds of device (page, other JSON, 404, redirect to https, 401 -> not the ticker; 500, silent -> can't tell). The real `barkaoke.py` + the real `ticker.py --standin` with a pretend printer at the ticker's address: the PC takes over after 45 s, `/` and `/play` come from the PC (`<body class="standin">`), the TV's code points at the PC. The SAME run with version 98's player: `ticker_up` true forever, guests sent to `http://<printer>/play`. With a real ticker program at the address: front door sends to the ticker; stop it -> the PC takes over; start it -> hands back. `apply.ps1` syntax-checked with the tree-sitter PowerShell grammar (same one pre-existing false alarm as version 98, and it does catch a removed bracket).
  - NOT tested: Windows. PowerShell could not be run in the cloud workspace (running the downloaded `pwsh` was blocked by auto mode). **And the stand-in has STILL never been seen running on the real PC** (see the version 88 note below): that is the one thing between Andrew and a karaoke night at a friend's.
  - **FIRST CHAT, when you next read the PC, please write under this line.** You have no shell there and `update.log` keeps nothing apply.ps1 prints, so version 100 (next item) makes it readable: open **`http://localhost:5555/api/standin?test=1`** on the PC (or `http://karaoke.local:5555/api/standin?test=1` from the home network; it takes up to 25 s). Want: `ok` true; `guest_page` and `app` each with `music_only` true; `log` without a Traceback; `firewall`: one line per rule name, five names, each "network setting: Any | from: LocalSubnet | on: True" (a second line for 80 or 8080 saying "Private, Domain" = the old rule was not removed; "NO RULE" = it was never made), and the line "this PC's network '...' is set to ..."; `ticker_up` true and `ticker` 192.168.5.0 at home. Also the player's log: no "answers but it isn't the ticker" line at home.
  - For Andrew, the real test at home: unplug the ticker for two minutes, wait for the TV's code to work, scan it. Away from home: join the Wi-Fi on the PC, give it a minute (for the first 45 s the front door still points at the ticker), scan the TV's code; the remote app is the same address without `/play`. Song search and new songs need internet; the jukebox/Spotify side needs the ticker; with no gaming PC the karaoke PC times words itself.
- **THE MOVE TO ITS OWN REPOSITORY: DONE on Dec 12, about 9:10 am (extra-effort chat). The karaoke system lives in `callis11/barkaoke`; PC version 101 is the move itself, the same number in both places.** Andrew said YES at 8:08 am; he created the empty public repository himself at 8:57 am (this chat's GitHub connection cannot create one on his account: "403 Resource not accessible by integration", also with his "Create repositories: always allow"). **FIRST CHAT: read the top of `HANDOFF.md` in barkaoke ("Has the switch worked?") and write what the PC shows THERE.** In short: `update.log` should say "applying version 101", "sync.ps1 replaced: this PC now checks github.com/callis11/barkaoke for updates", "done"; `sync-before-move.ps1` and, 15 minutes later, `version-old-home.txt` should exist in `C:\ProgramData\karaoke`; no "error:" line after that. The 9 am song batch may have been cut off by this update's restart of the player (the ticker sends it again in the same hour if it wakes in time, else the 2 pm batch does the work).
  - **The whole move is a script: `tools/move-to-barkaoke/` (README.md there has the design, the procedure, the checks and what to do if it goes wrong).** `move.py new` builds the new repository from a full clone (history carried, addresses switched, PC version = current + 1); `move.py old` turns `karaoke-pc/` here into the hand-over. Whoever runs it: fetch main first, it takes the PC version from main, so it can be run after more karaoke commits land here.
  - In short: bar-ticker's `apply.ps1` becomes a hand-over that runs the new home's `apply.ps1` only after PowerShell's own parser on the PC accepts it (else it errors and the PC stays as it is, retrying every 15 min); the new home's `apply.ps1` installs a new `sync.ps1` (parser-checked, old one kept) that checks the new home, keeps everything `apply.ps1` prints in `update.log`, and still watches this repository's `karaoke-pc/pc-version.txt` as a safety net; the gaming PC's helper follows by itself through a frozen `fastvoice.py` left here; the old setup lines become one-line forwarders. The phone pages and `ticker.py` stay here and stay shared.
  - Tested Dec 12 on scratch copies of the real repository: both halves of `move.py` (163 commits of history; player, word finder, slow tool and TV page byte for byte unchanged); the helper following the move in five cases with the real program. NOT tested: PowerShell actually running (blocked in the cloud workspace), so the three scripts are proofread and syntax-checked only.
  - **After the move, from Andrew (8:12-8:18 am): he wants the code PRIVATE and will pay for GitHub Pro "to get code private but keep sites going."** Looked up: GitHub Free serves Pages from public repositories only, Pro also from private ones, and the site itself stays public either way (only the code is hidden). Claude needs no new connector: private repositories go through the same GitHub connection, the Claude GitHub app just has to be allowed to see them (there are reports of private repositories on personal accounts not showing up, so try one first). It is a separate job AFTER the move: the karaoke PC, the gaming PC and the Pi all download without a login today, so each needs a read-only key first (Andrew types it himself; send it only to `raw.githubusercontent.com/callis11/`), then test with barkaoke made private for a few minutes (it can be flipped back), then the rest. `ticker.py` also reads `alerts/alerts.ticker` by its raw address and the Spotify return page is `callis11.github.io/bar-ticker/spotify.html`. Do not make anything private before that.
- **Version 97 (first chat, 8:20 am Dec 12): THE BATCHES HAVE NEVER FETCHED KARAOKE VERSIONS SINCE ONE ODD UPLOAD CAME IN, fixed.** The 4 am batch ran (`prep`: at 04:04, asked 270, queued 179, done 540, 17 missed; "prep: 179 downloads lined up from 270 songs, 17 not found" at 4:42; all 179 arrived by 4:50 am, one failed: "VALHALLA CALLING"; downloads flowing, no emoji crash). Library 469 -> **648** songs, but ALL 179 were sing-alongs: karaoke versions stayed at 270. Cause: the library has a karaoke upload titled "Karaoke | Pour Me A Drink Post Malone with backing vocals ..."; `song_name()` took the part before the "|" ("Karaoke"), stripped that word and returned "", and `have_song()` tests "is one name inside the other", which is true for "" against every song. So `have_song(x, "karaoke")` was True for everything: `prep()` skipped every karaoke version, and so did the twin fetch at line ~760 (the karaoke version fetched for a new sing-along). Fix in `barkaoke.py`: `song_name()` uses the first "|" part that says anything; `have_song()` ignores titles that boil down to under 2 letters. Tested on a made-up library. NOT seen on the PC: the 9 am batch (or 2 pm) should now queue karaoke versions for the ~180 new songs; read `prep.queued` and `kinds.karaoke`.
  Missed at 4 am (all sing-alongs, none found that passed the picker): Love Shack, Mr. Brightside, Your Man, Since U Been Gone, Hallelujah (Jeff Buckley), Crazy Rap, Still Into You, Gunpowder & Lead, Baby It's Cold Outside (Buble), Summer of '69, Every Morning, Never Said Goodbye, Our Turn To Learn, All the Way (BigXthaPlug), plus three junk entries that came from play history (a Voice contestant clip, a fan upload, "I Remember Everything Official Audio" as a title). **Looked, and fixed in version 98 (8:35 am):** searched on the PC: "Mr. Brightside (Official Music Video)" is on the channel "TheKillersMusic" and "Love Shack" on "RHINO", neither counted as trusted; "Summer of '69" is posted as "Summer Of 69" and the batch's word test kept the apostrophe. `trusted_channel()` now also trusts the artist's name with a word stuck on (music, tv, band, official ...: `OWN_TAILS`) and a channel whose whole name is a record label (`LABELS`); the batch compares words without apostrophes. Tested on 20 channel names (fan / lyrics channels and "Island Life Vlogs" stay untrusted). Not seen on the PC.
- **Version 96 (extra-effort chat, merged ~3:15 am Dec 12 on Andrew's "merge and push without asking"): FAILING SING-ALONGS GET THE WORDS OF ANOTHER VERSION, PLACED BY THEIR OWN SINGING. The job in `TASK-borrow-words.md` is built and on main. NOT yet seen on the real PC. Full notes: item 26 below ("Done" list). FIRST CHAT, when you next read the PC, please write under this line:**
  1. PC version (96?) and any Traceback or "borrowing words:" error line in the word finder's log.
  2. `/status?grades=1` -> `voice.borrow`: `fixed`, `from`, `improved`, `left`, and the whole `couldnt` list (each has `why`, with the song's "% of its lines sure"; the bar to pass is 85).
  3. The log lines "borrowing words, try N", "FIXED with borrowed words", "has words now, not proven on time", "couldn't fix it with borrowed words" for the 24 failing songs, especially the two with no words (In The Air Tonight HD Upgrade, Nine Ball Country Music).
  **ANSWERS, read by the first chat at 8:00 am Dec 12:**
  1. PC version **96** (applied 3:07-3:08 am). The only Tracebacks since are 3 x "ConnectionAbortedError 10053" (a client hanging up). No "borrowing words:" error line.
  2. `voice.borrow`: on true, **fixed 23**, from {"own": 15, "lyrics site": 5, "copy": 2, "captions": 1}, improved 3, left 0, bar 85. `couldnt` (23): has words now but under the bar: In The Air Tonight HD Upgrade (copy, 81%), Jolene (lyrics site, 81%), Shout Pt. 1 Mono (lyrics site, 78%); found but not enough: Heartbreak Boots (captions 69%), WAP (own 78%), Ain't It Fun (own 82%), Levitating (own 83%); none fits: Choosin' Texas Behind The Scenes (38%), the 1 Hour I Remember Everything (27%), Act-a-Fool (15%, 4 sets), I Remember Everything Official Audio (0%), McArthur (24%), I Can't Love You Anymore (37%), Nine Ball Country Music (copy, 0%), Tennessee Whiskey ft Snoop Dogg (29%), Tequila on Ed Sullivan (50%), At Last (33%), Push It Re-Recorded (62%, 4 sets), I Hope (26%, 4 sets); no other version with words: HUNTR/X Golden, 40 Years of I Love Rock 'n' Roll, Carly Rae Jepsen Vevo GO Shows, Olivia Dean So Easy Live Lounge (and "Man I Need" Live Lounge in the log).
  3. Of the first chat's 24 (3:09-3:35 am): FIXED 13: RAYE Joy, Ring of Fire (lyrics site, 15 lines not sung here left out), All Summer Long, Plush, Country Roads, Last Night, Something In The Orange (32 lines, 1.0 sure), Somethin' 'Bout A Woman (lyrics site), I'm Gonna Love You (copy: its karaoke version), Spin You Around, Darlin', Choosin' Texas Official Video (copy), Heartbreak Warfare (lyrics site). Words now, not proven: In The Air Tonight HD Upgrade (copy of the 2016 Remaster, 31 lines, 0.806), Jolene. Couldn't: the rest listed in 2; **Nine Ball (Official Audio) Country Music: "only 0 of its 25 lines are sung in this video"** with the good copy's words, so that upload is probably not the song (or has no singing): one for Wrong version. A second pass at 7:02-7:25 am on the 4 am batch's new songs fixed 10 more (Wonderwall, Ain't No Mountain High Enough, Como La Flor, Margaritaville with JJ Watt (captions of another upload), Endless Love, A Holly Jolly Christmas, Home Sweet Home, Shine, Stand By Your Man 1975, And I Love You So).
  Report cards at 8:00 am: 641 songs; A 3, B 343, C 111, D 172, F 12; sing-alongs **354 of 377 OK** (was 175 of 199), karaoke versions 258 of 264. Fast timing done 371, left 0, failed 0, 41 s a song; `fixable` empty; helper off.
  4. Sing-alongs OK before and after (it was 175 of 199). It must not go DOWN; no passing song is touched by design.
  5. How long a try takes on the karaoke PC (the "(N s)" at the end of each line).
  If most misses sit between 70 and 85% sure, the bar can be lowered without a new version: `wordfinder.json` `"borrow_ok": {"sure": 0.8}` (measured: the 0.80-0.85 band had 85% of lines on time, worst song 70%).
- **Andrew, 2:14-2:21 am Dec 12: the karaoke PC "has turned into its own thing ... should be able to live on its own ... the arcade PC is special to my setup, not everybody's ... I want my setup all integrated but also [the karaoke system] living on its own." NOT started. A plan was put to him at 3:15 am (new repo for the karaoke system; the PC's updater moved over in two safe steps; the phone remote and guest page served by the PC itself, with the ticker and the gaming-PC helper as optional add-ons; a separate chat/Project). Wait for his yes before moving anything: the PC and the ticker both update themselves from this repo.**
- **Andrew, 2:32 am: "Nine Ball was great earlier today with the music video, a little behind and some off on lyric breaks, but overall singable."** That is the voice-timed copy (DG3pGOvbIqc). "A little behind": lines are shown 0.15 s before they're sung (`voice_lead`); showing them earlier is one number, not changed. "Off on lyric breaks": the first line after an instrumental break; the loose placement (item 26) handles breaks better on the test songs, but it is only used on failing songs for now.
- **(DONE, version 96, see the first item.) The brief was: EXTRA-EFFORT CHAT: YOUR JOB IS IN `TASK-borrow-words.md` (written 2:10 am Dec 12).** Fix the 24 sing-alongs that still fail by taking the words from another version of the song and letting fast voice timing place them on our video. You own `wordfinder.py`, `fastvoice.py` and `voicealign.py` while you do it; the first chat stays out of them and reads the PC for you. Karaoke versions are out of scope (version 95: they play with their own words).
- **The 24 sing-alongs that still fail, read 2:05 am Dec 12 (PC on 95: karaoke versions OK 258 of 264, sing-alongs 175 of 199), and Andrew's idea for them: "use a cover of the real song to get the words and then match the song". NOT built.** Four kinds:
  (a) NO WORDS, 2: Phil Collins "In The Air Tonight" (Official Music Video HD Upgrade), Zach Bryan "Nine Ball (Official Audio) Country Music". Both have ANOTHER COPY IN THE LIBRARY with good words (the 2016 Remaster; "Zach Bryan - Nine Ball").
  (b) TIMING GOOD, WORDS POOR (on_time A, words D, via voice: the words were written down by listening), 3: "Somethin' 'Bout A Woman", Cody Johnson "I'm Gonna Love You", John Mayer "Heartbreak Warfare".
  (c) THE VIDEO ISN'T THE RECORD'S LENGTH, so lyric-site times can't fit, 7: Ring of Fire (-28 s), Take Me Home Country Roads (-24), Act-a-Fool (-69), Heartbreak Boots (+42), Chase Matthew "Darlin'" (+280), Tennessee Whiskey ft Snoop Dogg (-18), the 1 Hour "I Remember Everything" (+3594).
  (d) RIGHT LENGTH, TIMING OFF and voice timing didn't settle it, 9: Jolene (0 of 6 parts), Kid Rock "All Summer Long" (4/7), "Last Night" (2/5), STP "Plush" (2/9), "Something In The Orange" (2/7), RAYE "Joy" (4/9), "Spin You Around" (1/7), HARDY "McArthur" (0/8), "I Remember Everything" Official Audio (unclear 0/8). Plus 3 "not checked" yet (Been By Now Official Video, I Can't Love You Anymore, Choosin' Texas).
  Plan, in order: 1. BORROW THE WORDS FROM ANOTHER UPLOAD OF THE SAME SONG (first from the library, then a lyric video / cover / the karaoke version found by search): take only the TEXT, then let fast voice timing place it on this video's own singing. Fixes (a) and (b), and gives (c) words that don't depend on the record's length. 2. For (c) and (d), where the words are right but won't line up: try the album-audio upload as the sing-along (its length matches the lyric site exactly), or keep the video and trust voice timing over the lyric site when `len_diff` is big. 3. What's still failing after that goes on a short list in the app for Andrew's Wrong version button.
- **Ticker only, no PC version (first chat, 2:05 am Dec 12, Andrew: "minimize the wait between songs ... as many as possible pre-analyzed", only the few nobody thought of worked out on the spot).** The ticker already sent the PC a batch at 4 am and 2 pm (`prep_loop`); the button was never needed for that. Now: 4 am always, plus 9 am, 2 pm, 7 pm and 11 pm when no song is playing or in line on the PC (`pc_singing()`, was "not karaoke mode"). Bigger batches: favorites 45 -> 60, charts 20 -> 40 (with the 40 most-played and the 151 guest-list songs that is at most 291, under the 300 limit). `prep_popular()` returns 0 without using up a batch while the PC's last one is still running. Not tested beyond a syntax check; the first automatic batch with the guest lists is 4 am Dec 12: read `/api/info` -> `prep` and `player.log` ("prep: N downloads lined up from M songs, K not found") after it.
- **Version 95 (first chat, 1:55 am Dec 12, Andrew's decision): karaoke versions are "what's out there"; the work goes into sing-alongs.** Checked first: `tv.html` only draws OUR words over sing-alongs (`wordsFor`: `kind === "video"`); a karaoke version plays with its own built-in words and wipe. So `wordfinder.py` has a new `plays_fine(g, video)`: a sing-along must be `acceptable()`, a karaoke version is fine unless it has no words on it (`words` F). Used for: `push_until_ok` (no more "trying another upload" for a karaoke version just because the lyric site's line times are off its wipe; that fetched 100+ uploads on the night of Dec 11), the report cards' `ok` / `kinds` counts / `acceptable` total and so the guest page's "words checked" mark, and the review's better/same note. The letter grades are untouched and still say how well our copy lines up. `acceptable()` itself and every sing-along rule are unchanged. Tested: the rule on four cases only. NOT seen on the PC. Expect karaoke versions OK to jump from 62 of 264 to nearly all. The per-line-wipe idea below is shelved unless karaoke words on the LED ticker turn out to matter (Andrew was asked, didn't say).
- **Version 94 (first chat, 1:45 am Dec 12): THE PLAYER'S BACKGROUND DOWNLOADS DIED AT 10:01 PM Dec 11, fixed.** `player.log`: `UnicodeEncodeError: 'charmap' codec can't encode character '\U0001f3a4'` in `log("got", title)` (a karaoke upload whose title starts with a microphone emoji; the log file is opened in cp1252), raised again inside the download loop's own `except`, so "Thread-1 (loop)" ended. From then on nothing in the background was fetched: at 1:36 am `/api/info` showed `downloads_waiting` 111 and still 469 songs. Guests' own picks were not affected (second thread). Fix in `barkaoke.py`: `log()` never raises (stdout/stderr set to errors="replace", ASCII fallback), each pass of the download loop is wrapped so the thread can't end, `jobs.remove` guarded; `apply.ps1` opens player.log and engine.log as UTF-8. Tested here with a cp1252 log and an emoji title. The player restarts for 94, which drops the 111 queued alternates (they were "another upload" tries, see below); not re-requested.
- **What the overnight review did Dec 11 9:22 pm - Dec 12 1:36 am (read by the first chat; NOT changed).** `review`: looked 242, better 198, same 44, swapped 1. It re-read the karaoke versions start to finish and many came out LOWER: 23 "A -> D on time", 13 "A -> C", 14 "A -> B". Report cards went from karaoke versions 109 of 264 OK (11 pm) to **62 of 264** (1:36 am); overall A 2, B 217, C 88, D 148, F 8; sing-alongs unchanged at 175 of 199. Cause: the quick grade gives "on time" from how many lines agree with the screen (`agree` >= 5 -> A); the careful pass measures each line against its own color wipe (`check.line_err`), and for most of these the lyric site's line times are 0.3-1.3 s off this upload's wipe (14 caches read: line_err 0.14-1.34 on 7-24 lines, cover 0.71-1.0). So the lower grades look honest, not a bug. ONE looked wrong: "I'm A Little Crazy" got D from `line_err` 2.26 on only 2 lines (cover 0.29) while 14 lines agree; `grade()` only softens A to B on low cover and lets a D from 2 lines stand. For karaoke versions `careful_one()` takes the new result without comparing grades (the docstring says otherwise). Each D then asked for other uploads ("trying another upload", 102 times since 11 pm), which is where the 111 queued downloads came from. **Andrew's answer, 1:42 am Dec 12: on karaoke versions he reads OUR words, so their timing matters as much as a sing-along's; and he points out the difference: a sing-along has the singer's voice to time against, a karaoke version has none, so the on-screen color wipe is the only clock.** NOT built, the idea to test next: in `_words_for_file` the careful pass already has `pairs` (each line's lyric-site time and the shift measured from its own wipe) but places lines with one shift for the song (or `shift_map` when it drifts) and only REPORTS the leftover as `line_err`. Put each measured line on its own wipe (t + its own shift), give unmeasured lines their neighbours' shift (as `voice_merge` does for sing-alongs), and throw out a measurement that breaks from its neighbours. Risk: one wipe reading is only good to about a quarter second at 4 frames a second and can latch onto the line appearing instead of the wipe starting, so test on songs Andrew has judged by ear before it replaces anything.
- **Version 93 (first chat, 7:40 pm Dec 11, on Andrew's "Yes"): "get popular songs ready" now also fetches every song on the guests' page lists.** `ticker.py` `guest_lists()` reads the lists out of `play.html` (USA Top 100, Everyone sings, Easy first song, Country, Duets, 90s & 2000s, Christmas: 151 songs without repeats) and `prep_popular()` sends them after the 40 most-played and before the favorites batch and the charts. One press now sends up to 300 songs (`PREP_MOST`; the PC's `prep()` limit raised from 100 to 300 to match). Tested: the list is read correctly from the real page (151 songs, apostrophes and brackets intact). NOT tested: a real press. Andrew has to tap the button in the app once the ticker and the PC have the update; `/api/info` -> `prep` on the PC shows asked / queued / done / missed.
- **THE SECOND CHAT CLOSED AT 6:30 PM DEC 11 (Andrew: "Update handoff and changing chats"). Everything it built is on main; main = karaoke PC version 92. In one place:**
  - **What it shipped today (all merged on Andrew's "Yes"):** 83 fast voice timing (`fastvoice.py`) · 85 its speed settings · 87 the helper on the gaming PC (`setup-helper.ps1`, now working: about 10 s a song on a Quadro P620) and "only the next 3 in line" · 89 the fast way IS the voice timing, the slow way is a backup, nothing is held for it; report cards go through the ticker (`/api/wf`) · 90 the look-only lyrics check ("📖 Words a computer heard") · 91 firewall rules for 5555/5556/5557 hold on any network setting, home network only · 92 the lyrics-site search drops "(feat. ...)", "ft ...", "Official Audio" and the like, and no-words songs with such titles get one more look.
  - **NOT yet confirmed on the real PC: versions 89, 90, 91 and 92.** The list of what to read is the next item. Version 91 is PowerShell that could not be run before it shipped (proofread only): look at it first. The last reading anyone took was the first chat's at 5:50 pm (PC on 89, helper on).
  - **Waiting on Andrew:** (1) (DONE in version 99, he said yes on Dec 12.) The same firewall change for "Karaoke front door" (80) and "Karaoke stand-in apps" (8080). (2) After the PC updates: are the couple of songs where he noticed missed words in the "📖 Words a computer heard" box? If the box says "None", what he saw is timing on hard passages or the search bug fixed in 92, not heard words. (3) His 6:05 pm song, "Zach Bryan - I Remember Everything (feat. Kacey Musgraves) Official Audio": does it have words after 92?
  - **Next to build, in this order:** (a) whatever the readings show is broken; (b) redo heard songs for which the lyrics check now finds TIMED words (`pl.timed` and `pl.good`): today it only reports them; (c) step 2 of item 25, filling heard words from the site's plain words and letting the fast way time them (plan and the measurements are in item 25); (d) the 17-or-so songs the slow way finished without using its result (`va.use` ""): let the fast way take them; (e) a way for the helper and the karaoke PC to find each other that doesn't depend on names or a fixed address.
  - **How to test without the PC:** `tools/voice-tests/` (new) holds this chat's test scripts and a README: the 20 hand-timed songs, the pretend karaoke PC, stand-ins for the player, the slow tool and the lyrics site, and the app's report cards in a real browser. The slow tool and lrclib.net can't be reached from a cloud sandbox; Windows can't be tested there at all.
  - **Rules that held all day:** push a `claude/...` branch, then ask Andrew before merging to main (the permission system refused every merge he hadn't said yes to; after his yes it goes through). No force-push. Bump `karaoke-pc/pc-version.txt` for any PC change (no newline at its end). The other chat takes version numbers too: fetch main right before committing. Say what was tested and what wasn't. This chat could not see the PC (no computer link, the desktop app's browser can't be added mid-conversation, and scheduled messages are refused), so a new chat that should watch the PC has to be started with the computer linked.
- **>>> FIRST CHAT, PLEASE READ THESE ON YOUR NEXT LOOK AT THE PC AND WRITE THE ANSWERS RIGHT UNDER THIS ITEM (with the time). Andrew at 6:21 pm Dec 11: "Monitor and report, I am not able to." The second chat cannot see the PC (no computer link; the desktop app's browser can't be added to a chat already under way), and it cannot wake itself on a timer either (scheduled messages are refused in that conversation). SO THE MONITORING ANDREW ASKED FOR HAS TO COME FROM YOU: please watch the PC through tonight's updates and report to him directly, and write the readings here too. The second chat reads this file whenever Andrew next writes to it, and will fix anything these readings show is broken.**
  1. PC version now (`/api/info` on 5555). Main is 92.
  2. Version 91, firewall: in `C:\ProgramData\karaoke\update.log`, the three lines "firewall: '...' (port ...) allowed on any network setting, home network only" (or "left as it was: ...") and the line "network '...' is set to ...". Then: does the ticker still get words, does the app still say Connected, is the helper still on (`voice.fast.helper.on`)?
  3. Version 92, the search fix: `/words?title=Zach Bryan - I Remember Everything (feat. Kacey Musgraves) Official Audio` on 5556: `status`, how many `lines`, `via`, `grade`. In the word finder's log: was that song looked up again, and what did it say ("words from ...")? Were other songs with no words looked up again, and how many got words?
  4. Version 90, the lyrics check: the whole `voice.plain` block from `/status?grades=1` (heard, looked, found, good, timed, missing, the songs by name), and any "lyrics check:" lines in the log, especially "the lyrics site didn't answer".
  5. Version 89: `voice.slow` (should be "backup"), `voice.backup_left`, how many in `fixable`, whether any slow "voice timing" job ran, and any Traceback or error in the word finder's log since 5:30 pm.
  6. Fast timing: `done` / `left` / `failed`, `steps.helper`, `secs_a_song`.
  **ANSWERS, read by the first chat at 6:28 pm Dec 11 (PC reached through the computer link):**
  1. PC version **92** (applied 6:22-6:23 pm; 91 applied 6:07-6:08 pm; 90 never applied by itself, the PC went 89 -> 91).
  2. Firewall (91): **`update.log` has NO firewall or network lines.** It only ever holds "applying version N" / "done"; whatever apply.ps1 prints is not kept there, so 91's rule change can't be confirmed from the log. Not checked: the rules themselves (no shell on the PC from here). **The helper is OFF** (see 6). Ticker words / app "Connected": not looked at.
  3. Search fix (92): **works.** `/words` for 'Zach Bryan - I Remember Everything (feat. Kacey Musgraves) Official Audio': `status` ready, 44 lines, `source` video, title "I Remember Everything", grade overall C (words B, on_time C, vcheck "unclear" 0 of 8 parts, speed A). Log 6:27:07 "listening heard 0 words, not enough to place the lines", 6:27:08 "words from lyrics site: singing check says unclear". Four more no-words songs were looked up again 6:26-6:28 pm and all got "words from lyrics site": the 1 Hour Version of the same song (unclear, 5 ok 1 off), Luke Bryan "Country And She Knows It" (ok), Shaboozey & Jelly Roll "Amen" Visualizer (unclear), Miss Papaya "Hero" (unclear, worst 6.8 s).
  4. Lyrics check (90): `voice.plain` = on true, heard 10, left 6, looked 4, found 2, good 2, timed 2, missing 0.24, waiting 0. Found and good: Fleetwood Mac "Dreams" (match 0.85, 54 of the site's 234 words not heard, timed true) and Ole 60 "Thoughts of You" (match 0.76, 42 of 175, timed true). Looked, nothing usable: Jason Aldean "How Far Does A Goodbye Go" (Behind The Scenes), Teddy Swims "Lose Control" (Billboard awards). Not looked yet: Heartbreak Boots, Let Him In Anyway (Behind-The-Scenes), McArthur (Lyric Video), the other "How Far Does A Goodbye Go", Loving You On My Mind (YouTube's captions), Stand By Me. Log: at 6:08:47-52 pm nine songs in a row got "lyrics check: the site has no words for it" inside 5 seconds, straight after the restart for 91, INCLUDING Dreams and Ole 60 which were later found; that looks like the site not answering being counted as "no words". No "didn't answer" line.
  5. Version 89: `voice.slow` "backup", `backup_left` 16, `fixable` 4 (m2JFe1g__HU, pyaSM0JmDg0, 7syQR4YNs_c, PsqhicTooMM), no slow job ran since 5:39 pm, **no Traceback** in the word finder's log since 5:39 pm.
  6. Fast timing: done 182, left 5, failed 0, `secs_a_song` 48; used lines 110, fill 23, not used 23. `steps.helper` {"n": 19, "total": 8, "start": 2, "sep": 3, "listen": 3, "device": "cuda"}; quick n 145 total 48. Report cards: 437 songs, A 1, B 268, C 63, D 90, F 15; acceptable 270; sing-alongs 162 of 192 OK (was 98 of 198 at 4:39 pm); karaoke versions 108 of 245.
  **7:15 pm reading (first chat's check-in):** PC still on 92. No Traceback since 6:28 pm; only 25 log lines in 47 minutes (the PC is mostly idle). **Helper still OFF** (`on` false, `seen_ago` null, no "a helper is here" since 5:48 pm): Andrew has not re-run the setup line yet, or the gaming PC is asleep. Fast timing: done 191, **left 0**, failed 0; used lines 113, fill 23, not used 25; all jobs since 5:55 pm on the karaoke PC (29-168 s). `fixable` **empty**. `backup_left` 18, no slow job ran. Lyrics check: heard 12, left 0, looked 12, found 3, good 3, timed 3 (Dreams at 6:53 pm: 81% of 199 heard words in the site's record, 72 of 234 not heard). Report cards: 445 songs, A 1, B 272, C 68, D 90, F 14; acceptable 277; sing-alongs 169 of 199 OK; karaoke versions 108 of 246. Weak ones seen in the log: "I Remember Everything" Official Audio 0.0 of its lines sure, its 1 Hour Version 0.432 (168 s), the Gavin Rossdale Howard Stern clip 0.202.
  **8:46 pm reading (first chat's last check-in tonight; no more are scheduled):** PC on **93** (applied 7:37-7:38 pm). No Traceback since 7:15 pm, 20 log lines in 90 minutes, PC idle. Helper still OFF (expected until Sunday). Fast timing done 196, left 0, failed 0; `fixable` empty; `backup_left` 18. Report cards: 445 songs, A 1, B 272, C 73, D 90, F 9 (was 14); acceptable 282; sing-alongs 174 of 199 OK (was 169). **"Get popular songs ready" has NOT been pressed since 93 arrived:** `/api/info` `prep` is {running false, at null, asked 0}; still 450 songs, 175 GB free.
  **11:01 pm reading (first chat, Andrew asked):** PC on 93, word finder idle at that moment, helper OFF. 469 songs (karaoke versions 251 -> 270, sing-alongs 199), 6 downloads waiting, 174.6 GB free. **The new songs are NOT from the popular-songs button** (`prep` still {running false, at null, asked 0}: never pressed): since 9:22 pm the PC has been re-checking karaoke versions that grade D and fetching other uploads of them ("grades D/D/D, trying another upload"), for the songs sung today (Friends in Low Places, Zombie, Dreams, I Wanna Dance with Somebody, Play It Again...). Report cards: 463 songs, A 1, B 272, C 78, D 104, F 8; sing-alongs 175 of 199 OK; karaoke versions 109 of 264 OK. Fast timing done 197, left 0, failed 0. One slow backup job failed at 9:22 pm ("took too long", the 1 Hour Version of I Remember Everything); `backup_left` 18 -> 9. The 19 Tracebacks since 8:40 pm are all "ConnectionAbortedError 10053" (a phone or the ticker hanging up mid-answer), nothing else.
  **Andrew, 7:28 pm Dec 11: he can't get to the gaming PC until SUNDAY (Dec 13).** The helper stays off until he runs the setup line there again (admin PowerShell; closing that window does not stop the helper, it runs as a scheduled task). Until then the karaoke PC times new songs itself, 30-50 s each. On Sunday: confirm `voice.fast.helper.on` and "a helper is here" in the log, then that it survives a version bump.
  **THE HELPER DIED AT 5:53:48 PM AND NEVER CAME BACK.** Log: 5:48:54 "a helper is here: DESKTOP-0UQJ73T at http://192.168.4.38:5560 (cuda)", 19 jobs at 4-22 s, then 5:53:48 "didn't do it (ConnectionResetError)" mid-job and 5:55:08 "timed out"; no "a helper is here" after the PC's restarts at 6:08 and 6:23 pm. 5:53 is when version 90 reached main: the helper stops itself on a new pc-version (`os._exit(3)`), and Windows does not start a scheduled task again just because its program ended, so it stays off until a reboot. FIXED in `setup-helper.ps1` (first chat, 6:35 pm): `helper-run.ps1` now runs the helper in a loop. **Andrew has to run the setup line on the gaming PC once more** (helper-run.ps1 is written at setup). Not ruled out: the gaming PC simply went to sleep.
- **Version 92 (MERGED to main 6:22 pm Dec 11 by Andrew's clock, on his "Yes"; second chat): THE LYRICS-SITE SEARCH DROPS YOUTUBE'S EXTRAS. To confirm on the PC: the word finder's log should show 'I Remember Everything...' looked up again and "words from ...", and the app's chip for it should stop saying "Words: none".** Andrew's 6:05 pm screenshot: 'Zach Bryan - I Remember Everything (feat. Kacey Musgraves) Official Audio' playing with "Words: none". Cause: `split_title` left the track as 'I Remember Everything (feat. Kacey Musgraves) Official Audio' (it only strips "official" inside brackets and "official video"), so LRCLIB was asked for a song by that name and found nothing. Checked against the real site at 6:10 pm: asked as 'I Remember Everything' / 'Zach Bryan' it returns several records with timed lyrics, 227 s long, the video's own length (3:47). Fix: `clean_names(track, artist)` (drops '(feat. ...)', 'ft ...', 'Official Audio/Video/Visualizer', '(Audio)', '(Visualizer)', '(HD)', '(2022 Remaster)'); `candidates()` and `plain_records()` ask under the cleaned names FIRST when they differ, then as before. `split_title` itself is untouched (it also pairs songs with their karaoke versions). A song saved with status "none" whose title has such extras gets ONE more look (`cached()` returns None until `names_v` = `NAMES_V`); nothing else is redone (RETRY not bumped: that would redo every weak song at once). `PL_V` = 2, so the lyrics check looks its heard songs up again under the cleaned names; a heard song whose record shows `timed: true` there should then be redone (not automatic yet). Tested on the pretend PC with a strict stand-in site that knows a song only by its plain name: a no-words song with '(feat. Somebody Else) Official Audio' in its title was looked up again, found its words (82 lines, singing check ok); one the site doesn't have was asked once and left; a no-words song with a plain title was not asked again. 18 real-looking titles checked by eye ('Stay With Me', 'With Or Without You', 'Audio Adrenaline', 'A Bar Song (Tipsy)' are left alone). NOT tested on the real PC. Likely the same cause behind other songs with poor words (e.g. 'Chris Stapleton ft Snoop Dogg - Tennessee Whiskey', the fast way's least-sure song at 4:39 pm: the artist was sent as 'Chris Stapleton ft Snoop Dogg').**
- **Why the app's report cards hung on "Loading…" (second chat, 5:55 pm, from the first chat's 5:50 pm finding): almost certainly the same thing that kept the helper out. The karaoke PC's network was set to Public, the 5556 rule is Private/Domain only, so Windows dropped the phone's request without an answer (a silent drop is exactly an endless "Loading…"; the 4:41 pm screenshot also showed "No timed words found", which is the ticker failing on the same port). Andrew set it to Private at 5:48 pm. Since version 89 the app would say so instead of hanging. DONE in version 91 on Andrew's "Yes" at 6:02 pm (see the next line).**
- **Version 91 (merged ~6:10 pm Dec 11 by Andrew's clock, second chat): the karaoke PC's firewall rules for 5555, 5556 and 5557 now hold on ANY network setting, home network only.** apply.ps1 makes each rule again as `-Profile Any -RemoteAddress LocalSubnet` (the form that ran on the gaming PC for the helper), new rule first, old one removed after, so a failure leaves the old rule (logged as "left as it was"). It also logs the network's setting. setup-windows.ps1's 5555 rule matches. The home network is eero (192.168.4.0/22), so the ticker at 192.168.5.0, the phones and the gaming PC are all "local subnet". NOT tested: PowerShell can't be run in the sandbox; proofread only, brackets counted. **Check in `C:\ProgramData\karaoke\update.log` after the PC takes 91: three lines "firewall: '...' (port ...) allowed on any network setting, home network only" and a line "network '...' is set to ..."; then that the ticker still shows words and the app still reaches the PC.** If a rule line says "left as it was", the reason follows it. NOT changed (Andrew was only asked about the three): "Karaoke front door" (80) and "Karaoke stand-in apps" (8080) are still Private/Domain, so `http://karaoke.local/` and the stand-in would be blocked if the network flips to Public again. Same change is recommended for those two.
- **Version 90 (MERGED to main 5:52 pm Dec 11 by Andrew's clock, on his "Yes"; item 25, second chat): the PC LOOKS UP every sing-along whose words a machine heard on the lyrics site and matches its plain words word for word (`plain_one`, `voice.plain`, the app's "📖 Words a computer heard" box). It only looks: nothing that plays changes. Read the numbers, then build the fill.**
- **Version 89 (MERGED to main 5:27 pm Dec 11 by Andrew's clock, on his "Yes"; item 24, second chat; 88 was the first chat's stand-in fix): THE FAST WAY IS THE VOICE TIMING. Andrew, 4:51 pm: "we are only doing the fast way, testing is over". No test to pass any more, the slow way (voicealign.py) is a BACKUP only (failing songs the fast way couldn't fix, when nobody's singing), and no song is ever held for the slow way. Also: the app's Song report cards now come through the ticker (`/api/wf`) and can't sit on "Loading…" for ever. NEXT, Andrew's idea at 5:07 pm: use the lyrics site's PLAIN words to fill what the PC misheard (item 25, not built).**
- **Version 87 (~4:25 pm by Andrew's clock, item 23, second chat): a HELPER on the home network (the gaming PC's graphics card) can do the fast voice timing; the karaoke PC does it itself when no helper answers. Andrew runs `setup-helper.ps1` on the gaming PC once. Also: while people sing, only the next 3 songs in line are voice-timed on the karaoke PC. The settings change in 85 was measured (about 54 s a song, 3-5 s better): the chip is the limit.**
- **Version 85 (~3:30 pm by Andrew's clock, item 22; 84 was the first chat's 'dance' fix): the fast job no longer crawls at idle priority when nothing is on the TV, and the scorecard shows where its seconds go (`voice.fast.steps`). Check that first, then decide between keeping it loaded and the gaming-PC helper.**
- **Main = karaoke PC version 83 (merged ~2:50 pm Dec 11 by Andrew's clock; the first chat's afternoon times in this file run about an hour ahead of it; the PC was confirmed on 79 at 1:10 pm).** 441 songs. See items 10-21 below for today's changes; each item says how far it's been confirmed.
- **THE HELPER IS WORKING, 5:50 pm Dec 11 (first chat, read from the karaoke PC on version 89).** Cause of "did NOT answer": the karaoke PC's network was set to Public, and its firewall rule for 5556 is Private/Domain only. Andrew set it to Private at 5:48 pm; the helper called in within a minute (`voice.fast.helper`: `on` true, `name` DESKTOP-0UQJ73T, `device` cuda, `fails` 0). First 4 jobs: `steps.helper` {"n": 4, "total": 10, "start": 4, "sep": 4, "listen": 3, "device": "cuda"}, `secs_a_song` 10, against quick on the karaoke PC {"n": 137, "total": 48, "start": 7, "sep": 24, "listen": 17}. 159 done, 22 left, 0 failed. Not checked yet: whether helper results match the PC's own on the same song, and a held song's wait with the helper on. The gaming PC must be on and awake on karaoke nights; the karaoke PC does the job itself otherwise.
- **Helper set up on the gaming PC, 5:34 pm Dec 11 (Andrew's photo of `setup-helper.ps1` finishing; first chat).** Computer `DESKTOP-0UQJ73T`, card NVIDIA Quadro P620, torch 2.7.1+cu126, device cuda. Its self-test on a made-up minute of song: load 3.9 s, separate 0.4, listen 0.5, align 0.1 (about 1 s per minute of song, against roughly 12 s per minute on the karaoke PC). "Helper is running", but **"The karaoke PC did NOT answer by name"**, and at 5:34 pm the karaoke PC (version 87) shows `voice.fast.helper.on` false, `seen_ago` null: the two have not met. The karaoke PC is at **192.168.4.100** (the script's example said .90, the first chat's old mistake; corrected in the script). Andrew was told to run it again with `$env:KARAOKE_PC = "192.168.4.100"`. If that fails too: the karaoke PC's firewall rule for 5556 is Private/Domain only, so check its network isn't set to Public. Fast timing by then: 137 done, 44 left, 0 failed, quick 49 s a song over 119 songs.
- **NEW in 88 (Dec 11 5:25 pm, first chat): THE STAND-IN NEVER RAN ON THE PC, now fixed (first cause only).** `C:\ProgramData\karaoke\standin\standin.log` shows `ticker.py --standin` crashing at start 174 times up to 12:25 pm: `ImageFont.truetype(FONT_PATH)` -> "OSError: cannot open resource" (the Pi's DejaVu font path doesn't exist on Windows). So when the ticker was unplugged at midday, phones got nothing from the PC (the player's own `/api/standin` said `front` true, which only means port 80 answers). Fix in `ticker.py`: `FONT_PATH` falls back to the bundled fonts, then Windows' Arial, and `_any_font()` ends at Pillow's built-in face; `os.getuid` guarded. Tested here: starts and serves `/` and `/play` with the Pi's font path missing, with and without the `fonts` folder. STILL NOT SEEN RUNNING ON WINDOWS: the next read of `standin.log` after the ticker is off for a minute tells whether something else stops it. The stand-in is Music only (karaoke / jukebox + the guest page's Music part); trivia and the rest are hidden in it.
- **One hour of the PC working by itself, read at 4:39 pm Dec 11 (first chat's check-in; Andrew away since 3:38 pm). PC is on version 87 (`voice.fast.helper` present: `on` false, no helper has called in).**
  Fast timing 3:38 pm -> 4:39 pm: `done` 24 -> 76, `left` 156 -> 105, `failed` 0, `off` empty, `secs_a_song` 53. That is 52 songs in 61 minutes, about 70 s a song by the clock (the nightly review shares the PC: `looked` 16 -> 51, `better` 27, `same` 24).
  Put to use: `used` {"lines": 24, "fill": 23, "": 17} (was lines 1, fill 10): 47 songs now play with fast timing, 17 results were not good enough to use. `fixable` 104 -> 82.
  `steps`: gentle n 18, total 59 (start 7, sep 29, listen 22); quick n 58, total 53 (start 7, sep 26, listen 20), `set` all true.
  Accuracy: vs label captions 69% of lines within 0.4 s over 41 songs / 2,014 lines (median 0.19 s); same 11 songs, fast 67% vs slow 61%. Least sure: Act-a-Fool 0, Tennessee Whiskey (Stapleton ft Snoop Dogg) 0.175, Ring of Fire 0.342.
  Report cards (`status?grades=1`): 444 songs; B 206, C 112, D 103, F 23 (no A); acceptable 206; sing-alongs 98 of 198 OK, karaoke versions 108 of 246 OK. No 3:38 pm grade count was taken, so no before/after on grades.
- **Fast voice timing on the PC, THIRD reading, 4:12 pm Dec 11 (first chat). Still nothing new installed: PC `version.txt` 86 (dated 3:34 pm), main at 86, no commit to the code since 3:29 pm. If a change was meant to be measured here, it has not been pushed.**
  `voice.fast`: `done` 60, `left` 121, `failed` 0, `off` "" (empty), `secs_a_song` 54, `trusted` true, `used` {"lines": 12, "fill": 23, "": 13}, running "Chris Stapleton ft Snoop Dogg - Tennessee Whiskey (Official Music Video)---vmbktbYspSs.mp4".
  `voice.fast.steps`, whole block:
  `{"gentle": {"n": 18, "total": 59, "start": 7, "sep": 29, "listen": 22}, "quick": {"n": 42, "total": 54, "start": 7, "sep": 26, "listen": 20, "set": {"cpu": true, "mem": true, "qos": true, "io": true}}}`
  Newest result, `Nickelback_-_How_You_Remind_Me_OFFICIAL_VIDEO_---Aiay8I5IPB8.mp4.fast.json` (written 4:10 pm; log: "worked out in 53 s"):
  `"mode": {"pri": "below", "threads": 4, "set": {"cpu": true, "mem": true, "qos": true, "io": true}}`,
  `"secs": {"torch": 3.9, "load": 1.4, "decode": 0.9, "separate": 25.6, "listen": 17.0, "align": 2.6}` (sum 51.4), `how` "free", `heard` 0.526, `sure` 0.967.
  Three readings in a row (3:54, 4:05, 4:12): quick total 56, 53, 54. It has settled at about 54 s a song.
- **Fast voice timing on the PC, read AGAIN at 4:05 pm Dec 11 (first chat). Nothing new was installed between the two readings: PC still on version 86, files dated 3:34 pm, main still at 86.**
  `voice.fast`: `done` 53, `left` 127, `failed` 0, `off` "" (empty), `secs_a_song` 53, `trusted` true, `used` {"lines": 9, "fill": 23, "": 9}, running "Dolly Parton - Jolene [Official Music Video]---5m71Jbi7NkU.mp4".
  `voice.fast.steps`, whole block:
  `{"gentle": {"n": 18, "total": 59, "start": 7, "sep": 29, "listen": 22}, "quick": {"n": 35, "total": 53, "start": 7, "sep": 26, "listen": 20, "set": {"cpu": true, "mem": true, "qos": true, "io": true}}}`
  Newest result, `Kid_Rock_-_All_Summer_Long_Official_Music_Video_---aSkFygPCTwE.mp4.fast.json` (written 4:05 pm):
  `"mode": {"pri": "below", "threads": 4, "set": {"cpu": true, "mem": true, "qos": true, "io": true}}`,
  `"secs": {"torch": 4.6, "load": 1.6, "decode": 0.8, "separate": 25.6, "listen": 16.8, "align": 2.6}` (sum 52.0), `how` "free", `heard` 0.478, `sure` 0.707.
  Reading: quick is now 6 s a song quicker than gentle over 35 songs (53 vs 59; it was 56 at 3:54 with 23 songs). `pri` still "below", 4 threads.
- **Fast voice timing on the PC, read at 3:54 pm Dec 11 (first chat, from `status?voice=1` and the result files).** PC on version 86 (files dated 3:34 pm).
  `voice.fast`: `done` 41, `left` 139, `failed` 0, `off` "" (empty), `secs_a_song` 56, `trusted` true, `used` {"lines": 1, "fill": 22, "": 7}, running "Heartbreak Boots---hact5fyI6DE.mp4".
  `voice.fast.steps`, whole block:
  `{"gentle": {"n": 18, "total": 59, "start": 7, "sep": 29, "listen": 22}, "quick": {"n": 23, "total": 56, "start": 7, "sep": 28, "listen": 21, "set": {"cpu": true, "mem": true, "qos": true, "io": true}}}`
  (at 3:38 pm, with only 6 quick songs: quick total 69, start 8, sep 35, listen 26.)
  One recent result, `Zach_Top_-_Sounds_Like_The_Radio_Official_Music_Video_---cOKHBwNPQKo.mp4.fast.json` (written 3:53 pm):
  `"mode": {"pri": "below", "threads": 4, "set": {"cpu": true, "mem": true, "qos": true, "io": true}}`,
  `"secs": {"torch": 4.1, "load": 1.3, "decode": 0.7, "separate": 24.0, "listen": 15.4, "align": 2.3}` (sum 47.8), `how` "free", `heard` 0.56, `sure` 1.0.
  The one before it (Carly Pearce & Riley Green "If I Don't Leave I'm Gonna Stay", 3:53 pm) has the same `mode` and `secs` torch 4.3, load 1.3, decode 0.7, separate 24.0, listen 15.8, align 2.3.
  Reading: quick mode's settings all took (`set` all true) but it is only about 3 s a song quicker than gentle (56 vs 59); `pri` still says "below" with 4 threads in quick mode. About 85% of a song's time is separate + listen.
- **Andrew's ask, 3:35 pm, for whoever owns the voice code (NOT built): be mindful of the mini PC when the line is long.** With, say, 15 songs in line, don't voice-time all 15 during the night: only the next 2-3 that still need it (songs already done cost nothing), in play order with failing ones first, moving the window along as songs finish. The rest wait for when nobody is singing. Today every picked song is appended to `VA_FIRST` as soon as its words are in (`want_voice`), whatever its place in line.
- **NEW in 86 (Dec 11 3:30 pm, first chat; the other chat took 85 for fast-timing speed): "Wrong version" for the owner (Andrew: admin only, guests keep the automatic pick).** Main app, Music tab: 🔁 on every song in line and "🔁 Wrong version of this song" under the one playing. It lists the other uploads of that song (`barkaoke.py` `alts()`, GET `/api/alts?id=`); the one tapped takes the song's place (`swap()`, POST `/api/control` `do: swap`; a playing song is stopped and the new one goes to the front of the line). Remembered in `tries.json`: `_chosen` (score 20 in every search, wins the guest page's one-tap pick, never retired or purged) and `_wrong` (+ `_retired`: never offered, fetched or picked again; file moved to `retired`, not deleted). Ticker side: `PiKaraoke.alts()`, actions `pk_alts` / `pk_swap`, `now.id` in the status. Tested: the player's swap logic on a made-up library with a stand-in YouTube (in line, playing, change of mind, refusals). NOT tested: the buttons in the app on a phone, the real PC, moving a file the TV still has open on Windows (caught and logged; the copy is skipped by search either way).
- **NEW in 84 (Dec 11 3:15 pm, first chat): songs with "dance" in the name can be found again.** Guest page said "Couldn't find I Wanna Dance with Somebody" because `NEVER_RECORD` in `barkaoke.py` threw out every sing-along title containing the word "dance" (meant for dance videos). Now only "dance video / version / cover / practice / challenge / tutorial / choreography", and `never(title, q)` lets a banned word through when it is part of the song asked for ("Ignition (Remix)", "Tribute"). Tested on 10 titles in the cloud; not yet confirmed on the PC. The two library checks without a search (`purge_junk`, `/api/ready`) still use the plain rule. Andrew's idea, NOT built: first time a song is picked, show the versions, the choice is saved as that song's version until he says it's wrong.
- **First live test of fast voice timing, Dec 11 3:16-3:25 pm (Andrew queued 4 sing-alongs at once; first chat watched).** No failures. Whitney Houston 'I Wanna Dance with Somebody' played on caption words before any voice timing; Andrew: 'pretty good'. Two things for whoever owns the voice code: (1) fast timing did not start on the picked songs for about 3 minutes (picked 3:16-3:18, first job 3:19) because it gives way to first words, and the word finder was reading every song's karaoke twin; (2) it then started on Zombie (third in line, check 'ok') ahead of Dreams (next up, karaoke-version words judged 'off'). Picked songs should go in play order, failing ones first. By 3:13 pm it had put its timing to use on 4 library songs (fill).
- **NEW in 83: fast voice timing (item 21).** About 17 s a song on a 2-core cloud machine instead of ~320 s on the PC, 95% of lines within 0.4 s on 20 real test songs. It tests itself on the PC first and only then changes what plays. **SEEN ON THE PC Dec 11 3:05 pm (checked from the first chat): v83 installed 2:59 pm, no failures, 42-77 s a song (about 60; not the 17 s of the cloud machine, still 5x quicker than the slow way's 322 s). Passed its own test at 3:04 pm: 61% of lines within 0.4 s of the label's captions vs 53% for the slow way on the same 5 songs / 216 lines (bar is 60%, so it passed narrowly: 'Whiskey Glasses' scores 7% for BOTH ways with a steady 0.86 s gap, which looks like that video's captions being late, not the timing). Fast and slow agree with each other on 82-98% of lines. Nothing put to use yet at that moment (`used` all 0). Still to do: Andrew's ear; why 60 s not 17 s on the PC.** **Plan agreed with Andrew 3:08 pm: stay on the PC, RunPod stays parked. Step 1 (other chat): time each step of a fast job on the karaoke PC (start-up/model loading vs taking the music away vs listening) and close the gap; if loading is the cost, keep the models loaded between songs. Step 2, only if the listening itself is the slow part: Andrew has a gaming PC with an NVIDIA card on the same network; a small helper there takes the audio over the LAN and returns the timing, and the karaoke PC does the job itself whenever the gaming PC is off. Card model and memory not asked yet; nothing built.** First check: `http://localhost:5556/status?voice=1` -> `voice.fast` (`off`, `done`, `secs_a_song`, `same_songs`, `trusted`, `why`).
- **Merged this morning (7:35-7:45 am), NOT yet confirmed on the real hardware:**
  1. Voice timing switched on for sing-alongs (v69). Details: "VOICE TIMING SWITCHED ON" section below.
  2. Karaoke version picker rejects ukulele / piano / key-changed uploads unless asked for.
  3. Guest page: "Words checked" in search results and "Ready now" marks on every song list (v70).
  4. Removing a song from the Basement Top 10 fixed (ticker).
- **First thing to do in a new chat** (the session must be linked to the karaoke PC; built-in browser, localhost only):
  - `http://localhost:5555/api/info` -> `version` should be 70.
  - `http://localhost:5556/status?voice=1` -> `voice.on` true, `voice.used` (lines / fill counts) climbing, `voice.running`.
  - `http://localhost:5555/api/ready` -> the map the guest page's marks come from (1 = words checked).
  - Stage `C:\ProgramData\karaoke\wordfinder.log` (read-only folder grant) and look for "voice timing put to use"
    lines and any errors after the update. A check was scheduled for 7:55 am in the old chat; its result may not be here.
- **Waiting on Andrew:** try removing the bad Top 10 song again; try "Jukebox on the PC" (Spotify is installed and
  signed in on the PC as of 7:30 am, untested; if music plays on another computer, pick the PC by name in
  `SPOTIFY.device_for`); play 5-6 sing-alongs and say which feel off.
- **Known limits:** voice timing ~5.5 min a song, ~180 sing-alongs left (runs any time nothing is playing, not just
  at night); on-the-fly requests still use the fast method and are upgraded later; nothing voice-timed has been
  judged by ear yet.
- **Ideas offered, none built** (Andrew hasn't picked): "up next" singer on the ticker; party favorites first in the
  overnight queue; duet colors; countdown dots before a line; applause meter + leaderboard; guest thumbs-down for
  "words were off"; key/tempo buttons; game-aware music dip on a score; morning recap; theme nights.
- **How we work (changed Dec 11, 10:20 am):** Andrew said "update everything, don't ask, just inform". So: push to a
  `claude/...` branch, merge it into main yourself, then TELL him what changed and what version. If the merge gets
  blocked by the permission system, say so and ask once. Bump `karaoke-pc/pc-version.txt` for any PC change. Tell Andrew what changed, plainly. Always
  update this file. `TASK-voice-timing.md` is the brief for an extra-effort pass (remind him to switch effort first).

## The setup
- **Ticker** (Pi 4, 5 LED panels, 192.168.5.0 / ticker.local): `ticker.py`, phone app `index.html` (Home / Ticker / Music / Setup), guest page `play.html` (ticker.local/play). Pulls GitHub every 2 minutes on its own.
- **Karaoke PC** (wo-we P7, Windows 11, karaoke.local): `karaoke-pc/barkaoke.py` (player :5555, TV page `tv.html`) and `karaoke-pc/wordfinder.py` (words + report cards :5556). Updates when `karaoke-pc/pc-version.txt` changes (checks every 15 min), or right away in admin PowerShell:
  `Set-ExecutionPolicy -Scope Process Bypass -Force; irm https://raw.githubusercontent.com/callis11/bar-ticker/main/karaoke-pc/apply.ps1 | iex`
  The TV shows the installed version in its bottom-right corner.
- **PC version on main: 70.** The PC was on 68 at 6:50 am Dec 11; 69 and 70 not confirmed yet.

## Done Dec 10-11 (all pushed)
- Sing along picks: official music video, then album version (YouTube "Topic"), then the artist's own uploads. Stranger, lyric and stock-footage uploads rejected; junk already downloaded moved to `songs\retired` every 10 min.
- Guest page: tap twice to confirm (no pop-ups); results show which version and who posted it; reloads itself when the ticker has a newer page; moving progress bar for songs getting ready.
- TV: countdown ring while words line up; score crawl at the bottom while the LEDs show karaoke words, matching the bar ticker's games plus close/OT/upset and finals; version label.
- One tap: Game day / Live / Chill take the LEDs back from karaoke words (PC keeps playing); Karaoke PC puts them back.
- Phone app Music tab: "Basement Top 10: remove songs" (hidden, not deleted).
- Word finder: sing-alongs checked against the music video's own singing (one overall shift: moved if off, graded C "not checked" if unclear). Before, sing-alongs were graded on their karaoke twin, which is how "Zach Bryan - Plastic Cigarette" played way off while graded A.

- v57: sing-alongs use the music video's own YouTube captions first (label captions as they are; auto captions to place the real lyrics), karaoke-version timing only when there are none. Not yet tested on a real video. Caption-timed songs have no measured color fill.

## Dec 11 (later): branch `claude/easier-app-and-song-review`, PC version 58 -- NOT on main yet
Andrew has to say go before it's merged (merging is what puts it on the ticker and the karaoke PC).

**Word finder (`wordfinder.py`)**
- One shift for a whole song was the weak spot. New `shift_map` / `apply_shift`: follows a steady drift (karaoke
  re-recordings run a touch fast or slow) and jumps (a video adds a scene or cuts a part).
- Karaoke versions, guest waiting: after the first lines agree, 3 short spot checks spread over the rest of the song
  (`spot_checks`). Overnight: whole song, every line. `check.cover` / `check.parts` = how much of the song was checked.
- Sing-alongs (`video_words`): every way of placing the words (captions, karaoke version, listening, lyrics site) is
  checked against the video's own singing part by part, every 30 s (`vocal_parts`); parts that are off get moved
  (`move_parts`). Guest waiting: first one that checks out. Overnight: all tried, best kept. Grade A only when the
  parts say so; "off" = D.
- `ends`: how long each line is sung (from the singing), so the TV's blue fill finishes with the singer.
- Overnight review (`careful_one`, `REVIEW_V`): every song once, worst first; tally in `review.json`, shown in the
  Music tab's report cards. Sing-alongs that still fail get another video fetched (up to 3), better one kept.
- Listening (Vosk, `from_listening`): overnight only, own process, only when nothing else checked out.
  **Never run with the real listener** (model can't be downloaded in the cloud sandbox); plumbing tested with a stand-in.

**Player (`barkaoke.py`)**: guests' downloads have their own lane (never wait behind a background download).
**TV (`tv.html`)**: fill length from `ends`, else the song's own pace.
**Phone app (`index.html`)**: icon tabs; Home music tiles = Music tab's three + No music; the row editor is on Home
under the Screen picture (same one as the Ticker tab), "Scrolling" folded into "Everything" with its on/off tiles
inside; settings sections open from big rows; report cards show the overnight review.

**Tested only on made-up songs** (scratch tests, not in the repo): drifting / cut karaoke videos, synthetic singing.
Old code on the drifting test video: 2.4 s off by the end, graded A. New: 0.1 s. Real videos: not tested.
First night after merging, the PC re-reviews the whole library (hours); check `:5556/status?grades=1`.

## Dec 11, 1:15 am: voice timing in SHADOW mode (PC version 59)
Andrew wants sing-along timing close to bulletproof with no phone fiddling during karaoke. Plan agreed: quick method
on the spot (seconds), best method overnight.
- `karaoke-pc/voicealign.py` (own program): Demucs takes the music away, wav2vec2 listens to the singer 50x a second,
  the lyrics are laid over that letter by letter (CTC forced alignment, plain numpy). Per line: start, end, each
  word's time, and "conf" = share of letters heard. Two tries (no hints / within 20 s of the rough timing), the
  better-heard one wins.
- `wordfinder.py` `voice_one()`: overnight, after the review, one sing-along at a time, stops at once for a guest.
  Saves the full result in `words-cache/voice/` and a summary in the song's cache (`va`). **Changes nothing that
  plays.** Scorecard: `:5556/status?voice=1` and the Music tab's report cards. The number that matters:
  "vs_captions" (voice timing against captions a person timed) next to "now_vs_captions" (today's way, same songs).
- Install: `apply.ps1` pip-installs torch 2.5.1 (CPU), torchaudio, demucs 4.0.1, transformers 4.46.3 (about 1.5 GB);
  models download on first use into `C:\ProgramData\karaoke\models`.
- **Never run with the real models** (cloud sandbox can't download them). Tested here: the fitting math on made-up
  listener output, and the plumbing with a stand-in. First things to check on the PC: update.log shows
  "voice timing: installed", then `/status?voice=1` after a night: `off` empty, `secs_a_song`, the two scores.
- Not built yet: using it (switch-over, word-by-word fill from `words`), the "ready / karaoke only" gate on the
  guest page, a conf threshold (needs the real numbers first).
- Also: the lyrics record whose length matches the video is used (`len_diff` saved; >12 s off and not proven = not
  good to go, so another video gets fetched). Favorites to pre-build: 185 songs, 10 styles (added 80s, 2000s, more
  early rap), 45 a batch.

## Dec 11, 1:35 am: first look at the real karaoke PC (PC version 60)
This chat got linked to the karaoke PC (device name `karaoke`): built-in browser reaches `localhost:5555` / `:5556`,
and `C:\ProgramData\karaoke` is readable (logs, cache). No shell on the PC from the cloud session.
- v59 installed 01:23-01:30; torch 2.5.1+cpu, demucs 4.0.1, transformers 4.46.3 are in site-packages.
- Library: 317 songs (193 karaoke, 124 sing-along). Of the karaoke versions timed so far: 65 timed, 30 read off the
  screen, 18 errors. Of the sing-alongs: 44 placed and checked, 44 lyrics-site timing as is.
- **Real bugs found in wordfinder.log and fixed in v60:**
  1. The careful (overnight) read of a karaoke version ran past the end of the video; ffmpeg errors there, and the
     whole song failed (38 times in the log; the cause of the 18 "error" songs and of reviews that never finished).
  2. `settle:` crashed on every song (`None in "ABCDF"`), so the better of two uploads was never kept.
  3. `better:` timed out after 4 s (the player's search takes longer), so replacement uploads were never fetched.
  4. Windows OCR lost its test 0 of 3 though it matched Tesseract's timing and was about 2x faster on 2 of 3: it
     was judged against a saved timing that has since changed. Now judged against Tesseract on the same video.
  `RETRY` 5: weak and failed songs get redone.
- Wrong videos seen in the library (the picker needs work): a live Kacey Musgraves cover, a Luke Combs stadium
  recording, "Unofficial Music Video" uploads, a KPop dance cover, drone footage, a "Kids Songs" upload.
- Voice timing had not started yet (it runs after the review).

- **v61: label captions were being thrown away.** yt-dlp saved the label's own captions as `.vtt` for about 10 of
  the 76 videos checked (json3 only came for YouTube's automatic ones); the code only read json3 and wrote `.none`.
  `vtt_cues()` reads them now (music-note cues = lyrics; talking and sound effects dropped). Seen on the PC:
  Parker McCollum "What Kinda Man" (first sung line at 80.9 s after a skit), "Burn It Down" (a known problem song).
  Captions on the PC's sing-alongs: about 11 label-made, 33 automatic, 32 none. `REVIEW_V` 3.

- **v62: picker.** `barkaoke.py` `not_the_record()` (concert, TV performance, cover, unofficial/fan video, dance,
  drone, kids, acoustic, dated uploads) = never a sing along; `trusted_channel()` (artist's own, label, VEVO, Topic)
  is required for songs fetched ahead of time and for replacement videos. `purge_junk` retires what's already in the
  library by title (moved to `retired`, not deleted); the next prep batch fetches a proper one. Guests still see
  untrusted results, ranked lower. App: the Simple/Everything card is now a small icon by the refresh button.

- **v63 (Andrew's order for sing alongs), `rank()` in `barkaoke.py`:** 1. VEVO (12)  2. official video on the
  artist's/label's own channel (9), their official audio / album upload (7), a stranger's "official video" (5)
  3. concert / live / TV performance (3)  4. acoustic (2)  5. cover (1) (v64: covers moved to the bottom). When the search ends with "live", "concert"
  or "cover", or contains "acoustic", that kind goes first (13). `NEVER_RECORD` (-10): unofficial/fan, dance, drone,
  kids, remix/sped-up. Only VEVO / own-channel uploads are fetched ahead of time or auto-picked as the other
  version. New downloads are marked `auto` (fetched ahead) or not (a guest's pick); guests' picks are never retired.

## Dec 11, 2 am: first real results on the karaoke PC, and the overnight watch (PC version 65)
Andrew asked Claude to watch tonight's run, change what's needed, say what was done and keep this file current.
This chat is linked to the PC: status pages via the built-in browser (`localhost:5555/api/info`,
`localhost:5556/status?grades=1`, `/redo?file=`, `/voice?file=`), log via staging `C:\ProgramData\karaoke\wordfinder.log`.

**Seen on real songs (v64):**
- Real YouTube search, "parker mccollum burn it down": official video first, artist's official audio second, live
  and acoustic versions at the bottom. Order works.
- Drift is real: "Last Night" karaoke version changes 1.84 s along the song, "Lean On" 2.16 s, "I'm Gonna Love You"
  0.9 s. The old single shift would have been that far off by the end.
- Replacement uploads now get fetched (the `better:` fix) and the review finishes whole songs (the past-the-end fix).
- The singing check hears real singers much less clearly than test sound (matches about 0.3-0.4, not 0.6-0.8).
  It moved parts of Burn It Down's label captions, which it has no business doing.
- "What Kinda Man" (80 s skit): captions 6 of 7 parts agree; karaoke-version transfer and lyrics-site timing both
  fail on it. Listening (Vosk) runs but hears too little (26 and 58 words).
- Library went 317 -> 303: junk videos retired, and `settle` (working for the first time) retired karaoke versions,
  some of them wrongly (see fixes). Retired files are in `karaoke-songs\retired`, nothing is deleted.

**Fixed in v65:**
- Label captions are never moved by the singing check (second opinion only; grade B, A when the check agrees).
- Moving a part of a song now needs strong evidence (match >= 0.3 and 0.1 better than where the words are).
- Grading: words read off the screen are C/B (D/C under 12 lines), not B/B. `settle` only retires a version that is
  a whole grade worse than one that is itself good; a missing fill no longer decides it.
- The artist's own channel counts as trusted when its name is in the search (not just the title).
- `/voice?file=<video file>`: work out that song's voice timing next (for testing by hand).

## Dec 11, 3:35 am: FIRST REAL VOICE TIMING SCORES (PC version 66)
Run by hand on the karaoke PC (`/voice?file=`), two Parker McCollum official videos, scored against the label's own
captions (a person's timing). The lyrics given to it were the caption text.

| Song | Lines | Within 0.4 s of the captions | Within 1 s | Typical miss | Worst | Time on this PC |
|---|---|---|---|---|---|---|
| What Kinda Man (80 s skit first) | 46 | 43 (93%) | 45 | 0.13 s | 1.1 s | 528 s (first run, models downloading) |
| Burn It Down | 42 | 35 (83%) | 41 | 0.30 s | 1.2 s | 374 s (286 separating, 82 listening, 1 fitting) |

- Voice timing lands 0.12 to 0.27 s AFTER the caption on the typical line: captions come up just before the line
  is sung, so voice timing is probably the closer of the two to the singing itself.
- Burn It Down was placed with no hints at all (`how: free`).
- `conf` (letters heard) by bucket, 88 lines: 0.7+: 32 lines, all within 0.6 s. 0.5-0.7: 39 of 40. 0.3-0.5: 12 of 14.
  Under 0.3: 2 lines, both fine. So far low conf does not mean wrong; the two 1 s misses had conf 0.40 and 0.62.
- Cost: 6 to 9 minutes a song, nearly all of it Demucs. 113 sing-alongs = roughly 12 to 17 hours. Too slow for one
  night; fine over a few, and tomorrow's task should look at a faster separation setting.
- Only two songs, one artist, clean country vocals. Eight more label-captioned videos are queued by hand tonight.

v66: the singing check's whole-song move needs a solid match (>= 0.25; "Lean On" was moved 19 s on 0.17);
`shift_map` gives up when it sees more than 3 jumps ("Spin You Around" reported 12).

- **v67 (4:05 am):** a retired upload was being fetched again as the "next best" (21 replacement fetches in half an
  hour, e.g. "Last Night" u-AR6JBjj3M retired at 1:51 and back by 3:57). `retire()` now remembers it in `tries.json`
  under `_retired` and nothing fetches it automatically again. Voice timing tests asked for by hand now run before
  the queue (the 4 am prep batch would have kept them waiting for hours). Eight more label-captioned videos queued.
  Seen but not fixed: the karaoke-version picker takes odd uploads as replacements ("Ukulele Karaoke", "Stripped
  Version", "with backing vocals"); it needs the same kind of rules the sing-along picker got.

## Dec 11, 5:30 am: voice timing on TEN real songs (PC version 68)
All ten official videos with label captions, run by hand overnight, scored line by line against the captions.
Where the line counts differ the lines in use weren't the captions, and each voice line was scored against the
nearest caption, which makes those rows rougher (marked *).

| Song | Lines | Within 0.4 s | Within 1 s | Typical miss | Worst | Secs |
|---|---|---|---|---|---|---|
| Parker McCollum, What Kinda Man | 46 | 93% | 45 | 0.13 | 1.1 | 523 |
| Koe Wetzel, Good Die Young | 29 | 93% | 27 | 0.16 | 18.6 | 287 |
| Kacey Musgraves, Mexico Honey * | 41 | 87% | 41 | 0.22 | 0.8 | 365 |
| Parker McCollum, Burn It Down | 42 | 83% | 41 | 0.30 | 1.2 | 369 |
| Kacey Musgraves, Dry Spell * | 35 | 77% | 32 | 0.18 | 4.9 | 388 |
| Post Malone / Blake Shelton, Pour Me A Drink | 57 | 73% | 55 | 0.18 | 1.5 | 289 |
| Post Malone / Luke Combs, Guy For That | 37 | 67% | 27 | 0.26 | 34.8 | 288 |
| Carly Pearce / Riley Green, If I Don't Leave * | 34 | 61% | 32 | 0.32 | 1.2 | 320 |
| Kane Brown, Woman * | 51 | 60% | 32 | 0.13 | 2.7 | 316 |
| Thomas Rhett, After All The Bars Are Closed | 66 | 59% | 51 | 0.32 | 3.7 | 302 |
| **All ten** | **438** | **74%** | **87%** | 0.13 to 0.32 | | about 320 a song |

What it shows:
- When it's right it's very right (typical miss a fifth of a second), and it's right for most lines of every song.
- **It fails in clumps, at the start and the end.** "Guy For That": the first lines were put 15 to 35 s early (on
  the video's talking intro) and the repeated closing line ("Ain't got a guy for that", six times) 4 to 21 s late.
  "Good Die Young": first line 18.6 s early, last line 14.6 s late. Repeated lines and non-song speech are the
  weak spots: the fit is free to slide a repeated line onto any of its repeats.
- **`conf` is only a weak warning.** Under 0.3: 40% of lines within 0.6 s. 0.3-0.5: 77%. 0.5-0.7: 87%. 0.7+: 85%.
  Several of the worst misses had conf 0.6 to 0.9. A conf cut-off alone will not catch the clumps.
- The clumps are far from any sane timing (15 to 35 s), so a cross-check against the rough timing already in use
  (captions, lyrics site) should catch them: keep voice timing where the two agree within a few seconds, and where
  they don't, fit that stretch again held near the rough timing. That is the first thing to try tomorrow.
- About 5.5 minutes a song once the models are on the PC. 113 sing-alongs = about 10 hours.

v68: the simple singing check said "off" for 90 of 123 sing-alongs overnight, including songs where label captions
and voice timing agree to a fifth of a second. It can't be trusted to fail a song by itself: "off" now needs most
of the song clearly elsewhere on strong matches; otherwise the song is "unclear" (not checked, grade C).

## Dec 11, 6:50 am: where the night ended (PC version 68, no errors in the log since 4:08)
- Library 415 songs (225 karaoke, 190 sing-along) after the 4 am batch. Graded 408: B 180, C 110, D 90, F 28.
  Good to go: karaoke 108 of 220, sing-along 51 of 188. Reviewed start to finish so far: 67 (20 improved); 218 left.
  39 weaker copies swapped out (in `karaoke-songs\retired`).
- The PC's own scorecard (`status?voice=1`), 10 songs: voice timing vs label captions 77% of 403 lines within
  0.4 s, typical miss 0.23 s. **On the 4 of those songs whose words in use were NOT the captions, today's way was
  within 0.4 s on only 29% of 130 lines, typical miss 5 s.** Voice timing is far better than today's way wherever
  there are no label captions to lean on. 326 s a song. 180 sing-alongs still to do (it only runs after the review).
- The overnight watch ended here; no check is scheduled.

## Dec 11, 7:30 am: VOICE TIMING SWITCHED ON (PC version 69) -- branch `claude/voice-timing-on`

Andrew asked to "fix all" the open items from the morning summary. What changed:

**1. Voice timing is now used, not just scored** (`wordfinder.py`: `voice_merge`, `voice_fills`, `voice_apply`, `label_caps`, `voice_on`).
- The weak spot was clumps: lines at the very start/end landing 15-35 s out (talking intro, a closing line repeated).
  Fix = `voice_merge`: the timing already in use may sit in the wrong place, but the gaps between its lines are right.
  Any voice line that breaks from its neighbors by more than 1.5 s is put back where the neighbors say. One clearly
  heard line alone between two good ones is kept (there the rough timing is what's off).
- Scored on the real overnight results (6 songs whose label captions line up 1:1, 277 lines): raw voice 76% within
  0.4 s / 89% within 1 s, worst line 34.8 s. After the fix, worked from a deliberately bad starting timing (7 s late,
  jittery): 76% / 92%, worst line 3.8 s. Worked from good timing: 82% / 96%, worst 1.5 s.
- What it does per sing-along (`voice_apply`):
  - words timed by the label's own captions: line times stay (a person set them); voice adds the word-by-word blue
    fill; if voice agrees on 85%+ of lines the song is graded A (two independent checks agree).
  - every other sing-along: lines move to the voice timing (0.15 s early, `voice_lead`, like captions), fill and line
    ends come with it, `via` becomes "voice", graded A when 85%+ of lines were kept, B otherwise. The old lines are
    kept in `lines_before_voice`.
  - not used when under 70% of lines kept or the singing was heard poorly (`VOICE_OK`); those go to the old review.
- Songs already worked out overnight are put to use from their saved results at once (no 5-minute rerun). If the words
  were redone since, the song is worked out again.
- Order of work when nobody's singing: the review (karaoke versions) and voice timing (sing-alongs) now take turns;
  sing-alongs that aren't good enough go first, label-caption ones last. The old review skips a sing-along until voice
  timing has had its go. `cached()` no longer retries a voice-timed song.
- Switch: `"voice_use": false` in wordfinder.json turns it back to score-only. `voicealign.py` also saves the losing
  try's times (`alt`) for later study.
- On-the-fly songs are unchanged: the fast way first (seconds), voice timing upgrades them later while idle.
- Tested on copies of the PC's real cache files end to end (9 of 10 put to use: 3 fully, 6 fill; the 10th had its
  words redone and gets worked out again). NOT yet confirmed by ear -- still needs Andrew to play a few.

**2. Karaoke version picker** (`barkaoke.py` `ODD_KARAOKE`): ukulele / piano / acoustic / stripped / lower-higher key /
guide melody / slowed / nightcore uploads lose 6 points unless the search asks for that ("Piano Man" is fine).

**3. Guest page**: songs already on the PC show "Words checked" or "Words still being checked" in search results
(word finder `/ok` -> player `WORDS_OK` -> `words` on search results -> ticker passes it -> `play.html` `verTag`).

**4. App**: the Voice timing box now says how many sing-alongs it's in use on.

**5. Removing a song from the Basement Top 10 now works** (`ticker.py` `Plays.hide`, `Plays.same`). Two bugs: songs
played on the karaoke PC are keyed "pk:..." and the remove code cut the key at the last colon, so they were never
found; and the same song is often counted under several keys (Spotify's copy, the PC's copy, a remaster), so hiding
one let its twin move up into the same spot. Remove now hides every copy of that song (same title + first artist).

**6. "Ready now" marks on the guest page's song lists (PC version 70, branch `claude/ready-labels`).** Every list
(Basement Top 10, USA Top 100, genres...) shows "Ready now · words checked" or "On the PC · words still being checked"
under a song, for the kind the guest has picked (Sing along / Karaoke). No mark = not on the PC yet.
Path: player `/api/ready` ({kind: {squeezed song name: 1/0}}) -> ticker `/api/songs?ready=1` (`PIKARAOKE.ready_songs`,
cached a minute) -> `play.html` `readyLoad` / `readyMark` (matches title + first artist inside the PC's file name).

**7. Songs no lyrics site has: YouTube's automatic captions become the words (PC version 71, branch
`claude/captions-as-words`).** Before, automatic captions were only used to TIME lyrics we already had; with no lyrics
the song got nothing (grade F). Now `from_captions` -> `heard_lines` turns the captions themselves into lines
(refused when it's just a few scattered words), marked `words_from: "heard"`, words graded C at best (a machine heard
them: expect some wrong words, lines broken mid-phrase). Voice timing then sets the timing and fill as for any song.
Tested on two real caption files from the PC (41 and 42 lines).
v71 is merged (8:20 am).

**8. Songs with no words AND no captions: the PC writes the words down itself (PC version 72, branch
`claude/hear-the-words`). BUILT BUT NEVER RUN FOR REAL -- first real run is on the PC.**
- `voicealign.py --hear video out.json models`: Demucs isolates the voice -> Whisper (`openai/whisper-small` through
  the transformers already installed; ~1 GB download the first time, no new pip package) writes the lines ->
  `tidy_heard` drops "[Music]", "thanks for watching", a line repeated 4+ times -> the usual voice timing places
  every word. Output `heard_lines` + `lines`.
- `wordfinder.py` `hear_one` (idle only, after the review and voice timing in the worker's turn): any sing-along
  whose saved words are status "none". `heard_result` keeps only lines whose letters were really heard (conf >= 0.2),
  needs 8+ lines / 40+ words / half of what Whisper wrote; saves as via "voice", `words_from: "heard"` (words grade C),
  result file `words-cache/voice/<name>.heard.json`. A failure is remembered (`hear_v`, `hear_error`), song stays as is.
  Off switch: `"hear": false` in wordfinder.json.
- Tested here: the cleanup, result handling, grading, and the safe "not installed" path. NOT tested: Whisper itself
  (model can't be downloaded in the cloud workspace). CHECK ON THE PC: log lines "written down from the singing" /
  "tried to write the words down"; first test case is Ashley Wineland "Heartbreak Boots" (`EYJIZVvsP4w`). If the
  pipeline call errors, the error text is in `hear_error` in that song's cache JSON and in the log.

**9. "Update Karaoke" button on the PC's desktop (PC version 73, branch `claude/update-button`).** `apply.ps1` saves
`C:\ProgramData\karaoke\update-now.ps1` and makes `C:\Users\Public\Desktop\Update Karaoke.lnk` (runs as admin: one
"Yes" on the Windows prompt). It shows installed vs latest version, starts the "Karaoke PC sync" task if they differ,
waits for it, then shows player version / songs / free space and what the word finder is doing. To pin it: right-click
-> Show more options -> Pin to taskbar. NOT tested on Windows (written and syntax-read only; no PowerShell here).

**10. FIRST REAL RUN of writing words down (item 8): it works.** Dec 11, 9:58 am, PC on v74, Ashley Wineland
"Heartbreak Boots": 47 lines, 98% of what was heard kept, 682 s including the one-time model download. The words read
as real lyrics ("And take off your heartbreak boots", "Hey, I've seen your car before"), with ordinary mishearings
("trouble with the capital city" for "capital T"). Two cleanup flaws seen and fixed in v75 (branch
`claude/heard-cleanup`): long pieces weren't cut into lines (15+ words on one line) -> `cut_line` cuts at commas/full
stops, max 8 words; "Oh, oh, oh" x100 over a held note -> trimmed to three. `HEAR_V` = 2 so songs written down by v74
are redone; the raw Whisper pieces are now saved (`chunks` in the .heard.json).
**Karaoke PC memory, settled Dec 11, 11:03 am: 16 GB, 14.9 GB usable (was 4.9).** Two separate problems: (1) the
BIOS (Del at power-on -> Advanced -> UMA Frame buffer Size) had the graphics holding 3G; now 1G. (2) one of the two
spare Kingston 8 GB DDR4-2666 sticks Andrew fitted is bad: Windows showed "16 GB, 2 of 2" but the BIOS only brought up
8192 MB. Now running the PC's original 8 GB stick + the good Kingston. Windows settings were never the cause
(msconfig/bcdedit clean). PC is on a Windows 11 preview build (26300). "Auto Power On" in the BIOS was Power Off;
Andrew was told to set it to Power On (not confirmed). Voice timing / Whisper now have real headroom.

**11. THE TICKER CAN BE OFF: the karaoke PC stands in (PC version 76, merged Dec 11 ~11:35 am).** Andrew unplugged
the ticker and lost the apps, because both pages are served by the Pi. Now:
- **One address that always works: `http://karaoke.local/` (the app) and `http://karaoke.local/play` (guests)**, or the
  PC's IP (192.168.4.90 at last check). The player (`barkaoke.py`) runs a "front door" on port 80 (`Front`,
  `front_door`; also `/app` and `/play` on :5555). Ticker on -> it sends you to the ticker. Ticker off -> to the PC.
- `standin_loop` checks the ticker's port 80 every 15 s (`ticker_hosts`: 192.168.5.0, ticker.local). 3 misses (~45 s)
  -> starts `ticker.py --standin --port 8080` from `C:\ProgramData\karaoke\standin\` (its own copy of ticker.py,
  the two pages, icons, fonts; log `standin.log`). Ticker answers twice -> stops it. The stand-in also exits by itself
  when the player says the ticker is back, or the player is gone for 3 min.
- `--standin` (ticker.py): no LEDs, no Spotify, karaoke link forced to 127.0.0.1:5555, only `pikaraoke_loop` + the web
  server. Both pages get `<body class="standin">`: the app shows a banner and its Music part only; the guest page
  shows Music only (no trivia / pick'em, the stand-in has no real scores).
- The TV's "scan to pick your song" code now comes from `/api/qr` (pip `segno`) and points at the PC's front door,
  so it works with the ticker on or off; the old built-in code (ticker's address) stays as the fallback.
- Limits: the stand-in has its own empty play counts (Basement Top 10 is empty while the ticker is off; plays during
  that time aren't added to the ticker's counts); jukebox/Spotify control needs the ticker.
- Tested in the cloud workspace end to end (takeover after ~45 s, both pages through the front door in a phone
  browser, the TV code). NOT tested: on Windows (port 80 bind + firewall rules "Karaoke front door" 80 and "Karaoke
  stand-in apps" 8080 added by apply.ps1), karaoke.local from phones, and the hand-back when the ticker returns.
  Check `http://localhost:5555/api/standin` on the PC: ticker_up, running, listening, front, note.

**12. Guest page: one tap, no wait for ready songs, and a Remove button (PC version 77, merged Dec 11 ~12:50 pm).**
Andrew: "there's such a pause after you hit a song", then "does it really need double tap? how about a remove button".
- No more tap-twice anywhere on the guest page: one tap on a list song or a search result puts it in line.
- Songs already on the PC with checked words skip the YouTube search (that was the pause): the player's `/api/ready`
  now returns `[ok, youtube id, title, seconds, channel]` per song and `play.html` `readyHit` builds the pick from it.
  Other songs still need the search (button shows "Finding…", a few seconds).
- Guests see **✕ Remove** on their own songs in "Up next" (`button.unpick` -> POST /api/songs `{action:"unpick"}` ->
  `PIKARAOKE.unpick` / `SPOTIFY.unpick`; refused unless the name matches the song's singer). `guest_line` rows now
  carry the player's `id`. Names are on trust: someone typing another guest's name could remove their song.
- Follow-up the same hour (ticker only, no PC version change): Andrew saw "Finding…" then the button just went back
  to Sing. The song HAD been added (it went straight to playing because the line was empty), but nothing on screen
  said so. Now a green bar at the bottom of the screen (`flash`, `addedMsg`) says "✓ <song> is in / You're number N
  in line / It's starting now!", red when it couldn't be found or was refused, and the button reads "✓ Added" for 6 s.
- Also: the PC's address was seen as 192.168.4.100 (not .90) at 12:35 pm; no router reservation yet.

**13. Songs singers actually pick go first for voice timing (PC version 78, merged Dec 11 ~1:05 pm).** Andrew sang
"Sweet Caroline" (sing-along, `5JfU4PKgmJc`): words two full lines ahead by the end. Its words were still the QUICK
kind from Dec 10 (borrowed from the karaoke version, shifted -20 s, never reviewed, no voice timing): one of the ~170
sing-alongs voice timing hadn't reached. Fixes: (a) asked the PC by hand to voice-time it next (`/voice?file=`);
(b) `want_voice` in the word finder's `watcher`: any sing-along playing or in line that has no voice timing goes to
the front of `VA_FIRST` (done as soon as nothing's playing; keeps its place if a guest interrupts). Also fixed a
busy-loop the worker would have had while `VA_FIRST` waited during a song. Check after: its cache JSON should show
`via: "voice"`; ask Andrew to sing it again.

**14. Top 10 showed "Sweet Caroline" twice (ticker only, merged Dec 11 ~1:15 pm).** One row was Spotify's count
(Neil Diamond), the other the karaoke PC's copy (no artist). `Plays.merged` now adds copies of a song together for the
Top 10 and "most asked for" (`Plays.copies`: same title, and same first artist or one side has no artist); remove
hides every copy. Counts are simply added; if one play was ever recorded under both copies it counts twice.

**15. "Current song is not the real singer" (PC version 79, merged Dec 11 ~1:30 pm).** "I Never Lie" played a The
Voice contestant's performance (`VwAVaiU4Q7k`, channel "The Voice"). Nothing in its title says "cover", the live rule
only scored it low, and once it was on the PC it was listed first like any local copy (flat score 10, and its words
had been "checked"). Fixes in `barkaoke.py`: `SOMEONE_ELSE` / `someone_else()` (talent shows, show channels,
`X sings "Song"`, `"Song" by Artist` uploads; never applied to VEVO / Topic channels) scores 0.5 unless "cover" was
asked for; copies on the PC are no longer first just for being there (other-singer / cover / never copies go to the
bottom with `other: true`; words-checked copies go before unchecked ones); `/api/ready` leaves out anything that
isn't the record itself, so the one-tap pick can't choose it; `purge_junk` retires talent-show copies even when a
guest's tap fetched them (this one goes to `retired` at the next player start). `play.html` list taps skip
`other` results. Known leftover: a lyrics channel whose name is in its own title ("... | BUGG Lyrics") still counts
as "trusted" (5.0); the Garth Brooks "Friends in Low Places" sing-along on the PC is one of those.

**16. Guest page said "Couldn't find" for songs that are on the PC (ticker only, merged Dec 11 ~1:40 pm).** The
list-tap check compared the song name against each result with `norm()`, which cuts everything after " - ". Every
result titled "Artist - Song" became just the artist and was thrown out ("Zach Bryan - Something In The Orange" ->
"zachbryan"). Andrew hit it on 3 of the Top 10. It is also how the Voice contestant got picked for "I Never Lie": it
was the only result without " - " in its title. Now the check uses the whole title (`flat` / `whole` in the
`#sgIdeas` handler). Same push: Top 10 also merges a PC copy whose name is the wrong way round ("Morgan Wallen &
Jelly Roll" by "Been By Now"; `Plays.copies` swapped rule).

**17. Word finder's scorecard was crashing (PC version 80, merged Dec 11 ~1:55 pm). MY BUG from v72.** Songs whose
words were written down (Whisper) saved their voice record without "took"; `voice_summary` did `va["took"]` ->
`KeyError`, so every `/status?grades=1` / `?voice=1` request failed (60 times in the log by 1:16 pm): the app's
Karaoke report cards and Voice timing box couldn't load. The worker itself was never affected. Fixed (`.get`), the
written-down count now comes from the saved files (`wrote`, `wrote_failed`; the old `heard` key clashed with the
median-heard number), and new written-down songs save `took`.
"Something in the Orange" (`lA8F9sIhGdg`), Andrew 1:19 pm: "wrong after half way". The PC already knew: three
methods overnight all judged "off" by the singing check, two lines share one time (130.7 s), and the guest page said
"words still being checked". Queued for voice timing at 1:16 pm by the picked-songs-first rule. Check its result.

**18. Voice timing can now run WHILE songs are playing, for picked songs (PC version 81, merged Dec 11 ~2:10 pm).**
Andrew: "why didn't it try to do it on the fly rather than use the bad version?" Until now voice timing only ran with
nothing playing. Now (`voice_one` busy mode, `queued_now`, worker's `busy_try`): a sing-along that a singer picked
(playing or in line, in `VA_FIRST`) is voice-timed during other songs, on 2 threads (`voicealign.py --threads=2`,
`voice_busy_threads`) at low priority; songs waiting in line go before the one already on; it stops at once if a new
song needs its first words, and keeps its place. A job started at full speed while idle is still stopped when a song
starts, then restarts gently. Off switch: `"voice_while_playing": false` in wordfinder.json. The guest page warns when
a picked song's words aren't checked. Tested with a stand-in for the heavy tool (runs during a song, gets --threads=2,
result put to use, gives way to a new song). NOT measured on the PC: how long it takes on 2 threads, and whether the
TV's video stays smooth while it runs. Watch the first party night; the log says "voice timing started while a song
is playing".
A song that starts straight away (empty line) still plays its first time on whatever words it has: 5 minutes of
work can't be done in zero seconds.

**19. A picked song with FAILING words is fixed before it plays, like a brand-new song (PC version 82, merged Dec 11
~2:40 pm).** Andrew: "not really on the fly, but process it like it was the first time if it gets failing grades."
- Word finder: `fixable()` = sing-alongs whose grade fails and that haven't had voice timing; in `/status` as
  `fixable` (+ `voice_secs`, `voice_running`). The player's `/now_playing` gives `holding_file` while it holds a song;
  the watcher puts that song first for voice timing. Voice timing now treats "a song is on the TV" as the busy case
  (held song = nothing on, so it runs at full speed); a picked song's job is no longer killed when another song starts.
- Player (`barkaoke.py`): `needs_fix(e)`; the "up next" card holds such a song with a countdown ("Getting the words
  right…") until the word finder says it's fixed, at most `fix_wait` (420 s), then it plays as it is and isn't held
  again. `advance()` lets ready songs go ahead of ones being fixed; a held song steps aside after 8 s when another
  singer's ready song is waiting, and keeps being fixed during that song. Off switch: `"fix_first": false` in
  barkaoke.json.
- Guest page: picking an unchecked song says it may take up to about 5 minutes and that Ready now songs go first.
- LIVE-TESTED in the cloud workspace with the real player and word finder and a 14 s stand-in for the heavy tool:
  (1) failing song alone: held, fixed, released, plays; (2) failing song then a ready one: ready one plays first, the
  failing one is fixed meanwhile and plays next with the new words. NOT tested on the PC with the real 5-minute job:
  watch the first real hold (TV shows the countdown; log: "picked by a singer…", "voice timing put to use").
- Only FAILING songs are held. A song that passes its grade but isn't voice-timed yet plays at once and is
  voice-timed in the background (item 18).
Note for Andrew's "Nine Ball was fast": it had no wait because its 5 minutes were done at 7:45 am, in the background.

**20. PLAN: move the heavy word work to a rented graphics card (RunPod). Decided Dec 11 ~1:50 pm, NOT built.**
Why: voice timing takes ~5 min a song on the karaoke PC's processor; Andrew is fine with up to ~$20/month.
- Agreed shape: the box at the TV (PC now, maybe a Pi 5 for a second unit later) downloads the video and plays it;
  it sends only the song's SOUND to RunPod; RunPod does all the words work (isolate the voice, time every word,
  write words down when there are no lyrics, grade) and returns one words file. Downloads stay at home because
  YouTube tends to refuse data-center machines. Today's quick method stays on the PC as the fallback.
- Order: voice timing first (proves the hand-off), then the rest of the words work.
- RunPod account: exists, connected to Claude as a custom connector (`https://mcp.runpod.io/`, tools
  `mcp__Runpod__*`; Andrew signed in himself). At 1:55 pm: balance $0.00 (prepaid), no endpoints, nothing created.
  Andrew must add credit himself. RunPod's rules for these tools: every billable create needs the plan + hourly price
  shown to Andrew and his "go" first; list what was created afterwards.
- Not decided/unknown: how the worker image gets built (RunPod can build from a GitHub repo; the MCP tools can't
  build images), exact price per song, cold-start time. Listed price seen Dec 11: RTX 3090 $0.50/h, RTX 4090 $0.89/h.
  RunPod's own guides are readable through `mcp__Runpod__list-guides` / `read-guide` (golden paths 03, 05, 09, 23, 26).
- The gaming PC with an NVIDIA card was the free alternative; Andrew leaned to RunPod.
- **Status 2:05 pm: $50 credit added. Plan + price shown to Andrew (one serverless endpoint `karaoke-words`, pools
  AMPERE_24 at $0.75/h serverless, fallback AMPERE_16 at $0.58/h, min 0 / max 1 worker, 60 s idle, no volume; a public
  PyTorch image that fetches the handler from this repo at start, because `create-endpoint` needs an image and the MCP
  tools can't build one). He has NOT said go. Nothing created, nothing spent.**
- **Status 2:20 pm: RunPod speed test attempted, did NOT run; RunPod now PAUSED.** Andrew said go for the speed test.
  Created serverless endpoint `karaoke-words`, id `29iyc5gtdj9abh` (image `runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404`,
  pools AMPERE_24 + AMPERE_16 excluding L4, start command installs demucs/transformers/runpod and fetches
  `runpod/handler.py` from this repo). Every worker's container exited ~40-80 s after starting, before taking a job;
  the tools returned no container output, so the cause isn't known (best guess: pip on the Ubuntu 24.04 image; a
  venv version of the command was set but not seen running). Both test jobs were cancelled. The endpoint is left in
  place with workers max 0 so it cannot run or bill. Nothing else was created. `runpod/handler.py` itself starts fine
  (tested locally with the RunPod SDK's test mode).
- **Then the other chat reported a much faster method (Andrew, 2:13 pm): ~10 s a song on a 2-core cloud machine
  vs ~320 s today, 95% of lines within 0.4 s of hand-made timing, 97% within 1 s; a lighter tool removes the music
  and a small model built for sung lyrics does the listening; both MIT-licensed from GitHub.** If that holds on the
  karaoke PC, a rented graphics card isn't needed for timing at all. RunPod stays parked until that's settled.
- **The second chat reported (2:50 pm by Andrew's clock): fast voice timing is built and merged as PC version 83, see item 21. It
  did not need a graphics card. The voice parts of `wordfinder.py` are free for either chat again; `git pull` first.**
- **TWO CHATS ARE NOW WORKING ON VOICE TIMING.** Andrew started a second chat at extra effort on the "5 minutes a
  song" problem (`TASK-voice-timing.md`). To avoid stepping on each other: that chat owns `karaoke-pc/voicealign.py`
  and the voice parts of `karaoke-pc/wordfinder.py` until it reports; this chat holds off on those files. Whoever
  works next: `git pull` first, read items 10-20, and bump `pc-version.txt` from whatever main says (82 at 2:05 pm).
  The extra-effort design may assume a rented graphics card is available (this item).

**21. FAST VOICE TIMING: the same job in seconds (PC version 83, merged Dec 11 ~2:50 pm by Andrew's clock). Built in the second chat
(the extra-effort one). NOT yet seen running on the PC.**
Andrew's ask: make voice timing much faster than 5 minutes a song (`TASK-voice-timing.md`).

*What it is* (`karaoke-pc/fastvoice.py`, new; same command line and result file as `voicealign.py`, which is untouched):
1. Music taken away by Spleeter's 2-stem U-Net: Deezer's published weights (`2stems.tar.gz` from their GitHub release,
   MIT) run in PyTorch. `read_checkpoint()` reads the TensorFlow checkpoint with plain Python; TensorFlow isn't needed.
2. Listening by a small model made for SUNG lyrics: Huang, Benetos & Ewert, "Improving Lyrics Alignment through Joint
   Pitch Detection" (ICASSP 2022), `github.com/jhuang448/LyricsAlignment-MTL` (MIT; three checkpoints, pinned to commit
   `dde5139` and checked by size and SHA-256 on arrival). Their "Baseline" model sets the timing, their "BDR" helper
   says where lines start, their "MTL" model lines the song up a second time by itself.
3. The lyrics as sounds (CMU dictionary via `pip cmudict`; unknown words sounded out with the weights inside
   `g2p_en`, installed `--no-deps` because its own code needs nltk downloads) laid over that with the same forced
   alignment as `voicealign.py`.
4. **`sure`**: a line both models put within 0.3 s of each other. Per song, `sure` = the share of such lines.
Models: about 200 MB, fetched once into `C:\ProgramData\karaoke\models\fast` (by `apply.ps1`, or on first use).

*Measured in the cloud workspace (2 cores, no graphics card) on JamendoLyrics, English: 20 real songs (pop, rock,
hip-hop, reggae, metal, R&B), 868 lines, word times made by hand.* Run through the real program, one song at a time:

| | Lines within 0.4 s | Within 1 s | Typical miss | More than 5 s out | Seconds a song |
|---|---|---|---|---|---|
| **Fast voice timing (as shipped)** | **94.7%** | **97.1%** | 0.04 s | 1.2% | **17** (2 threads, whole program) |
| Slow voice timing on the PC (10 country songs, vs label captions; different songs and yardstick) | 74% | 87% | 0.13-0.32 s | clumps of 15-35 s | 320 |

- Where the 17 s go: start-up and loading 3-4, decoding 0.9, taking the music away 6.5, listening (three models) 5.5,
  fitting 0.7. One listening model and no second opinion: about 10 s.
- **`sure` works as a warning, which `conf` never did for the slow way:** sure lines (90% of all) are within 0.4 s
  98.0% of the time; unsure lines 64.7%. Songs with `sure` >= 0.85: 17 of 20, every one of them 90%+ on time. The three
  below 0.85 scored 77%, 79%, 80%.
- Why these parts (all on the same 20 songs): MTL model alone 89.5% / 92.2% (5% of lines more than 5 s out); Baseline
  alone 92.7% / 96.0%; Baseline + line starts 94.7% / 97.1%; averaging the two models + line starts 94.9% / 96.8% (no
  better, so the second model is only the second opinion); vocals net alone instead of both Spleeter nets: 1 point worse.
- Same failure kinds as the slow way, just rarer: a line after a long instrumental break put at the start of the break
  (40 s out), sung "ah / whoa" lines, a repeated chorus slid by one repeat, one R&B song it hears poorly (`sure` 0.38).
- What plays after the word finder's own rules (`fast_apply` = `voice_merge` + the gates), starting from rough timings
  like the quick method's: 19 of 20 songs used; on those about 98% of lines within 0.4 s and none more than 5 s out
  when the rough timing's spacing is right (86-93% over all 20 songs depending on how bad the rough timing was; the
  20th song is left as it was).
- The "near" try (lines held within 20 s of the rough timing) never won on these songs, with good or bad rough
  timing. It costs half a second, so it's still there.

*In the word finder* (`wordfinder.py`, section 3h: `fast_one`, `fast_apply`, `fast_summary`, `fast_verdict`,
`fast_on`, `fix_secs`; the slow way's code is unchanged except one line in `voice_apply` and one in `want_voice`):
- `fast_one()` runs first in the worker's loop. Nobody singing: every sing-along that hasn't had it, the
  label-captioned ones first. Result in `words-cache/voice/<song>.fast.json`, notes in the song's cache under `fa`
  (`sure`, `took`, `vs_caps`, `vs_voice` = against the slow way's result, `vs_now`, `use`).
- **The test (`fast_verdict`): it changes nothing that plays until, on THIS PC, it has been scored against the label's
  captions on at least 5 songs / 150 lines that the slow way was also scored on, and is no more than 5 points behind
  the slow way (and at least 60%).** The evidence is kept in `words-cache/voice/fast_test.json` and only grows.
  `"fast_use": true / false` in wordfinder.json overrides the test; `"fast": false` stops it running at all;
  `"fast_test": {"songs": .., "lines": .., "behind": .., "least": ..}` changes the bar.
- Once it passes: used on sing-alongs the slow way hasn't done (`va` missing). Same rules as the slow way: lines that
  break from their neighbors are put back, label captions keep their line times and get the word-by-word fill. Needs
  `sure` >= 0.6 and 70% of lines kept. Grade A when both are 0.85+, else B (`vcheck.how` = "fast"). Old lines stay in
  `lines_before_voice`. **The slow way still does every such song later, when nobody's singing, and its result then
  replaces the fast one** (that order can be flipped once the PC's numbers are in).
- While people are singing (and only once it's in use): only the songs they picked, on 2 threads. A picked or HELD
  song (item 19) gets the fast pass first, so the hold should last seconds; if the fast result isn't good enough the
  slow job takes over exactly as before. `/status` `voice_secs` says ~25 s for a held song the fast way hasn't tried.
- It gives way to a new song's first words, and background work gives way when somebody gets in line.
- Safety: 4 failures in a row switch it off (`voice.fast.off` says why); a failed model download is retried after 15
  minutes; a song whose words are redone is scored again by itself.
- `/fast?file=<video file name>`: do this song next (by hand). `/status?voice=1` -> `voice.fast`. Phone app: Karaoke ->
  report cards -> "Fast voice timing" box (done / to go, seconds a song, fast vs slow on the same songs, in use or not).

*Tested:* the alignment numbers above (real songs, real program). Live in the cloud workspace with the real word
finder, the real `fastvoice.py`, a stand-in player and 13 of the test songs set up as sing-alongs whose words were 3-8 s
off: it downloaded its models, passed its test on 5 label-captioned songs, then fixed the 8 failing songs (319 lines:
0% within 0.4 s before, 95.6% after, 98.7% within 1 s, worst line 3.2 s), a picked song during another song (2
threads, 17 s), a held song, and gave way to a new song. Also run under torch 2.5.1 (the PC's version).
*NOT tested:* Windows and the karaoke PC itself (speed, the installs in `apply.ps1`, written without PowerShell here);
country songs; videos with a talking intro; the slow way on the same test songs (its models can't be downloaded in
the cloud workspace, so the head-to-head happens on the PC, against the label's captions).

*Check on the PC first:* update.log shows "fast voice timing: models ready"; `status?voice=1` -> `voice.fast.off`
empty, `done` climbing, `secs_a_song`; after a few idle minutes `same_songs` (fast vs slow) and `trusted` / `why`;
wordfinder.log lines "fast voice timing worked out in N s" and "fast voice timing put to use". Then Andrew's ear.

*RunPod (item 20):* if the PC's numbers hold, a rented graphics card isn't needed for timing. Leave it parked.

*Next, once the PC has numbers:* (a) if fast is as good as slow, make it the main method and run the slow way only on
songs where `sure` is low; (b) hold a NEW sing-along the ~20 s until its fast timing is in, so first plays are
voice-timed from the first line (add "no fast timing yet" to `fixable()`); (c) keep `fastvoice.py` loaded between
songs to save the 3-4 s start-up; (d) numbers in lyrics ("24", "1999") are skipped, spell them out.

**22. WHY FAST VOICE TIMING TOOK A MINUTE ON THE PC, first move (PC version 85, Dec 11 ~3:30 pm by Andrew's clock;
second chat). Step 1 of the plan in the line at the top. NOT yet seen on the PC.**
The 17 s was measured on a 2-core cloud machine at normal priority. On the PC the job ran with three brakes on, all of
them there to protect the TV's video and none of them needed when nothing is on the TV:
- `LOW` = Windows' idle priority class (set twice: by the word finder and inside `fastvoice.py`);
- the word finder is a Scheduled Task registered without `-Priority`, so it runs at task priority 7, and Windows
  hands that down to everything it starts: below-normal CPU, LOW disk priority, LOW memory priority
  (Microsoft's table: learn.microsoft.com/windows/win32/taskschd/taskschedulerschema-priority-settingstype-element);
- 7 threads on a 4-core chip (`cpu_count() - 1`), which stalls whenever anything else needs a core.
Which of these matters, and how much, is NOT known yet: nobody has looked at the per-step times on the PC.

*Changed in 85:*
- `fastvoice.py --priority=below` + `unthrottle()`: below-normal priority instead of idle, memory priority and disk
  priority back to normal, Windows 11's power throttling for background work switched off for this one program. Each
  result's `mode.set` says which of those Windows accepted (`cpu`, `mem`, `qos`, `io`). Written without a Windows
  machine: the calls are standard (SetPriorityClass, SetProcessInformation, NtSetInformationProcess) but UNTESTED;
  if one fails the job still runs and `mode.set` shows it.
- `wordfinder.py` `fast_one`: nothing on the TV -> `--priority=below`, threads = half the logical cores (4 on this
  PC; `"fast_threads"` in wordfinder.json to change). A song on the TV -> exactly as before (idle priority, 2
  threads). `"fast_gentle": true` = always the old way.
- The scorecard now says where the seconds go: `status?voice=1` -> `voice.fast.steps` = `{"gentle": {...}, "quick":
  {...}}`, each `{n, total, start, sep, listen}` (typical song; start = program start + PyTorch + loading models,
  sep = reading the sound + taking the music away, listen = listening + fitting). "gentle" covers every job run
  before 85 (their step times were already saved in each song's `fa.secs`), "quick" the new way. The phone app's
  Fast voice timing box shows both lines. `secs_a_song` follows the quick way once 3 songs have been through it.
- Results are identical to 83's and 84's (same timings line for line on the test song); only how the program is run changed.

*Read it like this:*
- quick is clearly faster than gentle -> the brakes were the problem; see how far it got.
- "getting started" is a big share (say 10 s or more) -> keep `fastvoice.py` loaded between songs (one long-lived
  helper that takes songs one after another): that removes it almost entirely. Not built.
- "taking the music away" + "listening" still dominate at 30 s or more -> that's this chip's real speed, and step 2
  (the gaming PC with the NVIDIA card as a helper on the home network, karaoke PC as the fallback) is worth
  building: expect roughly 5-10 s a song there. Needs the card's model and memory. Not built.
- Not touched: the Scheduled Task's own priority (`New-ScheduledTaskSettingsSet -Priority 4` in apply.ps1 would lift
  the word finder and everything it starts to normal disk and memory priority). Worth trying if `mode.set.io` comes
  back false or "getting started" stays slow.

**23. A HELPER ON THE HOME NETWORK does the fast voice timing (PC version 87, Dec 11 ~4:25 pm by Andrew's clock; second
chat). Built and tested with a stand-in helper; the graphics-card path has NEVER RUN. Andrew said yes to building it.**
Why: item 22's brakes were not the problem. Three readings on the PC (3:54, 4:05, 4:12 pm) settled at about 54 s a
song with every Windows setting accepted; 46 of those seconds are taking the music away (26) and listening (20). That
is this chip's real speed, about four times slower than the cloud machine the 17 s came from. Andrew has a gaming PC
with an NVIDIA card on the same network.

*How it works:*
- `fastvoice.py --serve <models> --port=5560` on the faster computer: keeps the five models loaded (on the card when
  PyTorch can really use it, `pick_device()`; otherwise that computer's processor), one song at a time, lets the
  models go after 15 idle minutes. `GET /ping`, `POST /align` (first line = JSON with the lyrics, then the song's
  sound as plain 16-bit samples). Answers the home network only.
- Every 30 s it tells the karaoke PC "I'm here": `GET http://karaoke:5556/helper?port=5560&name=..&device=..`
  (tries `karaoke`, then `karaoke.local`). The word finder remembers the caller's address (`HELPER`, good for 120 s).
  No address has to be typed anywhere. `"fast_helper": "http://x.x.x.x:5560"` in wordfinder.json pins one;
  `"fast_helper": false` = never use one.
- Word finder `fast_one`: helper there -> `fast_remote()`: unpack the video's sound here with ffmpeg (about a second),
  send it with the lyrics, get back the same result `fastvoice.py` would have written (`mode.pri` = "helper",
  `mode.device` = "cuda" or "cpu"). Helper missing, busy-failing or erroring -> `fast_local()` (the old way) for that
  song, and the helper is left alone for a minute. Same test, same gates, same `fast_apply` either way.
- The sound goes as plain samples (about 40 MB a song) so the result is the same, line for line, as the local way
  (checked). Sending the packed sound track (4 MB) also works (`fmt: "file"`) but shifted a tenth of the lines on the
  test song, so it is not used. On Wi-Fi the 40 MB may cost a few seconds; that shows up as "unpacking and sending".
- The helper restarts itself when `pc-version.txt` on main changes, fetching the new `fastvoice.py` first.
- Scorecard: `voice.fast.helper` = `{on, name, device, jobs, fails, error, seen_ago}`; `voice.fast.steps.helper` =
  `{n, total, start, sep, listen, device}` (start = unpacking + sending). The app's Fast voice timing box shows
  "Helper on: NAME (its graphics card does the work)" and the helper's own time line.

*Setting it up (Andrew, once, on the gaming PC, PowerShell as administrator):*
`Set-ExecutionPolicy -Scope Process Bypass -Force; irm https://raw.githubusercontent.com/callis11/bar-ticker/main/karaoke-pc/setup-helper.ps1 | iex`
It finds the card (nvidia-smi), installs Python 3.12 if missing, a private venv in `C:\ProgramData\karaoke-helper` with
`torch==2.7.1` from PyTorch's `cu126` index (`cu128` for an RTX 50-series card, `cpu` with no NVIDIA card), the timing
program and models, a firewall rule (port 5560, local subnet only) and a start-up task "Karaoke helper" (SYSTEM).
It ends with a test run and says whether the card was used and whether the karaoke PC answered. Remove with
`$env:KARAOKE_HELPER = "remove";` in front of the same line. Log: `C:\ProgramData\karaoke-helper\helper.log`.
WRITTEN WITHOUT POWERSHELL OR WINDOWS TO TEST ON. If a step fails, the window says which.

*Also in 87, Andrew's ask from 3:35 pm (a long line and the mini PC):* while people are singing, only songs among the
next 3 in line (`"voice_window"` in wordfinder.json; the held song counts first) get voice-timed on this PC, in play
order with failing ones first, for both the fast way (`fast_one`) and the slow way (`voice_one`). As songs finish and
the line moves up, the next ones come into view. With a helper on, every picked song is done (it costs this PC a
second each). The watcher keeps the line's order in `STATE["line_order"]`. This also fixes the first chat's note from
3:25 pm (Zombie done ahead of Dreams).

*Tested in the cloud workspace (real word finder, real `fastvoice.py`, a stand-in player, the helper running on the
same machine's processor):* results through the helper identical to the local way; six songs in line with one
playing and no helper -> only the next three done, in order; line moves up -> the next ones done; helper comes on ->
the rest done at once through it; idle library pass through the helper; helper killed mid-song -> that song done
locally, helper left alone, retried later. Also run under torch 2.5.1.
*NOT tested:* a graphics card (none here: `.to("cuda")` paths are written carefully but unrun), torch 2.7.1 on
Windows, the setup script, name lookup of `karaoke` from the gaming PC, Windows firewall both ways.

*First things to check after Andrew runs the setup:* the setup window's last lines (card used? karaoke PC answered?);
`status?voice=1` -> `voice.fast.helper.on` true and `device` "cuda"; `voice.fast.steps.helper.total` (hoping for
under 10 s); wordfinder.log "a helper is here: NAME at http://..."; if the karaoke PC didn't answer by name, rerun the
setup with `$env:KARAOKE_PC = "<its address>";` in front, and give the PC a router reservation.

*Not done:* the slow way (Demucs) and writing words down (Whisper) still run on the karaoke PC; the helper could take
those too. Keeping `fastvoice.py` loaded on the karaoke PC (saves 7 s when there's no helper).

**First check by ear (Dec 11, 12:47 pm):** Andrew sang Zach Bryan "Nine Ball" (voice-timed 7:45 am, every line
kept): "almost perfect". Same hour, "Sweet Caroline" (still quick timing, not voice-timed) was two lines ahead at the
end. So far the ear agrees with the numbers: voice-timed = good, not yet voice-timed = can drift.

Spotify is now installed and signed in on the karaoke PC (Andrew, Dec 11 7:30 am) -- "Jukebox on the PC" untested.

Still open: ~~Spotify on the karaoke PC~~ for "Jukebox on the PC" (Andrew has to install and sign in); confirm by ear;
~5.5 min a song means the ~180 sing-alongs take about two quiet nights.

**24. THE FAST WAY IS THE VOICE TIMING; the slow way is a backup (PC version 89, Dec 11 ~5:25 pm by Andrew's clock; second
chat). Also: report cards through the ticker.**
Andrew at 4:51 pm: "At this point we are only doing the fast way. I think testing is over", then "Or is there value"
(in keeping the slow way). Answer given, from the PC's own 4:39 pm numbers: as the main method, none (same 11 songs:
fast 67% of lines within 0.4 s of the label's captions, slow 61%; about 54 s a song against 5+ minutes). The one job
worth keeping: a second try at songs the fast way can't fix (17 of its first 64 results were not sure enough to use).
- `slow_mode()` in wordfinder.py, wordfinder.json `"voice_slow"`: **"backup" (default)** / `true` = every song, as
  before 89 / `false` = never.
- Backup = `voice_one()` only takes a sing-along whose words FAIL their grade and that the fast way has had its go at
  without using its result (`slow_backup`), only while `idle()` (nothing playing, nobody in line); it stops within
  seconds when someone gets in line and comes back later. One try a song (`VA_SEEN`, keyed to the saved words' time
  stamp, like `FA_SKIP`). `/voice?file=` by hand still runs the slow way on any song (`VA_HAND`).
- `fast_verdict`: no test when the mode isn't "all" (`trusted` true at once; the old fast-vs-slow numbers are still
  shown as "the test it passed"). `fast_use: false` still switches it off by hand.
- `fixable()` (what the player holds): a failing sing-along is held only until the FAST way has had its go (seconds).
  One the fast way couldn't fix plays as it is. `voice_secs` is the fast way's seconds now. Before 89 such a song was
  held for the slow way's five minutes.
- `want_voice`: a picked song goes on the list only if the fast way hasn't had its go; `fast_one` takes it off again.
- `voice_due(c)`: the overnight review now waits for the FAST go (it used to wait for the slow one, which would never
  come). Seen on the pretend PC: when the review redoes a label-captioned song it drops `va`/`fa` (it always did);
  the fast way then times it again in seconds and puts its fill to use. So the slow way's old results stay in use
  until the review redoes that song, then the fast way's take over. Nothing is deleted.
- `voice` in `/status?grades=1` has `slow` (the mode) and `backup_left`. The app shows "⚡ Voice timing" (the fast way)
  first and "🎙️ Slow voice timing (backup only)" under it; an older word finder still gets the old two boxes.
- `hear_one` (words written down from the singing, Whisper via voicealign.py --hear) is untouched.
- NOT changed, on purpose: songs the slow way did but whose result wasn't used (`va.use` "") stay as they are; the
  fast way doesn't take those over. Worth a look later.

REPORT CARDS THROUGH THE TICKER. Andrew's phone showed "📊 Song report cards" stuck on "Loading…" twice (the app
asked the PC's port 5556 straight from the phone and that request never finished; the PC itself answered fine at
4:39 pm, so it's the phone-to-PC hop; exact cause not found).
- ticker.py: `GET /api/wf?grades=1` and `/api/wf?redo=<file>` (`PiKaraoke.wf`) ask the word finder from the ticker
  (20 s limit) and hand the answer back; 502 with the reason when the PC doesn't answer. Works in stand-in mode too.
- index.html: `wfGet` asks the ticker first (25 s), then straight from the phone as before (12 s), and then says so,
  with both reasons in small print, instead of "Loading…" for ever. If Andrew sends a screenshot of that small print
  it says which hop failed ("no answer in 25 s" = the PC's word finder is slow or down).

Tested here (pretend PC: 12 real songs, the real wordfinder.py and fastvoice.py, a stand-in player, and a STAND-IN for
voicealign.py because its models can't be fetched in the sandbox): fast trusted at once; a held failing song done
first (21 s) and let go; 8 failing songs fixed; 2 songs given another song's words stayed "not sure" (0 and 0.28),
were not held, and got one slow try each once the room was quiet; the slow job stopped within 14 s of a singer
getting in line and started again after; a broken slow result is not retried; `/voice` by hand works;
`voice_slow: false` never starts it; `voice_slow: true` behaves as 87 did (still testing, `voice_secs` 300).
App: four cases in real Chrome (new ticker / old ticker / PC not answering / both hanging -> message after 37 s), the
Redo button through the ticker with awkward file names, and the two boxes for each mode. No tracebacks.
NOT tested: on Windows or the real PC; the real voicealign.py in backup mode.

**25. Fill in misheard words from the lyrics site's PLAIN lyrics (Andrew's idea, Dec 11 5:07 pm). STEP 1 BUILT (PC
version 90, look only); the fill itself is NOT built.**
STEP 1, version 90 (section 3i in wordfinder.py):
- `plain_one()` runs first in the worker loop, only while `idle()`: one sing-along with `words_from: "heard"` (6+ lines)
  is looked up (`plain_records`: the same three searches as `candidates`, keeping every record that has
  `plainLyrics`), its lines (`site_lines`, [tags] dropped) matched word for word against the heard words
  (`word_match` / `same_words`: a true longest-common-run, because Python's difflib jumps between repeated choruses
  and scored one song 0.28 that is really 1.00). Result in the song's saved words as `pl` = {v, at, records, match,
  heard, site, missing, site_lines, lines_missing, id, name, timed, good}. One look a song (`PL_SEEN` by time stamp;
  the overnight review drops `pl` with the rest, then it's looked up again). Site not answering: nothing is marked,
  it tries again in 15 minutes (`PL["wait"]`).
- `good` = match >= 0.5 of the heard words, 25+ heard words. Measured on the 20 test songs: the same song with 1 word
  in 3 missing AND 1 in 3 wrong still matches 0.62+; a different song's words never matched above 0.27 (380 pairs).
- `timed: true` on a record means the site has TIMED lyrics for a song the PC treated as having none (the site was
  probably unreachable when the song was first done): that song should simply be redone.
- `/status?grades=1` -> `voice.plain` {on, heard, left, looked, found, good, timed, missing (typical share of the
  site's words nobody heard), songs [...up to 60, by name], waiting}. App: "📖 Words a computer heard" under the voice
  boxes, with the songs listed. If it says "None", Andrew's couple of songs have a different problem (timing on
  hard passages, not missing words): ask him which songs.
- `"plain": false` in wordfinder.json switches the look off. `"lyrics_site"` overrides the site's address (tests).
- Tested on the pretend PC with a stand-in lyrics site and five songs given damaged "heard" words: right record
  88-92% (picked over a wrong record offered first), a wrong song's words 12% (left alone), nothing on the site,
  a record with timed words flagged, the site down (waits 15 min; the fast way carries on). App box rendered in
  Chrome for each case. NOT tested: against the real lrclib.net (blocked in the sandbox), on the real PC.
WHAT ANDREW ASKED, and the plan for step 2:
Andrew: "on a couple songs when words get a little difficult to understand it misses it... that site we used at first
to match with Spotify to get lyrics... It would run alongside and match word for word what it's picking up and then
where there is a gap it would fill it in."
- Where words are HEARD today (so hard words get missed): a sing-along with no timed lyrics on LRCLIB and no label
  captions uses YouTube's automatic captions as the words (`from_captions`: "what YouTube heard IS the words",
  `words_from: "heard"`), or Whisper overnight (`hear_one`).
- The gap: `candidates()` only keeps LRCLIB records that have `syncedLyrics`. Records with only `plainLyrics` (the
  words, no times) are thrown away. Plain words were useless without times; the fast voice timing can now time them.
- Plan: for every sing-along with `words_from: "heard"`, look up plain lyrics (same search, keep `plainLyrics`),
  match them word for word against the heard words (same song and version if most heard words turn up in order),
  build the lines from the site's text (a rough time for each from the heard words it matched; lines nobody heard
  go between their neighbors), then let the fast way time them from the singer's voice. Keep what was heard when
  the match is poor (live version, different words). Keep the heard version beside it (nothing deleted).
- Can be built and tested here without lrclib.net (blocked in the sandbox): the Jamendo test songs' words stand in
  for the site, with words knocked out of them as the "heard" version. The live lookup gets proven on the PC.
- First number to get from the PC: how many sing-alongs have `words_from: "heard"`.
- Andrew at 5:18 pm: would it help the timing too ("if a word is missing you go from one word to the next and now
  you're probably off"), or just add time? MEASURED here at 5:25 pm, 20 hand-timed songs, production settings, the
  words damaged on purpose and what's left timed and scored (scratch script `gaps.py`, 3 random draws each):
  all the words 94.7% of lines within 0.4 s (1.2% more than 5 s out) · 1 word in 10 missing 90.4% · 1 in 5 missing
  84.9% · 1 in 5 missing and 1 line in 10 missing 79.8% (5.7% more than 5 s out) · 1 in 5 heard wrong 88.2% · 1 in 5
  missing + 1 in 5 wrong + 1 line in 10 missing 67.3% (10.4% more than 5 s out) · one stretch of 4 lines not made
  out, the rest complete 87.4% (7.1% more than 5 s out). So he's right: missing words cost timing, and complete
  words give it back. It will NOT move the PC's "67% vs label captions": that is measured on songs whose words a
  person typed (nothing missing there). Cost: one lookup and one more fast pass per heard song, once.

**26. BORROWED WORDS: a sing-along that fails gets another version's words, placed by its own singing (PC version 96,
Dec 12 ~3:15 am, extra-effort chat). Brief: `TASK-borrow-words.md`.**
What runs (wordfinder.py section 3j, `borrow_one()`, straight after `fast_one()` in the worker loop, idle only, gives
way to a guest's pick, one song at a time):
- WHICH SONGS: sing-alongs with no words, or whose report card fails `acceptable(g, True)`, once the usual fast voice
  timing has had its go (`fa.v`). A passing song is never read past its grade.
- WHERE THE TEXT COMES FROM, in this order, no two the same text (`borrow_texts`, `caption_texts`):
  "own" its own words when the words grade A/B (right words that won't line up: the (c) and (d) songs);
  "copy" another copy on the PC, either kind, words A/B and not "heard", found by `borrow_twins` (same_song, or every
  word of the shorter title in the longer: 'Zach Bryan - Nine Ball' / '... Nine Ball (Official Audio) Country Music');
  "lyrics site" asked more loosely (`site_texts`: cleaned names, every bracket dropped, then up to three trailing
  words dropped; records kept only if their name's words are all in our title and the artist matches; the record as
  long as the video first); and only if none of those passed, "captions": a person's captions on this video or on
  up to 3 other uploads from the player's `/api/search` (subtitles only, via the existing `captions()`; nothing is
  added to the library). At most 4 texts tried (+2 captions).
- HOW IT'S PLACED: `fastvoice.py --loose` (`viterbi_loose`, `LOOSE` = leave 6.0 a sound, other singing 0.3 a frame):
  a whole line may be left out (it comes back `t` None, `"out": true`), and between lines the path may sit on singing
  it has no words for. No rough timing is used at all. Through the helper when it has the new tool (`"loose"` in the
  request; an older helper answers the plain way, which is noticed and the PC then does it itself for an hour).
- WHAT COUNTS (`BORROW_OK`): "sure" = share of the placed lines both models put within 0.3 s. >= 0.85 and
  `acceptable()` -> the song passes (on time B; A from 0.90). 0.65-0.85 -> used ONLY on a song with no words or with
  on time D, graded C, still failing ("has words now, not proven"). Under 0.65 -> not used. At least 8 lines placed
  and half of the text sung here. Best of the texts = most sure lines.
- KEPT / MARKED: the replaced words go to `words-cache\before-borrow\<song>.json`; `/borrow?file=<file>&undo=1` puts
  them back, `/borrow?file=<file>` tries again. Every song tried gets `bw` {v, at, did, what, tried[...], why, part,
  site} so it isn't tried every night (`BW_V` bump = everything again; a song tried while the lyrics site was down
  gets one more look after 6 hours). The new words carry `words_from` ("copy" / "lyrics site" / "captions"; own words
  keep theirs), `borrowed` {from, what, lines, left_out}, `vcheck` {by "voice timing", how "loose", kept = sure}.
- `hear_one` (writing words down by listening) now waits until borrowing has had its go at a no-words song.
- REPORT: `/status?grades=1` -> `voice.borrow` {on, fixed, from, songs, couldnt[{title, file, yt, why, words}],
  improved, left, bar, running}; the report card rows carry `from` / `placed`. App: "🧩 Words borrowed from another
  version" box with the fixed songs and the "Couldn't fix" list (🟡 has words now, 🔴 nothing) pointing at the Wrong
  version button.
- Switches in wordfinder.json: `"borrow": false`, `"borrow_search": false` (no YouTube search for captions),
  `"borrow_ok": {"sure": 0.8, "some": 0.65}`.
MEASURED (20 hand-timed songs, saved listening, the real fastvoice.py; `tools/voice-tests/loose_eval.py`,
`loose_gate.py`), lines within 0.4 s, plain placement -> loose:
  right words 94.5 -> 96.3 (worst song 76.7 -> 81.2); 8 sung lines missing from the text 82.6 -> 92.0; 8 lines too
  many in the middle 74.9 -> 96.0, at the end 75.0 -> 95.4, 6 at the start 79.1 -> 96.1; first 6 lines missing 83.1
  -> 94.4; 1 word in 7 different 91.6 -> 92.5. Lines that aren't sung: 395 of 434 left out; sung lines left out by
  mistake: 14 of 868. Another song's words: never above 0.46 sure (plain: 0.52).
  The gate: sure >= 0.85 lets through 124 of 140 same-song results, 96.4% of their lines on time, none under 80%.
  Found on the way: with the PLAIN placement a result can look sure and still have 1 line in 8 more than 5 s out when
  the text is another version's, and dropping barely-heard lines then re-placing made it worse (`borrow_sure.py`,
  `borrow_repair.py`). That is why the loose placement was built instead of reusing the plain one.
TESTED END TO END (`tools/voice-tests/setup96.py`: a made-up library under the real titles, the real wordfinder.py and
fastvoice.py on real audio, stand-ins for the player, its search, the lyrics site and yt-dlp):
  'In The Air Tonight ... [HD Upgrade]' (no words) fixed from the '2016 Remaster' copy, 55 lines, 100% on time;
  'Nine Ball (Official Audio) Country Music' (no words) fixed from 'Zach Bryan - Nine Ball', 96%; on-time-but-poor
  words fixed from the lyrics site (the bracket dropped), 98%; a video starting 45 s into the record fixed with its
  own words, 4 unsung lines left out, 92%; a right-length song 3 s off fixed, 92%; a "karaoke version" holding
  another song's words refused (19% sure); a passing song untouched (file not rewritten, also when asked by hand);
  captions found on another upload through the search (talent-show upload skipped) and placed at 76% -> "has words
  now"; own words at 76% on a song merely "unclear" -> left alone, on a song known off -> replaced, still failing;
  nothing anywhere -> listed. Also: a singer getting in line stops the run in 5 s and it starts over later; the
  lyrics site down -> what's on the PC is still tried and the rest gets a second look; the helper with the new tool
  does the placing; a helper with version 95's tool is noticed and bypassed; undo and retry by hand; the app box in
  real Chrome. No tracebacks.
NOT TESTED / NOT KNOWN: the real PC and Windows; the real lyrics site and real YouTube captions and search; the
gaming PC's graphics card with the loose placement; and above all HOW SURE REAL SONGS COME OUT. The bar (85%) was set on
clean test recordings where right words score 0.96 in the middle. Real records with dense production may land
lower; each song's number is in the couldn't-fix list so the bar can be moved on evidence (see the first item).
(d) SONGS, what could be found without the PC: nothing in their `.fast.json` could be read from here. From the code,
a right-length song whose voice timing "didn't settle" was most likely refused for sure < 0.6 or for too few lines
agreeing with the lyric site's shape (`voice_merge`, which trusts the rough timing). The loose placement depends on
neither, and gets each of them another go with its own words; the result per song will be on the list. Not built for
(d): swapping to the album-audio upload (the careful review's `push_until_ok` already asks for other uploads).
NOT BUILT from the brief: step 4 (a cover written down by listening). `hear_one` on the song's own singing remains the
last resort; a cover's heard words would be no better than that. No helper video is ever downloaded, so there was
nothing to keep out of the library or delete.
IDEA, not done: the loose placement beat the plain one even with the right words (96.3 vs 94.5). It could become the
normal fast voice timing for every sing-along; that needs its own test against the PC's label-captioned songs first.

## Next (recommended to Andrew)
000. **As of Dec 11, 6:30 pm the current list is the "SECOND CHAT CLOSED" item at the top of this file** (confirm
    versions 89 to 92 on the PC, the 80/8080 firewall question, then the lyrics work). The older items below are
    kept for their detail.
00. **Confirm fast voice timing on the PC (item 21)**: is it running, how many seconds a song, did it pass its own
    test against the label's captions, and does Andrew's ear agree on 5 songs it fixed. Then decide the RunPod plan.
0. **(A first version of this was built and switched on Dec 11, 7:30 am; what's left is at the bottom of `TASK-voice-timing.md`.) With Andrew, at higher effort: the full brief is `TASK-voice-timing.md`.** Andrew will switch Fable 5.2 from medium to extra effort
   for this one conversation, then back. Start by reminding him to switch it. The job: read the voice timing scores
   (`localhost:5556/status?voice=1`: voice timing vs label captions, next to today's way on the same songs) and
   decide (a) when voice timing overrides captions / the karaoke version / the lyrics site, (b) the per-line
   "letters heard" cut-off for trusting a line, (c) why each still-failing song fails and what to do per kind.
   Then wire it in (use the saved `words-cache/voice/*.json`, word-by-word fill from `words`) and add the guest
   page's "ready / karaoke only" label.
1. **Line-by-line listening for sing-alongs.** Vosk is installed on the PC but unused. Isolate the singer (middle of the mix, voice range), recognize sung words with times, match to the lyrics, place every line where it's sung, grade on-time from that, run overnight on every sing-along, redo failures. Tonight's check only catches a constant offset.
2. Confirm on real hardware: v56 installed; Plastic Cigarette redone ("words are off" on its Music tab report card); TV crawl, countdown and version label look right.
3. Still open: karaoke PC's real address in eero + reservation; PC time zone to Eastern (was Pacific); Autologon after restart.

## Testing notes
- Sim: `python3 ticker.py --sim --demo --port 8099`; guest demo `play.html#demo-pc`; Playwright with `/usr/bin/google-chrome`.
- The two rows (one game, one row): `python3 tools/rows-test/rows_test.py <scratch copy>` and `held_test.py <scratch copy>`; want "0 of 12" and all OK. On a copy only, they save their own settings.json.
- Live checks via the built-in browser on Andrew's laptop (karaoke.local:5555 / :5556, 192.168.5.0); karaoke.local asks approval each time.
- No force-push (blocked). Andrew types passwords himself. Never forward router ports.
- The claude.ai project is full: put new notes here in the repo.

## Fire TV address (Dec 15)
- The Fire TV moved from 192.168.4.29 to 192.168.4.33 (router gave it a new address). Saved live with `tv_set` (it's in the Pi's settings, not in the code).
- The test then said "Connection refused": the TV answers, but ADB debugging is off on it. Andrew needs to turn on Settings → My Fire TV → Developer options → ADB debugging, then tap "Always allow" on the first try.
- Suggested he reserve .33 for the Fire TV in the router so it doesn't move again.

## Game in the corner (Dec 15, needs barkaoke 126)
- New action `pc_corner` in ticker.py → the PC's `/api/corner`. index.html: `#cornBox` card on the Music tab (shown in karaoke / jukebox modes, hidden on Karaoke Go), `cornFollow()` called next to `tuneFollow()`. Service buttons, paste-a-link, corner, size, mute / game sound, "Make it big to pick the game".
- Dec 15 later: the card now shows on the Music tab in every mode (not only karaoke / music videos), since Andrew couldn't find it. Still hidden on Karaoke Go.
- Dec 15, 3:45 pm: Andrew turned ADB debugging on. Test now says "failed to authenticate" = the TV is showing the "Allow USB debugging?" box and waits for him to tick Always allow. New `tv_no_reach()` in ticker.py turns adb's errors into plain words (allow box / ADB off / wrong address) for both the input switch and the TV volume.
- Dec 15, 3:44 pm: FIXED. Andrew allowed the Pi on the TV; the tile's last result is "Sent: TV to HDMI 1" and he confirmed the TV changed input. Fire TV is 192.168.4.33, reserved in his eero.
- Dec 15, 4 pm (needs barkaoke 127): the card got saved channel buttons (name + ⭐ Save, tap to switch, ✕ to remove), a "Showing: …" line, and a trackpad that appears while the game window is big (new ticker action `pc_mouse` → the PC's `/api/corner/input`). `pc_corner` also passes `fav_add` / `fav_del`, and shows the PC's own words when it refuses a link. If the PC reports the window behind the TV page, the card says so.
- Dec 15, 4:25 pm: the game window needs barkaoke **129** (127 put it full screen, 128 never really arrived: see barkaoke's HANDOFF, "stale file under a new number"). The card's "needs an update" messages now say 129.
- Dec 15, 5 pm: the game in the corner works on the basement PC with barkaoke 130 (see barkaoke's HANDOFF). Not yet tried by Andrew from the app: the phone-as-mouse pad and the saved channel buttons.
- Dec 15, 5:55 pm: Karaoke Go's admin page no longer shows "⏱️ Ticker words vs the TV" or "📝 Words on the ticker" (`body.standin #pkLed, #pkWordsRow` hidden). Andrew: it will never connect to a ticker.
- Dec 15, 7:10 pm: FIXED "Karaoke on the TV" -> "Karaoke on the ticker" leaving the LEDs on the normal cycle. Both tiles post `mode: pikaraoke`; the mode action always did `KARAOKE.act("stop")`, which took the current song's words off the LEDs, and `pikaraoke_loop` keeps its song key, so it never loaded them again until the next song (from Jukebox it worked because the mode really changed). Now the stop only happens when coming from another mode.
- Same evening: the PC's 3.5 mm jack ("Headphones (Senary Audio)") reports UNPLUGGED, so it can't be picked and the ticker tile's switch to the jack does nothing. The amp's STEREO input is cabled to the TV's jack (see bar-audio notes), so nothing is in the PC's jack. Asked Andrew.
- Dec 15, 7:17 pm, Andrew's audio plan: a MIXER in front of the amp takes the PC's 3.5 mm, the TV's 3.5 mm and the mic. Karaoke on the TV = PC sound over HDMI → TV → TV's 3.5 mm. Karaoke on the ticker = PC's own 3.5 mm. That is what the tiles already do (`pc_out` hdmi / jack); the jack shows "unplugged" until the PC's cable to the mixer is in. No code change needed.
- Dec 15, 8:10 pm: new action `pc_jukebox` (→ PC 132 `/api/jukebox`); the Jukebox-on-PC tile turns it on, the karaoke tiles off. See barkaoke HANDOFF v132.
- Dec 15, 8:08 pm: the 💻 Jukebox on the PC tile now also switches the TV back to the Fire TV (`tv_test` home), as its description promises.
- Dec 15, 8:12 pm: the TV is only sent back to the Fire TV when leaving **Karaoke on the TV** (`tvOnPc` = musicScene() was "pikaraoke" before the tap) — for Karaoke on the ticker and Jukebox on the PC. From a jukebox the TV is already on the Fire TV and "home" would press Home and lose the game (Andrew).
- Dec 15, 8:50 pm — **old iPad (iOS 12, Andrew's iPad mini 2 as the bar's control) support**: index.html and play.html had `??` and `?.` (a syntax error in Safari 12 = the whole page dead). All replaced: `nn(a, b)` helper defined at the top of the scripts. Checked with acorn as ES2019 (script at /tmp only; recreate: parse every inline <script> with ecmaVersion 2019). **Keep new code free of `??`, `?.`, `replaceAll`, `.at()`, pointer-only input.** Flex `gap` isn't in Safari 12 either, so spacing may look tight there (works).
- The game card's pad also takes touch events when there are no pointer events; the card links to the PC's full remote page (`<pc>/remote`, barkaoke 133).
- Dec 15, 8:55 pm: Music tab has a "⌨️ Karaoke PC remote" card (`#remoteBox`, not on Karaoke Go): it shows the PC's own /remote page in a frame, loaded only while the card is open.
- Dec 15, 10:35 pm: FIXED the game card showing "The ticker didn't answer" and staying greyed after every tap: the remote link used `KV`, which belongs to another section of the page (ReferenceError inside cornPaint, caught as "didn't answer"). Now uses the karaoke section's own `kv`. Pads made smaller (game pad 160 px, remote frame 560 px).
- Dec 15, 10:40 pm: removed the game card's "Full PC remote" link (same page as the Music tab's ⌨️ Karaoke PC remote card; Andrew asked what the difference was).
- Dec 15, 10:45 pm: on the iPad mini 2 (iOS 12) the Game in the corner card showed as an empty box while the PC remote card (plain <summary>) worked. Likely WebKit's old bug with a display:flex <summary>: the card titles of #cornBox and #tuneBox are now display:block with the small text floated right. Not confirmed on the iPad yet.
- Dec 15, 10:50 pm: the PC remote card wouldn't close on the iPad either. All cards (<details>) now open/close through one tap handler at the top of the first script (capture phase, preventDefault, toggles .open; taps on a button/field inside a title are left alone). Tested: one tap = one open/close.
- Dec 15, 10:55 pm: Music tab order (Andrew): 📺 Game in the corner, then ⌨️ Karaoke PC remote right under it; 🎚️ Sound tune moved to the bottom of the tab.
- Dec 16, 1:05 am: game card asks again 6 s after a tap (the PC now answers at once and does the window work afterwards: barkaoke v145).
- Dec 16, 1:50 am: Andrew: Karaoke Go's admin app needs taps twice / feels delayed. Measured its server (192.168.4.90:8080) while idle: 25-70 ms, so the slowness is the Atom when busy plus no sign a tap landed (a second tap then undid the first). Every button / card title now shows the tap at once (:active look, enabled on iPhone with an empty touchstart listener; a tapped button dims 0.9 s). iPad copies rebuilt.
- Dec 16, 2 am: on a stand-in (Karaoke Go) `words_on()` is False (no LED sign there, so no lyric lookups / line-up work) and pikaraoke_loop polls every 2.5 s instead of 1 s. Real ticker unchanged.
- Dec 16, 2 am: 🔇 No music (and 🌙 Closing time) also send `pc_quiet` (→ PC 151 `/api/quiet`) when coming from karaoke: the open mic's song ends at once. Before, the open mic only noticed after ~30 s that the ticker stopped asking, then played its song to the end.

## OPEN ITEMS as of Dec 16, 2 am (this chat) — details in barkaoke's HANDOFF
- Karaoke Go (192.168.4.90; admin app on :8080) gets PC 151 tomorrow (Andrew presses Update Karaoke); then confirm the game is silent while "Game muted" there, and that taps feel quicker.
- Waiting on Andrew's OK: Windows speed-up settings on Karaoke Go only (power plan, Search indexing, SysMain, visual effects, background apps). Not done.
- App changes tonight: Music tab order (game card, PC remote, Sound tune last); all cards open/close by our own tap handler; every tap shows at once; app + guest page free of `??` / `?.` (iPad mini 2, iOS 12; iPad copies via tools/ipad/build.py); No music / Closing time send `pc_quiet`; Fire TV only sent Home when leaving Karaoke on the TV; Jukebox on the PC → Fire TV + Spotify to the front (`pc_jukebox`).
- Fire TV: 192.168.4.33, reserved in eero, ADB allowed (Dec 15).
- Dec 16, 1:10 pm (needs barkaoke 156): **Karaoke Go's controls behind its admin PIN.** The stand-in now serves `GET /remote` (302 to the PIN page if not signed in; otherwise fetched from the PC) and passes `POST /api/input` to the PC (the POST gate already demands the PIN for non-guest paths). The app's ⌨️ remote frame uses `/remote` on a stand-in. New action `pc_info` (the PC's /api/info) and a health line `#goHealth` on Karaoke Go's Music tab: version, songs, memory free (warns under 600 MB), home reachable, screen restarts. Bar ticker / bar PC unchanged. iPad copies rebuilt.
- Dec 16, 7:05 pm: Andrew (iPad mini 2, iOS 12): the volume − / + did nothing. They were wired with pointer events only (Safari 12 has none). New `pressHold(btn, down, up)` helper at the top of the first script: pointer events, plus touch / mouse when there are no pointer events; used by the main volume and the PC volume buttons. Tested with pointer events removed: a tap sends the step. iPad copies rebuilt. Also: the mixer is now set up at the bar.
- Dec 16, 8:30 pm: Jukebox on the PC → Karaoke left Spotify playing under the karaoke. The mode switch only paused the saved jukebox device; now it first pauses the account's ACTIVE player (PUT /me/player/pause with no device), then the saved one. Backstop on the PC (barkaoke 158): the karaoke tiles' `pc_jukebox off` also mutes the Spotify app's sound session; Jukebox on the PC unmutes it.
- Dec 16, 9:30 pm: 🔇 No music "worked, just slow": the mode action waited on Spotify's API (GET player + pause), and Spotify was answering "slow down" (429, seen in /api/karaoke error) so the tap waited too. The pauses for No music and for switching to karaoke now run on their own thread; the app gets its answer at once. Spotify 429s came from the keep-the-music-going fill; not changed.
