# Moving the karaoke system to its own repository (callis11/barkaoke)

Andrew said yes on Dec 12, 2026 (8:08 am): name `barkaoke`, public. This folder is the whole move as a script, so
it can be run the minute the repository exists and run again if bar-ticker has moved on in between.

**Status: DONE on Dec 12, 2026, about 9:10 am.** Andrew created the empty repository himself at 8:57 am (this chat's
GitHub connection can't create one on a personal account: "403 Resource not accessible by integration"). Both
halves below were run as written; PC version 101 is the move. Whether the PC followed is recorded at the top of
barkaoke's `HANDOFF.md`.

## What must not break

Three devices update themselves from fixed addresses inside bar-ticker:

| Device | What it does today |
|---|---|
| Karaoke PC | `C:\ProgramData\karaoke\sync.ps1` (installed once, never replaced since) reads `karaoke-pc/pc-version.txt` every 15 minutes and, when the number changed, runs `karaoke-pc/apply.ps1`. `apply.ps1` downloads the programs from `karaoke-pc/` and the phone pages + `ticker.py` from the top folder. |
| Gaming PC (helper) | `helper-run.ps1` downloads `karaoke-pc/fastvoice.py` at every start and the program restarts when `karaoke-pc/pc-version.txt` changes. The address is written into that script. |
| Ticker (Pi) | `git pull` every 2 minutes. Uses nothing from `karaoke-pc/`. Not touched by the move. |

## How the move keeps them going

1. **The new repository gets everything karaoke, with its history** (`git filter-repo`): `karaoke-pc/`,
   `tools/voice-tests`, `tools/away-test`, `tools/ps-check.py`, `runpod/`, the two TASK files, `HANDOFF.md`.
   Program files are byte for byte the same except `fastvoice.py` (below). Every address of the karaoke folder
   points at the new home. The phone pages and `ticker.py` stay the ticker's and are still fetched from bar-ticker.
2. **bar-ticker's `karaoke-pc/apply.ps1` becomes a hand-over** (`files/bridge-apply.ps1`). The PC's old `sync.ps1`
   runs it once. It reads the new home's `apply.ps1`, checks that it is the right file and that PowerShell's own
   parser finds no mistake in it, and runs it. If anything is off it stops with an error: the old `sync.ps1` then
   doesn't mark the version as done, nothing on the PC changes, and it tries again in 15 minutes.
3. **The new home's `apply.ps1` installs the new `sync.ps1`** (`files/sync-install.ps1`, `files/sync.ps1`), again
   only after the parser check, keeping the old one as `sync-before-move.ps1`. The new `sync.ps1`:
   - part 1 checks the new home, exactly like before, and now keeps everything `apply.ps1` prints in `update.log`;
   - part 2 is the safety net: it still reads bar-ticker's `karaoke-pc/pc-version.txt` and runs bar-ticker's
     `apply.ps1` if that number ever CHANGES from what it was on the first run (`version-old-home.txt`). Each part
     has its own try/catch.
4. **Both repositories carry the same PC version on the day of the move** (current + 1), so the PC applies once.
5. **The gaming PC follows by itself.** bar-ticker keeps a frozen `fastvoice.py`. Started the old way (its
   `--version=` address names bar-ticker), it fetches the new home's `fastvoice.py`, runs that in its place and
   watches the new home's number (`new_home()`). No internet, a short or broken file, the copy failing: the frozen
   copy serves, as before. A helper set up after the move never takes this path.
6. **Old install lines keep working**: `setup-windows.ps1`, `setup-helper.ps1`, `setup-spotify.ps1` and
   `fix-pikaraoke-deps.ps1` in bar-ticker become one line that runs the same script from the new home.

## The procedure

    git clone https://github.com/callis11/bar-ticker /tmp/mv/full        # a FULL clone (the script refuses a shallow one)
    pip install git-filter-repo tree-sitter tree-sitter-powershell
    python tools/move-to-barkaoke/move.py new /tmp/mv/full /tmp/mv/barkaoke
    python tools/ps-check.py /tmp/mv/barkaoke/karaoke-pc/*.ps1
    cd /tmp/mv/barkaoke && git remote add origin https://github.com/callis11/barkaoke && git push -u origin main

Check before going on (all three must be right, or stop):

    curl https://raw.githubusercontent.com/callis11/barkaoke/main/karaoke-pc/pc-version.txt      # the new number
    curl -s https://raw.githubusercontent.com/callis11/barkaoke/main/karaoke-pc/apply.ps1 | grep -c "home: callis11/barkaoke"   # 2
    curl -s https://raw.githubusercontent.com/callis11/barkaoke/main/karaoke-pc/sync.ps1 | grep -c "callis11/barkaoke/main/karaoke-pc"   # 1

Then bar-ticker (fetch main first; if its `pc-version.txt` moved on, build the new repository again):

    python tools/move-to-barkaoke/move.py old <bar-ticker working tree> /tmp/mv/barkaoke
    git commit, push a claude/... branch, merge to main

Then tell Andrew, and have the PC read (see the top of barkaoke's `HANDOFF.md`, "Has the switch worked?"). The
proof is a later version pushed ONLY to barkaoke reaching the PC.

## If it goes wrong

- `update.log` says "error: the new home's apply.ps1 ...": the hand-over refused, the PC is untouched and retries
  every 15 minutes. Fix the new home's `apply.ps1`; nothing else to do.
- The PC is on the move's version but a later barkaoke version never arrives: the new `sync.ps1` isn't doing its
  job. Send a repair through the old address: put a repair script at bar-ticker `karaoke-pc/apply.ps1` and raise
  bar-ticker's `karaoke-pc/pc-version.txt` by one. Part 2 of the new `sync.ps1` runs it; if `sync.ps1` was never
  replaced, the old one runs it. `sync-before-move.ps1` on the PC is the old file.
- The helper is off after the move: the karaoke PC times songs itself (40 to 50 s a song instead of 10). Run the
  setup line from barkaoke's README on the gaming PC to put it back.

## What was tested (Dec 12, cloud workspace) and what was not

- `move.py new` and `move.py old` on scratch copies of the real repository: 163 commits of history carried over;
  `barkaoke.py`, `wordfinder.py`, `voicealign.py`, `tv.html` unchanged; the only bar-ticker addresses left in the
  new `apply.ps1` are the ticker's files; the ticker's own files untouched in bar-ticker.
- The helper following the move, with the real program: new home unreachable (the real address, 404 today) ->
  serves by itself; new home answering (a local stand-in for the address) -> runs the home's copy, ignores a change
  of the old number, restarts when the NEW number changes; home's copy broken -> falls back; cut short -> falls
  back; set up after the move -> fetches nothing extra. The ordinary timing job still runs.
- All `*.ps1`: `tools/ps-check.py` (tree-sitter grammar), no problems.
- **NOT tested: any PowerShell actually running.** Running the downloaded `pwsh` in the workspace was blocked. So
  `sync.ps1`, the hand-over and the sync install step are proofread only. That is why both steps ask PowerShell's
  parser on the PC before replacing anything, and why the old address stays watched.
