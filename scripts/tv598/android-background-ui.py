#!/usr/bin/env python3
"""Ordinary background-OFF setting, launcher departure and task return.
Only generated external-VIEW MP4; not Xray, optical, upgrade or process death.
"""
import re,time,math
from typing import NamedTuple

class MediaSample(NamedTuple):
 state:int
 position:int
 label:str
 raw_position:int
 speed:float
 updated_ms:int
 elapsed_ms:int

def sample_clock(state,position,speed,updated,elapsed):
 assert position>=0 and math.isfinite(speed) and 0<=speed<=4,'BACKGROUND_BAD_POSITION_OR_SPEED'
 assert updated>0 and -50<=elapsed-updated<=300000,'BACKGROUND_BAD_SNAPSHOT_CLOCK'
 return position+round(max(0,elapsed-updated)*speed) if state==3 else position

def observed(sample):
 return None if sample is None else {'state':sample.state,'estimated_position_ms':sample.position,'raw_position_ms':sample.raw_position,'speed':sample.speed,'updated_ms':sample.updated_ms,'elapsed_ms':sample.elapsed_ms}
SWITCHES={'Off':False,'關':False,'关':False,'On':True,'開':True,'开':True}

def setting(old,package):
 old['start']();old['settings']();old['open_option']('player')
 old['wait'](lambda:old['focus']('SettingPlayerActivity'),'BACKGROUND_SETTINGS_OWNER',10)
 value=old['ident']('backgroundText',4).get('text','');assert value in SWITCHES,'BACKGROUND_SETTING_UNKNOWN'
 if SWITCHES[value]:
  node=old['ident']('background',4)
  if node.get('focused')=='true':old['key']('DPAD_CENTER')
  else:
   old['tap'](node)
   if old['ident']('backgroundText',4).get('text','')==value:
    assert old['ident']('background',4).get('focused')=='true','BACKGROUND_SETTING_FOCUS'
    old['key']('DPAD_CENTER')
 assert SWITCHES.get(old['ident']('backgroundText',4).get('text','')) is False,'BACKGROUND_OFF_NOT_SELECTED'
 old['key']('BACK');old['key']('BACK');old['wait'](lambda:old['focus']('HomeActivity'),'BACKGROUND_SETTING_HOME',10)
 return {'state':'PASS','value':False,'scope':'ordinary settings label read back OFF'}

def media(old,package):
 raw=old['shell']('dumpsys','media_session')
 assert 'MEDIA SESSION SERVICE' in raw,'BACKGROUND_MEDIA_DUMP'
 rows=[p for p in re.split(r'(?m)^\s*package=',raw)[1:] if p.splitlines() and p.splitlines()[0].strip()==package]
 if not rows:return None
 assert len(rows)==1,'BACKGROUND_AMBIGUOUS_SESSION'
 states=re.findall(r'(?m)^\s*state=PlaybackState \{state=(?:[A-Z_]+\()?(\d+)\)?,\s*position=(-?\d+)',rows[0])
 labels=re.findall(r'(?m)^[ \t]*metadata:[^\n]*description=([^\n]{1,256})',rows[0])
 assert len(states)==1 and len(labels)==1,'BACKGROUND_SESSION_UNPARSEABLE'
 timing=re.findall(r'(?m)^\s*state=PlaybackState \{[^\n]*?speed=([0-9.eE+-]+),\s*updated=([0-9]+)',rows[0])
 assert len(timing)==1,'BACKGROUND_SNAPSHOT_TIMING_MISSING'
 uptime=old['shell']('cat','/proc/uptime').split()
 assert len(uptime)==2 and re.fullmatch(r'[0-9]+\.[0-9]+',uptime[0]),'BACKGROUND_DEVICE_CLOCK'
 state,position=map(int,states[0]);speed=float(timing[0][0]);updated=int(timing[0][1]);elapsed=round(float(uptime[0])*1000)
 return MediaSample(state,sample_clock(state,position,speed,updated,elapsed),labels[0],position,speed,updated,elapsed)

def video_owner(old,package):
 raw=old['shell']('dumpsys','activity','activities')
 matches=re.findall(r'(?m)^\s*(?:mResumedActivity|ResumedActivity|topResumedActivity):\s*ActivityRecord\{([a-fA-F0-9]{1,16}) u0 '+re.escape(package)+r'/com\.fongmi\.android\.tv\.ui\.activity\.VideoActivity t([1-9][0-9]*)\}',raw)
 owners=set(matches)
 return next(iter(owners)) if len(owners)==1 and old['focus']('VideoActivity') else None


def progressing(first,second):
 return second is not None and first[0]==second[0]==3 and second[2]==first[2] and second[1]>first[1]+500

def run(old,package,case,picture):
 evidence=case['background_off']={'state':'STARTED','position_ms':[],'pause_samples':[],'return_samples':[]}

 pid=old['shell']('pidof',package);assert pid.isdecimal(),'BACKGROUND_PLAYER_PID'
 owner=video_owner(old,package);assert owner is not None,'BACKGROUND_VIDEO_OWNER'
 before=media(old,package);assert before is not None and before[0]==3 and before.raw_position>=3000,'BACKGROUND_PLAYING_BEFORE'
 evidence['position_ms'].append(before[1]);evidence['before_snapshot']=observed(before)
 resolved=old['shell']('cmd','package','resolve-activity','--brief','--user','0','-a','android.intent.action.MAIN','-c','android.intent.category.HOME')
 launchers=[line.strip().split('/')[0] for line in resolved.splitlines() if re.fullmatch(r'[A-Za-z][A-Za-z0-9_.]+/[A-Za-z.][A-Za-z0-9_.$]+',line.strip())]
 assert len(launchers)==1 and launchers[0]!=package,'BACKGROUND_LAUNCHER_UNRESOLVED'
 def launcher():
  rows=[line for line in old['shell']('dumpsys','window').splitlines() if line.lstrip().startswith('mCurrentFocus=')]
  return len(rows)==1 and (' u0 '+launchers[0]+'/') in rows[0]
 old['key']('HOME')
 old['wait'](launcher,'BACKGROUND_LAUNCHER_NOT_OBSERVED',10)
 def off():
  sample=media(old,package)
  evidence['pause_samples'].append(observed(sample))
  # Extrapolated PLAYING time is an estimate, not a newly published engine
  # position. Compare the paused engine position to the last actual position.
  return sample if sample is not None and sample[0]==2 and sample[2]==before[2] and sample.raw_position>=before.raw_position-600 else None
 paused=old['wait'](off,'BACKGROUND_OFF_NOT_PAUSED',15);time.sleep(2);held=off()
 assert launcher() and held is not None and abs(held[1]-paused[1])<600,'BACKGROUND_PAUSE_NOT_STABLE'
 evidence['position_ms'].extend([paused[1],held[1]]);evidence['held_snapshot']=observed(held)
 assert old['shell']('pidof',package)==pid,'BACKGROUND_PROCESS_CHANGED'
 result=old['shell']('am','start','-W','-a','android.intent.action.MAIN','-c','android.intent.category.LAUNCHER','-f','0x10200000','-n',package+'/com.fongmi.android.tv.ui.activity.HomeActivity',timeout=20)
 assert 'Status: ok' in result,'BACKGROUND_LAUNCHER_RETURN_REJECTED'
 old['wait'](lambda:video_owner(old,package)==owner,'BACKGROUND_ORIGINAL_VIDEO_NOT_RETURNED',15)
 def restored():
  sample=media(old,package)
  return sample if sample is not None and sample[0]==3 and sample[2]==before[2] and held[1]-1500<=sample[1]<=held[1]+12000 else None
 first=old['wait'](restored,'BACKGROUND_ORIGINAL_PROGRESS_NOT_RESTORED',15)
 evidence['position_ms'].append(first[1]);start=time.monotonic()
 def advanced():
  second=media(old,package)
  assert old['shell']('pidof',package)==pid and video_owner(old,package)==owner,'BACKGROUND_RETURN_OWNER_CHANGED'
  evidence['return_samples'].append({'elapsed_ms':round((time.monotonic()-start)*1000),'state':second[0] if second else None,'position':second[1] if second else None,'snapshot':observed(second),'same_item':second is not None and second[2]==first[2]})
  return second if progressing(first,second) else None
 second=old['wait'](advanced,'BACKGROUND_RETURN_NOT_PROGRESSING',12)
 evidence['position_ms'].append(second[1])
 # A ready MediaSession bit is insufficient: require actual fresh moving frames
 # after progress resumed, not merely black-to-first-frame replacement.
 early=picture('early');time.sleep(3);late=picture('late')
 end=media(old,package)
 same_process=old['shell']('pidof',package)==pid;same_owner=video_owner(old,package)==owner
 changed=sum(abs(a-b)>=12 for a,b in zip(early,late));evidence['changed_sample_bytes']=changed
 evidence['final_check']={'state':end[0] if end else None,'position':end[1] if end else None,'same_item':end is not None and end[2]==second[2],'same_process':same_process,'same_activity_task':same_owner,'snapshot':observed(end)}
 assert progressing(second,end) and same_process and same_owner,'BACKGROUND_RETURN_DID_NOT_STAY_PLAYING'
 assert changed>500,'BACKGROUND_RETURN_FRAMES_NOT_CHANGING'
 evidence.update(state='PASS',scope='ordinary setting OFF, same item paused/held, same process/activity task return and preserved progress; bounded 12-second observation requires snapshot-time/speed-derived session progress plus two later changing frames; raw and estimated positions are recorded separately; no Core or process death')
 print('TV598_BACKGROUND_OFF','PASS_PAUSE_HOLD_AND_SAME_ITEM_RETURN',flush=True)
