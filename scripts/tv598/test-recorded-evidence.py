#!/usr/bin/env python3
"""Check exact-package persisted receipts; never transfer a historical pass."""
from pathlib import Path
import copy,json,re
R=Path(__file__).resolve().parents[2]
PACKAGE='com.fongmi.android.tv.tv598test'
ABIS={'armeabi-v7a','arm64-v8a'}
PASS_STATES={'PASS_EXACT_0940_RECEIPT_VERIFIED','PASS_EXACT_RECEIPT_VERIFIED'}

def passing(v):
 if isinstance(v,dict):
  assert 'failure' not in v and 'failure_observation' not in v
  if isinstance(v.get('state'),str):assert v['state']=='PASS'
  for w in v.values():passing(w)
 elif isinstance(v,list):
  for w in v:passing(w)

def check_receipt(lane,r,m,ledger):
 a=r['artifact'];manifest=r['apk_manifest'];receipt=r['receipt'];expected=ledger['apk_manifest']
 assert a['lane']==lane
 for key in ('run','artifact_id','artifact_size','artifact_sha256'):assert a[key]==m[key],(lane,key)
 assert re.fullmatch('[a-f0-9]{64}',a['artifact_sha256']) and a['artifact_size']>0
 assert manifest==expected,'RECEIPT_APK_IDENTITY_DIFFERS'
 assert manifest['source_commit']==receipt['source_commit']==ledger['product_source']
 assert manifest['package']==receipt['package']==PACKAGE
 assert len(manifest['apks'])==2 and {x['abi'] for x in manifest['apks']}==ABIS
 results=receipt['results'];assert results and all(x.get('cleanup') is True or x.get('test_app_cleanup') is True for x in results)
 passing(results)
 assert len({x['abi'] for x in results})==len(results)
 assert {x['abi'] for x in results}==({'armeabi-v7a'} if lane=='media9' else {'arm64-v8a'} if lane in ('catalog-ui','search-retry','storage-ui','home-recovery','wallpaper-ui') else ABIS)
 if lane in ('subtitle-ui','subtitle-resume-ui') or 'menu_driver' in receipt:assert receipt['menu_driver_cleanup'] is True
 if lane=='external-return-ui':assert receipt['caller_cleanup'] is True
 if lane=='live-library-ui':assert receipt['live_driver_cleanup'] is True
 if lane=='buttons-ui':
  assert receipt['mode']=='buttons-ui' and receipt['menu_driver_cleanup'] is True
  wanted=['ADDED_EXACT_COMMAND','MANAGER_REOPEN_PRESERVED','SAVED_FORM_EXACT','BUTTON_RESUMES_WITH_PROGRESS','BUTTON_PAUSES_STABLY','NORMAL_DELETE','DELETE_REOPEN_ABSENT']
  for result in results:
   assert [c['engine_setting'] for c in result['cases']]==['EXO','MPV']
   for case in result['cases']:
    assert case['kind']=='MP4' and case['state']=='PASS'
    b=case['buttons_ui'];assert b['state']=='PASS' and b['checks']==wanted and b['accepted_command']=='cycle pause'
    first,second=b['played_position_ms'];assert second>first+700 and b['resume_changed_sample_bytes']>500 and b['status_forward_cleanup'] is True

 if lane=='dlna-ui':
  assert receipt['helper_cleanup'] is True
  wanted=['ORDINARY_SSDP_AND_DEVICE_DESCRIPTION','SOAP_CAST_ACTIVITY_AND_MEDIA_REQUEST','CAST_ADVANCING_PICTURES_AND_TIME','PAUSE_AND_TRUE_POSITION_REPORT','SOAP_SEEK_ACTUAL_PLAYER','VOLUME_MUTE_AND_TV_KEY_READBACK','SOAP_RESUME_ADVANCES','SAME_URL_NEW_SELECTION_PLAYABLE','DIFFERENT_URL_REPLACEMENT_PLAYABLE','STOP_AND_NORMAL_RETURN_HOME']
  for result in results:
   assert result['reverse_cleanup'] is True and [c['engine_setting'] for c in result['cases']]==['EXO','MPV']
   for case in result['cases']:
    d=case['dlna'];assert d['state']=='PASS' and d['checks']==wanted and d['changed_sample_bytes']>500
    first,second=d['initial_session_samples'];assert first[0]==second[0]==3 and second[1]>first[1]+1000
    high,before,after=d['volume_observations'];assert high==100 and abs(before-40)<=7 and 0<=after<before
    assert d['description_url'].startswith('http://10.0.2.15:')

 if lane=='catchup-ui':
  wanted=['PAST_PROGRAMME_EXACT_REQUEST','ORIGINAL_QUERY_AND_MIXED_TOKENS_PRESERVED','REPLAY_ADVANCES_WITH_FRAMES','CURRENT_PROGRAMME_RETURNS_TO_ORIGINAL_URL','LIVE_RETURN_ADVANCES_WITH_FRAMES']
  for result in results:
   assert [c['engine_setting'] for c in result['cases']]==['EXO','MPV']
   for case in result['cases']:
    cu=case['catchup_ui'];assert cu['checks']==wanted and cu['state']=='PASS' and cu['forward_cleanup'] is True
    exp=cu['expanded_template'];assert exp['end_seconds']-exp['start_seconds']==exp['duration_seconds']==900
    base='/clip1.mp4?keep=fixture1%26value';assert cu['current']['path']==base
    assert cu['past']['path']==base+f"&start={exp['start_seconds']}&end={exp['end_seconds']}&duration=900&utc={exp['utc_start']}"
    for name in ('past','current'):
     proof=cu[name];first,second=proof['position_ms'];assert second>first+700 and proof['changed_sample_bytes']>500 and proof['same_playback_key'] is True

 if lane=='remote-ui':
  assert receipt['mode']=='remote-ui'
  wanted=['PAUSED_STATUS_MATCHES_ANDROID','PLAY_ADVANCES','PAUSE_STABLE','SEEK_MATCHES_ANDROID','SPEED_SET_AND_RESET','WRONG_KEY_REJECTED','NEW_ITEM_HAS_NEW_KEY','RETIRED_KEY_CANNOT_CHANGE_NEW_ITEM','CURRENT_KEY_STILL_WORKS']
  for result in results:
   assert [c['engine_setting'] for c in result['cases']]==['EXO','MPV']
   for case in result['cases']:
    assert case['kind']=='MP4' and case['state']=='PASS'
    remote=case['remote_ui'];assert remote['checks']==wanted and remote['state']=='PASS' and remote['forward_cleanup'] is True and remote['resume_changed_sample_bytes']>500
    for key in ('played_position_ms','new_item_position_ms'):
     first,second=remote[key];assert second>first+700

def check_ledger(path):
 ledger=json.loads(path.read_text());source=ledger['product_source']
 assert re.fullmatch('[a-f0-9]{40}',source)
 assert ledger['artifact']['source_commit']==ledger['apk_manifest']['source_commit']==source
 assert ledger['apk_manifest']['package']==PACKAGE
 relative=Path(ledger['evidence_directory']);assert not relative.is_absolute() and '..' not in relative.parts
 root=R/relative;assert root.resolve().parent==(R/'tv/evidence').resolve() and not root.is_symlink()
 items={k:v for k,v in ledger['lanes'].items() if v['state'] in PASS_STATES}
 if ledger.get('keyboard',{}).get('state')=='PASS':items['keyboard']=ledger['keyboard']
 files={p.stem:p for p in root.glob('*.json')};assert set(files)==set(items),'RECORDED_RECEIPTS_AND_LEDGER_DIVERGE'
 for lane,p in files.items():
  assert not p.is_symlink();check_receipt(lane,json.loads(p.read_text()),items[lane],ledger)
 return ledger,len(files)

def main():
 paths=sorted((R/'tv/history').glob('regression-*-closed.json'))+[R/'tv/current-candidate-regression.json']
 roots=set();sources=set();count=0;current=0
 for p in paths:
  ledger,n=check_ledger(p)
  assert ledger['evidence_directory'] not in roots and ledger['product_source'] not in sources,'CANDIDATE_IDENTITY_REUSED'
  roots.add(ledger['evidence_directory']);sources.add(ledger['product_source']);count+=n
  if p.name=='current-candidate-regression.json':current=n
 # Negative controls mutate one recorded full receipt, never a real result.
 history=json.loads(paths[0].read_text());root=R/history['evidence_directory']
 samples=list(root.glob('*.json'))
 if samples:
  original=json.loads(samples[0].read_text());lane=original['artifact']['lane'];m=history['keyboard'] if lane=='keyboard' else history['lanes'][lane]
  mutations=[lambda r:r['receipt'].__setitem__('source_commit','0'*40),lambda r:r['apk_manifest']['apks'][0].__setitem__('sha256','0'*64),lambda r:r['receipt']['results'][0].__setitem__('failure','NEGATIVE_CONTROL'),lambda r:r['receipt'].__setitem__('results',[]),lambda r:r['artifact'].__setitem__('run',-1)]
  for mutation in mutations:
   bad=copy.deepcopy(original);mutation(bad)
   try:check_receipt(lane,bad,m,history)
   except AssertionError:pass
   else:raise AssertionError('TAMPERED_RECEIPT_ACCEPTED')
 print('TV598_RECORDED_REAL_RECEIPTS',count,'historical+current;',current,'current; five wrong-identity/failure controls rejected; not a new Android run')
if __name__=='__main__':main()
