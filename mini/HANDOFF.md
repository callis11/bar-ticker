# Ticker Mini: handoff

Start here in a new chat about the Mini. `README.md` is the setup guide written for Andrew; this file is where
things stand and the technical side. Andrew wants direct recommendations, research first, everything tested
before it is called working, and this file updated after every change.

## WHERE THINGS STAND (Dec 15, 2026) -- read this first
- **Moving to its own repository, `callis11/ticker-mini`.** Andrew, Dec 15: "Let's branch this off as new idea",
  then picked "Its own GitHub repo". Until he creates the empty repository, this folder still sits in
  `callis11/bar-ticker` as `mini/`; bar-ticker's `HANDOFF.md` has the steps of the move.
- **v1.0 is written and tested on a desk computer only. Nothing has run on a real board.** The board had not
  arrived as of Dec 14 (Micro Center said 5 to 7 business days).
- Layout since Dec 15: `board/` holds exactly the 11 files that go on the board; `test/` is the desk-computer
  test rig; `README.md` is the guide.
- Gifts for friends, not for sale. Andrew's words: "No Music, No games just trivia, weather and sports."
- He liked the screen demo (artifact "Ticker Mini screen demo": "I do like it") and said "Sounds good" to logos
  with an on/off switch, on by default.
- Not answered yet: how many tickers he is making. Offered, not asked for: a cut list for the wood frame.

## Hardware and what was decided (Dec 13-14)
- **Board:** Pimoroni Interstate 75 W (RP2350), PIM727, board only, ordered from Micro Center. Advised against:
  the old Interstate 75 without Wi-Fi (PIM584), a bare Pico 2 W, Plasma 2350 W, Adafruit Matrix Portal M4.
- **Panels:** two Waveshare 64x64 P2 (2 mm pitch) panels, bought, side by side = 128x64, about 10" x 5".
  Desk / shelf version. Flexible panels were advised against.
- **The open risk:** Pimoroni only promises its own panels work. There are forum reports of generic 128x64 panels
  staying blank on this board (DP3364S / FM6373D chips). `board/panel_test.py` finds out in five minutes.
- **Power:** USB-C, 5 V 3 A, brightness held down in software (starts at 60%).
- **Frame:** wood, built by Andrew. Advice given: opening 256 x 128 mm plus 1 mm, at least 1.75" deep, no lip
  over the LEDs, panels fixed from behind with M3 screws, a back that comes off, about 10 degrees of tilt,
  optional diffusion acrylic (Adafruit's 10.2" x 5.1" sheet).
- **USB-C through the wood:** Adafruit "USB C Round Panel Mount Extension Cable" ($9.95; hole 21.5 to 27 mm,
  wood up to 16 mm thick).
- As little soldering as possible: none is needed with these parts.

## Files in `board/` (everything in it is copied to the board's top folder)
| File | Job |
| --- | --- |
| `main.py` | `App`: settings (`config.json`), what shows next (`build_plan`), score alerts, the fetch schedule (`tick`), Wi-Fi / setup mode |
| `tk_json.py` | `Walker`: streaming JSON reader. Fed bytes as they download; keeps only wanted paths. ESPN pages are 300 KB+, the board has ~520 KB RAM total, so pages are never held whole |
| `tk_net.py` | Wi-Fi, setup access point + catch-all DNS, async HTTP(S) GET (chunked + content-length), NTP. One download at a time (`_lock`) |
| `tk_data.py` | ESPN scoreboard / team page / team list, Open-Meteo weather + town lookup, trivia file, colours, time text |
| `tk_gfx.py` | `Gfx`: PicoGraphics wrapper, whole-frame brightness (viper loop over the frame buffer), PNG logos |
| `tk_screens.py` | One function per screen: sports, strip, weather, trivia, alert, clock, setup, link |
| `tk_web.py` | Phone page server: `/`, `/s`, `/set`, `/teams?lg=`, `/do`; in setup mode `/scan`, `/wifi`, everything else redirects (captive portal) |
| `page.html`, `setup.html` | The phone pages (no outside files) |
| `trivia.txt` | `CATEGORY|question|answer` per line, made from bar-ticker's `trivia.json` (355 lines). Regenerate if trivia.json changes |
| `panel_test.py` | Standalone panel check; A = next colour order, BOOT = other panel chip; saves into `config.json` |

## Where data comes from
- League scores: `site.api.espn.com/apis/site/v2/sports/<sport>/<league>/scoreboard` (college = ESPN's default
  set, i.e. mostly ranked teams; no `groups=`, those pages are megabytes).
- A chosen team: `.../teams/<id>`. Small (~20 KB), works for unranked college teams. `team.nextEvent[0]` holds the
  current or latest game; there `score` is an object (`displayValue`), the nested team has no colour, and the
  record is `team.record.items[0].summary`. Structure confirmed Dec 14 via a fetch of `nfl/teams/8`.
  When a team's game is also on the league page, the league page wins (`App.my_game`).
- Team lists for the picker: `.../teams?limit=1000`, streamed into `teams/<LG>.txt` on the board, once per league.
- Logos: `a.espncdn.com/combiner/i?img=/i/teamlogos/<dir>/500-dark/<key>.png&h=20&w=20`, then the feed's own
  logo path, then `/500/`. Saved to `logos/` on the board. **Never commit logos.** The combiner address is from
  memory of ESPN's site and is unverified; if it fails the screen falls back to colour bars.
- Weather: Open-Meteo forecast (also gives the UTC offset used for all clock text) and geocoding.
- TLS: certificate check is off (`CERT_NONE`) to save memory; nothing private is sent. After 3 failed score
  fetches the program flips between https and http (`tk_data.TLS`).

## Board facts that shaped the code (from pimoroni/interstate75 and pimoroni-pico source)
- `Interstate75(display=DISPLAY_INTERSTATE75_128X64, panel_type, stb_invert, color_order)`; `i75.display` is
  PicoGraphics PEN_RGB888; `i75.update()`. Frame buffer is 128*64*4 bytes (B, G, R, unused) via `memoryview(display)`.
- **No brightness control is exposed to Python**, so `Gfx.show()` scales the whole frame buffer.
- Fonts: `bitmap8` is used almost everywhere; `bitmap6` only for win-loss records (its R looks like an A).
- `pngdec` skips fully transparent pixels and cannot shrink a picture, hence the server-side resize.
- Panel refresh is interrupt-driven, so the picture holds while Python is busy.

## Testing without the board
`test/run.sh` (needs a MicroPython unix build; instructions at the top of the file). It runs the real program
from `board/` against `test/shim/` (fake PicoGraphics using Pimoroni's real font tables, fake board, small PNG reader) and
`test/fake_server.py` (stand-in ESPN / Open-Meteo built from one real recorded ESPN page). Dec 14 results:
all five stages pass; ~28 frames a second; about 180 KB in use on the 64-bit desk build (roughly half that on the
board); with a 220 KB desk heap two score fetches ran out of memory, with 150 KB it would not start.

## Unverified until hardware
Panels lighting (Waveshare panel + Interstate 75 is a known gamble), `ap.config(essid=, security=0)`, captive
DNS, asyncio TLS on rp2, real free memory, the `qrcode` module's calls, `switch_pressed(1)` (wrapped in try),
the logo combiner address, ESPN over plain http.

## Ideas not done
Updates over Wi-Fi for gift units (now: plug into a computer and copy files); opponent colour on team-page
games (shown grey); MLB/NBA alert wording; a second pair of panels for 256x64.

## While this folder is still inside bar-ticker
The bar Pi's updater (`pi/update.sh`) skips its restart when a pull only touched `mini/`, `alerts/` or the
top-level `HANDOFF.md`, so pushes here do not disturb the bar ticker. Once this is its own repository the Pi
never sees it at all.
