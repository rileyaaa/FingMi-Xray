#!/usr/bin/env python3
"""Normal paused-player audio sheet; generated duplicate tracks only.
No audible-output claim, hidden hook, or external service. Not subtitle parity.
"""
import re
ACTIONS='next prev parse player fingmiXray decoder reset replay repeat speed scale text audio video danmaku edition chapter disc_menu opening ending'.split()

def window(old,package):
 rows=[line for line in old['shell']('dumpsys','window').splitlines() if line.lstrip().startswith('mCurrentFocus=')]
 if len(rows)!=1:return None
 m=re.search(r'mCurrentFocus=Window\{([a-fA-F0-9]{1,16}) u0 '+re.escape(package)+r'/',rows[0])
 return m[1] if m else None

def rows(old,package):
 nodes=old['ui']();container=old['locate'](nodes,lambda n:n.get('resource-id')==package+':id/recycler')
 if container is None:return None
 result=[]
 for row in container.iter('node'):
  if row.get('focusable')!='true' or row.get('clickable')!='true' or row.get('enabled')!='true':continue
  names=[n.get('text','') for n in row.iter('node') if n.get('resource-id')==package+':id/text']
  if len(names)==1 and names[0] and old['bounds'](row):result.append((row,names[0]))
 return result if len(result)==2 else None

def open_audio(old,package,pid):
 # Use the same bounded, visible small action-strip reader as the subtitle
 # journey. The fullscreen id/video is not a track button; no product hooks.
 return open_action(old,package,pid,'audio',lambda:rows(old,package))

def selected_index(items):
 selected=[i for i,(node,_) in enumerate(items) if node.get('selected')=='true']
 assert len(items)==2 and len(selected)==1,'INITIAL_AUDIO_SELECTION_AMBIGUOUS'
 return selected[0]

def run(old,a,case,package):
 assert old['media_state']()[0]==2,'TRACK_UI_REQUIRES_PAUSED_MEDIA'
 pid=old['shell']('pidof',package);assert pid.isdecimal(),'TRACK_PLAYER_PID'
 current=open_audio(old,package,pid);labels=[name for _,name in current]
 assert len(set(labels))==2 and all(re.fullmatch(str(i+1)+r' · [^\r\n]{1,180}',label) for i,label in enumerate(labels)),'DUPLICATE_AUDIO_NOT_DISAMBIGUATED'
 case['initial_audio_selected']=[node.get('selected')=='true' for node,_ in current]
 initial=selected_index(current);target=1-initial
 before=window(old,package);assert before is not None,'TRACK_SHEET_WINDOW'
 old['tap'](current[target][0])
 if window(old,package)==before:
  after=rows(old,package)
  assert after is not None and [n for _,n in after]==labels and after[target][0].get('focused')=='true','TRACK_TARGET_ROW_FOCUS'
  old['key']('DPAD_CENTER')
 old['wait'](lambda:window(old,package)!=before,'TRACK_SELECTION_NOT_DISMISSED',10)
 selected=open_audio(old,package,pid)
 assert [n for _,n in selected]==labels and selected_index(selected)==target,'TARGET_AUDIO_NOT_SELECTED'
 case['audio_track_ui']={'state':'PASS','labels':labels,'initial_selected_index':initial,'selected_index':target,'scope':'actual normal sheet and distinct numbered labels; switch to the other row and read back selected after reopening; prior selection may be restored; no audible-output/subtitle proof'}
 old['key']('BACK')
 assert old['focus']('VideoActivity') and old['shell']('pidof',package)==pid,'TRACK_RETURN_OWNER'
 print('TV598_TRACK_UI',a.abi,case['engine_setting'],'PASS_DUPLICATE_LABELS_AND_SELECTION',flush=True)

def focused_action(nodes,package):
 # VideoActivity also has a full-screen player with id/video. It is NOT the
 # little Video track button in the bottom action strip. Never seek on it.
 found=[]
 for n in nodes:
  name=n.get('resource-id','').removeprefix(package+':id/')
  if name not in ACTIONS or n.get('focused')!='true' or n.get('enabled')!='true' or n.get('clickable')!='true':continue
  rect=list(map(int,re.findall(r'-?\d+',n.get('bounds',''))))
  if len(rect)==4 and 0<=rect[0]<rect[2]<=1280 and 0<=rect[1]<rect[3]<=720 and rect[2]-rect[0]<600 and rect[3]-rect[1]<180:
   found.append(name)
 return found

def open_action(old,package,pid,target,ready):
 """Remote-only menu movement with one current UI dump per key.
 Player controls auto-hide; do not spend several dumps locating a stale tap.
 """
 assert target in ACTIONS,'MENU_UNKNOWN_ACTION'
 assert old['focus']('VideoActivity') and old['shell']('pidof',package)==pid,'MENU_PLAYER_OWNER'
 if 'live_menu_action' in old:
  old['live_menu_action'](target)
  assert old['focus']('VideoActivity') and old['shell']('pidof',package)==pid,'MENU_PLAYER_OWNER'
  return old['wait'](ready,'MENU_ACTION_RESULT_NOT_WITNESSED',10)
 old['key']('MENU');reopened=0
 for attempt in range(28):
  assert old['focus']('VideoActivity') and old['shell']('pidof',package)==pid,'MENU_PLAYER_OWNER'
  nodes=old['ui']()
  known=focused_action(nodes,package)
  print('TV598_NORMAL_ACTION_FOCUS',target,attempt,known,flush=True)
  if len(known)!=1:
   assert reopened<3,'MENU_ACTION_FOCUS_UNAVAILABLE'
   reopened+=1
   # A missing action strip is reopened through its ordinary remote key,
   # not mistaken for the full-screen video control with the same short ID.
   old['key']('MENU');continue
  key=known[0]
  if key==target:
   old['key']('DPAD_CENTER');return old['wait'](ready,'MENU_ACTION_RESULT_NOT_WITNESSED',10)
  old['key']('DPAD_RIGHT' if ACTIONS.index(key)<ACTIONS.index(target) else 'DPAD_LEFT')
 raise AssertionError('MENU_ACTION_NOT_REACHED')
