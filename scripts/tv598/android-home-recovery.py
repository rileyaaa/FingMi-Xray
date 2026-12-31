#!/usr/bin/env python3
"""Ordinary TV sleep/wake with actual Home HTTP failure/success receipts.
Loopback synthetic recommendations, same process/window, no native Core.
"""
import http.server,json,re,runpy,tempfile,threading,time
from pathlib import Path
from urllib.parse import urlsplit
SITE='V09 North';CARDS=('Recovery Card One','Recovery Card Two','Recovery Card Three')

def home_card(nodes,package,expected):
 owned=[n for n in nodes if n.get('package')==package]
 title=[n for n in owned if n.get('resource-id')==package+':id/title' and n.get('text')==SITE]
 names=[n.get('text') for n in owned if n.get('resource-id')==package+':id/name']
 return len(title)==1 and names==[expected]

class Wire(http.server.BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_GET(self):
  p=urlsplit(self.path)
  if p.query or p.netloc or p.fragment:self.send_error(404);return
  origin='http://127.0.0.1:'+str(self.server.server_port);code=200;kind=None
  if p.path=='/v09-catalog.json':
   kind='config';data={'sites':[{'key':'recovery','name':SITE,'type':1,'api':origin+'/home-api','searchable':0,'filterable':0,'changeable':0}]}
  elif p.path=='/poster.png':self.reply(200,self.server.poster,'image/png');return
  elif p.path=='/home-api':
   with self.server.lock:
    mode=self.server.mode;self.server.count+=1;count=self.server.count
   kind='home'
   if mode=='failed' or mode=='fail-once' and count==1:code=503;data={'code':503,'msg':'Synthetic temporary Home failure'}
   else:
    card=CARDS[0 if mode=='initial' else 1 if mode=='fail-once' else 2]
    data={'code':0,'class':[{'type_id':'1','type_name':'Recovery Fixture'}],'list':[{'vod_id':card,'vod_name':card,'vod_pic':origin+'/poster.png','vod_remarks':'Generated Home recovery fixture'}]}
  else:self.send_error(404);return
  begin=time.monotonic()
  if self.reply(code,json.dumps(data).encode(),'application/json'):
   with self.server.lock:self.server.events.append({'kind':kind,'mode':mode if kind=='home' else 'config','status':code,'begin':begin,'end':time.monotonic()})
 def reply(self,code,body,mime):
  try:
   self.send_response(code);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body);self.wfile.flush();return True
  except OSError:return False

class Journal:
 def __init__(self,server):self.server=server
 def sent(self,kind):
  with self.server.lock:return any(e['kind']==kind for e in self.server.events)

def run(old,reference,package,result,save):
 assert result['abi']=='arm64-v8a'
 row=result['home_recovery_case']={'state':'STARTED','cycles':[]};save()
 assert old['shell']('pm','clear',package)=='Success','HOME_RECOVERY_RESET';old['start']()
 C=runpy.run_path(str(Path(__file__).with_name('android-catalog-ui.py')))
 with tempfile.TemporaryDirectory(prefix='tv598-home-recovery-')as folder:
  folder=Path(folder);C['stage'](reference,folder,package)
  vod=runpy.run_path(str(folder/'tv-ci-vod.py'));normal=runpy.run_path(str(folder/'v09-local/normal.py'))
  with http.server.ThreadingHTTPServer(('127.0.0.1',0),Wire)as server:
   server.poster=vod['synthetic_poster']();server.lock=threading.Lock();server.mode='initial';server.count=0;server.events=[]
   journal=Journal(server);threading.Thread(target=server.serve_forever,daemon=True).start()
   origin='http://127.0.0.1:'+str(server.server_port);port='tcp:'+str(server.server_port);old['adb']('reverse','--no-rebind',port,port)
   try:
    normal['start_config'](old,origin,journal)
    pid=old['shell']('pidof',package);assert pid.isdecimal(),'HOME_RECOVERY_PID'
    d=normal['Normal'](old,vod,int(pid),time.monotonic()+600)
    token=d.until(lambda:((t:=d.token()) is not None and t[0]=='HomeActivity' and t),'HOME_RECOVERY_WINDOW',15)
    def owned():return d.token()==token
    def card(expected):return owned() and home_card(old['ui'](),package,expected) and owned()
    old['wait'](lambda:card(CARDS[0]),'HOME_INITIAL_CARD',15);time.sleep(3)
    for mode,want,expected in [('fail-once',[503,200],CARDS[1]),('failed',[503,503,503],CARDS[1]),('restored',[200],CARDS[2])]:
     assert owned(),'HOME_RECOVERY_OWNER_CHANGED'
     old['key']('SLEEP')
     try:
      old['wait'](lambda:re.search(r'mWakefulness=(Asleep|Dozing)',old['shell']('dumpsys','power')),'HOME_SCREEN_NOT_ASLEEP',10)
      with server.lock:server.mode=mode;server.count=0;gate=len(server.events)
      # A detached receiver cannot claim a short display transition. Exercise
      # the documented >=90-second background re-entry, not an invented wake.
      time.sleep(92)
      with server.lock:assert len(server.events)==gate,'HOME_REQUEST_WHILE_ASLEEP'
     finally:old['key']('WAKEUP');old['shell']('wm','dismiss-keyguard')
     old['wait'](owned,'HOME_WAKE_OWNER',15)
     cycle={'mode':mode,'state':'STARTED'};row['cycles'].append(cycle);save()
     def seen():
      with server.lock:found=[e for e in server.events[gate:] if e['kind']=='home']
      cycle['observed_responses']=[e['status']for e in found];save();return found
     try:old['wait'](lambda:len(seen())>=len(want),'HOME_RECOVERY_REQUESTS_MISSING',20)
     except Exception:
      cycle['power']=old['shell']('dumpsys','power')
      cycle['connectivity']=old['shell']('dumpsys','connectivity')
      save();raise
     actual=seen();assert [e['status']for e in actual]==want,'HOME_RECOVERY_RESPONSE_SEQUENCE'
     old['wait'](lambda:card(expected),'HOME_RECOVERY_CARD_NOT_UPDATED',15)
     assert card(expected),'HOME_RECOVERY_CARD_NOT_STABLE'
     # Three attempts exhaust the documented finite schedule (350/1200/3500).
     # Do not count starting a request as successful recovery or allow a loop.
     time.sleep(7 if mode=='failed' else 4)
     assert len(seen())==len(want) and owned(),'HOME_RECOVERY_RETRY_NOT_BOUNDED'
     cycle.update(state='PASS',responses=want,card=expected,same_process_window=True);save()
     print('TV598_HOME_RECOVERY_PHASE',mode,'PASS',flush=True)
    row.update(state='PASS',scope='actual Home request responses after ordinary >90-second sleep/wake: failed request followed by success, three bounded failures retaining prior cards, later wake retries and updates same Home owner. Not WiFi replacement, DNS/DoH sockets, custom spider code or Hisense standby.');save()
   finally:server.shutdown();old['adb']('reverse','--remove',port,check=False);save()
