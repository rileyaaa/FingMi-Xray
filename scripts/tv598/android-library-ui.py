#!/usr/bin/env python3
"""Ordinary saved favorite and history lifecycle, authored one-site fixture only.
No database reads/writes, hidden product hooks, forced adapter callbacks or real accounts.
"""
import time,re,subprocess as sp
from pathlib import Path

def cards(nodes,package,title,*,remark=None,site=None,delete=None):
 result=[]
 for n in nodes:
  if n.get('package')!=package or n.get('focusable')!='true' or n.get('clickable')!='true' or n.get('enabled')!='true':continue
  child=list(n.iter('node'));values=lambda name:[v.get('text','') for v in child if v.get('resource-id')==package+':id/'+name]
  if values('name')!=[title]:continue
  if remark is not None and values('remark')!=[remark]:continue
  if site is not None and values('site')!=[site]:continue
  if delete is not None and any(v.get('resource-id')==package+':id/delete' for v in child)!=delete:continue
  result.append(n)
 return result

def run(old,vod,owner,journal,package,case,phase):
 evidence=case['library_ui']={'state':'STARTED','checks':[],'scope':'one authored source/item, favorite save/cold reopen/play/remove and Home history deletion/cold absence; no same-name collision, forced stale callback or cross-source restore claim'}
 def mark(label):evidence['checks'].append(label);phase(label)
 pid=old['shell']('pidof',package)
 def own(activity):assert old['focus'](activity) and old['shell']('pidof',package)==pid,'LIBRARY_SCREEN_OWNER'
 def home():
  for _ in range(5):
   if old['focus']('HomeActivity'):break
   old['key']('BACK')
  old['wait'](lambda:old['focus']('HomeActivity'),'LIBRARY_HOME',10);own('HomeActivity')
 def keep_state(saved):
  own('VideoActivity');n=old['ident']('keep',2)
  assert n.get('content-desc') in ('Keep, saved','Keep, not saved'),'LIBRARY_KEEP_DESCRIPTION'
  return n if n.get('content-desc')==('Keep, saved' if saved else 'Keep, not saved') else None
 def toggle(saved):
  n=keep_state(not saved);assert n is not None,'LIBRARY_INITIAL_KEEP_STATE';old['tap'](n)
  if keep_state(not saved) is not None:
   n=old['ident']('keep',2);assert n.get('focused')=='true','LIBRARY_KEEP_FOCUS'
   result=old['shell']('input','dpad','keyevent','KEYCODE_DPAD_CENTER',check=False,timeout=6)
   assert result.returncode==0 and not result.stdout.strip(),'LIBRARY_REMOTE_CENTER_REFUSED'
  old['wait'](lambda:keep_state(saved) is not None,'LIBRARY_KEEP_CHANGE',10)
 def kept():
  own('KeepActivity');n=cards(old['ui'](),package,vod['SHOW'],site=vod['SOURCE']);return n[0] if len(n)==1 else None
 def open_keep():
  home();old['home_item'](('Keep','收藏'));old['wait'](lambda:old['focus']('KeepActivity'),'LIBRARY_KEEP_SCREEN',10);own('KeepActivity')
 def empty_keep():
  own('KeepActivity');nodes=old['ui']()
  return not cards(nodes,package,vod['SHOW']) and any(n.get('resource-id')==package+':id/text' and n.get('text')=='Nothing here 👀' for n in nodes)
 def history():
  own('HomeActivity');n=cards(old['ui'](),package,vod['SHOW'],remark=vod['EPISODES'][0]);return n[0] if len(n)==1 else None
 def absent_history():
  own('HomeActivity');nodes=old['ui']()
  history_cards=cards(nodes,package,vod['SHOW'],remark=vod['EPISODES'][0]);recommendations=cards(nodes,package,vod['SHOW'],remark='Synthetic 593 TV')
  evidence['history_absence_observation']={'history_cards':len(history_cards),'recommendation_cards':len(recommendations),'same_title_cards':len(cards(nodes,package,vod['SHOW'])),'delete_cards':len(cards(nodes,package,vod['SHOW'],delete=True))}
  return not history_cards and len(recommendations)==1
 owner.verify(old,'LIBRARY_INITIAL_DETAIL_OWNER');old['key']('MEDIA_PAUSE');old['wait'](lambda:old['media_state']()[0]==2,'LIBRARY_INITIAL_PAUSE',10)
 toggle(True);mark('FAVORITE_SAVED')
 home();old['wait'](history,'LIBRARY_HISTORY_ROW',12);mark('HISTORY_VISIBLE')
 open_keep();old['wait'](kept,'LIBRARY_FAVORITE_ROW',12);mark('FAVORITE_LIST_READBACK')
 old['shell']('am','force-stop',package);pid=old['start']();open_keep();n=old['wait'](kept,'LIBRARY_COLD_FAVORITE_ROW',12);mark('FAVORITE_COLD_PERSISTENCE')
 gate=time.monotonic();old['tap'](n)
 if old['focus']('KeepActivity'):
  n=kept();assert n is not None and n.get('focused')=='true','LIBRARY_FAVORITE_CARD_FOCUS';old['key']('DPAD_CENTER')
 old['wait'](lambda:old['focus']('VideoActivity') and journal.newly_completed('detail',gate) and journal.newly_started(vod['MEDIA'][0],gate) and old['media_state']()[0]==3,'LIBRARY_FAVORITE_REAL_REOPEN',30);own('VideoActivity')
 import runpy
 media=runpy.run_path(str(Path(__file__).with_name('android-background-ui.py')))['media'](old,package)
 exact=runpy.run_path(str(Path(__file__).with_name('android-episode-ui.py')))['episode_label']
 assert exact(media,vod['SHOW'],vod['EPISODES'][0],vod['EPISODES']),'LIBRARY_REOPEN_ITEM_IDENTITY'
 evidence['reopen_request']={'new_detail_body':True,'new_first_episode_request':True,'exact_title_episode':True,'position_ms':media.position}
 old['key']('MEDIA_PAUSE');old['wait'](lambda:old['media_state']()[0]==2,'LIBRARY_REOPEN_PAUSE',10)
 assert keep_state(True) is not None,'LIBRARY_REOPEN_KEEP_STATE';mark('FAVORITE_REOPENS_CORRECT_DETAIL')
 toggle(False);mark('FAVORITE_REMOVED');home();old['wait'](history,'LIBRARY_HISTORY_PRESERVED',12)
 open_keep();old['wait'](empty_keep,'LIBRARY_FAVORITE_EMPTY',12);mark('FAVORITE_REMOVED_HISTORY_UNCHANGED');home()
 # Select the actual history row with ordinary remote navigation before hold.
 # A long touch on an unselected row is not a remote focus witness; subsequent
 # touch-mode exit can dispatch a separate parent-row selection and cancel delete.
 old['key']('TAB')
 for attempt in range(8):
  own('HomeActivity');n=history()
  if n is not None and n.get('focused')=='true':break
  old['key']('DPAD_DOWN')
 else:raise AssertionError('LIBRARY_HISTORY_REMOTE_FOCUS')
 evidence['history_remote_focus_before_hold']=True
 l,t,r,b=old['bounds'](n);x=(l+r)//2;y=(t+b)//2
 old['shell']('input','touchscreen','swipe',x,y,x,y,1200);time.sleep(.7)
 def delete_card():
  own('HomeActivity');n=cards(old['ui'](),package,vod['SHOW'],delete=True);return n[0] if len(n)==1 else None
 n=old['wait'](delete_card,'LIBRARY_DELETE_MODE',10)
 evidence['delete_row_focus_before_center']=n.get('focused')=='true'
 assert n.get('focused')=='true','LIBRARY_DELETE_FOCUS'
 old['key']('DPAD_CENTER')
 old['wait'](absent_history,'LIBRARY_HISTORY_NOT_REMOVED',12);mark('HISTORY_DELETED_RECOMMENDATION_RETAINED')
 old['shell']('am','force-stop',package);pid=old['start']();old['wait'](absent_history,'LIBRARY_HISTORY_COLD_ABSENCE',15)
 open_keep();old['wait'](empty_keep,'LIBRARY_FAVORITE_COLD_ABSENCE',12);home();mark('COLD_ABSENCE_AND_NORMAL_HOME')
 evidence['state']='PASS';return {'state':'PASS','scope':evidence['scope']}


def diagnose(old,a,case,package,images):
 # Failed acceptance remains failed. Read only current synthetic app state.
 if not any(old['focus'](name) for name in ('VideoActivity','HomeActivity','KeepActivity')):return
 pid=old['shell']('pidof',package)
 if not pid.isdecimal():return
 nodes=old['ui']();case['failure_ui']=[{k:n.get(k,'') for k in ('resource-id','bounds','focused','clickable','enabled','content-desc','text')} for n in nodes if n.get('resource-id') in [package+':id/'+x for x in ('keep','video','name','remark','site','delete','array','text','title')]]
 png=sp.run([str(a.sdk/'platform-tools/adb'),'-s','emulator-5554','exec-out','screencap','-p'],stdout=sp.PIPE,stderr=sp.PIPE,timeout=12,check=True).stdout
 if png.startswith(b'\x89PNG\r\n\x1a\n') and 24<len(png)<8000000:(images/'library-failure.png').write_bytes(png)
 port=None
 try:
  port=old['adb']('forward','tcp:0','jdwp:'+pid).strip();assert port.isdecimal()
  r=sp.run(['java','--add-modules','jdk.jdi',str(Path(__file__).with_name('LibraryOwnerDebug.java')),port],stdout=sp.PIPE,stderr=sp.PIPE,text=True,timeout=25)
  lines=r.stdout.strip().splitlines()
  if r.returncode==0 and lines and len(lines)<50 and lines[-1]=='DEBUG_READ_DONE=1' and all(re.fullmatch('[A-Z0-9_]+=[01]',x) for x in lines):case['read_only_failure_owner']=dict(x.split('=',1) for x in lines)
  else:case['read_only_failure_owner']={'result':'UNAVAILABLE'}
 finally:
  if port is not None and port.isdecimal():old['adb']('forward','--remove','tcp:'+port,check=False)
