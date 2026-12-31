#!/usr/bin/env python3
"""Inert current control-label/identity guards only; no Android acceptance."""
from pathlib import Path
import runpy
D=runpy.run_path(str(Path(__file__).with_name('android-controls-ui.py')))
P='com.fongmi.android.tv.tv598test';one=D['one'];number=D['accepted_number']
a={'resource-id':P+':id/reset','enabled':'true'}
assert one([a],P,'reset') is a
assert one([a,a],P,'reset') is None
assert one([dict(a,enabled='false')],P,'reset') is None
assert one([a],P+'other','reset') is None
assert one([a],P,'subtitleResetOffset') is None
assert number('1.5x','x')==1.5
assert number('+0.100s','s')==.1
assert number('-0,100s','s')==-.1
assert number('0.0x','x')==0
for value in ('nanx','Infinityx','1.5s','1.5xjunk','label 1.5x','1.5x\n',''):
 assert number(value,'x') is None
print('TV598_CONTROLS_DRIVER INERT_LABEL_AND_IDENTITY_GUARDS_PASS_NOT_ANDROID')

def menu(initial,wrong=False):
 state={'key':initial,'opened':False,'trace':[]};actions=D['T']['ACTIONS']
 def key(k):
  state['trace'].append(k)
  if k=='MENU' and state['key']=='unknown':state['key']='next'
  if k in ('DPAD_LEFT','DPAD_RIGHT'):
   index=actions.index(state['key'])+(1 if k=='DPAD_RIGHT' else -1);state['key']=actions[index]
  if k=='DPAD_CENTER':
   assert state['key']=='speed';state['opened']=True
 def wait(f,*args):
  assert f();return 'panel'
 old={'focus':lambda *a:not wrong,'shell':lambda *a:'5002','key':key,'wait':wait,
      'ui':lambda:[{'resource-id':P+':id/'+state['key'],'focused':'true','enabled':'true','clickable':'true','bounds':'[100,650][180,700]'}]}
 result=D['T']['open_action'](old,P,'5002','speed',lambda:state['opened'])
 assert result=='panel' and state['trace'].count('DPAD_CENTER')==1
for start in ('next','speed','audio','unknown'):menu(start)
try:menu('speed',True)
except AssertionError:pass
else:raise AssertionError('WRONG_OWNER_ACCEPTED')
print('TV598_CONTROLS_MENU 5 CURRENT_REMOTE_FOCUS_CONTROLS_NOT_ANDROID')

slider=D['offset_slider'];thumb={'class':'android.widget.SeekBar','enabled':'true','package':P,'resource-id':''};parent={'resource-id':P+':id/slider','enabled':'true'}
assert slider([thumb,parent],P) is thumb
assert slider([parent],P) is parent
assert slider([thumb,dict(thumb)],P) is None
assert slider([dict(thumb,package=P+'wrong')],P) is None
assert slider([dict(thumb,enabled='false')],P) is None
print('TV598_CONTROLS_VIRTUAL_SLIDER 5 ACCESSIBILITY_IDENTITY_GUARDS_NOT_ANDROID')

import xml.etree.ElementTree as ET
row=ET.fromstring('<node resource-id="'+P+':id/timeOffset" enabled="true" bounds="[720,171][1280,280]"><node resource-id="'+P+':id/title" bounds="[752,182][1175,211]"/><node resource-id="'+P+':id/value" text="+0.000s" bounds="[1175,183][1248,210]"/></node>')
point=D['offset_coordinate'];assert point([row],P)==(1000,245)
assert point([row,row],P) is None
assert point([row],P+'wrong') is None
row[1].set('text','wrong');assert point([row],P) is None
row[1].set('text','+0.000s');row.set('bounds','[720,171][1280,900]');assert point([row],P) is None
print('TV598_CONTROLS_ACTUAL_ROW_COORDINATE 5 OWNED_GEOMETRY_GUARDS_NOT_ANDROID')
