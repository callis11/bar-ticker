# Walker test: run under MicroPython. Feeds real ESPN pages in odd-sized pieces.
import sys, os
RIG = os.getenv("RIG"); MINI = os.getenv("MINI")
sys.path.insert(0, MINI); sys.path.insert(0, RIG + "/shim")
import sys, json, gc
import tk_data
from tk_json import Walker
FIX=RIG + '/fixtures/'
def run(name, piece):
    raw=open(FIX+name,'rb').read()
    out=[]; w=Walker(tk_data._B[0], tk_data._B[1], tk_data._B[2], tk_data._Sink('NFL', out))
    for i in range(0,len(raw),piece): w.feed(raw[i:i+piece])
    return raw, out
for name in ('nfl_sample.json',):
    for piece in (1,7,64,1024,100000):
        raw,out=run(name,piece)
        d=json.loads(raw); ev=d['events'][0]; c=ev['competitions'][0]
        g=out[0]
        exp={x['homeAway']:x for x in c['competitors']}
        for s,k in ((g.a,'away'),(g.h,'home')):
            e=exp[k]
            assert s.abbr==e['team']['abbreviation'] and s.score==e['score'] and s.id==e['team']['id'], (name,piece)
            assert s.color==e['team']['color'] and s.alt==e['team']['alternateColor'] and s.name==e['team']['shortDisplayName']
            assert s.rec==e['records'][0]['summary'] and s.rank==e['curatedRank']['current']
        assert g.id==ev['id'] and g.date==ev['date'] and g.state==c['status']['type']['state'] and g.detail==c['status']['type']['shortDetail'], (g.id,g.date,g.state,g.detail)
        assert len(out)==1
    print(name,'ok:',g.a.abbr,g.a.score,'@',g.h.abbr,g.h.score,g.state,g.detail,g.a.rec,g.when)
