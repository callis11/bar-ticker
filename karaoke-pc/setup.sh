#!/usr/bin/env bash
# Karaoke PC setup: PiKaraoke (video karaoke) + Raspotify (Spotify speaker) on Linux Mint / Ubuntu / Debian.
# Run once as your normal user (NOT root):  bash setup.sh            (karaoke only)
#   bash setup.sh karaoke spotify   (also makes the PC a Spotify speaker named "karaoke")
# Not yet tested on the Z83-V itself. Read the messages as it runs.
set -e
[ "$(id -u)" = 0 ] && { echo "Run this as your normal user, not root (it will ask for sudo when needed)."; exit 1; }

NAME="${1:-karaoke}"
WITH_SPOTIFY="${2:-}"          # the PC's name on the network, and the speaker name in Spotify
echo "== 1/6 Packages"
sudo apt update
sudo apt install -y ffmpeg python3 python3-venv pipx git curl wget avahi-daemon alsa-utils x11-xserver-utils

echo "== 2/6 Browser (PiKaraoke opens it full screen on the TV)"
if ! command -v chromium >/dev/null && ! command -v chromium-browser >/dev/null && ! command -v google-chrome >/dev/null; then
  wget -O /tmp/chrome.deb https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
  sudo apt install -y /tmp/chrome.deb
fi

echo "== 3/6 PiKaraoke"
pipx install pikaraoke || pipx upgrade pikaraoke
pipx ensurepath
mkdir -p "$HOME/pikaraoke-songs"

echo "== 4/6 Name this PC '$NAME' (so the ticker can find http://$NAME.local:5555)"
sudo hostnamectl set-hostname "$NAME"
sudo systemctl enable --now avahi-daemon

if [ "$WITH_SPOTIFY" = "spotify" ]; then
echo "== 5/6 Raspotify (shows up in Spotify as a speaker called '$NAME')"
curl -sL https://dtcooper.github.io/raspotify/install.sh | sh
sudo sed -i '/^#\?LIBRESPOT_NAME=/d' /etc/raspotify/conf
echo "LIBRESPOT_NAME=\"$NAME\"" | sudo tee -a /etc/raspotify/conf >/dev/null
sudo systemctl enable --now raspotify
else
echo "== 5/6 Skipping Spotify speaker (karaoke only; add it later with: bash setup.sh $NAME spotify)"
fi

echo "== 6/6 Start by itself at power-on, never sleep"
mkdir -p "$HOME/.config/autostart"
cat > "$HOME/.config/autostart/pikaraoke.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=PiKaraoke
Exec=bash -c "xset s off; xset -dpms; xset s noblank; sleep 8; \$HOME/.local/bin/pikaraoke --download-path \$HOME/pikaraoke-songs --volume 0.8"
X-GNOME-Autostart-enabled=true
DESK
# log in automatically (Mint/Ubuntu use LightDM; if yours is different, set auto-login in Settings > Login Window)
if [ -d /etc/lightdm ]; then
  sudo mkdir -p /etc/lightdm/lightdm.conf.d
  printf "[Seat:*]\nautologin-user=%s\nautologin-user-timeout=0\n" "$USER" | sudo tee /etc/lightdm/lightdm.conf.d/50-autologin.conf >/dev/null
fi
echo
echo "Done. Reboot now:  sudo reboot"
echo "After reboot: PiKaraoke should open on the TV. In the ticker app: Music > PiKaraoke > settings > address http://$NAME.local:5555"
[ "$WITH_SPOTIFY" = "spotify" ] && echo "In Spotify, the speaker '$NAME' should appear in the device list."
