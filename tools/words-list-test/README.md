# The "Words were off" list on the ticker's own app (Jan 1, 2027)

`ticker_list_test.py`: the ticker's real program with a pretend display, the real karaoke player and the real word
finder's list (its video work stood in for), in Chrome at phone size. 12 checks: the button puts the song on the
list (marked "from Basement"), the list shows on the Music tab, the row comes back "Redone by the arcade PC",
👎 Still off sends it round again, ✕ takes it off.

It needs the karaoke project's test rig (`callis11/barkaoke`, `tools/app-test/`: `setup.sh`, then
`run_homeonly.sh`, which starts the player on 5555 and the word finder's list on 5556), then:

    copy this repository's files (with demo/) to a scratch folder
    echo '{"url": "http://127.0.0.1:5555"}' > pikaraoke.json ; echo '{"mode": "pikaraoke"}' > spotify.json
    python3 ticker.py --sim --demo --port 8201       # in that folder
    python3 tools/words-list-test/ticker_list_test.py

Result on Jan 1, 2027: 12 of 12. Not tested on the Pi or with a real karaoke PC.
