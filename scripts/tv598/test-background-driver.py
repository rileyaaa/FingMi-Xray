#!/usr/bin/env python3
"""Inert background test-driver contracts, not Android or playback."""
import runpy
from pathlib import Path
s=runpy.run_path(str(Path(__file__).with_name('android-background-ui.py')))
p='com.fongmi.android.tv.tv598test';head='MEDIA SESSION SERVICE (dumpsys media_session)\n  package='+p+'\n'
def check(raw):return s['media']({'shell':lambda *a:'100.00 100.00' if a==('cat','/proc/uptime') else raw},p)
assert check('MEDIA SESSION SERVICE (dumpsys media_session)\n') is None
assert check(head+' state=PlaybackState {state=3, position=4500, buffered position=0, speed=1.0, updated=100000}\n metadata: size=2, description=clip.mp4, null, null\n')[:3]==(3,4500,'clip.mp4, null, null')
assert check(head+' state=PlaybackState {state=PAUSED(2), position=4600, buffered position=0, speed=1.0, updated=100000}\n metadata: size=2, description=clip.mp4, null, null\n')[:3]==(2,4600,'clip.mp4, null, null')
for bad in ['',head,head+head,head+' state=PlaybackState {state=3, position=abc}\n']:
 try:check(bad)
 except AssertionError:pass
 else:raise AssertionError('BAD_SESSION_ACCEPTED')
for selected,focused,touch in [('On',True,True),('On',False,True),('On',False,False),('Off',True,True),('關',False,False)]:
 state={'value':selected,'focus':focused,'clicks':0}
 def toggle():state['value']='Off';state['clicks']+=1
 def tap(_):
  if state['focus'] or touch:toggle()
  state['focus']=True
 def key(k):
  assert k in ('BACK','DPAD_CENTER')
  if k=='DPAD_CENTER':assert state['focus'];toggle()
 def require(ok,label):
  if not ok:raise AssertionError(label)
 old={'start':lambda:None,'settings':lambda:None,'open_option':lambda n:require(n=='player','NORMAL_PATH'),
      'wait':lambda f,l,*a:require(f(),l),'focus':lambda a:True,'ident':lambda n,*a:{'text':state['value']} if n=='backgroundText' else {'focused':str(state['focus']).lower()},'key':key,'tap':tap}
 assert s['setting'](old,p)['value'] is False and state['clicks']==int(selected=='On')
print('TV598_BACKGROUND_DRIVER 12 PASS_INERT_ONLY_NO_ANDROID')

first=(3,1000,'synthetic')
assert s['progressing'](first,(3,1501,'synthetic'))
for bad in [None,(3,1000,'synthetic'),(3,1500,'synthetic'),(2,2000,'synthetic'),(3,2000,'other'),(3,-1,'synthetic')]:assert not s['progressing'](first,bad)
assert not s['progressing']((2,1000,'synthetic'),(3,2000,'synthetic'))
print('TV598_BACKGROUND_PROGRESS_GUARD 8 PASS_INERT_ONLY_NO_ANDROID')

clock=s['sample_clock']
assert clock(3,4000,1,100000,103000)==7000
assert clock(3,4000,.5,100000,103000)==5500
assert clock(2,4000,1,100000,103000)==4000
assert clock(3,4000,0,100000,103000)==4000
assert clock(3,4000,1,100000,99980)==4000
for args in [(3,-1,1,100000,101000),(3,4000,float('nan'),100000,101000),(3,4000,1,0,101000),(3,4000,1,102000,101000),(3,4000,1,1,500000)]:
 try:clock(*args)
 except AssertionError:pass
 else:raise AssertionError('INVALID_CLOCK_ACCEPTED')
print('TV598_BACKGROUND_SNAPSHOT_CLOCK 10 PASS_INERT_ONLY_ESTIMATE_REQUIRES_REAL_FRAMES')
