# First-time setup: no Wi-Fi saved, so the program must start its own setup page, take the Wi-Fi
# details from the phone, save them and restart.
import sys, os, json, asyncio
RIG = os.getenv("RIG"); MINI = os.getenv("MINI")
sys.path.insert(0, MINI); sys.path.insert(0, RIG + "/shim")
import interstate75, main, machine
app = main.App(); app.port = 8081
last = [None]
def on_frame(fb): last[0] = bytes(fb)
interstate75.on_frame = on_frame
async def phone():
    await asyncio.sleep(2)
    assert app.setup, "should be in setup mode"
    open(RIG + "/out/screens/18_setup_live.raw", "wb").write(last[0])
    async def req(text):
        r, w = await asyncio.open_connection("127.0.0.1", 8081)
        w.write(text.encode()); await w.drain(); d = await r.read(4000); w.close(); return d.decode()
    a = await req("GET /generate_204 HTTP/1.1\r\nHost: connectivitycheck.gstatic.com\r\n\r\n"); print("phone's internet check ->", a.split("\r\n")[0], [l for l in a.split("\r\n") if l.startswith("Location")])
    a = await req("GET / HTTP/1.1\r\nHost: x\r\n\r\n"); print("setup page ->", a.split("\r\n")[0], "Set up your ticker" in a)
    a = await req("GET /scan HTTP/1.1\r\nHost: x\r\n\r\n"); print("wifi list ->", a.split("\r\n\r\n")[1])
    a = await req("GET /s HTTP/1.1\r\nHost: x\r\n\r\n"); print("settings page while in setup ->", a.split("\r\n")[0])
    body = json.dumps({"ssid": "Home WiFi", "pw": "p@ss word", "place": "49282"})
    a = await req("POST /wifi HTTP/1.1\r\nHost: x\r\nContent-Length: %d\r\n\r\n%s" % (len(body), body)); print("save ->", a.split("\r\n\r\n")[1])
    await asyncio.sleep(3)
async def go():
    asyncio.create_task(app.run())
    try:
        await phone()
    except SystemExit:
        pass
try:
    asyncio.run(go())
except SystemExit:
    pass
c = json.load(open("config.json"))
print("restart asked for:", len(machine.resets) >= 1, "| saved:", c["ssid"], "/", c["pw"], "/", c["place"])
