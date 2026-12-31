#!/usr/bin/env python3
"""Normal live favorite identity through visible rows and cold restart.
Generated source/media only; no DB edits, private calls or forced callbacks.
"""
import re,time,subprocess as sp,json

def rows(nodes,package,pane):
 containers=[n for n in nodes if n.get('package')==package and n.get('resource-id')==package+':id/'+pane]
 if len(containers)!=1:return None
 result=[]
 for n in containers[0].iter('node'):
  if n is containers[0] or n.get('package')!=package or any(n.get(k)!='true' for k in ('clickable','focusable','enabled')):continue
  names=[x.get('text','') for x in n.iter('node') if x.get('resource-id')==package+':id/name']
  numbers=[x.get('text','') for x in n.iter('node') if x.get('resource-id')==package+':id/number']
  b=re.fullmatch(r'\[([0-9]+),([0-9]+)\]\[([0-9]+),([0-9]+)\]',n.get('bounds',''))
  if (len(names)!=1 if pane=='group' else len(names)>1 or len(numbers)!=1) or b is None:continue
  box=tuple(map(int,b.groups()))
  if not (0<=box[0]<box[2]<=1280 and 0<=box[1]<box[3]<=720):continue
  result.append({'node':n,'name':names[0] if names else '', 'number':numbers[0] if numbers else None,'bounds':box,'selected':n.get('selected')=='true'})
 return sorted(result,key=lambda x:(x['bounds'][1],x['bounds'][0]))

def fixture(origin,clip):
 entries=[('Lab','Fixture0','clip0.mp4'),('Lab','Fixture1','clip1.mp4'),('Anonymous','','anon2.mp4'),('Anonymous','','anon3.mp4'),('Keep','ProviderSentinel','provider4.mp4')]
 result={'/'+path:clip for _,_,path in entries}
 result['/live.m3u']=('#EXTM3U\n'+''.join(f'#EXTINF:-1 group-title="{g}" tvg-chno="{200+i}",{name}\n{origin}/{path}\n' for i,(g,name,path) in enumerate(entries))).encode()
 return result

def run(old,a,package,server,case,phase,images,picture):
 e=case['live_library']={'state':'STARTED','checks':[],'scope':'two distinct nameless stations saved/read back/one removed/cold persistence; identically named provider Keep stays separate; ordinary row inputs only, not stale callback or real-provider claim'}
 pid=old['shell']('pidof',package)
 def own():assert old['focus']('LiveActivity') and old['shell']('pidof',package)==pid,'LIVE_LIBRARY_OWNER'
 def mark(s):e['checks'].append(s);phase(s)
 def drive(operation):
  own();answer=old['shell']('am','instrument','-w','-e','operation',operation,'org.fingmi.tv598liveautomation/.LiveLibraryAutomation',timeout=20)
  found=re.findall(r'(?m)^INSTRUMENTATION_RESULT: TV598_LIVE=(.*)$',answer)
  stage=re.findall(r'(?m)^INSTRUMENTATION_RESULT: stage=([A-Z0-9_]+)$',answer)
  e['last_operation']={'operation':operation,'stage':stage}
  diagnostic=re.findall(r'(?m)^INSTRUMENTATION_RESULT: TV598_LIVE_DIAGNOSTIC=(.*)$',answer)
  if diagnostic:e['last_operation']['observed_rows']=diagnostic
  assert len(found)==1 and found[0]!='NOT_WITNESSED' and 'INSTRUMENTATION_CODE: 0' in answer,'LIVE_LIBRARY_FAST_UI_NOT_WITNESSED'
  r=json.loads(found[0]);assert r['operation']==operation and r['state']=='PASS','LIVE_LIBRARY_FAST_UI_IDENTITY'
  e.setdefault('ordinary_operations',[]).append(r);own();return r
 def provider():drive('provider');mark('PROVIDER_KEEP_UNCHANGED')
 drive('save202');mark('FIRST_NAMELESS_SAVED')
 drive('save203');mark('SECOND_NAMELESS_INDEPENDENT')
 provider();drive('both')
 old['shell']('am','force-stop',package);pid=old['start']();old['home_item'](('Live','直播'))
 old['wait'](lambda:old['focus']('LiveActivity'),'LIVE_LIBRARY_COLD_OPEN',15);own()
 drive('both');mark('BOTH_NAMELESS_COLD_PERSISTENCE');provider()
 drive('remove202');mark('ONLY_CHOSEN_NAMELESS_REMOVED')
 provider();drive('source');mark('PROVIDER_ROWS_NOT_DELETED')
 old['shell']('am','force-stop',package);pid=old['start']();old['home_item'](('Live','直播'))
 old['wait'](lambda:old['focus']('LiveActivity'),'LIVE_LIBRARY_SECOND_COLD_OPEN',15);own()
 drive('one');mark('REMOVAL_COLD_PERSISTENCE')
 server.hits.clear();drive('play203')
 old['wait'](lambda:'/anon3.mp4' in server.hits and old['media_state']()[0]==3,'LIVE_LIBRARY_REMAINING_PLAYBACK',30);own()
 assert '/anon2.mp4' not in server.hits,'LIVE_LIBRARY_WRONG_NAMELESS_REQUEST'
 time.sleep(7);position=old['media_state']()[1];first=picture(a.sdk,images,'remaining-nameless-early');time.sleep(3)
 assert old['media_state']()[1]>position+1000,'LIVE_LIBRARY_REMAINING_CLOCK'
 second=picture(a.sdk,images,'remaining-nameless-late');changed=sum(abs(x-y)>=12 for x,y in zip(first,second));assert changed>500,'LIVE_LIBRARY_REMAINING_FRAMES'
 e['remaining_playback']={'path':'/anon3.mp4','positions_ms':[position,old['media_state']()[1]],'changed_sample_bytes':changed}
 mark('REMAINING_NAMELESS_ACTUALLY_PLAYING');e['state']='PASS';return e

def diagnose(old,a,case,package,images):
 if not old['focus']('LiveActivity'):return
 ns=old['ui']();e=case.setdefault('live_library',{})
 for pane in ('group','channel'):
  found=rows(ns,package,pane);e['failure_'+pane]=None if found is None else [{k:v for k,v in x.items() if k!='node'} for x in found]
 e['failure_structure']=[{k:n.get(k,'') for k in ('resource-id','text','bounds','focused','clickable','focusable','enabled','selected')} for n in ns if n.get('package')==package and n.get('resource-id') in [package+':id/'+x for x in ('group','channel','name','number')]]
 png=sp.run([str(a.sdk/'platform-tools/adb'),'-s','emulator-5554','exec-out','screencap','-p'],stdout=sp.PIPE,stderr=sp.PIPE,timeout=12,check=True).stdout
 if png.startswith(b'\x89PNG\r\n\x1a\n') and 24<len(png)<8000000:(images/'live-library-failure.png').write_bytes(png)
