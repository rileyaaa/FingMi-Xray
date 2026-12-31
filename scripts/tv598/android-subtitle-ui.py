#!/usr/bin/env python3
"""Ordinary duplicate subtitle labels/selection and paused rendered cue change.
Generated local SRT only. No translation provider, optical or personal subtitle.
"""
from pathlib import Path
import hashlib,re,runpy,subprocess as sp,time
T=runpy.run_path(str(Path(__file__).with_name('android-track-ui.py')))

def open_sheet(old,package,pid):
 return T['open_action'](old,package,pid,'text',lambda:T['rows'](old,package))

def selections(items):return [i for i,(n,_) in enumerate(items) if n.get('selected')=='true']

def choose(old,package,items,index):
 before=T['window'](old,package);assert before is not None,'SUBTITLE_SHEET_OWNER'
 old['tap'](items[index][0])
 if T['window'](old,package)==before:
  current=T['rows'](old,package)
  assert current is not None and [s for _,s in current]==[s for _,s in items] and current[index][0].get('focused')=='true','SUBTITLE_ROW_FOCUS'
  old['key']('DPAD_CENTER')
 old['wait'](lambda:T['window'](old,package)!=before,'SUBTITLE_SELECTION_NOT_DISMISSED',10)

def run(old,a,case,package,output):
 assert old['media_state']()[0]==2,'SUBTITLE_REQUIRES_PAUSED_MEDIA'
 pid=old['shell']('pidof',package);assert pid.isdecimal(),'SUBTITLE_PID'
 row=case['subtitle_ui']={'state':'STARTED','changes':[],'scope':'normal duplicate subtitle sheet, numbered rows, select/reopen/disable readback and same paused rendered cue; no external provider or dual-subtitle claim'}
 initial_position=old['media_state']()[1]
 def paused(label):
  current=old['media_state']();row.setdefault('pause_checkpoints',[]).append({'step':label,'sample':list(current)})
  assert current[0]==2 and abs(current[1]-initial_position)<600,'SUBTITLE_PAUSE_CHANGED_'+label
 paused('START')
 items=open_sheet(old,package,pid);paused('OPEN_FIRST');labels=[n for _,n in items];row['labels']=labels
 assert len(labels)==len(set(labels))==2 and all(re.fullmatch(str(i+1)+r' · [^\r\n]{1,180}',s) for i,s in enumerate(labels)),'DUPLICATE_SUBTITLE_NOT_DISAMBIGUATED'
 selected=selections(items);assert len(selected)<=1,'SUBTITLE_INITIAL_MULTI_SELECTION'
 # Clicking a selected subtitle disables it. First establish the other row
 # unambiguously and verify the actual selection in a freshly opened sheet.
 target=1-selected[0] if selected else 0
 choose(old,package,items,target);paused('CHOOSE_FIRST')
 current=open_sheet(old,package,pid)
 assert [n for _,n in current]==labels and selections(current)==[target],'SUBTITLE_FIRST_READBACK'
 paused('REOPEN_FIRST');row['changes'].append({'selected':[target]})
 other=1-target;choose(old,package,current,other);paused('CHOOSE_SECOND')
 current=open_sheet(old,package,pid)
 assert [n for _,n in current]==labels and selections(current)==[other],'SUBTITLE_SECOND_READBACK'
 paused('REOPEN_SECOND');row['changes'].append({'selected':[other]})
 old['key']('BACK');paused('BACK_SECOND')
 # At the same paused presentation, remove only the selected subtitle.
 # Compare actual pixels after ordinary controls have faded, not UI text alone.
 def capture(label):
  time.sleep(6)
  assert old['focus']('VideoActivity') and old['shell']('pidof',package)==pid and old['media_state']()[0]==2,'SUBTITLE_CAPTURE_OWNER'
  position=old['media_state']()[1]
  png=sp.run([str(a.sdk/'platform-tools/adb'),'-s','emulator-5554','exec-out','screencap','-p'],stdout=sp.PIPE,stderr=sp.PIPE,check=True,timeout=12).stdout
  assert png.startswith(b'\x89PNG\r\n\x1a\n') and 24<len(png)<8000000,'SUBTITLE_CAPTURE_PNG'
  (output/(case['engine_setting']+'-subtitle-'+label+'.png')).write_bytes(png)
  raw=sp.run(['ffmpeg','-v','error','-f','image2pipe','-i','pipe:0','-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','pipe:1'],input=png,stdout=sp.PIPE,stderr=sp.PIPE,check=True,timeout=12).stdout
  assert len(raw)==1280*720*3,'SUBTITLE_CAPTURE_DIMENSION'
  row.setdefault('captures',[]).append({'label':label,'position_ms':position,'png_sha256':hashlib.sha256(png).hexdigest()})
  return raw,position
 enabled,pos=capture('enabled')
 current=open_sheet(old,package,pid);assert selections(current)==[other],'SUBTITLE_ENABLE_LOST';choose(old,package,current,other)
 current=open_sheet(old,package,pid);assert [n for _,n in current]==labels and selections(current)==[],'SUBTITLE_DISABLE_READBACK';row['changes'].append({'selected':[]});old['key']('BACK')
 disabled,later=capture('disabled');assert abs(later-pos)<600,'SUBTITLE_PAUSED_POSITION_CHANGED'
 stride=1280*3
 # Leave transport controls at the bottom edge out of the authored cue region.
 top=sum(abs(x-y)>20 for x,y in zip(enabled[100*stride:350*stride],disabled[100*stride:350*stride]))
 cue=sum(abs(x-y)>35 for x,y in zip(enabled[450*stride:690*stride],disabled[450*stride:690*stride]))
 row['pixel_change']={'top_bytes':top,'cue_bytes':cue}
 if case['engine_setting']=='MPV' and top<1800 and cue<=1200:
  # Preserve the failed paused acceptance. Independently observe what ordinary
  # re-enable + play/pause does; never use this different frame as a pass.
  current=open_sheet(old,package,pid);assert selections(current)==[],'SUBTITLE_DIAGNOSTIC_DISABLED_STATE'
  choose(old,package,current,other);current=open_sheet(old,package,pid)
  assert selections(current)==[other],'SUBTITLE_DIAGNOSTIC_REENABLE'
  old['key']('BACK');old['key']('MEDIA_PLAY')
  old['wait'](lambda:old['media_state']()[0]==3 and old['media_state']()[1]>pos+2000,'SUBTITLE_DIAGNOSTIC_RESUME',15)
  old['key']('MEDIA_PAUSE');old['wait'](lambda:old['media_state']()[0]==2,'SUBTITLE_DIAGNOSTIC_PAUSE',8)
  _,after=capture('diagnostic-after-resume')
  row['resume_diagnostic']={'state':'OBSERVED_NOT_ACCEPTANCE','paused_before_ms':pos,'paused_after_ms':after,'same_pid':True,'method':'normal re-enable, MEDIA_PLAY, observed progress, MEDIA_PAUSE, actual screenshot; original zero-pixel failure retained'}
 assert top<1800 and cue>1200,'SUBTITLE_RENDERED_CUE_CHANGE_UNWITNESSED'
 current=open_sheet(old,package,pid);assert selections(current)==[],'SUBTITLE_DISABLED_STATE_LOST';choose(old,package,current,other)
 current=open_sheet(old,package,pid);assert [n for _,n in current]==labels and selections(current)==[other],'SUBTITLE_REENABLE_READBACK';row['changes'].append({'selected':[other]});old['key']('BACK')
 restored,final=capture('restored');assert abs(final-pos)<600,'SUBTITLE_PAUSED_POSITION_CHANGED'
 restore_diff=sum(abs(x-y)>35 for x,y in zip(enabled[450*stride:690*stride],restored[450*stride:690*stride]))
 restore_top=sum(abs(x-y)>20 for x,y in zip(enabled[100*stride:350*stride],restored[100*stride:350*stride]))
 row['pixel_change'].update(restored_cue_diff_bytes=restore_diff,restored_top_diff_bytes=restore_top)
 assert restore_top<1800 and restore_diff<1800,'SUBTITLE_RENDERED_CUE_RESTORE_UNWITNESSED'
 row['state']='PASS';print('TV598_SUBTITLE_UI',a.abi,case['engine_setting'],row['pixel_change'],'PASS',flush=True)

def diagnose(old,a,case,package,output):
 # This isolated lane has only authored video and no imported account/source.
 # Only inspect its current VideoActivity, before the test failure cleanup.
 if not old['focus']('VideoActivity'):return
 pid=old['shell']('pidof',package)
 if not pid.isdecimal():return
 entries=[]
 for n in old['ui']():
  rid=n.get('resource-id','')
  if not rid.startswith(package+':id/') and not (not rid and n.get('class')=='android.widget.SeekBar' and n.get('package')==package):continue
  entry={k:n.get(k,'') for k in ('resource-id','class','bounds','focused','selected','enabled','clickable')}
  if n.get('content-desc') in ('Subtitle offset','Current speed','Long press speed'):entry['content-desc']=n.get('content-desc')
  text=n.get('text','')
  # Track labels and numeric panel values only; never archive a source URL.
  if re.fullmatch(r'(?:[12] · English|English|[+-]?[0-9]+(?:[.,][0-9]+)?[xs]?)',text):entry['text']=text
  entries.append(entry)
  if len(entries)>=100:break
 case['failure_ui']={'pid':pid,'window':T['window'](old,package),'media_session':list(old['media_state']()),'nodes':entries}
 if not old['focus']('VideoActivity') or old['shell']('pidof',package)!=pid:return
 png=sp.run([str(a.sdk/'platform-tools/adb'),'-s','emulator-5554','exec-out','screencap','-p'],stdout=sp.PIPE,stderr=sp.PIPE,check=True,timeout=12).stdout
 if png.startswith(b'\x89PNG\r\n\x1a\n') and 24<len(png)<8000000:
  name=case['engine_setting']+'-subtitle-failure.png';(output/name).write_bytes(png);case['failure_ui']['capture']=name


def debug_caption_owner(old,a,row,package,pid):
 # Diagnostic only, after actual screenshot: suspend/read whitelisted fields,
 # invoke no player method and change no selection, settings, or return value.
 assert old['focus']('VideoActivity') and old['shell']('pidof',package)==pid,'CAPTION_DEBUG_OWNER'
 port=None
 try:
  port=old['adb']('forward','tcp:0','jdwp:'+pid).strip();assert port.isdecimal()
  result=sp.run(['java','--add-modules','jdk.jdi',str(Path(__file__).with_name('MpvCaptionDebug.java')),port],stdout=sp.PIPE,stderr=sp.PIPE,text=True,timeout=25)
  lines=result.stdout.strip().splitlines()
  if result.returncode==0 and lines and len(lines)<=180 and lines[-1]=='DEBUG_READ_DONE=1' and all(re.fullmatch(r'[A-Za-z0-9_]{1,90}=[A-Za-z0-9_#+.\-]{1,40}',x) for x in lines):
   row['read_only_owner_diagnostic']=dict(line.split('=',1) for line in lines)
   print('TV598_CAPTION_OWNER_READ',a.abi,row['read_only_owner_diagnostic'],flush=True)
  else:row['read_only_owner_diagnostic']={'state':'UNAVAILABLE','exit':result.returncode}
 except (sp.SubprocessError,AssertionError,OSError):row['read_only_owner_diagnostic']={'state':'UNAVAILABLE'}
 finally:
  if port is not None and port.isdecimal():old['adb']('forward','--remove','tcp:'+port,check=False)
 assert old['focus']('VideoActivity') and old['shell']('pidof',package)==pid,'CAPTION_DEBUG_OWNER_LOST'
