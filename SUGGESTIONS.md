# Efficiency Suggestions & Improvements for Bar Ticker + Karaoke Controls

**Date:** December 16, 2026  
**From:** Full code + HANDOFF review (physical hardware not tested from this session)  
**Purpose:** Suggestions only, with reasons. For Claude and Andrew to review before any implementation. Dual computer setups (home Pi ticker + main karaoke PC vs portable Karaoke Go travel PC) are the focus for efficiency.

## Current State Summary

- **bar-ticker**: Raspberry Pi 4 (1 GB) driving 640x64 LED ticker. Monolithic `ticker.py` (~10.5k lines). Phone control `index.html` + guest `play.html` (shared, served by Pi or stand-in on PC). Alerts, shows, sports, ParlayLabs, etc. Updates every 2 min via Git pull + restart (skips for some paths).
- **barkaoke**: Karaoke PC system (main home PC + Karaoke Go travel player). `barkaoke.py` large. Travelling player support via Tailscale (`travel.json`). Phone pages downloaded from bar-ticker. Version ~151. Stand-in mode when no ticker. Recent: Wi-Fi card for travel, corner game stream + PC remote, sound HDMI/3.5mm switch, equalizer, old iPad pages.
- **Two setups / purposes**:
  1. **Home integrated**: Pi ticker + main karaoke PC. Full sports, alerts, shows on LED + karaoke on TV. High integration.
  2. **Travel portable (Karaoke Go)**: Old Atom x5-Z8350 mini PC (4 GB). Standalone or linked to home. Serves own pages, Wi-Fi join, corner stream of game, lighter features. Different hardware constraints and purpose (guest house vs permanent bar).

Everything appears functional per HANDOFF history and structure, with many features tested in sim/browser and some not yet on real hardware (especially travel and sound paths). No critical broken functionality identified in review; focus is efficiency and maintainability for the dual setups.

## Suggestions & Improvements (why)

### 1. Modularize `ticker.py` (high priority)
Extract sports fetching/rendering, alerts engine, shows/pictures, Pi/LED specific drawing, control API into separate modules (e.g. `sports.py`, `alerts.py`, `shows.py`, `led.py`). Keep a thin main.

**Why:** 10k+ lines is hard to navigate, test, and optimize. Different setups need different subsets (travel stand-in doesn't need full LED or heavy sports). Easier incremental updates, better for Claude/Andrew reviews, and allows lighter code paths on constrained devices. Matches earlier HANDOFF notes on modularity.

### 2. Reduce coupling of shared phone pages
Move primary ownership of `index.html` / `play.html` (and related) into barkaoke, or set up a clear sync mechanism so PCs can own a copy that works fully standalone. Keep bar-ticker serving its optimized version for the Pi.

**Why:** Travel Karaoke Go must work without depending on the ticker repo or home Pi. Current download-from-bar-ticker creates lag and coupling between two different purposes/computers. Improves independence for the portable setup while home stays integrated. Reduces risk if one repo is private or unreachable.

### 3. Resource profiling and mode-specific defaults for dual hardware
Add explicit mode detection (home ticker, home PC, traveller/Karaoke Go, stand-in) and apply defaults: lighter rendering / fewer concurrent videos on Atom, smaller corner stream, disable voice-timing tools (already partially done), progressive disclosure in the app for travel vs full home. Profile memory/CPU on Karaoke Go for corner + karaoke.

**Why:** Atom x5 + 4 GB and Pi 1 GB are very different from a main PC. Travel purpose prioritizes reliability and low resource use over full bar features. Prevents stutter (noted as open risk), improves battery/heat/stability on portable, and makes "just works" better across setups.

### 4. Smarter, setup-aware update mechanisms
For travel PC: prefer on-demand or longer interval updates when away, with clear status. Ensure shared pages update promptly on both. Keep the existing Pi 2-min pull (it's efficient for home). Add a simple health/status endpoint that reports mode, last update, and resource use.

**Why:** Different purposes mean different update needs (home always-on vs travel occasional). Reduces unnecessary pulls/restarts on constrained or battery devices, and gives visibility for troubleshooting across setups.

### 5. Optional security hardening for open endpoints (travel especially)
Add optional admin PIN or Tailscale-only restriction for `/api/corner`, `/remote`, `/api/input`, Wi-Fi join, etc. Keep current behavior as default for home if desired.

**Why:** At a friend's house (travel purpose) anyone on the Wi-Fi who knows the address can currently use them (noted as open in HANDOFF). Home is trusted network; travel is not. Low-effort config flag improves safety without breaking home use.

### 6. Hardware abstraction for sound and outputs
Further abstract audio device selection, equalizer presets, and output routing so each setup (main PC speakers vs Karaoke Go HDMI/3.5mm vs future) can have saved profiles. Keep the existing switch and tune card.

**Why:** Sound hardware differs significantly between permanent bar wiring and portable travel kit. Efficiency in setup time and reliability when moving between computers/purposes. Builds on the recent equalizer and output work.

### 7. Expand automated tests for dual modes
Grow the existing `tools/` tests (travel-test, tune-test, voice-tests, sim) to cover more traveller vs home paths, Wi-Fi card, corner stream start/stop, page serving in stand-in, and resource limits. Add a simple checklist in HANDOFF for "tested on real hardware".

**Why:** Dual setups have many interactions. More sim coverage catches regressions early; clear "not tested on real" notes (already good in HANDOFF) help prioritize physical checks. Improves confidence when changing shared code.

### 8. Documentation cleanup for reviewability
Keep HANDOFF.md as the history log (append-only at top). Add a short `STATUS.md` or expand README with current dual-setup overview, known open items, and links to suggestions. Extract pure history if it grows further.

**Why:** HANDOFF is already 200k+ bytes. New chats and Claude reviews are faster with a concise current-state summary. Makes efficiency improvements easier to track.

### 9. LED vs web rendering efficiencies
For pictures/GIFs/shows: different processing paths or quality settings for 64px LED strip vs full TV web page. Cache processed assets per mode.

**Why:** Home ticker is ultra-low resolution; travel/TV is high. Shared code currently handles both. Optimizing reduces CPU on Pi and improves quality/speed on TV without extra work.

### 10. New-user / progressive disclosure polish (already noted)
First-time banner, collapse advanced options by default on travel or simple mode, clearer status line. Keep full power available.

**Why:** Home bar use is frequent and familiar; travel/guest use is occasional. Progressive disclosure improves efficiency for the different purposes without removing features.

## Streamlining Code Usage, Guest App Ease, and Supporting the Weaker PC (added Dec 16)

### Streamline code and how it is used
- Split large files into focused modules with clear entry points (ticker.py → sports/alerts/shows/led/api; barkaoke.py → player/travel/words/audio). Shared utilities in a common place or duplicated lightly for independence.
- Use feature flags / mode flags (e.g. `is_traveller`, `is_small_pc`, `is_standin`) so code paths for home full features and travel light features stay separate and easy to follow.
- Simplify update and apply flows so each computer only pulls what it needs (Pi gets LED paths; Karaoke Go skips voice tools and heavy analysis).
- **Why:** Easier for Claude and Andrew to review/change one area without risking the other setup. Reduces cognitive load when switching between home bar work and travel kit work.

### Ease of app use for guests (play.html / guest flow)
- Guest page stays extremely simple: big "Search song" or "Join trivia", name entry, queue view. Hide or collapse anything admin-like by default.
- On travel/Karaoke Go, auto-enable a "guest simple" mode: fewer buttons, larger touch targets, clear status ("Song copying from home...", "Ready").
- One-tap "Next person" (already on iPad version) available more broadly for multi-guest use.
- Clear error messages when the weaker PC or link is the limit ("This PC is busy / link slow — try karaoke version").
- **Why:** Guests at the bar or at a friend's house should never need to know about the two computers. Simpler flow reduces support and makes the system feel reliable even when the travel PC is the one running.

### Helping the weaker Karaoke Go PC without hurting the main setup
- Auto-detect small PC (RAM < 6 GB or Atom / travel.json present) and:
  - Force small/top-left corner stream, or offer "Off if stuttering".
  - Skip or sleep word-finder analysis and voice-timing tools (already partially done).
  - Prefer cached songs and saved words; show progress and fallback to direct YouTube karaoke when home link is slow.
  - Limit concurrent video decode (karaoke + corner game).
- Main home PC and Pi keep full features, full analysis, and integrated ticker. Mode flags ensure light paths never run on the strong machines unless chosen.
- Add a simple "resource status" line on the admin page for Karaoke Go so you can see memory/CPU and decide to turn corner off.
- **Why:** The Atom x5 + 4 GB is the known weak point (stutter risk with two videos, limited analysis). Helping it with automatic lighter defaults and clear fallbacks makes travel reliable. The stronger home setup stays untouched because the light paths are gated by detection, not forced everywhere. This directly addresses the computing differences noted in the review.

## Next Steps (for review)

Review these (including the new streamlining / guest / weaker-PC section), pick priorities (modularity + mode flags + guest simple mode + weaker-PC auto-defaults recommended), then implement and test on the relevant hardware. Update HANDOFF.md after any changes. Physical tests on Pi, main PC, and Karaoke Go remain the final check for each item.

All current functionality appears solid based on structure and HANDOFF; these are pure efficiency and dual-setup improvements.
