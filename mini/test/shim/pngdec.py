# Test rig only: a small PNG reader standing in for the board's built-in one (8-bit RGB / RGBA).
import deflate, io, struct


class PNG:
    def __init__(self, display):
        self.d = display
        self.img = None

    def open_file(self, path):
        raw = open(path, "rb").read()
        if raw[:8] != b"\x89PNG\r\n\x1a\n":
            raise OSError("not a PNG")
        pos = 8; idat = b""
        while pos < len(raw):
            ln, = struct.unpack(">I", raw[pos:pos + 4]); typ = raw[pos + 4:pos + 8]
            body = raw[pos + 8:pos + 8 + ln]; pos += 12 + ln
            if typ == b"IHDR":
                w, h, bd, ct = struct.unpack(">IIBB", body[:10])
            elif typ == b"IDAT":
                idat += body
        if bd != 8 or ct not in (2, 6):
            raise OSError("rig reads RGB/RGBA only")
        bpp = 4 if ct == 6 else 3
        data = deflate.DeflateIO(io.BytesIO(idat), deflate.ZLIB).read()
        rows = []; prev = bytearray(w * bpp); st = w * bpp
        for y in range(h):
            f = data[y * (st + 1)]; line = bytearray(data[y * (st + 1) + 1:(y + 1) * (st + 1)])
            for i in range(st):
                a = line[i - bpp] if i >= bpp else 0; b = prev[i]; c = prev[i - bpp] if i >= bpp else 0
                if f == 1: line[i] = (line[i] + a) & 255
                elif f == 2: line[i] = (line[i] + b) & 255
                elif f == 3: line[i] = (line[i] + ((a + b) >> 1)) & 255
                elif f == 4:
                    p = a + b - c; pa = abs(p - a); pb = abs(p - b); pc = abs(p - c)
                    pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                    line[i] = (line[i] + pr) & 255
            rows.append(line); prev = line
        self.img = (w, h, bpp, rows)

    def get_width(self): return self.img[0]
    def get_height(self): return self.img[1]

    def decode(self, x=0, y=0, scale=1, **kw):
        w, h, bpp, rows = self.img
        d = self.d
        for yy in range(h):
            r = rows[yy]
            for xx in range(w):
                o = xx * bpp
                if bpp == 3 or r[o + 3]:
                    d.set_pen(d.create_pen(r[o], r[o + 1], r[o + 2]))
                    d.rectangle(x + xx, y + yy, 1, 1)
