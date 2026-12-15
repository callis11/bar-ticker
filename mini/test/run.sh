#!/bin/sh
# Tests the Mini program on a desk computer, with no board.  Needs a MicroPython "unix" build:
#   git clone --depth 1 https://github.com/micropython/micropython && cd micropython
#   make -C mpy-cross && make -C ports/unix submodules && make -C ports/unix
# then:  MP=/path/to/micropython/ports/unix/build-standard/micropython sh run.sh
# Pictures of every screen land in out/ (sheet_*.png).  Python 3 with Pillow is needed for those.
set -e
RIG=$(cd "$(dirname "$0")" && pwd); MINI=$(dirname "$RIG")/board; export RIG MINI   # MINI = the files that go on the board
: "${MP:?set MP to the micropython unix program}"
mkdir -p "$RIG/fixtures" "$RIG/out/screens" "$RIG/out/run" "$RIG/out/work/logos"
rm -f "$RIG"/out/screens/*.raw "$RIG"/out/run/*.raw
# one real ESPN score page, recorded by someone else's public project (not kept in this repository)
[ -f "$RIG/fixtures/nfl_sample.json" ] || curl -sf -o "$RIG/fixtures/nfl_sample.json" \
  https://raw.githubusercontent.com/WallyMagill/gameday/ff7560fb298279874d3d301ac5f381afc5a0104f/fixtures/replay/nfl-20260911-0210/060.json
cd "$RIG/out/work"; rm -rf teams config.json logos; mkdir -p logos; cp "$MINI"/page.html "$MINI"/setup.html "$MINI"/trivia.txt .
python3 - <<'PY'
from PIL import Image, ImageDraw   # plain shapes standing in for team pictures
for name, col in (("nfl_sf", (200, 30, 40, 255)), ("nfl_lar", (30, 80, 200, 255))):
    im = Image.new("RGBA", (20, 20), (0, 0, 0, 0)); d = ImageDraw.Draw(im); d.ellipse((1, 1, 18, 18), fill=col, outline=(255, 255, 255, 255)); im.save("logos/%s.png" % name)
PY
echo "== 1. page reader on a real ESPN page"; "$MP" "$RIG/t_walk.py"
echo "== 2. every screen";                    "$MP" "$RIG/t_screens.py"
echo "== 3. panel test file";                 rm -f config.json; "$MP" "$RIG/t_panel.py" || true
echo "== 4. first-time Wi-Fi setup";          rm -f config.json; "$MP" "$RIG/t_setup.py"
echo "== 5. the whole program for ${SECS:=140} seconds against a stand-in ESPN (small memory: ${HEAP:=400k})"
rm -rf logos teams; mkdir -p logos
echo '{"ssid": "HomeWiFi", "pw": "secret-pw", "place": "49282", "mode": "mix", "teams": [["NFL","8","DET","Lions","0076b6","bbbbbb"],["CBB","127","MSU","Michigan St","18453b","ffffff"]]}' > config.json
python3 "$RIG/fake_server.py" > "$RIG/out/server.log" 2>&1 & SRV=$!
trap 'kill $SRV 2>/dev/null' EXIT; sleep 2
"$MP" -X heapsize=$HEAP "$RIG/t_run.py" $SECS 2>&1 | grep -v "clock not set"
python3 "$RIG/sheet.py" "$RIG/out/screens" "$RIG/out/sheet_screens_a.png" 1_ 2_ 3_ 4_ 5_ 6_ 7_ 8_ 9_ 10_
python3 "$RIG/sheet.py" "$RIG/out/screens" "$RIG/out/sheet_screens_b.png" 11_ 12_ 13_ 14_ 15_ 16_ 17_ 18_
