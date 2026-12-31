#!/usr/bin/env python3
"""Observe ordinary short cues before changing tracks, then on/off pixel pairs.
This does not reuse the long-cue paused-switch acceptance: a short cue selected
while paused can need the next demuxed cue. That separate limitation stays open.
"""
from pathlib import Path
import hashlib,runpy,subprocess as sp,time
S=runpy.run_path(str(Path(__file__).with_name('android-subtitle-ui.py')))

def pixel_delta(enabled,disabled):
 assert len(enabled)==len(disabled)==1280*720*3,'RESUME_SUBTITLE_DIMENSIONS'
 stride=1280*3
 return {'top_bytes':sum(abs(x-y)>20 for x,y in zip(enabled[100*stride:350*stride],disabled[100*stride:350*stride])),
         'cue_bytes':sum(abs(x-y)>35 for x,y in zip(enabled[450*stride:690*stride],disabled[450*stride:690*stride]))}

def run(old,a,case,package,output):
 assert old['media_state']()[0]==2,'RESUME_SUBTITLE_PAUSED'
 pid=old['shell']('pidof',package);assert pid.isdecimal(),'RESUME_SUBTITLE_PID'
 row=case['subtitle_ui']={'state':'STARTED','scope':'short cues rendered during ordinary playback before any track switch; two independently paused on/off pixel pairs, with actual play between re-enable and the second pair. Not instantaneous paused short-cue reselection.','pairs':[]}
 def capture(label):
  time.sleep(6)
  assert old['focus']('VideoActivity') and old['shell']('pidof',package)==pid and old['media_state']()[0]==2,'RESUME_SUBTITLE_OWNER'
  position=old['media_state']()[1]
  png=sp.run([str(a.sdk/'platform-tools/adb'),'-s','emulator-5554','exec-out','screencap','-p'],stdout=sp.PIPE,stderr=sp.PIPE,check=True,timeout=12).stdout
  assert png.startswith(b'\x89PNG\r\n\x1a\n') and 24<len(png)<8000000,'RESUME_SUBTITLE_PNG'
  (output/(case['engine_setting']+'-subtitle-'+label+'.png')).write_bytes(png)
  raw=sp.run(['ffmpeg','-v','error','-f','image2pipe','-i','pipe:0','-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','pipe:1'],input=png,stdout=sp.PIPE,stderr=sp.PIPE,check=True,timeout=12).stdout
  row.setdefault('captures',[]).append({'label':label,'position_ms':position,'png_sha256':hashlib.sha256(png).hexdigest()})
  return raw,position
 for index in range(2):
  enabled,pos=capture(str(index)+'-enabled')
  items=S['open_sheet'](old,package,pid);selected=S['selections'](items)
  assert len(selected)==1,'RESUME_SUBTITLE_DEFAULT_SELECTION'
  labels=[label for _,label in items]
  assert len(set(labels))==2,'RESUME_SUBTITLE_DISTINCT_ROWS'
  target=selected[0];S['choose'](old,package,items,target)
  off=S['open_sheet'](old,package,pid)
  assert [label for _,label in off]==labels and S['selections'](off)==[],'RESUME_SUBTITLE_DISABLE_READBACK'
  old['key']('BACK');disabled,later=capture(str(index)+'-disabled')
  assert abs(later-pos)<600,'RESUME_SUBTITLE_PAUSE_MOVED'
  change=pixel_delta(enabled,disabled);row['pairs'].append({'position_ms':pos,**change})
  assert change['top_bytes']<1800 and change['cue_bytes']>1200,'RESUME_SUBTITLE_RENDER_UNWITNESSED'
  off=S['open_sheet'](old,package,pid);assert S['selections'](off)==[],'RESUME_SUBTITLE_OFF_LOST'
  S['choose'](old,package,off,target)
  selected=S['open_sheet'](old,package,pid);assert S['selections'](selected)==[target],'RESUME_SUBTITLE_REENABLE'
  old['key']('BACK')
  if not index:
   old['key']('MEDIA_PLAY')
   old['wait'](lambda:old['media_state']()[0]==3 and old['media_state']()[1]>pos+2000,'RESUME_SUBTITLE_NEXT_CUE',15)
   old['key']('MEDIA_PAUSE');old['wait'](lambda:old['media_state']()[0]==2,'RESUME_SUBTITLE_REPAUSE',8)
 row['state']='PASS';print('TV598_SHORT_CUE_RENDER',a.abi,row['pairs'],'PASS',flush=True)
