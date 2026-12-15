# Ticker Mini - 5-minute panel test.  Run this once, before the real program, with the panels wired up.
# No Wi-Fi needed.  In Thonny: open this file from the board and press the green Run button.
#
# What you should see: a white outline around BOTH panels, the words RED, GREEN and BLUE each in
# their own colour, "LEFT" on the left panel and "RIGHT" on the right one, and a dot sliding along
# the bottom.
#
#   * Colours wrong (the word RED is not red)?  Press button A on the board. Each press tries the
#     next colour setting and restarts. Stop when the words match their colours.
#   * Nothing lights at all?  Press the BOOT button once. That switches to the other kind of panel
#     chip and restarts. (The little light on the board is green for the normal kind, blue for the other.)
#   * LEFT and RIGHT swapped?  Swap which panel the board's ribbon cable goes to.
#
# Whatever works is saved, and the real program uses it by itself.
import json
import time
import machine
from interstate75 import Interstate75, DISPLAY_INTERSTATE75_128X64

ORDERS = ("RGB", "RBG", "GRB", "GBR", "BRG", "BGR")


def load():
    try:
        with open("config.json") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(c):
    with open("config.json", "w") as f:
        json.dump(c, f)


cfg = load()
order = cfg.get("order", "RGB")
if order not in ORDERS:
    order = "RGB"
panel = cfg.get("panel", "generic")

i75 = Interstate75(display=DISPLAY_INTERSTATE75_128X64,
                   panel_type=Interstate75.PANEL_FM6126A if panel == "fm6126a" else Interstate75.PANEL_GENERIC,
                   color_order=getattr(Interstate75, "COLOR_ORDER_" + order))
d = i75.display
W, H = d.get_bounds()
d.set_font("bitmap8")
BLACK = d.create_pen(0, 0, 0)
WHITE = d.create_pen(110, 110, 110)
RED = d.create_pen(160, 0, 0)
GREEN = d.create_pen(0, 160, 0)
BLUE = d.create_pen(0, 0, 160)
try:
    i75.set_led(0, 0, 40) if panel == "fm6126a" else i75.set_led(0, 40, 0)
except Exception:
    pass


def pressed(n):
    try:
        return i75.switch_pressed(n)
    except Exception:
        return False


x = 0
while True:
    d.set_pen(BLACK)
    d.clear()
    d.set_pen(WHITE)
    d.rectangle(0, 0, W, 1)
    d.rectangle(0, H - 1, W, 1)
    d.rectangle(0, 0, 1, H)
    d.rectangle(W - 1, 0, 1, H)
    d.rectangle(W // 2, 0, 1, 4)
    d.text("LEFT", 4, 4, -1, 1)
    d.text("RIGHT", W - 4 - d.measure_text("RIGHT", 1), 4, -1, 1)
    d.set_pen(RED)
    d.text("RED", 8, 18, -1, 2)
    d.set_pen(GREEN)
    d.text("GREEN", 44, 18, -1, 2)
    d.set_pen(BLUE)
    d.text("BLUE", 8, 37, -1, 2)
    d.set_pen(WHITE)
    d.text("SET " + order, 64, 41, -1, 1)
    d.rectangle(x, H - 6, 3, 3)
    x = (x + 1) % (W - 3)
    i75.update()
    if pressed(0):                                   # button A: next colour setting
        cfg["order"] = ORDERS[(ORDERS.index(order) + 1) % len(ORDERS)]
        save(cfg)
        machine.reset()
    if pressed(2) or pressed(1):                     # BOOT: the other kind of panel chip
        cfg["panel"] = "generic" if panel == "fm6126a" else "fm6126a"
        save(cfg)
        machine.reset()
    time.sleep(0.03)
