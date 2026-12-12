# TASK: fix the sing-alongs that still fail, by borrowing the words from another version of the song

**STATUS, 3:15 am Dec 12: BUILT, PC version 96, on main (extra-effort chat). Not yet seen on the real PC.** What was
built, measured and tested is `HANDOFF.md` item 26; what to read on the PC is the first item under "WHERE THINGS
STAND". Short version: steps 1 to 3 of "The idea" are in (own words, another copy, the lyrics site asked loosely,
captions of another upload), placed by a new loose placement in `fastvoice.py` that can leave out lines the video
doesn't sing. Step 4 (a cover written down by listening) is not built. For (d) nothing could be read from the PC; the
same loose placement gives each of those songs another go with its own words.

Written by the first chat, 2:10 am Dec 12 2026, for an extra-effort chat. Read `HANDOFF.md` ("WHERE THINGS STAND")
first; this file is the brief for one job.

## What Andrew wants (his words, Dec 12)

- "Music videos is what we focus on and trust the pre built karaoke is done correct."
- "Nothing beats having the songs ready to go": as many songs as possible analyzed ahead of time while nobody is
  singing, so only the few nobody thought of are worked out on the spot.
- "If we have fails find how we can fix them maybe even using a cover to the real song to get the words and then
  match the song."

So: a sing-along (music video, our words drawn over it by `tv.html`) that fails should be FIXED by the PC by itself,
overnight, not left failing. Karaoke versions are out of scope: they play with their own built-in words
(`plays_fine()` in `wordfinder.py`, version 95). Do not go back to fetching other karaoke uploads for timing.

## The idea

A sing-along needs two things: the TEXT of the words, and WHEN each line is sung in this video. Fast voice timing
(`fastvoice.py`, `align_song(path, lines, rough=...)`) already answers "when" from the video's own singing, given
text. So when a video's words are missing or poor, take only the text from ANOTHER version of the same song and let
fast voice timing place it on this video. The other version's clock never matters.

Where the text can come from, cheapest first:

1. Another copy of the same song already in the library whose words pass (same `song_key`; see `karaoke_twin` for how
   a twin is found today, and `/ok` for which copies pass).
2. The lyrics site again under a looser search (version 92 fixed one search bug; check the misses are real).
3. The official lyric video or another upload: its captions (`from_captions` / `label_caps`), or words read off the
   screen (the karaoke reader in `_words_for_file` / `scan` / `merge`).
4. A cover or live version with a clearer voice, written down by listening (`hear_one`, `voicealign.py --hear`), only
   if 1 to 3 give nothing. Lowest trust: mark it so the grade can't exceed C on words (as `words_from == "heard"` does).

The player can already search and fetch other uploads: `barkaoke.py` `search()`, `better_version()`, `/api/better`,
`find_alt()`. A fetched helper copy that is only a word source must NOT become something a guest can pick: keep it out
of the library (or mark it and skip it in `search`, `/api/ready`, `purge_junk`), and delete it when done.

## The songs to prove it on (read from the PC at 2:05 am Dec 12; 24 sing-alongs fail, 175 of 199 pass)

(a) No words at all, 2. Both have another copy in the library with good words, so step 1 alone should fix them:
- Phil Collins - In The Air Tonight (Official Music Video) [HD Upgrade]  (the "2016 Remaster" copy has words)
- Zach Bryan - Nine Ball (Official Audio) Country Music  ("Zach Bryan - Nine Ball" DG3pGOvbIqc is voice-timed, A)

(b) Timing good, words poor (on_time A, words D, via voice: written down by listening), 3:
- Somethin' 'Bout A Woman;  Cody Johnson - I'm Gonna Love You (with Carrie Underwood);  John Mayer - Heartbreak Warfare

(c) The video isn't the record's length, so the lyric site's times can't fit, 7 (`len_diff` in seconds):
- Ring of Fire (-28), Take Me Home, Country Roads (-24), Act-a-Fool (-69), Heartbreak Boots (+42),
  Chase Matthew - Darlin' (+280), Chris Stapleton ft Snoop Dogg - Tennessee Whiskey (-18),
  the 1 Hour Version of I Remember Everything (+3594; fine to give up on this one)

(d) Right length, timing off, voice timing didn't settle it, 9 (parts ok / checked):
- Dolly Parton - Jolene (0/6), Kid Rock - All Summer Long (4/7), Last Night (2/5), Stone Temple Pilots - Plush (2/9),
  Zach Bryan - Something In The Orange (2/7), RAYE - Joy (4/9), Morgan Wallen - Spin You Around (1/7),
  HARDY ... - McArthur (0/8), Zach Bryan - I Remember Everything Official Audio (unclear 0/8)

Three more were "not checked" yet: Been By Now (Official Video), I Can't Love You Anymore, Choosin' Texas.

For (d), borrowed text won't help (the text is right). Look at WHY fast timing's result wasn't used on each
(`<song>.fast.json` in `words-cache\voice`: `sure`, `heard`, `how`; `voice.fast.weakest`), then decide between: trust
voice timing over the lyric site when the two disagree and the voice is sure; or swap the sing-along for the
album-audio upload, whose length matches the lyric site (the careful review already does this for some:
`push_until_ok`). Report what you find before building anything big for (d).

## Rules

- **Never make a passing song worse.** A borrowed-words result replaces what's in use only if it grades better by the
  existing sing-along rules (`acceptable(g, True)`, `v_score`, `VOICE_OK`), and the old cache is kept beside it so it
  can be put back.
- Idle time only, one song at a time, gives way to a guest's pick like everything else (`idle()`, `Busy`).
- Say where the words came from in the cache (`words_from`: "copy", "lyric video", "cover", ...) and show it on the
  report card.
- Give up cleanly: after trying, mark the song so the PC doesn't retry it every night; it then belongs on a short
  "couldn't fix" list in the app for Andrew's Wrong version button (`barkaoke.py` `alts()` / `swap()`, version 86).
- Test before shipping: at least the two (a) songs end to end with stand-ins for the models, plus a made-up library.
  State plainly what was and wasn't run on the real PC.
- House rules as always: commit to a `claude/...` branch, fast-forward into `main` and push WITHOUT asking, then tell
  Andrew what changed; bump `karaoke-pc/pc-version.txt` (pull first, another chat may have pushed; it is 95 now);
  update `HANDOFF.md`. Andrew reads plain English: no code names in what you tell him.

## Who owns what while this runs

The extra-effort chat owns `karaoke-pc/wordfinder.py`, `fastvoice.py`, `voicealign.py` for this job. The first chat
will stay out of those files, keep reading the PC (it has the computer link: `http://localhost:5556/status?voice=1`,
`/status?grades=1`, `/ok`, `/words?title=`, the logs under `C:\ProgramData\karaoke`), and will read results back on
request. The gaming PC helper is off until Andrew re-runs its setup on Sunday Dec 13; until then timing runs on the
karaoke PC at 30 to 50 s a song.

## How to tell it worked

- The two (a) songs and the three (b) songs pass, with words from another version.
- Sing-alongs passing goes up from 175 of 199 without any song that passed before now failing.
- A new sing-along that comes in with no words gets them the same way by itself, overnight.
