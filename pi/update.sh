#!/bin/bash
# Pulls new ticker code from GitHub and restarts the ticker if anything changed.
# Runs every 2 minutes from ticker-update.timer.
cd /home/pi/bar-ticker || exit 1
git config --system --get-all safe.directory | grep -qx '\*' || git config --system --add safe.directory '*'   # git refuses folders owned by another user otherwise
before=$(git rev-parse HEAD)
git pull --ff-only -q || exit 1
after=$(git rev-parse HEAD)
# anything new the ticker needs (ffmpeg turns phone videos into ticker loops)
command -v ffmpeg >/dev/null || apt-get install -y -q ffmpeg
command -v adb >/dev/null || apt-get install -y -q adb      # switches the Fire TV's HDMI input
if [ "$before" != "$after" ]; then
    # No restart when the only things that changed are ones this ticker does not run:
    #   alerts/     alerts you send from the laptop page; the ticker loads them by itself
    #   mini/       the Ticker Mini gift tickers' own program (runs on their own boards, never on this Pi)
    #   HANDOFF.md  notes for the next chat
    #   ipad.html, ipad-play.html  the old-iPad pages (read fresh on every visit) and their build script
    if git diff --name-only "$before" "$after" | grep -qvE '^(alerts/|mini/|HANDOFF\.md$|ipad\.html$|ipad-play\.html$|ipad-manifest\.json$|ipad-play-manifest\.json$|tools/ipad/|\.github/)'; then
        echo "updated $before -> $after, restarting ticker"
        systemctl restart ticker
    else
        echo "new from GitHub $before -> $after, nothing this ticker runs (alerts, Ticker Mini or notes): no restart"
    fi
fi
