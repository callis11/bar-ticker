#!/bin/bash
# engine_try.sh NAME SRC : run SRC/ticker.py the way a karaoke PC's launcher does (runpy, --engine --ffmpeg), ask it three things
name=$1; src=$2; dir=/tmp/bt/eng-$name
rm -rf $dir; mkdir -p $dir; cp $src/ticker.py $src/pictures.py $dir/
cat > $dir/launch.py <<EOT
import sys, runpy
log = open(r'$dir/engine.log', 'a', buffering=1, encoding='utf-8', errors='replace')
sys.stdout = sys.stderr = log
sys.argv = ['ticker.py', '--engine', '--ffmpeg', r'/usr/bin/ffmpeg']
runpy.run_path(r'$dir/ticker.py', run_name='__main__')
EOT
cd $dir && (setsid nohup python3 launch.py > /dev/null 2>&1 < /dev/null &)
sleep 20
P=$(grep -o "engine on port [0-9]*" $dir/engine.log | grep -o "[0-9]*$")
echo "port: $P"
curl -s -m 5 http://127.0.0.1:$P/engine/state > $dir/state.json; echo "state: $(wc -c < $dir/state.json) bytes"
curl -s -m 5 -X POST -d '{"now": 0, "follow": true, "held": false, "p": null, "cfg": {}, "key": "x"}' http://127.0.0.1:$P/engine/sync > $dir/sync.json; echo "sync: $(wc -c < $dir/sync.json) bytes"
curl -s -m 5 -X POST -d '{"action": "later", "by": 1}' http://127.0.0.1:$P/engine/act > $dir/act.json; echo "act: $(wc -c < $dir/act.json) bytes"
curl -s -m 5 -o /dev/null -w "another address: %{http_code}\n" http://127.0.0.1:$P/api/state
sleep 8
echo "tracebacks: $(grep -c Traceback $dir/engine.log)"; head -3 $dir/engine.log | cut -c1-160
fuser -k $P/tcp > /dev/null 2>&1; sleep 1
