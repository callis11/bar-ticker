#!/bin/bash
# One clean run of the 85-step evening against a copy of the TICKER's program with a pretend display.
#   run_ticker_side.sh NAME SRC      (SRC = a bar-ticker folder; the answers go to /tmp/bt/evening-NAME.json)
name=$1; src=$2; cd /tmp/rig
pkill -f "barkaoke.py"; pkill -f "ticker.py --standin"; pkill -f "ticker.py --sim"; pkill -f "app.py --port"; pkill -f tvpage.py; pkill -f wf_stub.py; sleep 2
rm -rf pc/songs pc/player wfcache reports-home.json; mkdir -p pc/songs; cp -r /home/claude/barkaoke/karaoke-pc pc/player; rm -f ytdlp.log
cat > pc/player/barkaoke.json <<EOT
{"port": 5555, "songs": "/tmp/rig/pc/songs", "ytdlp": "/tmp/rig/bin/yt-dlp", "open_tv": false, "wf": "http://127.0.0.1:5556",
 "front_port": 8190, "standin_port": 8101, "standin_dir": "/tmp/rig/none", "ticker_hosts": ["127.0.0.9"], "open_mic": false}
EOT
(cd /tmp/wf && setsid nohup python3 wf_stub.py 5556 /tmp/rig/pc/songs /tmp/rig/wfcache /tmp/rig/reports-home.json > /tmp/rig/wf-stub.log 2>&1 < /dev/null &)
(cd pc/player && setsid nohup python3 barkaoke.py > ../player-ticker-$name.log 2>&1 < /dev/null &)
for i in $(seq 1 30); do sleep 1; curl -s -m 2 -o /dev/null http://127.0.0.1:5555/now_playing && break; done
/tmp/bt/up_ticker.sh $src 8201
for i in $(seq 1 40); do sleep 1; curl -s -m 2 -o /dev/null http://127.0.0.1:8201/api/karaoke && break; done
(cd /tmp/cut && setsid nohup python3 tvpage.py http://127.0.0.1:5555/tv 12 > tv.log 2>&1 < /dev/null &); sleep 6
python3 /tmp/cut/scenario.py http://127.0.0.1:8201 /tmp/bt/evening-$name.json
