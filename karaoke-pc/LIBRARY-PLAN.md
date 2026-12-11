# Karaoke song library plan

Goal: when a guest picks a song, it's already on the karaoke PC with its words lined up and graded, so it starts
right away. Songs that aren't there yet still get built fast on the spot.

## Two speeds
| When | How the word finder works |
|---|---|
| A guest is waiting (their song is in line or playing) | **Quick:** read until enough lines agree (about 8 s), measured fill afterwards |
| Nothing playing, nobody in line | **Careful:** whole song, twice the frames, every line checked, fill at 12 frames a second; stops the moment a guest needs it |

## Growing the library (automatic)
Twice a day the ticker sends the karaoke PC the next batch to fetch (both the karaoke version and the sing along):
- **4 am every day**, and **2 pm** when it isn't karaoke night.
- Each batch:
  1. **The bar's own songs:** sung tonight, asked for in the last 15 days, played this week, Basement Top 10 (up to 40).
  2. **Bar favorites by style:** the most-sung karaoke songs in 8 styles, 135 songs (`KARAOKE_FAVES` in `ticker.py`), 30 a batch, taking turns.
  3. **This week's charts:** Apple's top songs in country, hip-hop, pop, rock and alternative, 20 a batch, never the same song twice.
- Every 10 minutes while idle: any sing along without its karaoke version gets one (3 at a time).
- Stops when the disk has under 5 GB free.

## Quality: what "acceptable" means
| Check | Acceptable |
|---|---|
| Line starts vs the karaoke video's own wipe (median of all lines) | within 0.3 s |
| Lines with a measured word-by-word fill (those land within about 0.1-0.2 s) | 80% |
| Lines matching the words printed in the karaoke video | 90% |

Songs that pass are left alone. Songs that don't: careful look, then up to 3 other uploads; the better-graded one
is kept and the other moves to `retired`. The numbers live in `ACCEPT` in `wordfinder.py`.

## Faster on demand (done and ideas)
Done:
- Guest downloads use 4 connections at once; background ones stay slow and polite.
- A sing along's karaoke version downloads right after the guest's video (it carries the timing and fill).
- Songs wait on the Up next card (up to 2 minutes) for their words instead of starting without them.

Ideas to try next:
- Start downloading the top search result while the guest is still looking at the list.
- Record each step's time (search, download, words, fill) on the report card to find the slowest step.
- When the same song is asked for twice in a month, move it into the favorites list automatically.

## Where to look
- Phone app: Music tab, Karaoke, **📊 Song report cards** (good-to-go count, weakest songs, Redo).
- Word finder: `http://karaoke.local:5556/status?grades=1`.
