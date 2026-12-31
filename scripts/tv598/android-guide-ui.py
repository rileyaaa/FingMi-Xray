#!/usr/bin/env python3
"""Ordinary paused Live EPG: exact two station-owned overlapping rows.
Only a pinned generated XML/PNG fixture; no instrumented product hook.
"""
import hashlib,re,runpy,time,xml.etree.ElementTree as ET
from datetime import datetime,timedelta,timezone
from pathlib import Path
PIN='13feb8f85e2f4947d0c6232f9c061e4ddf9ff3733bc7e8b691f777a3d1f1f17b'
def assets(reference,old,origin,clip):
 p=reference/'scripts/media-source/tv-ci-live-guide.py'
 assert hashlib.sha256(p.read_bytes()).hexdigest()==PIN,'GUIDE_FIXTURE_IDENTITY'
 source=runpy.run_path(str(p))
 epoch=old['shell']('date','+%s');zone=old['shell']('date','+%z')
 assert re.fullmatch('[0-9]{10}',epoch) and re.fullmatch('[+-][0-9]{4}',zone),'GUIDE_DEVICE_TIME'
 minutes=(int(zone[1:3])*60+int(zone[3:]))*(-1 if zone[0]=='-' else 1)
 value=source['fixture'](origin,int(epoch),(clip,clip),tuple(source['synthetic_logo'](i) for i in range(2)),zone_offset_minutes=minutes,overlap=True)
 return value.bodies,expected_times(value.bodies['/atlas-guide.xml'],int(epoch),minutes)

def expected_times(xml,epoch,minutes):
 # 598 keeps complete dates and labels Today/Yesterday; 593's clock-only
 # fixture readback is not its UI contract. Retain exact generated instants.
 zone=timezone(timedelta(minutes=minutes));today=datetime.fromtimestamp(epoch,zone).date()
 programmes=ET.fromstring(xml).findall('programme')
 assert len(programmes)==4 and all(programmes[i].get(k)==programmes[i+2].get(k) for i in range(2) for k in ('start','stop')),'GUIDE_EXPECTED_FIXTURE_ROWS'
 variants=[]
 for labels in (('Today','Yesterday'),('今天','昨天')):
  rows=[]
  for p in programmes[:2]:
   a,b=(datetime.strptime(p.get(k),'%Y%m%d%H%M%S %z').astimezone(zone) for k in ('start','stop'))
   def label(d):
    if d.year!=today.year or a.year!=b.year:return d.isoformat()
    delta=(d-today).days
    assert delta in (0,-1),'GUIDE_DATE_OUTSIDE_FIXTURE'
    return labels[-delta]
   rows.append(label(a.date())+' '+a.strftime('%H:%M')+' ~ '+(label(b.date())+' ' if a.date()!=b.date() else '')+b.strftime('%H:%M'))
  variants.append(tuple(rows))
 return tuple(variants)

def diagnostic(nodes,package):
 # Only fixed fixture titles/date labels and structural attributes. No raw UI.
 panes=[n for n in nodes if n.get('resource-id')==package+':id/epgData']
 result={'panes':len(panes),'nodes':[]}
 for pane in panes[:2]:
  for n in list(pane.iter('node'))[:24]:
   text=n.get('text','')
   safe=bool(re.fullmatch(r'Atlas (One|Two) (Current|Next)|[0-9 :~\-今天昨日YesterdayToda]+',text))
   result['nodes'].append({'id':n.get('resource-id','').rsplit('/',1)[-1][:40],
     'text':text if safe and len(text)<=80 else '<empty-or-other>',
     **{k:n.get(k) for k in ('bounds','clickable','focusable','focused','enabled','selected')}})
 return result

def bounds(n):
 m=re.fullmatch(r'\[([0-9]+),([0-9]+)\]\[([0-9]+),([0-9]+)\]',n.get('bounds',''))
 if m is None:return None
 a,b,c,d=map(int,m.groups());return (a,b,c,d) if a<c and b<d else None

def inside(parent,child):return parent is not None and child is not None and parent[0]<=child[0]<child[2]<=parent[2] and parent[1]<=child[1]<child[3]<=parent[3]

def snapshot(nodes,package,station,intervals):
 assert station in ('0','1') and len(intervals)==2
 panes=[n for n in nodes if n.get('package')==package and n.get('resource-id')==package+':id/epgData']
 if len(panes)!=1:return None
 pane=panes[0];box=bounds(pane);rows=[]
 titles=('Atlas One Current','Atlas One Next') if station=='0' else ('Atlas Two Current','Atlas Two Next')
 title_nodes=[n for n in pane.iter('node') if n.get('resource-id')==package+':id/title']
 time_nodes=[n for n in pane.iter('node') if n.get('resource-id')==package+':id/time']
 if len(title_nodes)!=2 or len(time_nodes)!=2:return None
 for n in pane.iter('node'):
  if n is pane or n.get('package')!=package or any(n.get(k)!='true' for k in ('focusable','clickable','enabled')):continue
  ts=[x for x in n.iter('node') if x in title_nodes];ms=[x for x in n.iter('node') if x in time_nodes]
  if len(ts)!=1 or len(ms)!=1:continue
  b=bounds(n)
  if n.get('selected') not in ('true','false') or not inside(box,b) or not inside(b,bounds(ts[0])) or not inside(b,bounds(ms[0])):return None
  rows.append((ts[0].get('text'),ms[0].get('text'),n.get('selected'),b))
 rows.sort(key=lambda x:x[3][1])
 if len(rows)!=2 or rows[0][3][3]>rows[1][3][1]:return None
 if tuple(r[0] for r in rows)!=titles or tuple(r[2] for r in rows)!=('true','false') or tuple(r[1] for r in rows) not in intervals:return None
 return rows

def channel_ready(nodes,package,station):
 panes=[n for n in nodes if n.get('resource-id')==package+':id/channel']
 if len(panes)!=1:return False
 focused=[n for n in panes[0].iter('node') if n.get('package')==package and n.get('focused')=='true' and n.get('enabled')=='true']
 return len(focused)==1 and [n.get('text') for n in focused[0].iter('node') if n.get('resource-id')==package+':id/name']==['Fixture'+station]

def run(old,package,pid,station,intervals,server,navigation,evidence):
 def owned():
  sample=old['d07_session']()
  return old['focus']('LiveActivity') and old['shell']('pidof',package)==pid and sample is not None and sample[:2]==(station,2)
 navigation(old,package,pid,station)
 old['key']('MEDIA_PAUSE');old['wait'](owned,'GUIDE_PAUSE_OWNER',10)
 observations=evidence['observations']=[]
 evidence['expected_time_variants']=intervals
 for repeat in range(2):
  assert owned(),'GUIDE_OWNER_CHANGED'
  old['key']('DPAD_CENTER')
  assert channel_ready(old['ui'](),package,station),'GUIDE_CHANNEL_FOCUS'
  old['key']('DPAD_RIGHT')
  first_nodes=old['ui']();first=snapshot(first_nodes,package,station,intervals)
  second_nodes=old['ui']();second=snapshot(second_nodes,package,station,intervals)
  current_owner=owned()
  evidence['last_check']={'first':diagnostic(first_nodes,package),'second':diagnostic(second_nodes,package),'owned':current_owner,'first_valid':first is not None,'second_valid':second is not None,'equal':first==second}
  assert first is not None and first==second and current_owner,'GUIDE_EXACT_ROWS_NOT_STABLE'
  assert '/atlas-guide.xml' in server.guide_bodies and '/atlas-'+('one' if station=='0' else 'two')+'.png' in server.guide_bodies,'GUIDE_FULL_XML_OR_LOGO_BODY'
  observations.append({'rows':[list(r[:3]) for r in first],'guide_request_count':server.guide_requests})
  old['key']('BACK')
  assert owned() and not any(n.get('resource-id')==package+':id/recycler' for n in old['ui']()),'GUIDE_BACK_NOT_FULLSCREEN'
 assert observations[0]['guide_request_count']==observations[1]['guide_request_count'],'GUIDE_REOPEN_DID_NOT_REUSE_CACHE'
 old['key']('MEDIA_PLAY');old['wait'](lambda:old['d07_session']() is not None and old['d07_session']()[:2]==(station,3),'GUIDE_RESUME',10)
 evidence.update({'state':'PASS','station':station,'scope':'ordinary Center/Right, exact overlapping programme rows with one selected, same owner twice and reopening cached day, full fixture XML and matching logo response; no logo-pixel, cross-day, catch-up, proxy or physical TV claim'})
 return evidence
