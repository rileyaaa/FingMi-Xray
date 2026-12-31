#!/usr/bin/env python3
"""Inert driver contract only: never a QR, LAN, phone or Android acceptance."""
import runpy
import xml.etree.ElementTree as ET
from pathlib import Path
scope=runpy.run_path(str(Path(__file__).with_name('android-settings-ui.py')))
count=0
for focused,touch_activates,lan,behind in [(True,True,True,False),(False,True,True,False),(False,False,True,False),(False,False,False,False),(False,True,True,True)]:
 state={'focused':focused,'open':False,'clicks':0,'closed':False}
 title='手機傳送分享連結'
 def button():return {'text':title,'class':'android.widget.Button','focused':str(state['focused']).lower()}
 def ui():
  if state['closed']:return []
  if state['open']:return [ET.Element('node',{'text':'請用手機掃碼，3 分鐘內送出並確認。'}),ET.Element('node',{'text':'確認帶入','enabled':'false'})]+([button()] if behind else [])
  return [button()]
 def require(ok,label):
  if not ok:raise AssertionError(label)
 def activate():state['clicks']+=1;state['open']=lan
 def tap(_):
  if state['focused'] or touch_activates:activate()
  state['focused']=True
 def key(k):
  if k=='DPAD_CENTER':require(state['focused'],'FOCUS');activate()
  elif k=='BACK':require(state['open'],'OPEN');state['open']=False;state['closed']=True
  else:raise AssertionError('UNEXPECTED_KEY')
 old={'start':lambda:None,'settings':lambda:None,'editor':lambda:None,'text':lambda *a:button(),
      'tap':tap,'key':key,'require':require,'ui':ui,'locate':lambda nodes,p:next((n for n in nodes if p(n)),None),
      'wait':lambda fn,label,*a:require(fn(),label),'services':lambda:None,'panel':lambda nodes:'OTHER',
      'shell':lambda *a:'mCurrentFocus=Window{'+('bbb' if state['open'] else 'aaa')+' u0 test/SettingActivity}'}
 row=scope['qr_case'](old,'test','SHARE','BACK')
 require(state['clicks']==1,'EXACTLY_ONE_CLICK')
 require(row['state']==('PASS' if lan else 'NOT_AVAILABLE'),'NO_FAKE_READY')
 count+=1
print('TV598_SETTINGS_DRIVER',count,'PASS INERT_ONLY_NO_ANDROID')
