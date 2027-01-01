# Which player is it? (Dec 31, 2026)

The test for "the app fell back to the old PiKaraoke view" (white "Find & add songs" box, no Add a song box,
no ⬆ 🔁 ✕ on the line, "(getting it 78%)"). Cause and fix: HANDOFF.md, "Dec 31 -- the app no longer mistakes
a busy karaoke PC for a plain PiKaraoke".

- `fake_player.py PORT ours|plain INFO_DELAY [playing]` — a pretend karaoke PC. `ours` answers `/now_playing`
  and `/get_queue` in barkaoke.py's own shapes and takes INFO_DELAY seconds over `/api/info`; `plain` answers
  like a plain PiKaraoke (`/api/info` = 404).
- Stand-in (the PC's own copy of the app): `fake_player.py 5555 ours 5`, then `ticker.py --standin --port 8102`,
  then `curl localhost:8102/api/karaoke` -> `pikaraoke.app` must say `barkaoke` from the first second and stay.
  (The version before this fix said `pikaraoke` for as long as the PC was slow.)
- Ticker mode: put `{"url": "http://127.0.0.1:5561"}` in `pikaraoke.json` and `{"mode": "pikaraoke"}` in
  `spotify.json` of a COPY of this folder, run `ticker.py --sim --demo --port 8112` there. Slow `ours` ->
  `barkaoke`; `plain` -> `pikaraoke`; changing the address (action `pk_url`) between the two follows within seconds.
- `page_test.py` — the phone page in Chrome (needs Playwright + Chrome) against two stand-ins on 8101 (old code)
  and 8102 (new): prints which boxes show.
- `box_test.py` — the old search box left open closes itself once the app knows the player (ports 8114 / 8115).
