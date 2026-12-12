# Handoff: Barkaoke, the karaoke PC system (its own repository since Dec 12, 2026)

Start here in a new chat. Andrew wants direct recommendations based on numbers, research first, and everything
tested before it's called working. Plain English to him, lead with the answer, say what was tested and what was not.

## THE MOVE (Dec 12, 2026) -- read this first

Andrew, 2:14 am: the karaoke PC "has turned into its own thing ... should be able to live on its own ... I want my
set up to be all integrated but also live on its own." 8:10 am: "For my personal set up the ticker is fine to host
everything, if I take the karaoke pc to a friend's I want to be able to work without ticker app."

So the karaoke system moved here from `callis11/bar-ticker`, with its history. **This repository is now the one
place for karaoke PC code.** PC version at the move: **@VERSION@** (the numbering carries on from bar-ticker's).

- **Rules, unchanged except for the place:** fetch `main` right before committing (two chats work on this); push a
  `claude/...` branch, merge it into `main` yourself, then TELL Andrew what changed and what version (he said:
  "update everything, not ask, just inform"). Raise `karaoke-pc/pc-version.txt` HERE for any PC change (the file has
  no line break at the end: write it with `printf`). No force-push. Andrew types passwords himself. Never forward
  router ports. Nothing is deleted on the PC. Update this file after every change.
- **A chat that only has bar-ticker attached must add this repository to its session first** (`callis11/barkaoke`).
- **What did NOT move:** the phone remote and the guest page (`index.html`, `play.html`) and `ticker.py`, which also
  serves them on the PC when there is no ticker ("stand-in"), plus `pictures.py`, icons and fonts. They are the
  ticker's and stay in bar-ticker; `apply.ps1` here still downloads them from there. A change to the phone pages
  is a bar-ticker change (the Pi takes it in 2 minutes; the PC's own copy only at its next `apply.ps1` run, so
  raise the number here too when the PC needs it). Making the remote this repository's own is the next step.
- **How the PC was switched** (bar-ticker's `tools/move-to-barkaoke/` has the script and the full procedure):
  1. bar-ticker's `karaoke-pc/apply.ps1` became a hand-over: it reads `apply.ps1` from here, checks it with
     PowerShell's own parser, and runs it. If it can't, it stops with an error and the PC stays as it was.
  2. `apply.ps1` here installs `sync.ps1` (parser-checked first; the old one is kept as `sync-before-move.ps1`).
     The new `sync.ps1` checks THIS repository every 15 minutes and keeps everything `apply.ps1` prints in
     `update.log`. Its second half still watches bar-ticker's `karaoke-pc/pc-version.txt` as a safety net: if that
     number ever changes from what it was on the first run (`version-old-home.txt`), the PC runs bar-ticker's
     `apply.ps1` again. That is how to send a repair if this repository can't be reached.
  3. The helper on the gaming PC downloads bar-ticker's frozen `fastvoice.py` at every start; that copy fetches
     this repository's `fastvoice.py` and runs it instead (`new_home()`), and watches the number here.
- **Has the switch worked? Check, in this order:**
  1. `C:\ProgramData\karaoke\update.log`: "applying version @VERSION@", then "sync.ps1 replaced: this PC now checks
     github.com/callis11/barkaoke for updates", then "done". "error: the new home's apply.ps1 ..." means the
     hand-over refused (the PC is untouched and tries again every 15 minutes).
  2. The files `sync-before-move.ps1` and, 15 minutes later, `version-old-home.txt` exist in `C:\ProgramData\karaoke`.
  3. THE PROOF: the next version pushed HERE (and only here) reaches the PC. `http://localhost:5555/api/info` ->
     `version`, also small in a corner of the TV. From that update on, `update.log` holds what `apply.ps1` printed
     (the firewall lines, "apply: ok ...").
  4. The gaming PC's `C:\ProgramData\karaoke-helper\helper.log`: "moved: running the copy from
     github.com/callis11/barkaoke".
- **Not tested before the move:** anything on Windows. PowerShell could not be run in the cloud workspace, so the
  three scripts (`sync.ps1`, the hand-over, the part of `apply.ps1` that installs `sync.ps1`) were proofread and
  syntax-checked with `tools/ps-check.py` only. What protects the PC: the hand-over and the install step both ask
  PowerShell's own parser on the PC before they replace anything, and a mistake there leaves the old updater in
  place and still watching the old address.
- **Next, from Andrew (8:18 am Dec 12): "Once all done, I'll pay for Pro to get code private but keep sites going."**
  Do NOT make this repository or bar-ticker private before every device has a key: the karaoke PC (`sync.ps1`,
  `apply.ps1`, `update-now.ps1`), the gaming PC (`helper-run.ps1`, `fastvoice.py`) and the Pi (`git pull`) all
  download without a login. Plan: a read-only key file on each device that Andrew types in himself, the download
  lines send it only to `raw.githubusercontent.com/callis11/`, test with this repository made private for a few
  minutes (it can be flipped back), then bar-ticker and parlay-lab. GitHub Pages on a private repository needs
  GitHub Pro, and the sites stay public; only the code is hidden.

Everything below the line is bar-ticker's handoff as it stood at the move: karaoke and ticker notes together, the
history of how this was built. New karaoke notes go ABOVE the line. Ticker notes carry on in bar-ticker's HANDOFF.md.
