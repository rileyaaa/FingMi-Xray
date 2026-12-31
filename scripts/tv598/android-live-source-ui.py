#!/usr/bin/env python3
"""Normal invalid live-source submission must retain the proven live catalog.
Only locally authored sources, no database read/write or product callbacks.
"""
import re,time

def rejected_sources():
 return {'/empty-body.txt':b'', '/truncated-list.m3u':b'#EXTM3U\n#EXTINF:-1,Unfinished\n', '/malformed.json':b'{"lives": [', '/bad-http.txt':b'owned synthetic unavailable'}

def window(old,package):
 rows=[x for x in old['shell']('dumpsys','window').splitlines() if x.lstrip().startswith('mCurrentFocus=')]
 if len(rows)!=1:return None
 m=re.search(r'mCurrentFocus=Window\{([a-fA-F0-9]{1,16}) u0 '+re.escape(package)+r'/',rows[0])
 return m[1] if m else None

def run(old,a,package,server,origin,case,phase,images,picture):
 evidence=case['live_source']={'state':'STARTED','attempts':[],'scope':'four ordinary invalid source submissions, completed HTTP responses and return to the original settings window, unchanged source URL, cold reopen of correct prior channel with real request/frames/progress; not late-callback, protected source, plugin or proxy acceptance'}
 old['exit_player'](a.abi,'BEFORE_INVALID_LIVE_SOURCE')
 for index,(path,body) in enumerate(rejected_sources().items()):
  row={'path':path,'state':'STARTED'};evidence['attempts'].append(row)
  old['settings']();assert old['focus']('SettingActivity'),'LIVE_SOURCE_SETTINGS_OWNER'
  base=window(old,package);assert base is not None,'LIVE_SOURCE_SETTINGS_WINDOW'
  old['open_option']('live');entry=old['playlist_entry']('REJECT_SOURCE_INPUT')
  previous=entry.get('text','');assert previous==origin+'/live.m3u','LIVE_SOURCE_PREVIOUS_SELECTION'
  old['tap'](entry);old['key']('MOVE_END',*(['DEL']*len(previous)))
  old['shell']('input','text','h');old['shell']('input','text',origin[7:]+path)
  assert old['playlist_entry']('REJECT_SOURCE_INPUT').get('text')==origin+path,'LIVE_SOURCE_TYPED_URL'
  old['open_option']('positive')
  old['wait'](lambda:path in server.rejected_bodies,'LIVE_SOURCE_REAL_RESPONSE',20)
  # Never cancel an in-flight load and mistake that for validation failure.
  old['wait'](lambda:old['focus']('SettingActivity') and window(old,package)==base,'LIVE_SOURCE_COMPLETION_WINDOW',25)
  old['open_option']('live');assert old['playlist_entry']('RETAINED_SOURCE').get('text')==previous,'LIVE_SOURCE_INVALID_REPLACED_ACTIVE_URL'
  old['key']('BACK');old['key']('BACK');old['wait'](lambda:old['focus']('HomeActivity'),'LIVE_SOURCE_HOME',12)
  old['shell']('am','force-stop',package);old['start']();server.hits.clear();old['home_item'](('Live','直播'))
  def playing():
   state=old['d07_session']()
   return old['focus']('LiveActivity') and state is not None and state[:2]==('1',3) and '/clip1.mp4' in server.hits
  old['wait'](playing,'LIVE_SOURCE_COLD_RETAINED_CHANNEL',35)
  time.sleep(7);first=old['d07_session']();p=picture(a.sdk,images,'rejected-'+str(index)+'-early');time.sleep(3)
  last=old['d07_session']();q=picture(a.sdk,images,'rejected-'+str(index)+'-late')
  changed=sum(abs(x-y)>=12 for x,y in zip(p,q));assert first is not None and last is not None and first[:2]==last[:2]==('1',3) and last[2]>first[2]+1000 and changed>500,'LIVE_SOURCE_COLD_REAL_PLAYBACK'
  row.update(state='PASS',http_status=503 if path=='/bad-http.txt' else 200,response_bytes=len(body),unchanged_selection=True,cold_channel='Fixture1',positions_ms=[first[2],last[2]],changed_sample_bytes=changed)
  phase('REJECTED_SOURCE_RETAINED_COLD_PLAYBACK')
  if index<len(rejected_sources())-1:old['exit_player'](a.abi,'REJECTED_LIVE_SOURCE_'+str(index))
 # A rejecting loader must also accept a later good replacement; retention alone
 # could hide an implementation which simply refuses every source change.
 old['exit_player'](a.abi,'BEFORE_VALID_LIVE_REPLACEMENT')
 server.files['/replacement.mp4']=server.files['/clip0.mp4']
 server.files['/replacement.m3u']=('#EXTM3U\n#EXTINF:-1 group-title="Replacement",Fixture0\n'+origin+'/replacement.mp4\n').encode()
 for path,wanted,accepted in [('/replacement.m3u',origin+'/replacement.m3u',True),('/bad-http.txt',origin+'/replacement.m3u',False)]:
  row={'path':path,'state':'STARTED','expected_acceptance':accepted};evidence.setdefault('replacement_attempts',[]).append(row)
  old['settings']();assert old['focus']('SettingActivity'),'LIVE_REPLACEMENT_SETTINGS_OWNER'
  base=window(old,package);assert base is not None,'LIVE_REPLACEMENT_SETTINGS_WINDOW'
  old['open_option']('live');entry=old['playlist_entry']('VALID_SOURCE_INPUT')
  previous=entry.get('text','');assert previous==(origin+'/live.m3u' if accepted else wanted),'LIVE_REPLACEMENT_PRIOR_URL'
  old['tap'](entry);old['key']('MOVE_END',*(['DEL']*len(previous)))
  old['shell']('input','text','h');old['shell']('input','text',origin[7:]+path)
  assert old['playlist_entry']('VALID_SOURCE_INPUT').get('text')==origin+path,'LIVE_REPLACEMENT_TYPED_URL'
  server.hits.clear();server.guide_bodies.discard(path);server.rejected_bodies.discard(path)
  old['open_option']('positive')
  old['wait'](lambda:path in (server.guide_bodies if accepted else server.rejected_bodies),'LIVE_REPLACEMENT_COMPLETED_HTTP',20)
  old['wait'](lambda:old['focus']('SettingActivity') and window(old,package)==base,'LIVE_REPLACEMENT_COMPLETION_WINDOW',25)
  old['open_option']('live');assert old['playlist_entry']('NEW_RETAINED_SOURCE').get('text')==wanted,'LIVE_REPLACEMENT_SELECTION_WRONG'
  old['key']('BACK');old['key']('BACK');old['wait'](lambda:old['focus']('HomeActivity'),'LIVE_REPLACEMENT_HOME',12)
  old['shell']('am','force-stop',package);old['start']();server.hits.clear();old['home_item'](('Live','直播'))
  def replacement_playing():
   sample=old['d07_session']()
   return old['focus']('LiveActivity') and sample is not None and sample[:2]==('0',3) and '/replacement.mp4' in server.hits
  old['wait'](replacement_playing,'LIVE_REPLACEMENT_COLD_PLAYBACK',35)
  time.sleep(7);first=old['d07_session']();a0=picture(a.sdk,images,'replacement-'+str(accepted)+'-early');time.sleep(3)
  last=old['d07_session']();b0=picture(a.sdk,images,'replacement-'+str(accepted)+'-late')
  changed=sum(abs(x-y)>=12 for x,y in zip(a0,b0));assert first is not None and last is not None and first[:2]==last[:2]==('0',3) and last[2]>first[2]+1000 and changed>500,'LIVE_REPLACEMENT_REAL_PLAYBACK'
  assert not ({'/clip0.mp4','/clip1.mp4'} & server.hits),'LIVE_REPLACEMENT_OLD_MEDIA_REQUEST'
  row.update(state='PASS',selection_matches=True,cold_channel='Fixture0',fresh_media_path='/replacement.mp4',old_media_paths_absent=True,positions_ms=[first[2],last[2]],changed_sample_bytes=changed)
  phase('VALID_SOURCE_REPLACED_COLD_PLAYBACK' if accepted else 'NEW_SOURCE_SURVIVES_NEXT_REJECTION')
  if accepted:old['exit_player'](a.abi,'BEFORE_REPLACEMENT_SOURCE_REJECTION')
 evidence['scope']+='; additionally later valid replacement is accepted/cold played from its distinct media URL and survives a subsequent real HTTP503 rejection'
 evidence['state']='PASS';return evidence
