#!/usr/bin/env python3
"""Ordinary search -> provider tab -> short last row -> empty page retry.
Only one generated loopback provider. No media, app test endpoint or Core.
"""
import http.server,json,runpy,tempfile,threading,time
from pathlib import Path
from urllib.parse import urlsplit,parse_qsl
SITE='V09 North';FIRST='Retry First Card';SECOND='Retry Second Card'

def snapshot(normal,nodes):
 if not normal['locally_scoped'](nodes):return None
 pager=normal['resource'](nodes,'pager');title=normal['resource'](nodes,'result')
 if pager is None or title is None or normal['named'](title) not in ('Search results for A','「A」的搜尋結果','“A”的搜索结果'):return None
 inside=set(pager.iter('node'));names=[];cards={}
 for n in inside:
  if normal['ident'](n)!='name':continue
  name=normal['named'](n)
  if name not in (FIRST,SECOND) or name in cards:return None
  owners=[x for x in inside if x is not pager and normal['focusable'](x) and x.get('clickable')=='true' and n in normal['children'](x)]
  if len(owners)!=1:return None
  cards[name]=owners[0];names.append(name)
 if not names or set(names) not in ({FIRST},{FIRST,SECOND}):return None
 focuses=[n for n in nodes if n.get('focused')=='true' and normal['focusable'](n)]
 if len(focuses)!=1:return None
 f=focuses[0];role=next((name for name,n in cards.items() if n is f),None)
 if role is None:
  if f in inside or normal['ident'](f)!='text' or normal['named'](f) not in ('All','全部',SITE):return None
  role=normal['named'](f)
 return (tuple(sorted(names)),role,tuple(sorted((name,normal['bounds'](n))for name,n in cards.items())))

class Wire(http.server.BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_GET(self):
  parts=urlsplit(self.path)
  try:pairs=parse_qsl(parts.query,strict_parsing=True,max_num_fields=5,keep_blank_values=True)
  except ValueError:self.send_error(404);return
  q=dict(pairs);origin='http://127.0.0.1:'+str(self.server.server_port);kind=None
  if len(q)!=len(pairs) or parts.netloc or parts.fragment:self.send_error(404);return
  if parts.path=='/v09-catalog.json' and not q:
   kind='config';data={'sites':[{'key':'retry','name':SITE,'api':origin+'/retry-api','type':1,'searchable':1,'quickSearch':0,'filterable':0,'changeable':0}]}
  elif parts.path=='/poster.png' and not q:
   self.reply(self.server.poster,'image/png');return
  elif parts.path=='/retry-api' and not q:
   kind='home';data={'class':[{'type_id':'1','type_name':'Retry Fixture'}],'page':1,'pagecount':1,'list':[]}
  elif parts.path=='/retry-api' and q.get('wd')=='A' and q.get('quick')=='false' and q.get('extend')=='' and set(q)<= {'wd','quick','extend','pg'}:
   page=q.get('pg','1')
   with self.server.lock:
    if page=='1':kind='page-1';name=FIRST;count=3
    elif page=='2':
     self.server.second_requests+=1
     kind='page-2-empty' if self.server.second_requests==1 else 'page-2-retry'
     name=None if self.server.second_requests==1 else SECOND;count=-1 if name is None else 2
    else:self.send_error(404);return
   data={'page':int(page),'pagecount':count,'limit':1,'total':2,'list':[] if name is None else [{'vod_id':name,'vod_name':name,'vod_pic':origin+'/poster.png','vod_remarks':'Generated retry fixture'}]}
  else:self.send_error(404);return
  stamp=time.monotonic()
  if self.reply(json.dumps(data).encode(),'application/json'):
   with self.server.lock:self.server.events.append((kind,stamp,time.monotonic()))
 def reply(self,body,mime):
  try:
   self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body);self.wfile.flush();return True
  except OSError:return False

class Journal:
 def __init__(self,server):self.server=server
 def sent(self,kind):
  with self.server.lock:return any(k==kind for k,_,_ in self.server.events)

def run(old,reference,package,result,save):
 assert result['abi']=='arm64-v8a'
 row=result['search_retry_case']={'state':'STARTED','phases':[]};save()
 def phase(name):row['phases'].append(name);save();print('TV598_SEARCH_RETRY_PHASE',name,flush=True)
 stage=runpy.run_path(str(Path(__file__).with_name('android-catalog-ui.py')))['stage']
 assert old['shell']('pm','clear',package)=='Success','RETRY_APP_RESET';old['start']()
 with tempfile.TemporaryDirectory(prefix='tv598-search-retry-') as folder:
  folder=Path(folder);stage(reference,folder,package)
  vod=runpy.run_path(str(folder/'tv-ci-vod.py'));normal=runpy.run_path(str(folder/'v09-local/normal.py'))
  with http.server.ThreadingHTTPServer(('127.0.0.1',0),Wire) as server:
   server.poster=vod['synthetic_poster']();server.lock=threading.Lock();server.events=[];server.second_requests=0
   journal=Journal(server);threading.Thread(target=server.serve_forever,daemon=True).start()
   origin='http://127.0.0.1:'+str(server.server_port);port='tcp:'+str(server.server_port);old['adb']('reverse','--no-rebind',port,port)
   try:
    normal['start_config'](old,origin,journal)
    pid=old['shell']('pidof',package);assert pid.isdecimal(),'RETRY_PID'
    d=normal['Normal'](old,vod,int(pid),time.monotonic()+650)
    d.home_search(journal);win=d.query('','A');d.until(lambda:journal.sent('page-1'),'RETRY_FIRST_BODY',10)
    def read():
     r=d.snap('CollectActivity')
     if r is None or r[0]!=win:return None
     return snapshot(normal,r[1])
    for _ in range(4):
     s=d.until(read,'RETRY_OWNED_CARDS',10);assert read()==s,'RETRY_CARDS_CHANGED'
     if s[1]==FIRST:break
     assert s[1] in ('All','全部',SITE),'RETRY_INITIAL_FOCUS'
     d.key('CollectActivity',win,'DPAD_DOWN' if s[1]==SITE else 'DPAD_RIGHT')
    else:raise AssertionError('RETRY_CARD_FOCUS')
    phase('PROVIDER_CARD_FOCUS')
    if not journal.sent('page-2-empty'):d.key('CollectActivity',win,'DPAD_DOWN')
    d.until(lambda:journal.sent('page-2-empty'),'RETRY_EMPTY_BODY',12)
    s=d.until(read,'RETRY_AFTER_EMPTY',10);assert s[0]==(FIRST,) and s[1]==FIRST and read()==s,'RETRY_EMPTY_CHANGED_CARD'
    with server.lock:assert server.second_requests==1,'RETRY_UNEXPECTED_AUTOMATIC_REQUEST'
    phase('EMPTY_NEGATIVE_COUNT_RETAINS_FIRST_CARD')
    gate=time.monotonic();d.key('CollectActivity',win,'DPAD_DOWN')
    d.until(lambda:journal.sent('page-2-retry'),'RETRY_SECOND_BODY',12)
    expected=tuple(sorted((FIRST,SECOND)))
    s=d.until(lambda:((r:=read()) is not None and r[0]==expected and r),'RETRY_NEW_CARD_MISSING',12)
    assert read()==s,'RETRY_NEW_CARDS_CHANGED'
    with server.lock:
     events=list(server.events);assert server.second_requests==2
    retry=[e for e in events if e[0]=='page-2-retry'];assert len(retry)==1 and retry[0][1]>=gate,'RETRY_REQUEST_PRECEDES_KEY'
    row['page_bodies']=[e[0] for e in events if e[0].startswith('page-')]
    assert row['page_bodies']==['page-1','page-2-empty','page-2-retry'],'RETRY_PAGE_SEQUENCE'
    phase('MANUAL_RETRY_NEW_CARD_VISIBLE')
    d.key('CollectActivity',win,'BACK');old['wait'](lambda:old['focus']('SearchActivity'),'RETRY_SEARCH_RETURN',10);old['key']('BACK');old['wait'](lambda:old['focus']('HomeActivity'),'RETRY_HOME_RETURN',10)
    row.update(state='PASS',scope='same search/window/provider; short last row Down, empty pagecount=-1, one manual Down re-requests page2 and displays new card; no hidden endpoint/media/native Core');phase('NORMAL_EXIT')
   finally:server.shutdown();old['adb']('reverse','--remove',port,check=False);save()
