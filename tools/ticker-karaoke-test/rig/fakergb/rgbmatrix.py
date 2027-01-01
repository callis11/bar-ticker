"""A pretend LED library for the sandbox: the ticker's real start-up path (no --sim) opens "panels" that only count frames."""
class RGBMatrixOptions:
    pass
class _Canvas:
    def SetImage(self, img, x=0, y=0): RGBMatrix.frames += 1
    def Clear(self): pass
class RGBMatrix:
    frames = 0
    def __init__(self, options=None):
        self.brightness = getattr(options, "brightness", 60)
        print("pretend LED panels opened: rows %s cols %s chain %s parallel %s mapping %s pwm_bits %s" % tuple(getattr(options, k, None) for k in ("rows", "cols", "chain_length", "parallel", "hardware_mapping", "pwm_bits")), flush=True)
    def CreateFrameCanvas(self): return _Canvas()
    def SwapOnVSync(self, c): return c
