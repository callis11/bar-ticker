# Bar ticker: ideas for later

Not built yet. Parked on purpose; come back to these when ready.

## From Dec 15 review (to implement as part of "do all")
- **Bar night scene templates**: one-tap locks a layout + music mode + brightness (e.g. "Friday night football + karaoke on ticker").
- **Weather / stock takeovers**: severe warning or big stock move flashes like close-game alerts.
- **Modularity**: extract sports fetching/parsing, drawing/looks, alert watcher, and web handler from ticker.py into separate modules (keep behavior identical).
- **New-user polish**: first-time banner on Home tab, collapse advanced options behind "More", simple status line (ESPN ok / last update / panels).
- **Logging & health**: structured logging + /api/health JSON endpoint.

## Pick'em tab
Today: guests already pick tonight's winners at ticker.local/play (Pick'em), and the leaderboard can show on the ticker (Ticker tab, Extras, Pick'em).

Later:
- Its own **Pick'em tab** on the phone app that only shows when Pick'em is turned on.
- **How many games** to pick: all of tonight's games, 5, 10, only my teams' games, or games the owner hand-picks. Pick the sports too.
- **Game types** to try:
  - Winners (what exists now)
  - Against the spread
  - Over/under
  - Confidence points (rank your picks, most sure = most points)
  - Survivor (one team per week, can't reuse a team)
  - Closest score / exact score tiebreaker
  - Upset bonus (extra points for picking the underdog)
  - Tournament bracket (March Madness)
- Owner controls: reset tonight, show leaders on the ticker on/off.

### Setup choices for any Pick'em game
- **Number of picks:** how many each person makes: 3, 5, 10, every game, or "pick any X of tonight's games" (you choose which ones count). Fantasy: roster size 3, 5 or 8 players. Owner sets it; the guest page shows "3 of 5 picked".
- **Play solo or in teams:** everyone for themselves, or 2 to 6 teams (bar side vs bar side, couples, families). Team score = total or average of its players.
- **Rounds:** one night, a whole Sunday (early / late / night games as rounds 1-2-3), a weekend, a full season, or a tournament (each round of March Madness or the NFL playoffs).
- **Scoring:** 1 point a win, confidence points, bonus for upsets, streak bonus, and a tiebreaker (total points in the last game).
- **Prizes on the ticker:** leader banner each round, "round winner" flash, champion celebration at the end.

### More Pick'em games
- **Quarter-by-quarter:** pick who leads after each quarter; points come in as the game goes.
- **Next score:** before each drive / period, everyone picks who scores next and how (TD, FG, none). Fast, live, great at the bar.
- **Prop bingo:** each player gets a bingo card of things that might happen (safety, 50+ yd FG, pick-six, onside kick, coach's challenge). Squares light up live.
- **Squares:** the classic 10x10 board, numbers drawn on the TV, winners by quarter. The ticker shows the winning square each quarter.
- **Margin pool:** pick the winner and by how much (1-6, 7-12, 13+).
- **Last man standing:** pick one winner each round; miss and you're out. Ticker counts who's left.
- **Pick a team:** each person picks (or draws at random) one team for the night, the weekend or the season, and rides with it: points when it wins, scores or covers. No two people can have the same team, so it's first come, first served, or a random draw for fairness. The ticker shows each team with its owner's name ("LIONS - MIKE") and cheers for that person when their team scores. Good for tournaments too: draw a March Madness team and last one standing wins.
- **Head to head:** two people go 1v1 on the same slate; bracket of 1v1s for bigger groups.

### Fantasy-style game for one big game (Super Bowl idea)
- Each guest drafts a small team from the players in that one game: for example 1 QB, 2 skill players (RB/WR/TE), 1 kicker, 1 defense, with a salary cap so you can't take all the stars.
- **Live draft night:** snake draft on everyone's phone, picks show on the TV and the ticker ("MIKE TAKES MAHOMES").
- **Live scoring:** points from the game's stats (yards, TDs, catches, field goals, sacks, turnovers) update as the game goes; the ticker crawls the standings and flashes big moves ("JEN JUMPS TO 1ST - KELCE TD").
- **Captain pick:** one player scores double points.
- **Halftime check-in:** standings take over the screen at halftime; a halftime trivia round counts as bonus points.
- **Super Bowl party pack:** Squares + Prop bingo + fantasy draft + the commercial/halftime props (coin toss, Gatorade color, anthem length, first commercial), one combined leaderboard for the whole night.
- Works for any single big game too: Lions playoff game, MSU bowl game, Final Four.

## ParlayLabs: "how am I doing"
ParlayLabs is hidden everywhere for now (one switch, `PL_HIDDEN` in ticker.py). Later, bring it back as a "how am I doing" view instead of the old crawl:
- Record, money up or down this week, streaks.
- Live bets still alive while games are on.
- Decide what shows and when (only when a bet is live, or once per lap).
