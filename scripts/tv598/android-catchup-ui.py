#!/usr/bin/env python3
"""Normal programme replay with exact authored template expansion, no provider/proxy."""
import json,re,runpy,time,urllib.request,xml.etree.ElementTree as ET
from datetime import datetime,timezone
from pathlib import Path
G=runpy.run_path(str(Path(__file__).with_name('android-guide-ui.py')))

def assets(reference,old,origin,clip):
 import hashlib
 assert re.fullmatch(r'http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}',origin) and int(origin.rsplit(':',1)[1])<65536,'CATCHUP_LOOPBACK_REQUIRED'
 p=reference/'scripts/media-source/tv-ci-live-guide.py'
 assert hashlib.sha256(p.read_bytes()).hexdigest()==G['PIN'],'CATCHUP_FIXTURE_IDENTITY'
 source=runpy.run_path(str(p));epoch=old['shell']('date','+%s');zone=old['shell']('date','+%z')
 assert re.fullmatch('[0-9]{10}',epoch) and re.fullmatch('[+-][0-9]{4}',zone),'CATCHUP_DEVICE_TIME'
 now=int(epoch);offset=(int(zone[1:3])*60+int(zone[3:]))*60*(-1 if zone[0]=='-' else 1)
 assert 3600<(now+offset)%86400<84000,'CATCHUP_DAY_TRANSITION_NOT_RUN'
 start=now//60*60-1800;end=start+900;stamp=lambda s:datetime.fromtimestamp(s,timezone.utc).strftime('%Y%m%d%H%M%S +0000')
 utc=datetime.fromtimestamp(start,timezone.utc).strftime('%Y%m%d%H%M%S')
 xml=ET.Element('tv');lines=[f'#EXTM3U x-tvg-url="{origin}/atlas-guide.xml" catchup="append" catchup-days="2" catchup-source="?start=${{start}}&end={{utcend}}&duration={{duration}}&utc=${{(b)yyyyMMddHHmmss|UTC}}"'];files={};live={};replay={}
 for i in range(2):
  station=str(i);ident='catchup-'+station;logo='/atlas-'+('one' if i==0 else 'two')+'.png'
  live[station]=f'/clip{i}.mp4?keep=fixture{i}%26value';replay[station]=live[station]+f'&start={start}&end={end}&duration=900&utc={utc}'
  lines += [f'#EXTINF:-1 tvg-id="{ident}" tvg-name="Fixture{i}" tvg-logo="{origin}{logo}" group-title="Replay",Fixture{i}',origin+live[station]]
  c=ET.SubElement(xml,'channel',id=ident);ET.SubElement(c,'display-name').text='Fixture'+station;ET.SubElement(c,'icon',src=origin+logo)
  for label,a,b in [('Past',start,end),('Current',now//60*60-600,now//60*60+3600)]:
   p=ET.SubElement(xml,'programme',channel=ident,start=stamp(a),stop=stamp(b));ET.SubElement(p,'title').text='Replay '+station+' '+label
  files[live[station]]=clip;files[replay[station]]=clip;files[logo]=source['synthetic_logo'](i)
 files['/live.m3u']=('\n'.join(lines)+'\n').encode();files['/atlas-guide.xml']=ET.tostring(xml,encoding='utf-8',xml_declaration=True)
 return files,{'live':live,'replay':replay,'start_seconds':start,'end_seconds':end,'duration_seconds':900,'utc_start':utc}

def programme(nodes,package,station,label):
 panes=[n for n in nodes if n.get('resource-id')==package+':id/epgData' and n.get('package')==package]
 if len(panes)!=1:return None
 pane=panes[0];target='Replay '+station+' '+label;rows=[]
 for n in pane.iter('node'):
  if n is pane or any(n.get(k)!='true' for k in ('clickable','focusable','enabled')):continue
  names=[x for x in n.iter('node') if x.get('resource-id')==package+':id/title']
  if len(names)==1 and names[0].get('text')==target and G['inside'](G['bounds'](pane),G['bounds'](n)):rows.append(n)
 return rows[0] if len(rows)==1 else None

def run(old,a,package,pid,server,expected,navigation,case,images,picture):
 station='1';row=case['catchup_ui']={'state':'STARTED','checks':[],'scope':'normal EPG past-programme selection, exact mixed template expansion retaining original query, actual replay frames/progress, then normal current-programme return; not protected STRM, real provider, proxy, cross-day or every template'}
 def owned():assert old['focus']('LiveActivity') and old['shell']('pidof',package)==pid,'CATCHUP_OWNER'
 port=old['adb']('forward','tcp:0','tcp:9978').strip();assert port.isdecimal() and 1024<int(port)<65536,'CATCHUP_STATUS_PORT'
 def state():
  owned()
  with urllib.request.urlopen('http://127.0.0.1:'+port+'/remote',timeout=8) as r:
   assert r.status==200;raw=r.read(65537);assert len(raw)<=65536
  obj=json.loads(raw);assert obj['active'] and type(obj['position']) is int and re.fullmatch('[0-9a-f]{32}',obj['mediaKey']),'CATCHUP_STATUS';return obj
 def mark(name):row['checks'].append(name);print('TV598_CATCHUP_PHASE',a.abi,case['engine_setting'],name,flush=True)
 def select(label,path):
  owned();navigation(old,package,pid,station)
  old['key']('MEDIA_PAUSE');old['wait'](lambda:old['media_state']()[0]==2,'CATCHUP_PAUSE',10)
  old['key']('DPAD_CENTER');assert G['channel_ready'](old['ui'](),package,station),'CATCHUP_CHANNEL_ROW';old['key']('DPAD_RIGHT')
  nodes=old['ui']();past=programme(nodes,package,station,'Past');current=programme(nodes,package,station,'Current')
  assert past is not None and current is not None,'CATCHUP_PROGRAMME_ROWS'
  target=past if label=='Past' else current
  server.hits.discard(path);old['tap'](target);time.sleep(1)
  if path not in server.hits:
   again=programme(old['ui'](),package,station,label)
   if again is not None:
    assert again.get('focused')=='true','CATCHUP_ROW_FOCUS';old['key']('DPAD_CENTER')
  def playing():
   owned();sample=old['d07_session']()
   return path in server.hits and sample is not None and sample[:2]==(station,3)
  old['wait'](playing,'CATCHUP_EXACT_REQUEST_NOT_PLAYING',35)
  # A current-programme action may leave its drawer visible. Close only that drawer.
  if any(n.get('resource-id')==package+':id/epgData' for n in old['ui']()):old['key']('BACK')
  owned();time.sleep(3)
  first=state();before=picture(a.sdk,images,case['engine_setting']+'-catchup-'+label+'-early');time.sleep(3);later=state();after=picture(a.sdk,images,case['engine_setting']+'-catchup-'+label+'-late')
  changed=sum(abs(x-y)>=12 for x,y in zip(before,after))
  proof={'path':path,'position_ms':[first['position'],later['position']],'changed_sample_bytes':changed,'same_playback_key':first['mediaKey']==later['mediaKey']}
  row[label.lower()]=proof
  assert proof['same_playback_key'] and first['playWhenReady'] and later['playWhenReady'] and later['position']>first['position']+700 and changed>500,'CATCHUP_PROGRESS_OR_FRAMES'
  return proof
 try:
  first=select('Past',expected['replay'][station]);mark('PAST_PROGRAMME_EXACT_REQUEST')
  row['expanded_template']={k:expected[k] for k in ('start_seconds','end_seconds','duration_seconds','utc_start')};mark('ORIGINAL_QUERY_AND_MIXED_TOKENS_PRESERVED');mark('REPLAY_ADVANCES_WITH_FRAMES')
  select('Current',expected['live'][station]);mark('CURRENT_PROGRAMME_RETURNS_TO_ORIGINAL_URL');mark('LIVE_RETURN_ADVANCES_WITH_FRAMES')
  row['state']='PASS'
 finally:
  row['forward_cleanup']=old['adb']('forward','--remove','tcp:'+port,check=False).returncode==0
