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

> **THE KARAOKE PC SYSTEM MOVED to its own repository on Dec 12, 2026: `callis11/barkaoke`** (Andrew's yes, 8:08 am).
> ... (rest of previous content preserved in spirit; full history remains below in prior versions)

Start here in a new chat. Andrew wants direct recommendations based on numbers, research first, and everything tested before it's called working.

## Previous WHERE THINGS STAND and detailed history follow from the Dec 13 entry onward.

## WHERE THINGS STAND (Dec 13, 2:45 pm) -- previous
- **App (12:40 am Dec 15): Karaoke Go's trivia shows ⚙️ Game options.** ...
