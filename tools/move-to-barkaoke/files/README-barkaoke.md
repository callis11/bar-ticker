# Barkaoke

Karaoke for a home bar, on one Windows PC plugged into a TV.

- Guests scan a code on the TV and pick songs on their phones. Nothing to install.
- Songs come from YouTube: real karaoke versions, or the real music video with the words added (a "sing-along").
- The PC finds the words for sing-alongs, checks them against the singing and times every line to the voice,
  overnight and between songs. Every song gets a report card.
- It runs on its own. Two things are optional add-ons: an LED sports ticker that also shows the words
  ([bar-ticker](https://github.com/callis11/bar-ticker)), and a second PC with an NVIDIA card that does the heavy
  timing work in about 10 seconds a song instead of 40 to 50.

This started inside the bar-ticker project and moved here on December 12, 2026, with its history.

## What you need

- A Windows 11 PC on your home network with an HDMI cable to a TV (built on a small "wo-we P7" mini PC).
- Internet, for finding and fetching songs.
- Phones on the same Wi-Fi.

## Install

In a PowerShell window opened with "Run as administrator":

    Set-ExecutionPolicy -Scope Process Bypass -Force; irm https://raw.githubusercontent.com/callis11/barkaoke/main/karaoke-pc/setup-windows.ps1 | iex

then restart the PC. `karaoke-pc/GUIDE.md` has the details.

Be warned: this has been installed from nothing exactly once, on one PC, and has grown by automatic updates since.
A fresh install has not been tried since. Expect to fix things.

## Using it

- The TV shows the player and a code. Guests scan it and get the song page.
- The host's remote is the same address without `/play`: `http://karaoke.local/` or the PC's address.
- With no ticker on the network, the PC serves both pages itself. It takes about 45 seconds after starting to
  decide there is no ticker.
- To see whether the PC can run alone, open `http://localhost:5555/api/standin?test=1` on it: `ok` should be true.
- Away from home: join the Wi-Fi on the PC, wait a minute, scan the TV's code.

## How it stays up to date

Every 15 minutes the PC looks at `karaoke-pc/pc-version.txt` in this repository. When the number changes it
downloads and runs `karaoke-pc/apply.ps1`, which is safe to run again and again. The "Update Karaoke" button on the
PC's desktop does the same right away. So: change the code, raise the number, push, and the PC follows.

## Add-ons

**The LED ticker.** When a [bar-ticker](https://github.com/callis11/bar-ticker) is on the network (it is looked for
at `192.168.5.0` and `ticker.local`), the phone pages come from the ticker, the ticker shows the words as they are
sung, and the Spotify jukebox side works. The PC notices by itself when the ticker goes away or comes back.

**A helper PC with an NVIDIA card.** On that computer, in PowerShell as administrator:

    Set-ExecutionPolicy -Scope Process Bypass -Force; irm https://raw.githubusercontent.com/callis11/barkaoke/main/karaoke-pc/setup-helper.ps1 | iex

When the helper is off or asleep, the karaoke PC does the work itself.

## What's where

| Path | What it is |
|---|---|
| `karaoke-pc/barkaoke.py`, `tv.html` | The player: the TV page, the line of singers, song search and downloads (port 5555) |
| `karaoke-pc/wordfinder.py` | Finds, checks and grades the words; report cards (port 5556) |
| `karaoke-pc/fastvoice.py` | Times words to the singing (the fast way); also the helper PC's program |
| `karaoke-pc/voicealign.py` | The slow way of the same, kept as a backup |
| `karaoke-pc/apply.ps1`, `sync.ps1`, `update-now.ps1`, `pc-version.txt` | How the PC updates itself |
| `karaoke-pc/setup-windows.ps1`, `setup-helper.ps1` | One-time setup of the karaoke PC and of a helper PC |
| `tools/voice-tests/`, `tools/away-test/`, `tools/ps-check.py` | How things were tested without the real PC |
| `HANDOFF.md` | Where things stand, for whoever works on this next. Start there. |

## What is not its own yet

- The phone remote and the guest page (`index.html`, `play.html`) and the program that serves them (`ticker.py`)
  still live in the bar-ticker repository. The PC downloads its own copy from there and runs it in "music only"
  mode. Making them Barkaoke's own is the next step.
- The ticker's addresses (`192.168.5.0`, `ticker.local`) are built in.
- One PC, Windows only.
