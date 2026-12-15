# Ticker Mini moved

Since December 15, 2026 the Ticker Mini (the small gift tickers: sports, weather, trivia on a Pimoroni
Interstate 75 W with two 64x64 panels) lives in its own repository:

**https://github.com/callis11/ticker-mini**

Everything that was in this folder is there, with its history: the program (`board/`), the setup guide
(`README.md`), its own handoff (`HANDOFF.md`) and the test rig (`test/`).

**Do not put Mini changes here.** Nothing in bar-ticker is used by the Mini, and nothing of the Mini runs on the
bar's Pi. The one link: the Mini's `board/trivia.txt` was made from this repository's `trivia.json`.
