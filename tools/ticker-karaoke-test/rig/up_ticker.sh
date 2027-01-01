#!/bin/bash
# up_ticker.sh SRC PORT : a scratch copy of a bar-ticker folder, run with a pretend display, pointed at the player on 5555
src=$1; port=$2; dir=/tmp/bt/run-$port
[ -f /tmp/bt/ticker-$port.pid ] && kill $(cat /tmp/bt/ticker-$port.pid) 2>/dev/null; sleep 1
rm -rf $dir; mkdir -p $dir
(cd $src && tar cf - --exclude=.git --exclude=tools --exclude=previews --exclude=hardware --exclude='*.md' .) | (cd $dir && tar xf -)
echo '{"url": "http://127.0.0.1:5555"}' > $dir/pikaraoke.json; echo '{"mode": "pikaraoke"}' > $dir/spotify.json
cd $dir && setsid nohup python3 ticker.py --sim --demo --port $port > /tmp/bt/ticker-$port.log 2>&1 < /dev/null &
echo $! > /tmp/bt/ticker-$port.pid
