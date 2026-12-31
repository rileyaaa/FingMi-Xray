#!/usr/bin/env python3
"""Let an authored first episode finish, with no next/seek/playback injection."""
from pathlib import Path
import runpy,time
B=runpy.run_path(str(Path(__file__).with_name('android-background-ui.py')))
E=runpy.run_path(str(Path(__file__).with_name('android-episode-ui.py')))

def run(old,a,owner,vod,journal,package,case,phase):
 owner.verify(old,'AUTONEXT_INITIAL_OWNER')
 first=B['media'](old,package)
 assert E['episode_label'](first,vod['SHOW'],vod['EPISODES'][0],vod['EPISODES']),'AUTONEXT_INITIAL_ITEM'
 pid=old['shell']('pidof',package)
 evidence=case['automatic_next']={'state':'STARTED','first_positions_ms':[first.position],'scope':'one normal unmodified 60-second first episode reaches its end, then correct second episode actually plays; no injected seek, fake completion callback or explicit next key'}
 case['automatic_next']=evidence
 deadline=time.monotonic()+100;next_sample=None
 while time.monotonic()<deadline:
  owner.verify(old,'AUTONEXT_DETAIL_OWNER');assert old['shell']('pidof',package)==pid,'AUTONEXT_PROCESS_CHANGED'
  current=B['media'](old,package)
  if E['episode_label'](current,vod['SHOW'],vod['EPISODES'][1],vod['EPISODES']):
   next_sample=current;break
  if E['episode_label'](current,vod['SHOW'],vod['EPISODES'][0],vod['EPISODES']):evidence['first_positions_ms'].append(current.position)
  time.sleep(1.5)
 assert next_sample is not None and max(evidence['first_positions_ms'])>=55000,'AUTONEXT_END_TO_SECOND_NOT_WITNESSED'
 assert journal.has(vod['MEDIA'][1]),'AUTONEXT_SECOND_MEDIA_NOT_REQUESTED'
 evidence.update(state='PASS',second_position_ms=next_sample.position,second_path=vod['MEDIA'][1],same_pid=True)
 phase('NATURAL_END_ADVANCED_TO_CORRECT_SECOND')
