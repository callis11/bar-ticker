# Ticker Mini

A small sports / weather / trivia ticker to give to a friend. No music, no games.
One Pimoroni **Interstate 75 W (RP2350)** board drives **two 64x64 P2 panels side by side** (128 x 64 dots,
about 10" x 5"). Everything is set from a phone; nothing to type on the ticker itself.

It is a separate program from the bar ticker. Nothing here runs on the bar's Pi.

## What it shows

- **Sports**: one game at a time, big (team, record, score, clock), with other scores sliding along the bottom.
  "My teams" always show, and the screen flashes TOUCHDOWN / FIELD GOAL / GOAL / FINAL when they score or finish.
  Team logos are downloaded from ESPN the first time a team appears and kept on the board (switch on the phone page).
- **Weather**: now, feels like, high / low, and the next four days, for a ZIP code or town.
- **Trivia**: a question for 9 seconds, then the answer for 4. 355 questions; topics can be switched off.
- **Mix**: goes round all three.

## What you need for each ticker

| Part | Note |
| --- | --- |
| Pimoroni Interstate 75 W (RP2350), PIM727 | the board |
| Two 64x64 P2 panels | with the ribbon cable and power lead that come with them |
| USB-C power supply, 5 V 3 A, and a cable | a phone charger that says 3 A is fine |
| Panel-mount USB-C socket | for the wood frame |
| A computer with Thonny (free, thonny.org) | only to load the program once |

## 1. Wire it (no soldering)

1. Lay the two panels face down, side by side, arrows on the back pointing the same way.
2. Push the board onto the **input** connector of the first panel (the end the arrows point away from).
3. Short ribbon cable: first panel's **output** to the second panel's **input**.
4. Power lead: the two white plugs go into the panels; the forked ends go under the board's two screws.
   **Red to +, black to -.** Getting this backwards can ruin a panel, so check twice.
5. USB-C into the board.

## 2. Check the board's software (2 minutes)

Plug the board into the computer and open Thonny. Bottom-right corner: pick **MicroPython (Raspberry Pi Pico)**.
In the Shell at the bottom type `import interstate75` and press Enter.

- Nothing happens: good, go on.
- An error: the board needs Pimoroni's software. Get the newest **Interstate 75 W (RP2350)** file from
  <https://github.com/pimoroni/interstate75/releases/latest>, hold **BOOT** and tap **RST** on the board, and drag
  the file onto the "RP2350" drive that appears.

## 3. Copy the program on

On GitHub: green **Code** button, **Download ZIP**, unzip. In Thonny: **View > Files**, open the `board` folder
(it is inside `mini`), select everything in it, right-click, **Upload to /**.

The `board` folder holds exactly the 11 files the ticker needs and nothing else:

`main.py` `tk_data.py` `tk_gfx.py` `tk_json.py` `tk_net.py` `tk_screens.py` `tk_web.py`
`panel_test.py` `page.html` `setup.html` `trivia.txt`

## 4. Panel test (5 minutes)

In Thonny, double-click `panel_test.py` on the board and press the green **Run** button.

You should see a white outline round both panels, the words RED, GREEN and BLUE in their own colours,
LEFT on the left panel, RIGHT on the right, and a dot sliding along the bottom.

| What you see | What to do |
| --- | --- |
| The word RED is not red | Press button **A** on the board. Each press tries the next colour setting. Stop when they match. |
| Nothing lights at all | Press **BOOT** once (switches to the other kind of panel chip). Still nothing: check the power lead and ribbon. |
| LEFT and RIGHT are swapped | Move the board to the other panel and swap the ribbon ends. |
| Speckles, missing rows, or it never lights | Tell Claude exactly what you see. This board is fussy about some panels. |

What works is saved; the real program uses it by itself. Press the red **Stop** button when done.

## 5. First start

Unplug and plug back in. The program starts by itself and the screen says **WI-FI SETUP**.

1. On a phone, join the Wi-Fi called **Ticker-Setup**.
2. A setup page should pop up. If it does not, open a browser and go to **192.168.4.1**.
3. Pick the home Wi-Fi, type its password, add a ZIP code for weather, press **Save and connect**.
4. Put the phone back on the home Wi-Fi.

The ticker restarts, joins the Wi-Fi and shows a short address (numbers like 192.168.1.50) for 12 seconds.
Open that address on the phone. That page is the remote control; add it to the home screen.

If it comes back to WI-FI SETUP, the name or password was wrong. Do the steps again.

## 6. The phone page

- Four big buttons: **Mix, Sports, Weather, Trivia**.
- **Brightness**. Starts at 60%, which is plenty indoors and easy on the USB power.
- **My teams**: up to six. Pick the league, then the team. The first time you open a league the ticker fetches
  its team list from ESPN (a few seconds; the two college lists can take a minute or two).
- **Flash when my team scores** and **Show team logos** switches.
- **Other scores to show**: which leagues slide along the bottom and fill in between your teams.
- **Weather for**: ZIP code or "Town, State".
- **Trivia topics**: tap one to switch it off. (LIONS, PISTONS, MSU, TIGERS, RED WINGS and MICHIGAN are in there;
  a friend who follows other teams may want those off.)
- **Sleep at night**: screen goes dark between two times.
- **More**: test alert, show the address on the ticker, colour fix, restart, change Wi-Fi.

Buttons on the board itself: **A** steps through the four modes, **BOOT** shows the phone address for 15 seconds.

## Giving one as a gift

Do steps 1 to 4 yourself. Leave step 5 for your friend: all they need is a phone and their Wi-Fi password.
Worth writing on a card: *"Plug it in. Join the Wi-Fi called Ticker-Setup on your phone and follow the page."*

## If something is off

| Trouble | Try |
| --- | --- |
| Stuck on JOINING WI-FI, then WI-FI SETUP | Wrong password, or the router is 5 GHz only. The board needs 2.4 GHz. |
| "GETTING SCORES" never goes away | The Wi-Fi has no internet, or a guest network is blocking it. |
| Phone page will not open | Phone must be on the same Wi-Fi. Press BOOT on the board to see the address again. |
| No logos, just colour bars | Give it a few minutes after a team first shows. If they never come, tell Claude. |
| Screen dims or flickers on bright screens | Turn brightness down, or use a stronger (3 A) power supply. |
| Want to start over | Phone page > More > Change Wi-Fi. Or delete `config.json` in Thonny. |

## What has been tested, and what has not

**Tested** (on a desk computer, running the real program on real MicroPython with a stand-in for the board and
for ESPN; see `test/`): reading a real recorded ESPN score page in every piece size; a full-size 400,000-character
score page arriving in ragged chunks; every screen (pictures in `test/out/` after a run); score alerts
(touchdown, field goal, final); weather and town lookup; trivia; the phone page's every setting, including bad
input; first-time Wi-Fi setup; the panel test file; running in a small amount of memory.

**Not tested yet, because the board had not arrived:** that these Waveshare panels light up on this board (the
known risk with the Interstate 75; step 4 finds out in five minutes); joining real Wi-Fi and the setup pop-up;
the secure connection to ESPN from the board itself; ESPN's logo-resizing address; memory on the real board;
the on-screen QR code. Expect the first power-up to need a fix or two. Tell Claude what the screen and Thonny's
Shell say.

Team logos are ESPN's pictures, downloaded onto the board. Fine on a gift at home; not for anything sold.
