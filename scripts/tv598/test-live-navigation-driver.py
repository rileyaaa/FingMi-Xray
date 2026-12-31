#!/usr/bin/env python3
"""Finite navigation-driver contract only, never live Android acceptance."""
import runpy
from pathlib import Path
f=runpy.run_path(str(Path(__file__).with_name('android-vod-playback.py')))['live_navigation']
count=0
for fault in ('none','owner','panel','not_fullscreen','no_focus','unstable','wrong_station'):
 state={'tab':False,'reads':0};events=[]
 def ui():
  state['reads']+=1
  base={'package':'test','resource-id':'test:id/video','bounds':'[0,0][1280,720]','class':'View','enabled':'true'}
  if state['tab'] and fault!='no_focus':base['focused']='true'
  if state['tab'] and fault=='unstable' and state['reads']==3:base['class']='OtherView'
  return [base]+([{'package':'test','resource-id':'test:id/control'}] if fault=='panel' else [])
 def key(k):
  assert k=='TAB';events.append(k);state['tab']=True
 old={'focus':lambda _:fault!='owner','shell':lambda *a:'123','ui':ui,'bounds':lambda n:[0,0,640,360] if fault=='not_fullscreen' else [0,0,1280,720],
      'key':key,'d07_session':lambda:('1' if fault=='wrong_station' else '0',3,1000)}
 try:r=f(old,'test','123')
 except AssertionError:assert fault!='none'
 else:assert fault=='none' and r['state']=='PASS'
 assert len(events)<=1 and all(k=='TAB' for k in events)
 count+=1
print('TV598_LIVE_NAV_DRIVER',count,'PASS INERT_ONLY_NOT_ANDROID')
