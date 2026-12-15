# Test rig only: a stand-in for the board itself.
import picographics
from picographics import DISPLAY_INTERSTATE75_128X64
frames = []          # every frame sent to the "panel" is handed to on_frame if set
on_frame = None
pressed = set()
made = []
SWITCH_A = 0
SWITCH_B = 1
SWITCH_BOOT = 2


class Interstate75:
    PANEL_GENERIC = 0
    PANEL_FM6126A = 1
    COLOR_ORDER_RGB = 0; COLOR_ORDER_RBG = 1; COLOR_ORDER_GRB = 2
    COLOR_ORDER_GBR = 3; COLOR_ORDER_BRG = 4; COLOR_ORDER_BGR = 5
    SWITCH_A = 0; SWITCH_B = 1; SWITCH_BOOT = 2

    def __init__(self, display=None, panel_type=0, stb_invert=False, color_order=0, **kw):
        self.display = picographics.PicoGraphics(display)
        self.width, self.height = self.display.get_bounds()
        made.append((panel_type, stb_invert, color_order))

    def update(self, display=None):
        if on_frame:
            on_frame(self.display._fb)

    def switch_pressed(self, n):
        return n in pressed

    def set_led(self, r, g, b):
        pass
