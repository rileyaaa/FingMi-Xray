#!/usr/bin/env python3
"""Inert UI guard and real loopback fixture self-check, not Android acceptance."""
from pathlib import Path
import copy,http.server,json,os,runpy,tempfile,threading,urllib.request,urllib.error,xml.etree.ElementTree as ET
R=Path(__file__).resolve().parents[2];REF=Path(os.environ.get('TV598_REFERENCE',str(R/'test-reference')))
M=runpy.run_path(str(Path(__file__).with_name('android-search-retry.py')));C=runpy.run_path(str(Path(__file__).with_name('android-catalog-ui.py')));P='com.fongmi.android.tv.tv598test';checks=0

def yes(v):
 global checks
 assert v;checks+=1
with tempfile.TemporaryDirectory(prefix='retry-driver-') as folder:
 folder=Path(folder);C['stage'](REF,folder,P);N=runpy.run_path(str(folder/'v09-local/normal.py'))
 def fixture(two=False):
  root=ET.Element('hierarchy')
  def add(parent,id='',text='',bounds='[0,0][100,50]',**extra):return ET.SubElement(parent,'node',{'package':P,'resource-id':P+':id/'+id if id else '', 'text':text,'bounds':bounds,'enabled':'true','focusable':'false','focused':'false',**extra})
  add(root,'result','Search results for A')
  add(root,'text','V09 North',bounds='[0,55][100,85]',focusable='true')
  pager=add(root,'pager',bounds='[0,100][600,600]')
  for i,name in enumerate((M['FIRST'],M['SECOND'])if two else (M['FIRST'],)):
   card=add(pager,bounds=f'[{i*200},110][{i*200+180},400]',focusable='true',focused='true' if i==0 else 'false',clickable='true')
   add(card,'name',name,bounds=f'[{i*200+5},120][{i*200+170},150]')
  return root
 def read(r):return M['snapshot'](N,tuple(r.iter('node')))
 for two in (False,True):yes(read(fixture(two)) is not None)
 for mutate in [lambda r:r[0].set('text','Other query'),lambda r:r[2][0][0].set('text','Other card'),lambda r:r[2][0].set('focused','false'),lambda r:r[1].set('focused','true'),lambda r:r[2][0].set('clickable','false'),lambda r:r[2].append(copy.deepcopy(r[2][0])),lambda r:r[2][0][0].set('package','alien')]:
  r=fixture();mutate(r);yes(read(r) is None)
 with http.server.ThreadingHTTPServer(('127.0.0.1',0),M['Wire'])as server:
  server.poster=b'fixture';server.lock=threading.Lock();server.events=[];server.second_requests=0;threading.Thread(target=server.serve_forever,daemon=True).start();origin='http://127.0.0.1:'+str(server.server_port)
  def get(path):return json.load(urllib.request.urlopen(origin+path,timeout=3))
  yes(get('/v09-catalog.json')['sites'][0]['name']=='V09 North')
  yes(get('/retry-api')['list']==[])
  prefix='/retry-api?wd=A&quick=false&extend='
  yes(get(prefix)['list'][0]['vod_name']==M['FIRST'])
  empty=get(prefix+'&pg=2');yes(empty['pagecount']==-1 and empty['list']==[])
  retry=get(prefix+'&pg=2');yes(retry['pagecount']==2 and retry['list'][0]['vod_name']==M['SECOND'])
  for path in ['/bad',prefix+'&pg=3',prefix+'&wd=A',prefix+'&token=synthetic']:
   try:get(path)
   except urllib.error.HTTPError as e:yes(e.code==404)
   else:raise AssertionError('OUT_OF_SCOPE_REQUEST_ACCEPTED')
  server.shutdown()
print('TV598_SEARCH_RETRY_DRIVER',checks,'INERT_UI_AND_LOOPBACK_FIXTURE_ONLY_NOT_ANDROID')
