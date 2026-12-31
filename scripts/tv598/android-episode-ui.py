#!/usr/bin/env python3
"""Normal detail controls and explicit episode choice, no product test endpoint.

Keep the generated first episode paused while reading static UI trees. Reuse
historical exact geometry/order witnesses; only add a witnessed preview focus.
"""
import time

def preview_focus(vod,nodes,detail,package):
 if detail is None or detail.focus is not None:return detail
 focused=[n for n in nodes if n.get('package')==package and n.get('focused')=='true' and n.get('enabled')=='true']
 if len(focused)!=1:return detail
 node=focused[0]
 if node.get('resource-id')!=package+':id/video':return detail
 box=vod['bounds'](node)
 if box is None:return detail
 return vod['Detail'](detail.order,detail.direction,('video','',box),detail.shape)

def episode_label(sample,title,episode,episodes):
 if sample is None or sample.state!=3:return False
 fields=[f.strip() for f in sample.label.split(',')]
 return bool(fields) and fields[0]==title and set(fields[1:]).intersection(episodes)=={episode}

def run(old,vod,owner,journal,package,case,phase,media):
 owner.verify(old,'VOD_DETAIL_OWNER_CHANGED')
 first=media(old,package)
 assert episode_label(first,vod['SHOW'],vod['EPISODES'][0],vod['EPISODES']),'VOD_FIRST_EPISODE_TITLE'
 old['key']('MEDIA_PAUSE');old['wait'](lambda:old['media_state']()[0]==2,'VOD_NAV_PAUSE',10)
 # Static readback avoids an idle-based tree dump racing the video animation.
 # Preserve an already witnessed preview/control focus. TAB is only needed
 # when the touch-driven entry actually exposes no owned detail focus.
 evidence=case['episode_controls']={'state':'STARTED','changes':[],'focus_samples':[]}
 def inspect():
  owner.verify(old,'VOD_DETAIL_OWNER_CHANGED')
  nodes=old['ui']();detail=preview_focus(vod,nodes,vod['inspect_detail'](nodes),package)
  evidence['focus_samples'].append({'recognized':detail.focus if detail else None,'focused':[dict(n.attrib) for n in nodes if n.get('focused')=='true']})
  evidence['focus_samples']=evidence['focus_samples'][-12:]
  owner.verify(old,'VOD_DETAIL_OWNER_CHANGED')
  assert old['media_state']()[0]==2,'VOD_NAV_PAUSE_LOST'
  return detail
 def key(name):
  owner.verify(old,'VOD_DETAIL_OWNER_CHANGED');vod['dpad_key'](old,name,'VOD_DETAIL_KEY_ACK_UNAVAILABLE')
 navigation={**old,'key':key}
 start=old['wait'](inspect,'VOD_INITIAL_ORDER_UNAVAILABLE',12)
 if start.focus is None:
  old['key']('TAB');start=old['wait'](inspect,'VOD_INITIAL_ORDER_UNAVAILABLE',12)
 trial=vod['Rehearsal'](start)
 vod['prime_detail'](old,start,inspect,key,phase)
 for stage in ('PLAY_REVERSE','PLAY_FORWARD','SORT_REVERSE','SORT_FORWARD'):
  names={trial.last.direction} if stage.startswith('PLAY') else vod['SORT']
  prior,after=vod['choose_dpad'](navigation,inspect,'array',names);trial.authorize(prior,after)
  key('DPAD_CENTER')
  observed=old['wait'](lambda:((s:=inspect()) is not None and (s.direction,s.order)!=(trial.last.direction,trial.last.order) and s),'VOD_DETAIL_UNCHANGED',8)
  trial.accept(observed)
  assert inspect()==observed,'VOD_DETAIL_CHANGED_AFTER_ACTION'
  evidence['changes'].append({'action':stage,'order':list(observed.order),'direction':observed.direction});phase(stage)
 prior,after=vod['choose_dpad'](navigation,inspect,'episode',{vod['EPISODES'][1]});trial.authorize(prior,after)
 gate=time.monotonic();key('DPAD_CENTER')
 def playing():
  owner.verify(old,'VOD_DETAIL_OWNER_CHANGED');sample=media(old,package)
  return sample if journal.newly_started(vod['MEDIA'][1],gate) and episode_label(sample,vod['SHOW'],vod['EPISODES'][1],vod['EPISODES']) else None
 seen=old['wait'](playing,'VOD_EPISODE_TWO_NOT_PLAYING',35)
 evidence.update(state='PASS',selected_episode=vod['EPISODES'][1],media_path=vod['MEDIA'][1],position_ms=seen.position,
                 scope='four exact order/direction transitions, one ordinary remote episode activation, fresh MKV request and exact MediaSession episode title; frames measured separately')
 phase('EPISODE_TWO_PLAYING')
