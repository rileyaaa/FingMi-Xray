#!/usr/bin/env python3
"""Home fixture and UI guard self-check; no Android/network-recovery claim."""
import http.server,json,runpy,threading,urllib.request,urllib.error
from pathlib import Path
M=runpy.run_path(str(Path(__file__).with_name('android-home-recovery.py')));P='test.package';count=0

def yes(v):
 global count
 assert v;count+=1
nodes=[{'package':P,'resource-id':P+':id/title','text':M['SITE']},{'package':P,'resource-id':P+':id/name','text':M['CARDS'][0]}]
yes(M['home_card'](nodes,P,M['CARDS'][0]))
for bad in [[],nodes[:1],nodes+nodes[1:],nodes[1:],nodes+nodes[:1],[{**n,'package':'other'}for n in nodes]]:yes(not M['home_card'](bad,P,M['CARDS'][0]))
yes(not M['home_card'](nodes,P,M['CARDS'][1]))
with http.server.ThreadingHTTPServer(('127.0.0.1',0),M['Wire'])as server:
 server.poster=b'synthetic';server.lock=threading.Lock();server.mode='initial';server.count=0;server.events=[];threading.Thread(target=server.serve_forever,daemon=True).start();origin='http://127.0.0.1:'+str(server.server_port)
 def get(path):
  try:r=urllib.request.urlopen(origin+path,timeout=3)
  except urllib.error.HTTPError as error:r=error
  with r:return r.code,r.read()
 code,body=get('/v09-catalog.json');yes(code==200 and json.loads(body)['sites'][0]['name']==M['SITE'])
 code,body=get('/home-api');yes(code==200 and json.loads(body)['list'][0]['vod_name']==M['CARDS'][0])
 for mode,statuses,card in [('fail-once',[503,200],M['CARDS'][1]),('failed',[503,503,503],None),('restored',[200],M['CARDS'][2])]:
  with server.lock:server.mode=mode;server.count=0
  for status in statuses:
   code,body=get('/home-api');yes(code==status)
   if code==200:yes(json.loads(body)['list'][0]['vod_name']==card)
 for path in ['/missing','/home-api?wd=A','/v09-catalog.json?x=y']:yes(get(path)[0]==404)
 server.shutdown()
print('TV598_HOME_DRIVER',count,'INERT_UI_AND_LOOPBACK_FIXTURE_ONLY_NOT_ANDROID')
