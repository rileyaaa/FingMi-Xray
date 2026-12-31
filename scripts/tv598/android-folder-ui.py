#!/usr/bin/env python3
"""Normal local category folders/filter aliases/empty-result recovery; no product hooks."""
import http.server,json,re,runpy,threading,time
from pathlib import Path
from urllib.parse import urlsplit,parse_qsl
SOURCE='Owned Folder Source';CATEGORY='Owned Folders'
VALUES=('Alias One','Alias Two','Empty Choice')

def rows(origin,tid,choice):
 labels={'1':('Top Folder','branch1'),'branch1':('Nested Folder','branch2'),'branch2':('Leaf Marker','leaf')}
 if tid not in labels or choice not in ('','a','empty'):raise ValueError('FIXTURE_SCOPE')
 name,child=labels[tid]
 return {'page':1,'pagecount':1,'limit':12,'total':0 if choice=='empty' else 1,'list':[] if choice=='empty' else [{'vod_id':child,'vod_name':name,'vod_tag':'folder','vod_pic':origin+'/poster.png','vod_remarks':'Owned navigation fixture'}]}

def route(origin,path,poster):
 u=urlsplit(path);pairs=parse_qsl(u.query,keep_blank_values=True,strict_parsing=True,max_num_fields=5);q=dict(pairs)
 if u.scheme or u.netloc or u.fragment or len(q)!=len(pairs):return None
 if u.path=='/source.json' and not q:return ('config','application/json',json.dumps({'sites':[{'key':'ownedfolders','name':SOURCE,'type':1,'api':origin+'/api.json','searchable':0,'quickSearch':0}]}).encode())
 if u.path=='/poster.png' and not q:return ('poster','image/png',poster)
 if u.path!='/api.json':return None
 if not q:
  data={'class':[{'type_id':'1','type_name':CATEGORY,'type_flag':'1'}],'filters':{'1':[{'key':'kind','name':'Owned choice','value':[{'n':VALUES[0],'v':'a'},{'n':VALUES[1],'v':'a'},{'n':VALUES[2],'v':'empty'}]}]},'list':[]};return ('home','application/json',json.dumps(data).encode())
 if set(q)-{'ac','t','pg','f'} or q.get('ac')!='detail' or q.get('pg')!='1':return None
 try:
  ext=json.loads(q.get('f','{}'))
  if not isinstance(ext,dict) or set(ext)-{'kind'}:return None
  choice=ext.get('kind','');data=rows(origin,q.get('t'),choice)
 except (ValueError,TypeError):return None
 return ('category:'+q['t']+':'+choice,'application/json',json.dumps(data).encode())

def run(old,reference,package,result,save):
 evidence=result['folder_ui_cases']=[{'state':'STARTED','checks':[],'scope':'ordinary two-level folder navigation and Back, current-category same-value filter aliases, empty results and recovery; no process recreation, forced callbacks or playback claim'}];case=evidence[0]
 def mark(name):case['checks'].append(name);save();print('TV598_FOLDER_PHASE',result['abi'],name,flush=True)
 poster=runpy.run_path(str(reference/'scripts/media-source/tv-ci-vod.py'))['synthetic_poster']()
 class Handler(http.server.BaseHTTPRequestHandler):
  def log_message(self,*a):pass
  def do_GET(self):
   try:r=route(origin,self.path,poster)
   except ValueError:r=None
   if r is None:self.send_error(404);return
   kind,mime,body=r;self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.end_headers()
   try:self.wfile.write(body);self.wfile.flush()
   except (BrokenPipeError,ConnectionResetError):return
   with lock:receipts.append((kind,time.monotonic()))
 with http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
  origin='http://127.0.0.1:'+str(server.server_port);receipts=[];lock=threading.Lock();port='tcp:'+str(server.server_port)
  old['adb']('reverse','--no-rebind',port,port);threading.Thread(target=server.serve_forever,daemon=True).start()
  try:
   def responded(kind,gate=0):
    with lock:return any(k==kind and t>=gate for k,t in receipts)
   old['settings']();old['open_option']('vod');entry=old['playlist_entry']('FOLDER_SOURCE_INPUT')
   assert entry.get('text','') in ('','Please enter the config…','請輸入配置…','请输入配置…'),'FOLDER_SOURCE_NOT_EMPTY'
   old['tap'](entry);old['shell']('input','text','h');old['shell']('input','text',origin[7:]+'/source.json')
   assert old['playlist_entry']('FOLDER_SOURCE_TYPED').get('text')==origin+'/source.json','FOLDER_SOURCE_TYPED_URL'
   old['open_option']('positive');old['wait'](lambda:responded('config'),'FOLDER_CONFIG_HTTP',15)
   old['key']('BACK');old['wait'](lambda:old['focus']('HomeActivity') and responded('home'),'FOLDER_HOME_HTTP',20)
   old['home_item'](('Vod','點播','点播'));old['wait'](lambda:old['focus']('VodActivity') and responded('category:1:'),'FOLDER_CATEGORY_HTTP',20)
   pid=old['shell']('pidof',package)
   def owned():assert old['focus']('VodActivity') and old['shell']('pidof',package)==pid,'FOLDER_SCREEN_OWNER'
   def labels(value):
    owned();return [n for n in old['ui']() if n.get('package')==package and n.get('text')==value and n.get('enabled')=='true']
   def visible(value):return len(labels(value))==1
   def activate(value,done):
    owned();nodes=old['ui']();targets=[n for n in nodes if n.get('package')==package and n.get('text')==value];assert len(targets)==1,'FOLDER_TARGET_NOT_UNIQUE'
    target=targets[0];parents=[n for n in nodes if n.get('package')==package and n.get('focusable')=='true' and n.get('enabled')=='true' and any(c is target for c in n.iter('node'))]
    assert parents,'FOLDER_NO_INPUT_ROW'
    def area(n):l,t,r,b=old['bounds'](n);return (r-l)*(b-t)
    parent=min(parents,key=area);old['tap'](parent)
    if not done():
     matches=[n for n in old['ui']() if n.get('package')==package and n.get('focused')=='true' and any(c.get('text')==value for c in n.iter('node'))]
     assert len(matches)==1,'FOLDER_ROW_NOT_FOCUSED';old['key']('DPAD_CENTER')
    old['wait'](done,'FOLDER_INPUT_DID_NOT_COMPLETE',15)
   old['wait'](lambda:visible('Top Folder'),'FOLDER_ROOT_ROW',15);mark('ROOT_CATEGORY_VISIBLE')
   for label,tid,nextlabel in [('Top Folder','branch1','Nested Folder'),('Nested Folder','branch2','Leaf Marker')]:
    gate=time.monotonic();activate(label,lambda:responded('category:'+tid+':',gate) and visible(nextlabel));mark('OPEN_'+tid.upper())
   for name in ('Nested Folder','Top Folder'):
    for _ in range(3):
     if visible(name):break
     old['key']('BACK')
    old['wait'](lambda:visible(name),'FOLDER_BACK_STACK_WRONG',12)
    mark('BACK_NESTED' if name=='Nested Folder' else 'BACK_ROOT')
   old['key']('MENU');old['wait'](lambda:all(visible(x) for x in VALUES),'FOLDER_FILTERS_VISIBLE',12);mark('FILTERS_VISIBLE')
   def selection(wanted):
    nodes=old['ui']();actual={n.get('text'):n.get('selected')=='true' for n in nodes if n.get('package')==package and n.get('text') in VALUES}
    return set(actual)==set(VALUES) and [x for x in VALUES if actual[x]]==[wanted]
   for value,choice in [(VALUES[0],'a'),(VALUES[1],'a'),(VALUES[2],'empty')]:
    gate=time.monotonic();activate(value,lambda:responded('category:1:'+choice,gate) and selection(value))
    assert selection(value),'FOLDER_FILTER_ALIAS_DUPLICATE_SELECTION'
    if choice=='empty':assert not visible('Top Folder'),'FOLDER_EMPTY_KEPT_OLD_ROWS'
    else:assert visible('Top Folder'),'FOLDER_FILTER_LOST_CATALOG'
    mark('ALIAS_ONE_SELECTED' if value==VALUES[0] else 'ALIAS_TWO_EXCLUSIVE' if value==VALUES[1] else 'EMPTY_WITH_FILTERS_AVAILABLE')
   # Closing/reopening an empty list must not lose the normal filter entrance.
   old['key']('BACK');old['wait'](lambda:not any(visible(x) for x in VALUES),'FOLDER_FILTER_CLOSE',12)
   old['key']('MENU');old['wait'](lambda:all(visible(x) for x in VALUES) and selection(VALUES[2]),'FOLDER_EMPTY_FILTER_REOPEN',12);mark('EMPTY_FILTER_REOPEN')
   gate=time.monotonic();activate(VALUES[0],lambda:responded('category:1:a',gate) and selection(VALUES[0]) and visible('Top Folder'));mark('EMPTY_RECOVERS_WITH_NORMAL_FILTER')
   old['key']('BACK');old['key']('BACK');old['wait'](lambda:old['focus']('HomeActivity'),'FOLDER_RETURN_HOME',12);mark('NORMAL_HOME_RETURN')
   case['state']='PASS';case['actual_http_responses']=[k for k,_ in receipts if k!='poster'];save()
  finally:server.shutdown();old['adb']('reverse','--remove',port,check=False)
