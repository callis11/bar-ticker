# Test rig: a stand-in for ESPN / Open-Meteo so the Mini program can be run end to end on a desk computer.
# The NFL page is built from a real recorded ESPN page (repeated to full Sunday size, ~300 KB, sent in chunks).
import json, copy, time, sys, io
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from PIL import Image, ImageDraw
import os
FIX=os.path.join(os.path.dirname(os.path.abspath(__file__)),'fixtures','nfl_sample.json')
base=json.load(open(FIX))['events'][0]
T0=time.time(); hits={}
TEAMS=[('8','DET','Lions','0076b6','bbbbbb'),('9','GB','Packers','204e32','ffb612'),('3','CHI','Bears','0b1c3a','e64100'),('16','MIN','Vikings','4f2683','ffc62f'),
       ('6','DAL','Cowboys','002a5c','b0b7bc'),('21','PHI','Eagles','06424d','000000'),('12','KC','Chiefs','e31837','ffb612'),('2','BUF','Bills','00338d','d50a0a'),
       ('33','BAL','Ravens','29126f','000000'),('23','PIT','Steelers','000000','ffb612'),('25','SF','49ers','aa0000','b3995d'),('14','LAR','Rams','003594','ffd100'),
       ('26','SEA','Seahawks','002a5c','69be28'),('22','ARI','Cardinals','a40227','ffffff'),('15','MIA','Dolphins','008e97','fc4c02'),('20','NYJ','Jets','115740','ffffff'),
       ('17','NE','Patriots','002a5c','c60c30'),('19','NYG','Giants','003c7f','c9243f'),('28','WSH','Commanders','5a1414','ffb612'),('1','ATL','Falcons','a71930','000000'),
       ('29','CAR','Panthers','0085ca','000000'),('18','NO','Saints','d3bc8d','000000'),('27','TB','Buccaneers','bd1c36','3e3a35'),('34','HOU','Texans','00143f','c41230'),
       ('11','IND','Colts','003b75','ffffff'),('30','JAX','Jaguars','007487','d7a22a'),('10','TEN','Titans','4b92db','002a5c'),('7','DEN','Broncos','0a2343','fc4c02'),
       ('13','LV','Raiders','000000','a5acaf'),('24','LAC','Chargers','0080c6','ffc20e'),('4','CIN','Bengals','fb4f14','000000'),('5','CLE','Browns','472a08','ff3c00')]
def det_score():
    n=hits.get('board',0)
    return (14,'in','9:12 - 3rd') if n<2 else (21,'in','7:40 - 3rd') if n<3 else (24,'in','0:22 - 4th') if n<4 else (24,'post','Final')
def event(i, a, h, asc, hsc, state, detail, date):
    ev=copy.deepcopy(base); ev['id']='4018%05d'%i; ev['date']=date; c=ev['competitions'][0]; c['id']=ev['id']
    for comp in c['competitors']:
        t=h if comp['homeAway']=='home' else a
        comp['id']=t[0]; comp['score']=str(hsc if comp['homeAway']=='home' else asc)
        tm=comp['team']; tm['id']=t[0]; tm['abbreviation']=t[1]; tm['shortDisplayName']=t[2]; tm['color']=t[3]; tm['alternateColor']=t[4]
        tm['logo']='https://a.espncdn.com/i/teamlogos/nfl/500/scoreboard/%s.png'%t[1].lower()
        comp['records'][0]['summary']='%d-%d'%(10-i%5, 3+i%5)
    for st in (c['status'], ev['status']):
        st['type']['state']=state; st['type']['shortDetail']=detail; st['type']['completed']=state=='post'
    ev['leadersPad']=[{'name':'passingYards','leaders':[{'displayValue':'21/30, 250 YDS, 2 TD','athlete':{'id':'1','fullName':'A \"Q\" B','headshot':'https://a.espncdn.com/'+'h'*70,'links':[{'href':'l'*90}]*3,'team':{'id':'8'}}}]*6}]*5
    ev['name']='He said "go" \\ then é & left'      # awkward text the reader must step over
    return ev
def board():
    hits['board']=hits.get('board',0)+1
    sc,state,detail=det_score(); evs=[event(0,TEAMS[1],TEAMS[0],14,sc,state,detail,'2026-12-14T18:00Z')]
    for i in range(1,16):
        a,h=TEAMS[2*i],TEAMS[2*i+1]
        st=('in','post','pre')[i%3]
        evs.append(event(i,a,h,3*i,7+i,st,{'in':'%d:%02d - 2nd'%(i,i*3),'post':'Final','pre':'12/14 - 8:15 PM EST'}[st],time.strftime('%Y-%m-%dT%H:%MZ',time.gmtime(time.time()+3*3600))))
    return json.dumps({'leagues':[{'id':'28','name':'National Football League','calendar':[{'label':'x'*200}]*8}],'season':{'type':2,'year':2026},'week':{'number':15},'events':evs},separators=(',',':')).encode()
def team(tid):
    if tid=='8':
        sc,state,detail=det_score()
        comp=lambda t,ha,s:{'curatedRank':{'current':99},'homeAway':ha,'id':t[0],'order':0,'record':[{'displayValue':'10-3','type':'total'}],'score':{'displayValue':str(s),'value':float(s)},
              'team':{'abbreviation':t[1],'displayName':t[2],'id':t[0],'links':[{'href':'x'*120}]*4,'location':'X','logos':[{'href':'https://a.espncdn.com/i/teamlogos/nfl/500/%s.png'%t[1].lower()}]*4,'nickname':t[2],'shortDisplayName':t[2]},'type':'team','winner':False}
        ne={'competitions':[{'attendance':0,'boxscoreAvailable':True,'broadcasts':[],'competitors':[comp(TEAMS[0],'home',max(14,sc-7)),comp(TEAMS[1],'away',14)],'date':'2026-12-14T18:00Z','id':'401800000',
             'status':{'clock':0.0,'displayClock':'0:00','isTBDFlex':False,'period':3,'type':{'completed':state=='post','description':'x','detail':detail,'id':'2','name':'S','shortDetail':detail,'state':state}},'type':{'id':'1'},'venue':{'fullName':'Ford Field'}}],
            'date':'2026-12-14T18:00Z','id':'401800000','links':[],'name':'GB at DET','season':{},'seasonType':{},'shortName':'GB @ DET','timeValid':True,'week':{}}
        t=TEAMS[0]; rec='10-3'; lgname='National Football Conference'
    else:
        t=('127','MSU','Michigan St','18453b','ffffff'); o=('130','MICH','Michigan','00274c','ffcb05'); rec='8-2'
        comp=lambda t,ha:{'curatedRank':{'current':7 if t[0]=='127' else 12},'homeAway':ha,'id':t[0],'order':0,'team':{'abbreviation':t[1],'displayName':t[2],'id':t[0],'logos':[{'href':'x'}],'shortDisplayName':t[2]},'type':'team'}
        when=time.strftime('%Y-%m-%dT%H:%MZ',time.gmtime(time.time()+2*86400))
        ne={'competitions':[{'competitors':[comp(t,'home'),comp(o,'away')],'date':when,'id':'401900001','status':{'clock':0.0,'displayClock':'0:00','period':0,'type':{'completed':False,'detail':'x','shortDetail':'12/16 - 7:00 PM EST','state':'pre'}}}],'date':when,'id':'401900001','name':'x'}
    return json.dumps({'team':{'abbreviation':t[1],'alternateColor':t[4],'color':t[3],'displayName':t[2],'franchise':{'x':1},'groups':{'id':'7','isConference':True,'parent':{'id':'9'}},'id':t[0],'isActive':True,
        'links':[{'href':'y'*100}]*6,'location':'X','logos':[{'href':'z'*90,'rel':['full','default']}]*8,'name':t[2],'nextEvent':[ne],'nickname':t[2],
        'record':{'items':[{'summary':rec,'type':'total','stats':[{'name':'a','value':1.0}]*20},{'summary':'6-1','type':'home'}]},'shortDisplayName':t[2],'slug':'x','standingSummary':'1st','uid':'u'}}).encode()
def team_list():
    return json.dumps({'sports':[{'id':'20','name':'Football','leagues':[{'id':'28','name':'NFL','teams':[{'team':{'id':t[0],'uid':'u','slug':'s','abbreviation':t[1],'displayName':'City '+t[2],'shortDisplayName':t[2],'name':t[2],
        'nickname':t[2],'location':'City','color':t[3],'alternateColor':t[4],'isActive':True,'logos':[{'href':'h'*80,'rel':['full']}]*4,'links':[{'href':'k'*90,'text':'Roster'}]*5}} for t in sorted(TEAMS,key=lambda t:t[2])]}]}]}).encode()
WX={"latitude":42.04,"longitude":-84.38,"generationtime_ms":0.1,"utc_offset_seconds":-18000,"timezone":"America/Detroit","timezone_abbreviation":"GMT-5","elevation":331.0,
    "current_units":{"time":"iso8601","interval":"seconds","temperature_2m":"°F","apparent_temperature":"°F","weather_code":"wmo code"},
    "current":{"time":"2026-12-14T15:15","interval":900,"temperature_2m":27.6,"apparent_temperature":18.9,"weather_code":73},
    "daily_units":{"time":"iso8601","weather_code":"wmo code","temperature_2m_max":"°F","temperature_2m_min":"°F"},
    "daily":{"time":["2026-12-14","2026-12-15","2026-12-16","2026-12-17","2026-12-18"],"weather_code":[73,3,61,0,71],"temperature_2m_max":[30.6,34.9,41.2,37.5,29.4],"temperature_2m_min":[21.8,25.1,33.0,19.6,15.2]}}
GEO={"results":[{"id":1,"name":"Somerset Center","latitude":42.04,"longitude":-84.38,"country_code":"US","admin1":"Michigan","postcodes":["49282"]},{"id":2,"name":"Elsewhere","latitude":1,"longitude":2,"country_code":"DE","admin1":"X"}],"generationtime_ms":0.3}
def png(col):
    im=Image.new('RGBA',(20,20),(0,0,0,0)); d=ImageDraw.Draw(im); d.rectangle((2,2,17,17),fill=col,outline=(255,255,255,255)); b=io.BytesIO(); im.save(b,'PNG'); return b.getvalue()
class H(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*a): pass
    def do_GET(self):
        host=self.headers.get('Host',''); p=self.path; body=None; ctype='application/json'
        hits[host]=hits.get(host,0)+1; hits.setdefault('paths',[]).append(host+p[:70])
        if host=='site.api.espn.com':
            if p.endswith('/football/nfl/scoreboard'): body=board()
            elif p.endswith('/scoreboard'): body=b'{"leagues":[],"events":[]}'
            elif '/teams?limit' in p: time.sleep(1.5); body=team_list()
            elif '/teams/' in p: body=team(p.rsplit('/',1)[1])
        elif host=='api.open-meteo.com': body=json.dumps(WX).encode()
        elif host=='geocoding-api.open-meteo.com': body=json.dumps(GEO).encode()
        elif host=='a.espncdn.com':
            if '500-dark/det' in p or '500/scoreboard/gb' in p or '500-dark/chi' in p: body=png((0,118,182,255) if 'det' in p else (255,182,18,255)); ctype='image/png'
        elif host=='stats': body=json.dumps(hits).encode()
        if body is None:
            self.send_response(404); self.send_header('Content-Length','0'); self.send_header('Connection','close'); self.end_headers(); return
        self.send_response(200); self.send_header('Content-Type',ctype); self.send_header('Connection','close')
        if len(body)>50000:                       # big pages: chunked, in ragged pieces, like the real thing
            self.send_header('Transfer-Encoding','chunked'); self.end_headers(); i=0; k=0
            while i<len(body):
                n=(1371,8192,3,4096,16000)[k%5]; k+=1; part=body[i:i+n]; i+=n
                self.wfile.write(b'%x\r\n'%len(part)+part+b'\r\n')
            self.wfile.write(b'0\r\n\r\n')
        else:
            self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
        self.close_connection=True
if __name__=='__main__':
    print('board bytes', len(board())); hits.clear(); sys.stdout.flush()
    ThreadingHTTPServer(('127.0.0.1',8765),H).serve_forever()
