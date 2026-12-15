# Runs the panel test file for a few frames on the fake screen and saves what it drew.
import sys, os
RIG = os.getenv("RIG"); MINI = os.getenv("MINI")
sys.path.insert(0, MINI); sys.path.insert(0, RIG + "/shim")
import interstate75
n = [0]
def on_frame(fb):
    n[0] += 1
    if n[0] == 40:
        with open(RIG + "/out/screens/17_panel_test.raw", "wb") as f: f.write(fb)
        print("panel test drew", n[0], "frames; settings used:", interstate75.made)
        raise SystemExit
interstate75.on_frame = on_frame
import panel_test
