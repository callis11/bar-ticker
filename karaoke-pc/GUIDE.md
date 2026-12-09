# RECOMMENDED for the Z83-V (Atom x5-Z8350, 4 GB, Windows 10 Pro): keep Windows

Once I saw the specs I changed my mind. Linux on these Atom boxes often has no working sound and weaker video playback, plus a 32-bit boot problem. Windows already works on it. The rest of this guide (Linux) is the backup plan.

## Remote control (no keyboard on the PC) and automatic updates
After the factory reset and the PiKaraoke install, run `setup-windows.ps1` once (instructions are at the top of that file). It turns on:
- **Remote Desktop:** from your phone (Microsoft Remote Desktop app) or any PC, connect to `karaoke` and see its screen.
- **SSH:** from your phone (Termius or similar) or a PC, `ssh <windows-username>@karaoke` gives you a PowerShell prompt.
- **Auto-sync from GitHub:** every 15 minutes the PC checks `karaoke-pc/pc-version.txt`. When it changes, the PC runs `apply.ps1` once. Log: `C:\ProgramData\karaoke\update.log`. So I can change the PC by pushing to GitHub.
- **Weekly PiKaraoke update** (Sundays 5 am), no restart at bad times, never sleep.
To have me make changes later: connect with SSH or Remote Desktop, run `claude` there (installed as described in the chat), and tell it what to do. Or paste commands I give you into the SSH window.

---

## Sound only through the PC's headphone jack, volume from the ticker app
One-time, on the PC (Remote Desktop is fine):
1. Right-click the speaker icon > **Sound settings** > **Sound Control Panel** (Playback tab).
2. Right-click the **HDMI / Display audio** device and choose **Disable**. Now Windows can never send sound to the TV by accident.
3. Right-click **Speakers / Headphones** (the 3.5 mm jack) and choose **Set as Default Device**.
4. Set the Windows volume to about **80 to 100%** and leave it. Use the ticker app's slider for loudness. If it distorts, lower Windows to about 60%.
5. Plug the 3.5 mm cable from the PC's jack to the amp (through your panel jack and RCA cable).
**How it's wired at the amp:** the wireless mic receiver (two mics, each with its own volume knob) goes into the amp's mic input with its 1/4" cord. The amp's other input is the music input. The TV and the PC both go through a **2-input RCA audio switch**, and the switch output goes into that music input (RCA to 3.5 mm cable). That input is line level, so no attenuator is needed. Mic volume and music volume stay independent.
- Parts: a 2-in 1-out RCA audio switch (about $10 to $15), two 3.5 mm to RCA cables (TV jack to the switch, PC headphone jack to the switch), and one RCA to 3.5 mm cable (switch to the amp).
- Flip the switch to the PC for karaoke and to the TV for the game or Spotify.

Then the **volume slider in the ticker app** (Music tab > PiKaraoke) is the only volume control. It sets PiKaraoke's player volume from 0 to 100%. Keep the amp's own knob at a level that is loud enough at about 70%.
Known limit: this controls PiKaraoke's volume only. Spotify on the TV keeps using the TV's own volume.

---

## Windows steps (about 30 minutes)
1. **Plug in** the TV (HDMI), keyboard, mouse and network cable (Wi-Fi is OK if there's no cable).
2. **Name it:** Settings > System > About > Rename this PC > `karaoke`. Restart.
3. **Install PiKaraoke:** open the PiKaraoke releases page (github.com/vicwomg/pikaraoke/releases), download `PiKaraoke-<version>-setup.exe` and run it. Windows shows a blue "protected your PC" screen: click **More info**, then **Run anyway**. It adds a desktop shortcut.
4. **First run:** open the PiKaraoke shortcut. It opens a full-screen player on the TV with a web address and QR code. Add a test song from your phone.
5. **Start by itself at power-on:**
   - Press Win+R, type `shell:startup`, Enter. Copy the PiKaraoke desktop shortcut into that folder.
   - Auto-login: press Win+R, type `netplwiz`, untick "Users must enter a user name and password", OK, type the password once.
   - BIOS: tap Del or Esc at power-on and set the power option "AC power loss" to Power On. (If you can't find it, skip it and just use a smart plug that restores power.)
6. **Never sleep:** Settings > System > Power & sleep: set Screen and Sleep to **Never**.
7. **Updates (Windows 10 is no longer supported by Microsoft):** Settings > Update & Security > Advanced options: turn on "Pause updates", and set Active hours to the bar's hours so it doesn't restart mid-night. Keep Windows Security on. Keep this PC off anything sensitive, and don't browse the web on it.
8. **Sound:** right-click the speaker icon > Sound settings. Choose **Headphones/Speakers** (the 3.5 mm jack) for the amp, or **HDMI** if the TV should play it. Set the volume to about 80%.
9. **Ticker:** in the ticker app, Music tab > PiKaraoke > PiKaraoke settings > address `http://karaoke.local:5555` (or the IP shown on the TV). Windows needs the PC's firewall to allow PiKaraoke on private networks: click **Allow** when Windows asks.
10. **Test:** add a song, check the video on the TV, the sound at the amp and the words on the ticker. Then unplug the PC, plug it back in, and confirm it comes up by itself.

Don't run the Linux script on Windows. `setup.sh` is only for the Linux backup plan.

---

# Karaoke PC (Z83-V mini PC): plan and step-by-step

## The plan
The mini PC does **karaoke only**. The TV keeps doing Spotify for the jukebox.
- **PiKaraoke on the PC:** karaoke videos on the TV (HDMI, switch the TV to that input) or headless with the words on the ticker. Sound: through the TV's jack to the amp, or the PC's 3.5 mm jack into the amp via the RCA switch.
- **Jukebox and Spotify Karaoke:** play from the TV's Spotify app as before. The ticker follows Spotify and shows the words.
- **The ticker Pi:** looks up the words and shows them for both. In the ticker app, Music tab: pick the mode, and set the PiKaraoke address.
- The mics plug into the amp, so singing works in every mode. The U-Phono is not needed.
- Optional: `bash setup.sh karaoke spotify` also makes the PC a Spotify speaker, plus the "Always play on this speaker" setting. Skip it unless you want that.

Yes, install Linux (Linux Mint, XFCE edition, 64-bit). It stays up for days, and Windows can restart for updates in the middle of a night. If Linux won't boot on this box (see Part 2), keep Windows and use the Windows fallback at the end.

## Part 0: Before you start (10 min)
1. Settings > System > About: write down the Processor and Installed RAM. Tell me, and I'll confirm the plan.
2. Check the storage size (File Explorer > This PC). Mint wants about 20 GB. If it only has 32 GB it works, but keep songs on a USB stick or SD card.
3. Nothing on it needs saving? Installing Linux erases Windows.
4. Gather: a USB stick (8 GB+), a keyboard, a mouse, the TV with its HDMI cable, and a network cable if you can.

## Part 1: Make the install USB (on any other computer)
1. Download **Linux Mint 22 XFCE (64-bit)** from linuxmint.com.
2. Download **balenaEtcher** (etcher.balena.io), write the Mint ISO to the USB stick.

## Part 2: Z83-V boot gotcha (read this first)
Many Atom Z8350 boxes have a **32-bit UEFI** even though the CPU is 64-bit, so the 64-bit Mint USB may not appear in the boot menu. If it doesn't boot:
1. Find a file named `bootia32.efi` (search "bootia32.efi Z8350 Linux", or take it from the grub-efi-ia32 package).
2. Copy it onto the USB stick into the folder `EFI/BOOT/` next to the existing `bootx64.efi`.
3. Try booting again.
If that still fails, don't fight it. Use the Windows fallback below.

## Part 3: Boot and install Mint
1. Plug in the keyboard, mouse, TV (HDMI), network, and the USB stick. Turn the PC on and tap **Del** or **Esc** (or F7) to open the BIOS or boot menu.
2. In the BIOS, find **Power / AC power loss** and set it to **Power On** (or "Always On"). That makes it start by itself after an outage.
3. Boot from the USB stick. Choose "Start Linux Mint".
4. Double-click **Install Linux Mint**. Pick English, connect to the network, and tick "Install multimedia codecs".
5. Choose **Erase disk and install Mint**. Name the computer `karaoke`, make a user (for example `bar`) and a password you'll remember, and tick **Log in automatically**.
6. When it finishes, remove the USB stick and restart.

## Part 4: Run the setup script
1. Open a terminal (Ctrl+Alt+T) and run:
   ```
   wget https://raw.githubusercontent.com/callis11/bar-ticker/main/karaoke-pc/setup.sh
   bash setup.sh
   ```
   (That link works once the ticker update is on GitHub. Until then copy `setup.sh` from the patch onto a USB stick.)
2. It takes 5 to 10 minutes. When it says Done, run `sudo reboot`.
3. After the reboot, PiKaraoke should open full screen on the TV by itself, showing a web address and a QR code.

## Part 5: Sound
1. Plug the 3.5 mm cable from the PC's headphone jack into the amp's aux input (through your panel jack and RCA cable if you built one).
2. In Mint: Menu > Sound. Set the **Output** to the headphone jack (not HDMI) if you want the amp to play it. If you want the TV to play it instead, choose HDMI.
3. If you hear a hum, a $10 USB sound card on the PC fixes it. A ground loop isolator is the next fix.

## Part 6: Connect the ticker
1. Make sure the new ticker update is on GitHub (the Pi updates itself within about 2 minutes).
2. In the ticker app, Music tab, tap **PiKaraoke**, open **PiKaraoke settings**, and enter `http://karaoke.local:5555`. If that doesn't connect, use the PC's IP address instead (shown on the TV screen).
3. Leave **Always play on this speaker** blank (only for the optional Spotify speaker setup).

## Part 7: Test it
1. **Jukebox:** Music tab > Spotify Jukebox. Add a song at ticker.local/play. It plays from the TV's Spotify app as before.
2. **Spotify Karaoke:** pick it, play a song, and check the words on the ticker.
3. **PiKaraoke:** pick it, add a song (Find & add songs), and check the words on the ticker. If they're off, tap the 👆 button once. It remembers the fix for that song.
4. **Power-cut test:** unplug the PC, plug it back in, and wait 2 minutes. It should come up by itself with PiKaraoke on the TV.

## Notes and gotchas
- **Dummy plug:** if the TV is off when the PC boots and PiKaraoke doesn't start, put a $5 HDMI dummy plug in as insurance.
- **Songs:** they save in `~/pikaraoke-songs`. Download your favorites ahead of time. The Atom is slow at converting songs while a guest waits.
- **Speed:** if the video stutters, in the PiKaraoke web page > Info, lower the quality or turn off "high quality".
- **If something won't start:** reboot once, then tell me exactly what the screen says.
- Not tested on the Z83-V itself. Tell me where any step differs and I'll fix the guide.

## Windows fallback (if Linux won't boot)
1. Reset Windows (Settings > Recovery > Reset this PC) and set up with a local account.
2. Settings > Accounts > Sign-in options: no password at sign-in, or turn on auto-login (netplwiz).
3. Install Python and FFmpeg, then `pip install pikaraoke`.
4. Put a shortcut to `pikaraoke` in the Startup folder (Win+R, `shell:startup`).
5. Settings > System > Power: never sleep. Windows Update: set active hours to the bar's hours.
6. Install the Spotify desktop app, sign in once, and set the device name in Spotify (it appears as the PC's name).
