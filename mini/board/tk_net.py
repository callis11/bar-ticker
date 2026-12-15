# Ticker Mini - Wi-Fi and fetching pages from the internet.
import asyncio
import time

try:
    import network
except ImportError:          # only missing on a desk computer during testing
    network = None

_ctx = None
_lock = asyncio.Lock()      # one download at a time: a secure connection needs a big slice of memory
FORCE = None                # test rig only: (address, port) of a stand-in server


def _tls():
    # Scores and weather are public, read-only pages and nothing private is ever sent,
    # so the certificate check is turned off to save the board's memory.
    global _ctx
    if _ctx is None:
        import ssl
        _ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        _ctx.verify_mode = ssl.CERT_NONE
    return _ctx


async def _get(host, path, tls, on_chunk, port, piece):
    reader = None
    try:
        if FORCE:
            reader, writer = await asyncio.open_connection(FORCE[0], FORCE[1])
        elif tls:
            reader, writer = await asyncio.open_connection(host, port or 443, ssl=_tls(), server_hostname=host)
        else:
            reader, writer = await asyncio.open_connection(host, port or 80)
        writer.write(("GET %s HTTP/1.1\r\nHost: %s\r\nUser-Agent: TickerMini/1\r\nAccept: */*\r\n"
                      "Connection: close\r\n\r\n" % (path, host)).encode())
        await writer.drain()
        line = await reader.readline()
        parts = line.split()
        status = int(parts[1]) if len(parts) > 1 else 0
        length = -1
        chunked = False
        while True:
            line = await reader.readline()
            if not line or line == b"\r\n":
                break
            low = line.lower()
            if low.startswith(b"content-length:"):
                length = int(low.split(b":")[1])
            elif low.startswith(b"transfer-encoding:") and b"chunked" in low:
                chunked = True
        if status != 200:
            return status
        if chunked:
            while True:
                line = await reader.readline()
                if not line:
                    break
                size = int(line.split(b";")[0].strip() or b"0", 16)
                if size == 0:
                    break
                while size > 0:
                    d = await reader.read(min(size, piece))
                    if not d:
                        return -1
                    size -= len(d)
                    on_chunk(d)
                    await asyncio.sleep_ms(0)
                await reader.readline()
        else:
            while length != 0:
                d = await reader.read(piece if length < 0 else min(length, piece))
                if not d:
                    break
                if length > 0:
                    length -= len(d)
                on_chunk(d)
                await asyncio.sleep_ms(0)
        return 200
    finally:
        if reader is not None:
            try:
                reader.close()
                await reader.wait_closed()
            except Exception:
                pass


async def get(host, path, on_chunk, tls=True, port=0, timeout=45, piece=1024):
    """Fetch a page and hand it to on_chunk(bytes) a piece at a time. Returns 200 when it worked,
    another number (or -1) when it did not. Never raises."""
    async with _lock:
        try:
            return await asyncio.wait_for(_get(host, path, tls, on_chunk, port, piece), timeout)
        except Exception as e:
            print("fetch failed", host, repr(e))
            return -1


async def get_small(host, path, tls=True, port=0, limit=12000):
    """Fetch a small page whole. Returns bytes or None."""
    parts = []
    size = [0]

    def keep(d):
        size[0] += len(d)
        if size[0] <= limit:
            parts.append(d)

    st = await get(host, path, keep, tls, port, 25)
    if st != 200 or size[0] > limit:
        return None
    return b"".join(parts)


# ---------------------------------------------------------------- Wi-Fi
def wifi_ip():
    if network is None:
        return "127.0.0.1"
    w = network.WLAN(network.STA_IF)
    return w.ifconfig()[0] if w.isconnected() else None


async def wifi_connect(ssid, pw, name="ticker", timeout=25):
    if network is None:
        return "127.0.0.1"
    try:
        network.hostname(name)
    except Exception:
        pass
    w = network.WLAN(network.STA_IF)
    w.active(True)
    try:
        w.config(pm=0xA11140)        # keep the radio awake so the phone page answers quickly
    except Exception:
        pass
    if not w.isconnected():
        w.connect(ssid, pw)
        t0 = time.ticks_ms()
        while not w.isconnected():
            if time.ticks_diff(time.ticks_ms(), t0) > timeout * 1000:
                return None
            await asyncio.sleep_ms(250)
    return w.ifconfig()[0]


def wifi_scan():
    if network is None:
        return ["Home WiFi", "Neighbor"]
    w = network.WLAN(network.STA_IF)
    w.active(True)
    best = {}
    try:
        for s in w.scan():
            nm = s[0].decode() if isinstance(s[0], bytes) else s[0]
            if nm and (nm not in best or s[3] > best[nm]):
                best[nm] = s[3]
    except Exception as e:
        print("scan failed", repr(e))
    return sorted(best, key=lambda k: -best[k])[:12]


def ap_start(name):
    """Start the ticker's own little Wi-Fi network for first-time setup. Returns (address, password or "")."""
    if network is None:
        return "127.0.0.1", ""
    ap = network.WLAN(network.AP_IF)
    pw = ""
    try:
        ap.config(essid=name, security=0)      # open network, like most gadgets' setup mode
    except Exception:
        pw = "ticker123"                       # this firmware insists on a password: show it on the screen
        ap.config(essid=name, password=pw)
    ap.active(True)
    return ap.ifconfig()[0], pw


async def captive_dns(ip):
    """In setup mode, answer every name lookup with the ticker's own address so the phone pops the
    setup page open by itself."""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setblocking(False)
    try:
        s.bind(socket.getaddrinfo("0.0.0.0", 53)[0][-1])
    except Exception as e:
        print("dns helper off", repr(e))
        return
    tail = b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x3c\x00\x04" + bytes(int(x) for x in ip.split("."))
    while True:
        try:
            q, addr = s.recvfrom(256)
            if len(q) > 12:
                s.sendto(q[:2] + b"\x81\x80" + q[4:6] + q[4:6] + b"\x00\x00\x00\x00" + q[12:] + tail, addr)
        except OSError:
            await asyncio.sleep_ms(120)


def set_clock():
    """Set the board's clock from the internet (UTC). Returns True when it worked."""
    try:
        import ntptime
        ntptime.settime()
        return True
    except Exception as e:
        print("clock not set", repr(e))
        return False
