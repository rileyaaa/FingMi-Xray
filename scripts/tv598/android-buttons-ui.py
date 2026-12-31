#!/usr/bin/env python3
"""Ordinary named command buttons, both engines; public UI only, no Lua claim."""
import json,re,runpy,time,urllib.request
from pathlib import Path
T=runpy.run_path(str(Path(__file__).with_name('android-track-ui.py')))
TITLE='FixturePause';COMMAND='cycle pause'

def field(nodes,package,name):
 found=[n for n in nodes if n.get('package')==package and n.get('resource-id')==package+':id/'+name and n.get('enabled')=='true']
 return found[0] if len(found)==1 else None

def clickable_label(nodes,package,title):
 matches=[n for n in nodes if n.get('package')==package and n.get('text')==title and n.get('enabled')=='true']
 if len(matches)!=1:return None
 leaf=matches[0]
 candidates=[n for n in nodes if n.get('package')==package and n.get('clickable')=='true' and n.get('focusable')=='true' and n.get('enabled')=='true' and any(c is leaf for c in n.iter('node'))]
 valid=[]
 for n in candidates:
  b=list(map(int,re.findall(r'-?\d+',n.get('bounds',''))))
  if len(b)==4 and 0<=b[0]<b[2]<=1280 and 0<=b[1]<b[3]<=720:valid.append(((b[2]-b[0])*(b[3]-b[1]),n))
 return min(valid,key=lambda x:x[0])[1] if valid else None

def run(old,a,case,package):
 pid=old['shell']('pidof',package);assert pid.isdecimal() and old['media_state']()[0]==2,'BUTTONS_INITIAL_OWNER'
 manage='Scripts' if case['engine_setting']=='MPV' else 'Commands'
 media=runpy.run_path(str(Path(__file__).with_name('android-media-test.py')))
 output=a.root/'media-results'/a.abi
 row=case['buttons_ui']={'state':'STARTED','checks':[],'scope':'normal add command and exact form text, two actual pause/play changes, close/reopen saved item and delete; not generic Lua, auto-load, process-death or every command'}
 def owned():assert old['focus']('VideoActivity') and old['shell']('pidof',package)==pid,'BUTTONS_OWNER'
 def nodes():owned();return old['ui']()
 def get(name):return field(nodes(),package,name)
 def has(title):return clickable_label(nodes(),package,title) is not None
 def mark(text):row['checks'].append(text);print('TV598_BUTTON_PHASE',a.abi,case['engine_setting'],text,flush=True)
 def activate(target,done):
  owned();n=target();assert n is not None and old['bounds'](n),'BUTTONS_TARGET_UNIQUE'
  old['tap'](n)
  if not done():
   n=target();assert n is not None and n.get('focused')=='true','BUTTONS_TARGET_FOCUS'
   old['key']('DPAD_CENTER')
  old['wait'](done,'BUTTONS_ACTION_RESULT',12)
 def by_label(title,done):activate(lambda:clickable_label(nodes(),package,title),done)
 def by_id(name,done):activate(lambda:get(name),done)
 def open_manager():
  assert get('primary') is None,'BUTTONS_DIALOG_ALREADY_OPEN'
  old['live_menu_action'](manage);old['wait'](lambda:get('primary') is not None,'BUTTONS_MANAGER_OPEN',12)
 def close_manager():
  assert get('primary') is not None,'BUTTONS_NOT_AT_LIST'
  old['key']('BACK');old['wait'](lambda:get('primary') is None,'BUTTONS_MANAGER_CLOSE',10)
 open_manager();assert not has(TITLE),'BUTTONS_INITIAL_NOT_EMPTY'
 by_id('primary',lambda:get('command') is not None if manage=='Commands' else has('MPV command'))
 if manage=='Scripts':by_label('MPV command',lambda:get('command') is not None)
 initial={name:get(name).get('text','') for name in ('title','command')}
 row['initial_form_accessibility']={name:value if value in ('','Name','MPV command','Playback command (e.g. seek +90)') else 'UNEXPECTED_TEXT' for name,value in initial.items()}
 # TextInputLayout can expose the placeholder as accessible text for an empty
 # editor. Do not clear it: typing must then yield the exact fixture value,
 # proving that no prior editable content was silently discarded.
 assert initial['title'] in ('','Name') and initial['command'] in ('','MPV command' if manage=='Scripts' else 'Playback command (e.g. seek +90)'),'BUTTONS_FORM_NOT_EMPTY_OR_EXACT_HINT'
 for name,value in [('title',TITLE),('command',COMMAND)]:
  n=get(name);old['tap'](n);assert get(name).get('focused')=='true','BUTTONS_EDITOR_FOCUS'
  old['shell']('input','text',value.replace(' ','%s'))
  assert get(name).get('text','')==value,'BUTTONS_EXACT_TYPED_VALUE'
 by_id('primary',lambda:get('command') is None and has(TITLE));mark('ADDED_EXACT_COMMAND')
 close_manager();open_manager();assert has(TITLE),'BUTTONS_REOPEN_LOST_ITEM';mark('MANAGER_REOPEN_PRESERVED')
 by_label(TITLE,lambda:has('Edit command'))
 by_label('Edit command',lambda:get('command') is not None)
 assert get('title').get('text','')==TITLE and get('command').get('text','')==COMMAND,'BUTTONS_SAVED_VALUE_CHANGED';mark('SAVED_FORM_EXACT')
 # Save the unchanged public form; do not mutate preferences from the driver.
 by_id('primary',lambda:get('command') is None and has(TITLE));close_manager()
 assert old['media_state']()[0]==2,'BUTTONS_PAUSE_BEFORE_ACTION'
 old['live_menu_action'](TITLE);old['wait'](lambda:old['media_state']()[0]==3,'BUTTONS_PLAY_EFFECT',12)
 # dumpsys position is a MediaSession's last reported anchor, not a live
 # player clock. Keep its samples as evidence, but witness the actual player's
 # fresh position through the same public web-status endpoint a phone uses.
 # This read-only observation does not send play/pause commands to the app.
 port=old['adb']('forward','tcp:0','tcp:9978').strip();assert port.isdecimal() and 1024<int(port)<65536,'BUTTONS_FORWARD_PORT'
 def actual():
  with urllib.request.urlopen('http://127.0.0.1:'+port+'/remote',timeout=8) as response:
   assert response.status==200 and response.headers.get('Cache-Control')=='no-store','BUTTONS_STATUS_RESPONSE'
   raw=response.read(65537);assert len(raw)<=65536,'BUTTONS_STATUS_BOUND'
  state=runpy.run_path(str(Path(__file__).with_name('android-remote-ui.py')))['validate'](json.loads(raw))
  assert state['active'],'BUTTONS_STATUS_INACTIVE'
  return state
 try:
  first_state=actual();key=first_state['mediaKey'];first=first_state['position'];anchor1=list(old['media_state']())
  early=media['picture'](a.sdk,output,case['engine_setting']+'-button-resume-early')
  time.sleep(3);later=actual();second=later['position'];anchor2=list(old['media_state']())
  late=media['picture'](a.sdk,output,case['engine_setting']+'-button-resume-late')
  changed=sum(abs(x-y)>=12 for x,y in zip(early,late))
  row.update(played_position_ms=[first,second],media_session_anchor_samples=[anchor1,anchor2],resume_changed_sample_bytes=changed)
  assert first_state['mediaKey']==later['mediaKey']==key and first_state['playWhenReady'] and later['playWhenReady'] and anchor1[0]==anchor2[0]==3 and second>first+700 and changed>500,'BUTTONS_PLAY_PROGRESS'
  mark('BUTTON_RESUMES_WITH_PROGRESS')
  old['live_menu_action'](TITLE);old['wait'](lambda:old['media_state']()[0]==2,'BUTTONS_PAUSE_EFFECT',12)
  paused=actual();time.sleep(2);still=actual()
  assert paused['mediaKey']==still['mediaKey']==key and not paused['playWhenReady'] and not still['playWhenReady'] and abs(still['position']-paused['position'])<600,'BUTTONS_PAUSE_STABLE';mark('BUTTON_PAUSES_STABLY')
 finally:
  row['status_forward_cleanup']=old['adb']('forward','--remove','tcp:'+port,check=False).returncode==0
 open_manager();by_label(TITLE,lambda:has('Delete'))
 by_label('Delete',lambda:get('primary') is not None and not has(TITLE));mark('NORMAL_DELETE')
 close_manager();open_manager();assert not has(TITLE),'BUTTONS_DELETE_REOPEN';mark('DELETE_REOPEN_ABSENT');close_manager()
 row.update(state='PASS',accepted_command=COMMAND,played_position_ms=[first,second]);owned()
