#!/usr/bin/env python3
"""Ordinary speed and subtitle offset panels on authored paused media.
No private state, injected callbacks, provider, or perceived A/V timing claim.
"""
from pathlib import Path
import re,runpy
S=runpy.run_path(str(Path(__file__).with_name('android-subtitle-ui.py')))
T=S['T']

def one(nodes,package,name):
 found=[n for n in nodes if n.get('resource-id')==package+':id/'+name and n.get('enabled')=='true']
 return found[0] if len(found)==1 else None

def accepted_number(text,suffix):
 if type(text) is not str or not re.fullmatch(r'[+-]?[0-9]+(?:[.,][0-9]+)?'+re.escape(suffix),text):return None
 return float(text[:-len(suffix)].replace(',','.'))

def offset_slider(nodes,package):
 # Material Slider exposes its accessible thumb as a virtual SeekBar, which
 # need not repeat the parent view's resource ID. Prefer that current thumb.
 virtual=[n for n in nodes if n.get('class')=='android.widget.SeekBar' and n.get('enabled')=='true' and n.get('package',package)==package]
 if len(virtual)==1:return virtual[0]
 return one(nodes,package,'slider') if not virtual else None

def offset_coordinate(nodes,package):
 # The actual API30 dump omits Material Slider's thumb altogether, while the
 # current authored screenshot shows it in the lower half of timeOffset.
 # Bound a normal tap from this exact visible row/title/value, never fixed
 # screen coordinates or a synthetic selected/focused state.
 row=one(nodes,package,'timeOffset')
 if row is None:return None
 rect=lambda n:list(map(int,re.findall(r'-?\d+',n.get('bounds',''))))
 r=rect(row)
 if len(r)!=4 or not (0<=r[0]<r[2]<=1280 and 0<=r[1]<r[3]<=720):return None
 titles=[n for n in row.iter('node') if n.get('resource-id')==package+':id/title']
 values=[n for n in row.iter('node') if n.get('resource-id')==package+':id/value' and accepted_number(n.get('text',''),'s') is not None]
 if len(titles)!=1 or len(values)!=1:return None
 title=rect(titles[0]);value=rect(values[0])
 if len(title)!=4 or len(value)!=4:return None
 edge=max(title[3],value[3])
 if not (r[1]<edge<r[3] and 35<=r[3]-edge<=100):return None
 return (r[0]+r[2])//2,(edge+r[3])//2

def run(old,a,case,package):
 pid=old['shell']('pidof',package);assert pid.isdecimal(),'CONTROLS_PID'
 assert old['media_state']()[0]==2,'CONTROLS_NOT_PAUSED'
 row=case['controls_ui']={'state':'STARTED','steps':[],'scope':'ordinary speed preset/reopen/reset and single selected subtitle offset/readback/reset plus fixed tab reset identity; not audible speed, subtitle time alignment or stale-callback injection'}
 def owner():
  assert old['focus']('VideoActivity') and old['shell']('pidof',package)==pid,'CONTROLS_OWNER'
  w=T['window'](old,package);assert w is not None,'CONTROLS_WINDOW';return w
 def node(name):return one(old['ui'](),package,name)
 def activate(name,done):
  before=owner();target=node(name);assert target is not None and target.get('clickable')=='true' and old['bounds'](target),'CONTROLS_TARGET_'+name.upper()
  old['tap'](target)
  if done():
   owner();return
  assert owner()==before,'CONTROLS_ACTIVATION_WINDOW'
  target=node(name);assert target is not None and target.get('focused')=='true','CONTROLS_ACTIVATION_FOCUS'
  old['key']('DPAD_CENTER');old['wait'](done,'CONTROLS_ACTION_'+name.upper(),8)
 def speed_value():
  values=[n for n in old['ui']() if n.get('resource-id')==package+':id/value' and old['bounds'](n)]
  values.sort(key=lambda n:old['bounds'](n)[1])
  return accepted_number(values[0].get('text',''),'x') if values else None
 def speed_open():
  T['open_action'](old,package,pid,'speed',lambda:node('preset05') is not None)
  return owner()
 speed_open();assert speed_value() is not None,'CONTROLS_SPEED_LABEL'
 activate('preset05',lambda:speed_value()==1.5)
 assert speed_value()==1.5,'CONTROLS_SPEED_ACCEPTED_VALUE';row['steps'].append({'speed_selected':1.5})
 old['key']('BACK');speed_open();assert speed_value()==1.5,'CONTROLS_SPEED_REOPEN'
 activate('reset',lambda:speed_value()==1.0)
 assert speed_value()==1.0,'CONTROLS_SPEED_RESET';row['steps'].append({'speed_reopened':1.5,'speed_reset':1.0});old['key']('BACK')
 items=S['open_sheet'](old,package,pid);selected=S['selections'](items)
 if not selected:
  S['choose'](old,package,items,0);items=S['open_sheet'](old,package,pid)
 assert len(S['selections'](items))==1,'CONTROLS_SUBTITLE_SELECTION'
 def panel_open():
  activate('setting',lambda:node('tabAppearance') is not None)
  assert node('reset') is not None,'CONTROLS_APPEARANCE_RESET';return owner()
 panel_open()
 reset_names=('reset','subtitleResetAdjust','subtitleResetOffset','subtitleResetAdvanced')
 def tab(name,reset):
  activate(name,lambda:node(reset) is not None)
  visible=[n for n in reset_names if node(n) is not None]
  assert visible==[reset],'CONTROLS_FIXED_RESET_IDENTITY';row['steps'].append({'tab':name,'visible_reset':reset})
 tab('tabAdjust','subtitleResetAdjust');tab('tabOffset','subtitleResetOffset')
 def offset_value():
  values=[accepted_number(n.get('text',''),'s') for n in old['ui']() if n.get('resource-id')==package+':id/value']
  values=[v for v in values if v is not None]
  return values[0] if len(values)==1 else None
 assert offset_value()==0.0,'CONTROLS_INITIAL_OFFSET'
 nodes=old['ui']();slider=offset_slider(nodes,package);before=owner()
 if slider is not None and old['bounds'](slider):
  old['tap'](slider)
  slider=offset_slider(old['ui'](),package);assert slider is not None and slider.get('focused')=='true','CONTROLS_OFFSET_FOCUS'
  row['offset_input']='exposed current slider'
 else:
  assert offset_coordinate(nodes,package) is not None,'CONTROLS_OFFSET_SLIDER'
  # Touch can leave this TV-only non-touch-focusable Slider without key focus.
  # Use actual remote Down through the current reset/tab instead. An omitted
  # virtual thumb is not fabricated into XML; the accepted 100 ms step below
  # remains the independent proof that the remote reached the live slider.
  focus_route=[]
  for _ in range(4):
   now=old['ui']();focused=[n.get('resource-id','').removeprefix(package+':id/') for n in now if n.get('focused')=='true']
   focus_route.append(focused)
   if not focused and len(focus_route)>1:break
   if focused==['slider']:break
   assert focused in ([],['subtitleResetOffset'],['tabOffset']),'CONTROLS_OFFSET_REMOTE_ROUTE'
   old['key']('DPAD_DOWN');assert owner()==before,'CONTROLS_OFFSET_REMOTE_WINDOW'
  else:raise AssertionError('CONTROLS_OFFSET_REMOTE_NOT_REACHED')
  row['offset_input']='ordinary remote Down from current reset and Offset tab to omitted Material thumb'
  row['offset_focus_route']=focus_route
 assert owner()==before,'CONTROLS_OFFSET_WINDOW'
 # Read the accepted value after normal touch, then prove one remote grid step.
 baseline=offset_value();assert baseline is not None,'CONTROLS_OFFSET_BASELINE'
 old['key']('DPAD_RIGHT')
 old['wait'](lambda:offset_value() is not None and abs(offset_value()-baseline-.1)<.00001,'CONTROLS_OFFSET_STEP',8)
 shifted=offset_value();assert abs(shifted)>.00001,'CONTROLS_OFFSET_UNCHANGED';row['steps'].append({'offset_before':baseline,'offset_after':shifted})
 old['key']('BACK');S['open_sheet'](old,package,pid);panel_open();tab('tabOffset','subtitleResetOffset')
 assert offset_value()==shifted,'CONTROLS_OFFSET_REOPEN'
 activate('subtitleResetOffset',lambda:offset_value()==0.0)
 assert offset_value()==0.0,'CONTROLS_OFFSET_RESET';row['steps'].append({'offset_reopened':shifted,'offset_reset':0.0})
 tab('tabAdvanced','subtitleResetAdvanced');tab('tabAppearance','reset')
 old['key']('BACK');owner();assert old['media_state']()[0]==2,'CONTROLS_PAUSE_LOST'
 row['state']='PASS';print('TV598_CONTROLS_UI',a.abi,case['engine_setting'],'PASS',flush=True)
