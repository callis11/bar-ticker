# Ticker Mini - reads big score pages a piece at a time.
#
# ESPN's score page for one league is 300,000+ characters and the board only has a few hundred
# thousand bytes of memory in total, so the page is never held in memory. It is fed through this
# reader in small pieces as it downloads; the reader keeps only the handful of values it was asked
# for (team, score, clock...) and skips everything else without storing it.
#
# Paths look like "/events/competitions/competitors/team". Items inside a list share the list's path.
import json


class Walker:
    def __init__(self, branch, leaf, mark, sink):
        self.branch = branch    # set: paths worth stepping into (everything else is skipped)
        self.leaf = leaf        # dict: path -> {key: tag} for values to report with sink.val(tag, text)
        self.mark = mark        # dict: path -> tag for objects reported with sink.enter / sink.leave
        self.sink = sink
        self.buf = b""
        self.path = ""
        self.arr = False
        self.cur = None
        self.key = None
        self.stack = []
        self.skip = 0           # how deep we are inside a part nobody asked for
        self.depth = 0

    def _open(self, is_arr):
        if self.depth:
            p = self.path if self.arr else self.path + "/" + self.key
            if p not in self.branch:
                return 1
        else:
            p = ""
        self.depth += 1
        self.stack.append((self.path, self.arr))
        self.path = p
        self.arr = is_arr
        if is_arr:
            self.cur = None
        else:
            self.cur = self.leaf.get(p)
            t = self.mark.get(p)
            if t is not None:
                self.sink.enter(t)
        return 0

    def _close(self):
        if not self.arr:
            t = self.mark.get(self.path)
            if t is not None:
                self.sink.leave(t)
        self.path, self.arr = self.stack.pop()
        self.depth -= 1
        self.cur = None if self.arr else self.leaf.get(self.path)

    def feed(self, data):
        buf = self.buf + data if self.buf else data
        n = len(buf)
        i = 0
        skip = self.skip
        while i < n:
            c = buf[i]
            if c == 34:                                   # a quote: text starts here
                j = buf.find(b'"', i + 1)
                while j > 0:                              # is that quote escaped with a backslash?
                    k = j - 1
                    while buf[k] == 92:
                        k -= 1
                    if (j - 1 - k) & 1:
                        j = buf.find(b'"', j + 1)
                    else:
                        break
                if j < 0:
                    break                                 # text not finished yet: wait for more
                if skip:
                    i = j + 1
                    continue
                m = j + 1
                while m < n and buf[m] <= 32:
                    m += 1
                if m >= n:
                    break
                if buf[m] == 58:                          # followed by a colon: it is a name
                    self.key = str(buf[i + 1:j], "utf-8")
                    i = m + 1
                else:
                    cur = self.cur
                    if cur is not None:
                        t = cur.get(self.key)
                        if t is not None:
                            raw = buf[i + 1:j]
                            if b"\\" in raw:
                                v = json.loads(buf[i:j + 1])
                            else:
                                v = str(raw, "utf-8")
                            self.sink.val(t, v)
                    i = j + 1
            elif c == 123 or c == 91:                     # { or [
                if skip:
                    skip += 1
                else:
                    skip = self._open(c == 91)
                i += 1
            elif c == 125 or c == 93:                     # } or ]
                if skip:
                    skip -= 1
                elif self.depth:
                    self._close()
                i += 1
            elif c <= 32 or c == 44 or c == 58:
                i += 1
            else:                                         # a number, true, false or null
                j = i + 1
                while j < n:
                    d = buf[j]
                    if d == 44 or d == 125 or d == 93 or d <= 32:
                        break
                    j += 1
                if j >= n:
                    break
                if not skip:
                    cur = self.cur
                    if cur is not None:
                        t = cur.get(self.key)
                        if t is not None:
                            self.sink.val(t, str(buf[i:j], "utf-8"))
                i = j
        self.buf = buf[i:] if i < n else b""
        self.skip = skip
        if len(self.buf) > 24000:
            raise ValueError("page piece too long")
