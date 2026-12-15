import sys, os
RIG = os.getenv("RIG"); MINI = os.getenv("MINI")
sys.path.insert(0, MINI); sys.path.insert(0, RIG + "/shim")
import sys, json, time
import interstate75, tk_data, tk_gfx, tk_screens as S
from tk_json import Walker
OUT=RIG + '/out/screens/'
last=[None]
def _of(fb): last[0]=bytes(fb)
interstate75.on_frame=_of
g=tk_gfx.Gfx()
def snap(name):
    g.show(); open(OUT+name+'.raw','wb').write(last[0])
class App: pass
app=App(); app.cfg={'logos':True,'town':'Somerset'}; app.off=-5*3600; app.segs=[]; app.seg_w=0; app.scroll=0; app.wx=None; app.boards={}
raw=open(RIG + '/fixtures/nfl_sample.json','rb').read()
out=[]; w=Walker(tk_data._B[0],tk_data._B[1],tk_data._B[2],tk_data._Sink('NFL',out)); w.feed(raw)
live=out[0]
def mk(lg,a,asc,h,hsc,state,detail,ac='0076b6',hc='203731',arec='10-3',hrec='9-4',when=0,ar=99,hr=99):
    gm=tk_data.Game(lg); gm.id=a+h; gm.state=state; gm.detail=detail; gm.when=when
    for nm,sc,c,rec,rk,home in ((a,asc,ac,arec,ar,False),(h,hsc,hc,hrec,hr,True)):
        s=tk_data.Side(); s.abbr=nm; s.score=sc; s.color=c; s.alt='bbbbbb'; s.rec=rec; s.rank=rk; s.id=nm; s.home=home
        if home: gm.h=s
        else: gm.a=s
    return gm
now=time.time()
app.boards={'NFL':[live, mk('NFL','DET','31','TEN','24','post','Final'), mk('NFL','GB','0','CHI','0','pre','',when=now+7200)],
            'NBA':[mk('NBA','DET','102','BOS','99','in','4:12 - 4th','c8102e','007a33')]}
S.build_strip(g, app, live.id); app.scroll=150
S.sports(g, app, live); snap('1_sports_live_logos')
app.cfg['logos']=False; S.sports(g, app, live); snap('2_sports_live_bars')
fin=mk('NFL','DET','31','TEN','24','post','Final','0076b6','4b92db'); app.scroll=420; S.sports(g, app, fin); snap('3_sports_final')
pre=mk('CBB','MSU','','MICH','','pre','',  '18453b','00274c','8-2','9-1',now+3*86400,7,12); app.segs=[]; S.sports(g, app, pre); snap('4_sports_pregame_ranked')
app.wx={'temp':28,'feels':19,'code':73,'days':[('MON',73,31,22),('TUE',3,35,25),('WED',61,41,33),('THU',0,38,20),('FRI',95,44,30)],'off':-18000}
S.weather(g, app); snap('5_weather_snow')
app.wx={'temp':101,'feels':108,'code':2,'days':[('SAT',2,103,78),('SUN',0,99,75),('MON',80,88,70),('TUE',95,84,66),('WED',3,80,61)],'off':-18000}
S.weather(g, app); snap('6_weather_hot')
tv=tk_data.Trivia('trivia.txt'); print('trivia', len(tv.offs), 'questions,', len(tv.cats), 'categories:', tv.cats)
longest=None
for i in range(len(tv.offs)):
    f=open('trivia.txt','rb'); f.seek(tv.offs[i]); p=str(f.readline(),'utf-8').strip().split('|'); f.close()
    n=len(g.lines(p[1],124))
    if longest is None or n>longest[0] or (n==longest[0] and len(p[1])>len(longest[1][1])): longest=(n,p)
    if g.width(p[2],2)>124 and len(g.lines(p[2],124))>4: print('answer too long', p)
print('most lines:', longest[0], longest[1])
S.trivia(g, app, tuple(longest[1]), 3000, 9000, False); snap('7_trivia_longest_q')
S.trivia(g, app, tuple(longest[1]), 0, 9000, True); snap('8_trivia_answer')
q=tv.pick(('KIDS',)); S.trivia(g, app, q, 6000, 9000, False); snap('9_trivia_random'); S.trivia(g, app, q, 0, 9000, True); snap('10_trivia_random_answer')
S.alert(g, app, ('TOUCHDOWN','LIONS','DET 21  GB 14',tk_data.team_rgb('0076b6','bbbbbb')), 0); snap('11_alert')
S.alert(g, app, ('FINAL','SPARTANS WIN','MSU 78  MICH 71',tk_data.team_rgb('18453b','ffffff')), 2000); snap('12_alert_final')
S.setup(g, 'Ticker-Setup', '192.168.4.1'); snap('13_setup')
S.link(g, '192.168.100.157'); snap('14_link_no_qr')
S.clock(g, app, 'GETTING SCORES'); snap('15_clock')
g.level=256; S.sports(g, app, live); snap('16_full_bright')
print('done')
