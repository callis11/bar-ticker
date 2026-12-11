# Task for tomorrow: decide how voice timing gets used (run this at extra effort)

Written Dec 11, 2026, 2:15 am, for Andrew to start with Fable 5.2 switched from medium to **extra** effort.
To start it, open a chat linked to the karaoke PC and say:

> Read TASK-voice-timing.md and HANDOFF.md in callis11/bar-ticker and do the task.

## The goal
Sing-along words that are right without anyone touching a phone. Every sing along should either be proven on time
before it's ever played, or not be offered as a sing along.

## What exists (all on main, karaoke PC version 65 or later)
- Quick method when a guest is waiting (seconds): label captions, then automatic captions, then the karaoke version's
  timing, then the lyrics site as is; each checked against the video's singing in 30-second parts.
- Overnight: every song reviewed start to finish; then **voice timing in shadow mode** (`karaoke-pc/voicealign.py`):
  music removed (Demucs), singer listened to (wav2vec2), lyrics laid over it letter by letter. Per line it saves
  start, end, each word's time and `conf` (share of letters heard). It changes nothing that plays.
- Results: `C:\ProgramData\karaoke\words-cache\voice\*.json` (full timing per song) and a summary in each song's
  cache file under `va`. Scorecard: `http://localhost:5556/status?voice=1`.
- Test one song by hand: `http://localhost:5556/voice?file=<video file name>` (runs next, only while nothing plays).

## Step 1: read the evidence before deciding anything
1. `status?voice=1`: `done`, `failed`, `off`, `secs_a_song`, `heard`.
2. The two numbers that matter, on the same songs: `vs_captions` (voice timing against captions a person timed) and
   `now_vs_captions` (today's way against the same captions). Each has `within` (share of lines within 0.4 s) and
   `med` (typical miss).
3. Open 5 or 6 of the per-song files, good and bad. Look at `conf` line by line next to how far each line is from
   the caption. Is low `conf` a reliable sign that a line is wrong? That decides whether a cut-off can work.
4. Read the tail of `C:\ProgramData\karaoke\wordfinder.log` for voice timing failures.
5. Ask Andrew which songs were off when played. His ear is the final test.

Known going in (from Dec 11): the simple singing check matches real singers only weakly (about 0.3 to 0.4), the
built-in listener (Vosk) hears too little to place lines, and `conf` could not be calibrated on made-up sound.
**Update 3:35 am: voice timing works on real songs.** Two Parker McCollum videos against the label's captions:
93% and 83% of lines within 0.4 s, typical miss 0.13 and 0.30 s, worst 1.2 s, about 6 to 9 minutes a song. Low
`conf` did not pick out the wrong lines in these two. Details and the table are in HANDOFF.md ("FIRST REAL VOICE
TIMING SCORES"). 
**Update 5:30 am: ten songs.** 438 lines: 74% within 0.4 s of the label captions, 87% within 1 s, about 5.5 minutes
a song. It fails in clumps at the start and end of a song (talking intros, a closing line repeated many times):
misses of 15 to 35 s in "Guy For That" and "Good Die Young". `conf` is only a weak warning (bad lines with conf
0.6 to 0.9), so a cut-off alone won't do. First thing to try: cross-check against the rough timing in use and
re-fit, held near it, any stretch that disagrees by more than a few seconds. Full table in HANDOFF.md ("voice
timing on TEN real songs"). The per-song files are in `words-cache\voice` on the PC.

## Step 2: decide (this is the part worth the extra effort)
a. **When does voice timing win?** Against label captions, automatic captions, the karaoke version's timing, the
   lyrics site. Probably not one rule: label captions may stay on top; voice timing may replace the rest.
b. **The cut-off.** What `conf` makes a line trusted, and what share of trusted lines makes a song "good to go".
   Pick it from the per-line evidence in step 1, not from a guess.
c. **Mixing.** Can a song use voice timing for most lines and fall back for the lines it didn't hear (keep them
   between their trusted neighbors)?
d. **Failures by kind.** For each kind of failing song (a long skit, rap or fast words, backing vocals, a duet,
   lyrics that don't match the recording), what happens: another video, the album-audio upload, karaoke only?
e. **Is it fast enough?** `secs_a_song` times the library, against how many new songs arrive per night.
If the scores say voice timing is not better than today's way, say so plainly and do not switch it on.

## Step 3: build what was decided
- Use the saved timings for the words (no recomputing), with the rule from step 2.
- Word-by-word blue fill on the TV from each line's `words` times.
- Grades: a sing along is "good to go" only by the rule from step 2. Report cards show which method each song uses.
- Guest page (`play.html`): songs that pass show as ready; songs that don't are offered as "karaoke version only".
- Keep the quick method for songs requested on the spot; they get voice timing that night.

## Step 4: prove it
Test on the real PC with real songs, including the known hard ones: Zach Bryan "Plastic Cigarette" and "Nine Ball",
Parker McCollum "What Kinda Man" (80-second skit) and "Burn It Down". Have Andrew watch at least five songs on the
TV before calling it done. Update HANDOFF.md with what was decided, why, and the numbers behind it.

## Working rules
- Andrew says yes before anything is merged to main (merging is what puts it on the PC and the ticker).
- Bump `karaoke-pc/pc-version.txt` with every PC change. Tell Andrew what changed each time.
- Nothing is deleted on the PC; weaker copies go to `karaoke-songs\retired`.

## Update Dec 11, 7:30 am: a first version is switched on (PC version 69)

See HANDOFF.md "VOICE TIMING SWITCHED ON". The medium-effort answer: voice timing as the base, lines that break from
their neighbors put back by the old timing's spacing, label captions kept on top. What's left for the extra-effort pass:
- judge it on the full library once ~50 songs are through (app -> Karaoke -> report cards -> Voice timing box, and
  `words-cache/voice/*.json`); check `kept`/`put_back` against what Andrew hears;
- use the saved `alt` try and the per-letter confidence to choose per line instead of the 1.5 s neighbor rule;
- speed: 5.5 min a song is too slow for the whole library (smaller Demucs model, skip separation where captions exist);
- whether on-the-fly songs can get a quick voice pass on only the first minute.

## Update Dec 11, 2:50 pm: the speed part is done (PC version 83)

See HANDOFF.md item 21. `karaoke-pc/fastvoice.py` does the same job in about 17 s a song on a 2-core machine (the slow
way: about 320 s on the PC): a lighter separator (Spleeter's U-Net) and a small model made for sung lyrics. On 20 real
songs with hand-made timings: 95% of lines within 0.4 s, 97% within 1 s. Each line is marked sure when two models
agree, and that mark does what `conf` couldn't: sure lines are right 98% of the time.

Answers to this brief's open questions, from that evidence:
- **(b) the cut-off**: use `sure` (two models within 0.3 s), not `conf`. Song level: `sure` >= 0.85 picked out every
  song that was 90%+ on time.
- **(c) mixing**: unsure lines that break from their neighbors are put back by the rough timing's spacing (same rule
  as before).
- **(e) fast enough**: yes. The whole library is about an hour of idle time, and a picked song is seconds.
- **On-the-fly voice pass**: now practical for every song, not just the first minute.

Still open, to settle on the PC's own numbers (`status?voice=1` -> `voice.fast`):
- fast vs slow against the label's captions on the same songs (the word finder runs this test itself and only then
  puts the fast timing to use);
- whether the slow way is still worth running at all, or only on songs with low `sure`;
- holding a brand-new sing-along the ~20 s until its fast timing is in;
- the hard songs in step 4 (Plastic Cigarette, Nine Ball, What Kinda Man, Burn It Down) and Andrew's ear on five.
