# Voice timing test tools (second chat, Dec 11 2026)

These are the scripts behind the numbers in `HANDOFF.md` items 21 to 25. They were written in a cloud sandbox and
are saved here so the next chat can run the same tests instead of rebuilding them. **Nothing on the ticker or the
karaoke PC uses this folder.** Paths inside the scripts are the sandbox's (`/home/claude/research`, `/tmp/jamcache`,
`/tmp/live`, `/tmp/l88`, `/home/claude/bar-ticker`): recreate those or change them.

## What you need first
1. The 20 hand-timed test songs: `git clone https://github.com/f90/jamendolyrics /home/claude/research/jam`
   (English songs, 868 lines, word and line times made by hand).
2. The models: `python3 karaoke-pc/fastvoice.py --fetch /tmp/live/pc/models` (GitHub only; hashes are checked).
   The prototype scripts expect the same files unpacked under `/home/claude/research/dl/spleeter/model` and
   `/home/claude/research/mtl/checkpoints/` (clone `github.com/jhuang448/LyricsAlignment-MTL` at commit
   `dde51396875c65fd4fd4cc8f0c523fffec1002be` for the checkpoints).
3. `pip install torch numpy cmudict==1.1.3` and `pip install --no-deps g2p_en==2.1.0`; ffmpeg; for the app tests
   `pip install playwright` and a Chrome.
4. `fastvoice_prototype.py` must be importable as `fastvoice` by the scripts in group A (copy it next to them under
   that name). It is the research version (`phones_for`, `posteriors_many`); `karaoke-pc/fastvoice.py` is the one
   that runs for real.

## A. Accuracy on the 20 hand-timed songs
- `evaljam.py`: the song list and the hand-made times (`songs()`, `truth()`).
- `cachejam.py`: listens to every song once and saves the result in `/tmp/jamcache` (minutes), so the rest run in
  seconds.
- `tryalign.py`: the model and setting comparison (production = Baseline + line starts 0.8: 94.7% of lines within
  0.4 s, 97.1% within 1 s).
- `trust.py`: the "sure" rule (both models within 0.3 s: 98% right).
- `mergesim.py`: what plays after `fast_apply`. `evalcli.py`: the real `karaoke-pc/fastvoice.py` command on all 20.
- `gaps.py`: words removed or changed on purpose, then timed (1 in 10 missing 90.4%, 1 in 5 missing 84.9%, ...).

## B. A pretend karaoke PC (the real wordfinder.py and fastvoice.py, everything else stand-ins)
- `fakeplayer.py`: stands in for the player on port 5599; it answers from `/tmp/live/state.json`
  (`{"now": {...}, "queue": [...]}`; `holding_file` = the song the player is holding).
- `setup_live.py`: the first rig (versions 83 to 87), also makes the song files under `/tmp/live/songs/video`.
- `setup88.py [json settings]`: the rig used for versions 89 to 92 in `/tmp/l88` (12 songs: 3 already done by the
  slow way, rough words to fix, two with another song's words, and a stand-in `voicealign.py` that waits
  `/tmp/l88/stub_secs` seconds). Then `cd /tmp/l88/pc && python3 wordfinder.py` (port 5557).
- `look.py [-v]`: what that word finder says (slow mode, fast scorecard, which songs the player would hold).
- `heard90.py`: turns five songs into "heard" songs with words missing (version 90).
- `sitestub.py` / `sitestub2.py`: stand-ins for the lyrics site on port 5598 (`"lyrics_site":
  "http://127.0.0.1:5598/api"` in the settings). The second only knows a song by its plain name (version 92).

## C. The app's report cards in a real browser
Run `python3 ticker.py --sim --demo --port 8099` from a copy of the repo, then:
- `app_cards_four_cases.py`: new ticker / old ticker / PC not answering / both hanging (wants a word finder on 5556
  for the first two; port in the script).
- `app_cards_boxes.py`: the voice timing and "Words a computer heard" boxes from saved `/status?grades=1` answers.

## Not possible in the sandbox
The real slow tool (`voicealign.py`: its models' hosts are blocked), the real lyrics site from the shell
(lrclib.net is blocked; one read through the web tool worked), anything Windows (PowerShell, firewall, CUDA).
