# Ticker Mini - drawing on the LED panels (two 64x64 panels side by side = 128 x 64 dots).
import os
import micropython
from interstate75 import Interstate75, DISPLAY_INTERSTATE75_128X64

W = 128
H = 64
WHITE = (255, 255, 255)
GREY = (140, 140, 140)
DIM = (70, 70, 70)
RED = (255, 45, 45)
GREEN = (70, 225, 100)
GOLD = (255, 185, 40)
BLUE = (90, 165, 255)
ICE = (170, 225, 255)
ORDERS = ("RGB", "RBG", "GRB", "GBR", "BRG", "BGR")


@micropython.viper
def _dim(buf: ptr8, n: int, lvl: int):
    # Turn the whole picture down just before it goes to the panels (lvl 0-256).
    i = 0
    while i < n:
        buf[i] = (buf[i] * lvl) >> 8
        i += 1


class Gfx:
    def __init__(self, panel="generic", order="RGB", stb=False):
        pt = Interstate75.PANEL_FM6126A if panel == "fm6126a" else Interstate75.PANEL_GENERIC
        co = getattr(Interstate75, "COLOR_ORDER_" + order, Interstate75.COLOR_ORDER_RGB)
        self.i75 = Interstate75(display=DISPLAY_INTERSTATE75_128X64, panel_type=pt, stb_invert=stb, color_order=co)
        self.d = self.i75.display
        try:
            self.fb = memoryview(self.d)
        except TypeError:
            self.fb = self.d._fb          # desk-computer test rig
        self.level = 150                  # brightness, 0-256
        self.pens = {}
        self.small = False
        self.d.set_font("bitmap8")
        self.png = None
        self.no_logo = set()

    def pen(self, c):
        p = self.pens.get(c)
        if p is None:
            if len(self.pens) > 96:
                self.pens = {}
            p = self.pens[c] = self.d.create_pen(c[0], c[1], c[2])
        return p

    def clear(self):
        self.d.set_pen(self.pen((0, 0, 0)))
        self.d.clear()

    def _font(self, small):
        if small != self.small:
            self.small = small
            self.d.set_font("bitmap6" if small else "bitmap8")

    def width(self, s, scale=1, small=False):
        self._font(small)
        return self.d.measure_text(s, scale) - scale if s else 0

    def text(self, s, x, y, c, scale=1, small=False, wrap=-1):
        self._font(small)
        self.d.set_pen(self.pen(c))
        self.d.text(s, x, y, wrap, scale)

    def rtext(self, s, xr, y, c, scale=1, small=False):
        self.text(s, xr - self.width(s, scale, small), y, c, scale, small)

    def ctext(self, s, y, c, scale=1, small=False, x0=0, x1=W):
        self.text(s, x0 + (x1 - x0 - self.width(s, scale, small)) // 2, y, c, scale, small)

    def rect(self, x, y, w, h, c):
        self.d.set_pen(self.pen(c))
        self.d.rectangle(x, y, w, h)

    def circle(self, x, y, r, c):
        self.d.set_pen(self.pen(c))
        self.d.circle(x, y, r)

    def line(self, x1, y1, x2, y2, c):
        self.d.set_pen(self.pen(c))
        self.d.line(x1, y1, x2, y2)

    def frame(self, c, t=2):
        self.rect(0, 0, W, t, c)
        self.rect(0, H - t, W, t, c)
        self.rect(0, 0, t, H, c)
        self.rect(W - t, 0, t, H, c)

    def lines(self, s, width, scale=1, small=False):
        """Split text into lines that fit a width (same rule the board's own wrapping uses)."""
        out = []
        cur = ""
        for word in s.split(" "):
            trial = (cur + " " + word) if cur else word
            if cur and self.width(trial, scale, small) > width:
                out.append(cur)
                cur = word
            else:
                cur = trial
        if cur:
            out.append(cur)
        return out

    def logo(self, path, x, y):
        """Draw a small team picture saved on the board. False if there isn't one (or it is bad)."""
        if path in self.no_logo:
            return False
        try:
            if self.png is None:
                import pngdec
                self.png = pngdec.PNG(self.d)
            self.png.open_file(path)
            self.png.decode(x, y)
            return True
        except Exception:
            self.no_logo.add(path)
            return False

    def show(self):
        if self.level < 256:
            _dim(self.fb, len(self.fb), self.level)
        self.i75.update()

    def button(self, n):
        try:
            return self.i75.switch_pressed(n)
        except Exception:
            return False


def exists(path):
    try:
        os.stat(path)
        return True
    except OSError:
        return False
