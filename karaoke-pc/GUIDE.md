# Karaoke PC (Z83-V mini PC): requirements, setup, and use

## 1. Requirements (what we agreed)

**The ticker app (Music tab)**
- Three options, only one active at a time: **Jukebox**, **Karaoke**, **Bluetooth**. Each shows a note saying where to put the amp switch.
- Karaoke PC card: now playing, pause, skip, start over, **volume slider**, **switch between the karaoke version and the music video** (same spot in the song), up next with ✕ / ⬆, **add a song** (karaoke version or music video), "Words on the ticker" switch, address setting.
- Picking Karaoke PC keeps Spotify quiet. Picking anything else stops its words.

**Roles**
- **Karaoke PC (Z83-V):** runs **Bar Karaoke**, our own player (it replaced PiKaraoke): YouTube search for karaoke versions or music videos, downloads, the line, and a full-screen TV screen that shows only the video, who's singing and who's up next. Starts by itself at login.
- **TV:** Spotify jukebox and the game, as now. No karaoke and no mic role.
- **Ticker Pi:** display only for words. It gets finished words from the PC for both the karaoke PC and Spotify Karaoke. It still controls Spotify (jukebox, requests, the pause between songs) and tells the PC what's playing.
- **Spare 1 GB Pi:** not used. **U-Phono:** on the karaoke PC, hearing the TV for the Spotify words.

**Sound**
- The PC's sound goes **only out its headphone jack**. HDMI sound is turned off.
- PC headphone jack → **the wireless mic receiver's extra input**. The receiver sends the mics plus the PC music to the amp's **mic input** over its 1/4" cord.
- TV → the amp's **3.5 mm input**, as now.
- The amp's switch on the back picks the TV input or the mic input. Each mic has its own knob on the receiver.
- Karaoke volume: the **ticker app's slider**. TV volume: the amp's knob and the TV.

**Running it**
- Windows 10 Pro (not Linux: these Atom boxes often lose sound under Linux).
- No keyboard or mouse after setup. Controlled from your phone by Remote Desktop or SSH.
- Updates come by themselves: the PC checks GitHub every 15 minutes for changes I push, and updates yt-dlp (the YouTube downloader) every Sunday at 5 am. The ticker updates itself from GitHub every 2 minutes.

**Words (automatic, no tapping)**
- The karaoke PC does all the word work. For every song the player downloads, its **word finder** reads the lyric lines off the video, finds the song's timed words, and works out exactly how the video is shifted from them, mostly from the color sweep across each line as it's sung. It saves the finished words, timed to the video.
- The ticker only displays: it asks the PC for the finished words and shows them in step with the player. **Music videos** borrow the timing from the song's karaoke version: the PC matches the two recordings by their sound (intro differences and small speed differences are handled), and the words also show on the TV over the music video. No tap or Early/Late buttons when the PC did the work.
- If no timed words exist for a song, the PC sends the lines it read off the video instead.
- Backup only: if the word finder isn't answering, the ticker does its own lookup (and the tap button comes back).
- Tested on made-up karaoke videos: within 0.1 s on videos with a color sweep, within about 0.6 s on videos without one. Each song takes the PC a minute or two in the background, usually done before the song comes up.
- Installed by itself through the GitHub sync (Python, Tesseract, ffmpeg and the word finder, about 150 MB). Check it at `http://karaoke.local:5556/status`. Log: `C:\ProgramData\karaoke\wordfinder.log`.

**Spotify words (the PC does these too)**
- The **U-Phono** plugs into the karaoke PC by USB. The TV's 3.5 mm output goes through a **Y splitter**: one side to the amp as now, the other into the U-Phono's input (3.5 mm to RCA cable). The PC hears whatever the TV plays.
- The PC runs the **Spotify words engine**: the ticker tells it what Spotify is playing; the PC finds the words, listens to the TV (when the song really starts, the singing, and songs it has learned), and keeps them in time. The ticker just shows the PC's words.
- If the PC doesn't answer, the ticker does the Spotify words itself, as before. It switches back by itself when the PC returns.
- Installed by itself through the GitHub sync. It starts when Windows logs in. Check it at `http://karaoke.local:5557/engine/state` (or the PC's address). Log: `C:\ProgramData\karaoke\engine\engine.log`.
- The Music tab says "Words timed by the karaoke PC" in Spotify Karaoke when it's working.

**Still open**
- Real-song testing on this PC (words, timing, video smoothness).
- The size of the receiver's extra input jack (3.5 mm or 1/4"), which decides the cable.

**How each choice in the Music tab plays** (the app shows the amp-switch note for you)
| Pick | Music from | Amp switch | Ticker |
|---|---|---|---|
| **Karaoke** | karaoke PC (video always out the PC's HDMI; the TV input you pick decides if it's seen) | **MIC** | words on/off (one switch) |
| **Jukebox, Play on PC** | Spotify app on the karaoke PC | **MIC** | song name: on/off + how often |
| **Jukebox, Play on TV** | the TV's Spotify | **INPUT** | song name: on/off + how often |
| **Bluetooth** | a phone paired to the amp (the ticker starts nothing) | **BLUETOOTH** | song name: on/off + how often |
- **Sing this one** (Jukebox): finds the karaoke version of the song that's playing, puts it first in the karaoke line, and when it's ready switches to Karaoke (Spotify keeps playing until then).
- **Guests** request at ticker.local/play. With Karaoke PC picked, they choose **🎤 Karaoke version** or **🎬 Music video**, and their song goes into the player's line (songs already on the PC go straight in; new ones take about a minute to download). Otherwise they go to Spotify.
- **Now playing** on the ticker: pick **When each song starts** (slides across once per new song) or **Once per scroll** (in the crawl). Never both.
- **Jukebox on the PC** needs the Spotify app on the PC (below). Its sound goes PC → mic receiver → amp, so the amp switch goes to the mic input.


> **Music video words (how they're found, best first):** 1) copied from the song's karaoke version by lining up the
> sound; 2) the video's own YouTube captions — the label's captions as they are, or the real lyrics moved to where
> YouTube's automatic captions hear them; 3) online timed lyrics as they are (can be early if the video has an intro).
> On the TV the line being sung fills in blue.

## 2. Parts
- 3.5 mm Y splitter (one male to two female) and a 3.5 mm to RCA cable: TV output to both the amp and the U-Phono.
- HDMI cable, PC to a spare TV input.
- Audio cable, PC headphone jack to the mic receiver's extra input: **3.5 mm to 3.5 mm**, or **3.5 mm to 1/4"** if that jack is 1/4".
- A network cable if one reaches (Wi-Fi works too).
- Optional: an HDMI dummy plug (about $5) in case the PC boots with the TV off and the TV screen doesn't start.
- Borrow a keyboard and mouse for the one-time setup.

## 3. Setup (one time, about 45 minutes)
1. **Factory reset:** Settings > Update & Security > Recovery > Reset this PC > **Remove everything**. Set it up with a **local account** and a password you'll remember.
2. **Plug in** the TV (HDMI), keyboard, mouse and network.
3. **No player to install:** the GitHub sync installs Bar Karaoke (our player), yt-dlp and Deno by itself after step 4. (If PiKaraoke was installed earlier, it's switched off automatically.)
4. **Run the setup script:** Start > type PowerShell > right-click > **Run as administrator**, then paste:
   ```
   Set-ExecutionPolicy -Scope Process Bypass -Force; irm https://raw.githubusercontent.com/callis11/bar-ticker/main/karaoke-pc/setup-windows.ps1 | iex
   ```
   It turns on Remote Desktop and SSH, opens the firewall for the player, stops sleep, stops surprise restarts, adds the weekly update and the GitHub sync, and names the PC `karaoke`. When it says Done, run `Restart-Computer`.
5. **Auto-login:** Win+R, `netplwiz`, untick "Users must enter a user name and password", OK, type the password once.
6. **Nothing to add at login:** the player and its TV screen start by themselves when Windows logs in.
7. **Sound, headphone jack only:** right-click the speaker icon > Sound settings > **Sound Control Panel** > Playback tab.
   - Right-click the **HDMI / Display audio** device > **Disable**.
   - Right-click **Speakers / Headphones** > **Set as Default Device**.
   - Set the Windows volume to about **50%** and leave it.
8. **Cable:** PC headphone jack to the mic receiver's extra input.
9. **BIOS (optional):** at power-on tap Del or Esc, find "AC power loss" and set it to **Power On**, so it starts by itself after an outage. If you can't find it, skip it.
10. **Router:** give the PC a fixed address (a "DHCP reservation"), so it's always found at the same address.
11. **Ticker app:** Music tab > **Karaoke PC** > Karaoke PC settings > address `http://karaoke.local:5555` (if that doesn't connect, use the PC's IP address, shown on the TV).
12. **Phone remote:** install **Microsoft Remote Desktop**, add PC `karaoke` (or its fixed address) with the Windows username and password, and check you can see the screen.
13. Unplug the keyboard and mouse.

## 3b. Spotify on the PC (only for "Jukebox plays on Karaoke PC")
1. On the PC (Remote Desktop), open a **normal** PowerShell window (not administrator) and run:
   ```
   irm https://raw.githubusercontent.com/callis11/bar-ticker/main/karaoke-pc/setup-spotify.ps1 | iex
   ```
   It installs Spotify if needed and sets it to open by itself, minimized, at every login.
2. Spotify opens: sign in with the bar's Spotify account (the same one the ticker uses). Only the first time.
3. (If you ever change it by hand: Spotify > Settings > Startup and window behaviour: **Minimized**.)
4. In the ticker app: Music > Spotify Jukebox > **Jukebox plays on: 💻 Karaoke PC**. If it says it can't find the PC, check the PC's name in Spotify (it's usually the computer's name, `KARAOKE`) and type it in **Karaoke PC's name in Spotify**.

## 4. Test
1. Amp switch to the **mic input**. Ticker app: Music > **Karaoke PC**. Add a song under **Add a song** (try one karaoke version and one music video).
2. Check: video on the TV (TV on the PC's HDMI input), sound through the speakers, mics working over the music, words on the ticker.
3. Volume: set the slider to about 50%, then turn the amp up until it's loud enough. Leave the amp there. If it distorts, lower the Windows volume.
4. Words: wait for the app to say "Words lined up to the video by the karaoke PC". The first time, the PC needs about 15 minutes to install the word finder, and a minute or two per new song.
5. Power-cut test: unplug the PC, plug it back in, wait 2 minutes. The karaoke screen should be back on the TV.
6. Write down any song whose words are missing or wrong, and how. Check `http://karaoke.local:5556/status` if no words come.

## 5. Everyday use
- **Karaoke night:** amp switch to mic input, TV to the PC's HDMI input (if you want the video), Music tab > Karaoke PC.
- **Game or jukebox:** amp switch to the TV input, TV back to its own input, Music tab > Spotify Jukebox (or Off).
- Songs download from YouTube the first time they're picked. The Atom is slow at that, so add favorites ahead of time.

## 6. Remote control and updates
- **Remote Desktop:** see and use the PC's screen from your phone.
- **SSH:** `ssh <windows-username>@karaoke` from a phone app such as Termius gives you a PowerShell prompt.
- **Claude on the PC (optional):** in PowerShell, `irm https://claude.ai/install.ps1 | iex`, then run `claude` over SSH or Remote Desktop and say what to change. Close it during bar hours (the PC has only 4 GB).
- **GitHub sync:** every 15 minutes the PC checks `karaoke-pc/pc-version.txt`. When it changes, the PC runs `apply.ps1` once. Log: `C:\ProgramData\karaoke\update.log`. Anything in that file runs with full rights, so keep the GitHub account protected with a strong password and two-step sign-in.
- **yt-dlp** (the YouTube downloader): updated every Sunday at 5 am. YouTube changes often; if searches stop working, this update is the fix.
- Windows 10 no longer gets security fixes, so use this PC for karaoke only. Don't browse the web on it, and don't forward router ports to it.

## 7. If something goes wrong
- **"Can't reach the karaoke PC" in the app:** check the PC is on and the address in Karaoke PC settings. Try the IP address instead of `karaoke.local`.
- **No sound:** amp switch on the mic input? Receiver on? Windows default device still Speakers/Headphones?
- **Distorted sound:** lower the Windows volume, then use the slider.
- **The karaoke screen didn't start at boot:** check Task Scheduler has "Bar Karaoke player"; log: `C:\ProgramData\karaoke\player\player.log`. Add the HDMI dummy plug if the TV was off.
- **Video stutters:** tell me; the player can download a smaller size (it uses 720p).
- Not tested on the Z83-V yet. Tell me where any step differs.

## Appendix: Linux (not recommended for this PC)
`setup.sh` installs PiKaraoke on Linux Mint or Ubuntu (`bash setup.sh`, add `spotify` to also make the PC a Spotify speaker). Use it only if Windows is abandoned. Atom Z8350 boxes often need a `bootia32.efi` file on the USB stick to boot Linux, and their sound often doesn't work under Linux.

**Fire TV input switch (optional)**
- On the Toshiba Fire TV: Settings, My Fire TV, Developer Options, turn on **ADB debugging**. Give the TV a fixed address in the router.
- Music tab, "Fire TV input": enter the TV's address, pick the HDMI port the karaoke PC is on, tap **Show karaoke PC on the TV** and tap **Always allow** on the TV the first time.
- Once the address is saved, two buttons show near the top: **Show karaoke PC on the TV** and **Back to the game (Fire TV)**. Nothing switches by itself, so the game can stay on the TV while the ticker shows the words.
- The ticker Pi installs `adb` by itself on its next update. Some TVs ignore the input command; then use "Alexa, switch to HDMI 2" or an IR blaster.
