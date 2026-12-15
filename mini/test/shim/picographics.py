# Test rig only: a stand-in for Pimoroni's PicoGraphics that draws into memory the same way the
# board does (same font tables, same text layout rules), so screens can be checked without hardware.
import fontdata
DISPLAY_INTERSTATE75_128X64 = 7
PEN_RGB888 = 0
_FONTS = {"bitmap8": fontdata.bitmap8, "bitmap6": fontdata.bitmap6}


class PicoGraphics:
    def __init__(self, display=DISPLAY_INTERSTATE75_128X64, pen_type=PEN_RGB888, **kw):
        self.w, self.h = 128, 64
        self._fb = bytearray(self.w * self.h * 4)
        self._pen = 0
        self._font = _FONTS["bitmap8"]
        self._clip = (0, 0, self.w, self.h)

    def get_bounds(self):
        return self.w, self.h

    def create_pen(self, r, g, b):
        return ((r & 255) << 16) | ((g & 255) << 8) | (b & 255)

    def set_pen(self, p):
        self._pen = p

    def set_font(self, name):
        self._font = _FONTS[name]

    def set_clip(self, x, y, w, h):
        x2 = min(self.w, x + w); y2 = min(self.h, y + h)
        self._clip = (max(0, x), max(0, y), x2, y2)

    def remove_clip(self):
        self._clip = (0, 0, self.w, self.h)

    def clear(self):
        self.rectangle(0, 0, self.w, self.h)

    def pixel_span(self, x, y, l):
        self.rectangle(x, y, l, 1)

    def pixel(self, x, y):
        self.rectangle(x, y, 1, 1)

    def rectangle(self, x, y, w, h):
        cx, cy, cx2, cy2 = self._clip
        x2 = min(x + w, cx2); y2 = min(y + h, cy2)
        x = max(x, cx); y = max(y, cy)
        if x2 <= x or y2 <= y:
            return
        p = self._pen
        px = bytes((p & 255, (p >> 8) & 255, (p >> 16) & 255, 0)) * (x2 - x)
        fb = self._fb
        for yy in range(y, y2):
            o = (yy * self.w + x) * 4
            fb[o:o + len(px)] = px

    def line(self, x1, y1, x2, y2):
        dx = abs(x2 - x1); dy = -abs(y2 - y1)
        sx = 1 if x1 < x2 else -1; sy = 1 if y1 < y2 else -1
        err = dx + dy
        while True:
            self.rectangle(x1, y1, 1, 1)
            if x1 == x2 and y1 == y2:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy; x1 += sx
            if e2 <= dx:
                err += dx; y1 += sy

    def circle(self, x, y, r):
        ox = r; oy = 0; err = -r
        while ox >= oy:
            last = oy
            err += oy; oy += 1; err += oy
            self.pixel_span(x - ox, y + last, ox * 2 + 1)
            if last != 0:
                self.pixel_span(x - ox, y - last, ox * 2 + 1)
            if err >= 0 and ox != last:
                self.pixel_span(x - last, y + ox, last * 2 + 1)
                if ox != 0:
                    self.pixel_span(x - last, y - ox, last * 2 + 1)
                err -= ox; ox -= 1; err -= ox

    def _cw(self, c, scale):
        if c < 32 or c > 127:
            return 0
        return self._font[2][c - 32] * scale

    def measure_text(self, text, scale=2, spacing=1, fixed_width=False):
        scale = int(scale)
        t = text.encode() if isinstance(text, str) else text
        return sum(self._cw(c, scale) + spacing * scale for c in t)

    def _char(self, c, x, y, scale):
        if c < 32 or c > 127:
            return
        h, mw, widths, data = self._font
        two = h > 8
        per = mw * 2 if two else mw
        base = (c - 32) * per
        for cx in range(widths[c - 32]):
            col = data[base + cx]
            for cy in range(8):
                if col & (1 << cy):
                    self.rectangle(x + cx * scale, y + cy * scale, scale, scale)

    def text(self, text, x, y, wordwrap=0x7FFFFFFF, scale=2, angle=0, spacing=1, fixed_width=False):
        scale = max(1, int(scale))
        t = text.encode() if isinstance(text, str) else text
        wrap = wordwrap if wordwrap > 0 else 0xFFFFFFFF
        h = self._font[0]
        co = 0; lo = 0
        space = self._cw(32, scale) + spacing * scale
        i = 0; n = len(t)
        while i < n:
            ns = t.find(b" ", i + 1)
            if ns < 0: ns = n
            nl = t.find(b"\n", i + 1)
            if nl < 0: nl = n
            nb = min(ns, nl)
            ww = sum(self._cw(c, scale) + spacing * scale for c in t[i:nb])
            if co != 0 and co + ww > wrap:
                co = 0; lo += (h + 1) * scale
            for j in range(i, min(nb + 1, n)):
                c = t[j]
                if c == 10:
                    lo += (h + 1) * scale; co = 0
                elif c == 32:
                    co += space
                else:
                    self._char(c, x + co, y + lo, scale)
                    co += self._cw(c, scale) + spacing * scale
            i = nb + 1
