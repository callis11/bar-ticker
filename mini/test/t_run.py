# Test rig: run the real Mini program on a desk computer against the stand-in server.
import sys, os
RIG = os.getenv("RIG"); MINI = os.getenv("MINI")
sys.path.insert(0, MINI); sys.path.insert(0, RIG + "/shim")
import sys, gc, json, time, asyncio
SECS = int(sys.argv[1]) if len(sys.argv) > 1 else 60
OUT = RIG + '/out/run/'
import interstate75, tk_net, tk_data, main
tk_net.FORCE = ("127.0.0.1", 8765)
app = main.App(); app.port = 8080
st = {'n': 0, 'last': 0, 'saved': 0, 'peak': 0, 'kinds': {}, 'alerts': []}
_orig = main.scr.alert
def _al(g, a, al, el):
    if al not in st['alerts']: st['alerts'].append(al)
    _orig(g, a, al, el)
main.scr.alert = _al
def on_frame(fb):
    st['n'] += 1
    now = time.ticks_ms()
    if time.ticks_diff(now, st['last']) >= 1900:
        st['last'] = now; st['saved'] += 1
        with open(OUT + '%d_f.raw' % st['saved'], 'wb') as f: f.write(fb)
interstate75.on_frame = on_frame
async def watch():
    t0 = time.time()
    while time.time() - t0 < SECS:
        await asyncio.sleep(1)
        gc.collect(); u = gc.mem_alloc()
        if u > st['peak']: st['peak'] = u
    print('frames drawn', st['n'], '=> about', st['n'] // SECS, 'per second')
    print('most memory really in use (64-bit desk build)', st['peak'], 'bytes')
    print('alerts fired:', [(a[0], a[1], a[2]) for a in st['alerts']])
    print('boards:', {k: len(v) for k, v in app.boards.items()}, 'strip pieces', len(app.segs), 'width', app.seg_w)
    print('my games:', [(k, (g.a.abbr, g.a.score, g.h.abbr, g.h.score, g.state, g.detail) if g else None) for k, g in app.team_games.items()])
    print('weather:', app.wx, 'town', app.cfg['town'], 'offset', app.off)
    import os
    print('logos saved:', sorted(os.listdir('logos')), 'teams files:', os.listdir('teams'))
    print('tls flag', tk_data.TLS, 'config saved town:', json.load(open('config.json')).get('town'))
async def go():
    asyncio.create_task(app.run())
    await watch()
asyncio.run(go())
