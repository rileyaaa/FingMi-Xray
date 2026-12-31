#!/usr/bin/env python3
"""Verify recorded exact-pair native receipts, not a new Android execution."""
from pathlib import Path
import copy,json,re
R=Path(__file__).resolve().parents[2]
def validate(h,m):
 r=h['receipt'];assert h['apk_manifest']==m and r['product_source']==m['source_commit']
 assert len(r['controls'])==4 and all(x['state']=='PASS_INIT_ONLY'and x['cleanup']is True for x in r['controls'])
 assert r['ui_driver']['package']=='org.fingmi.tv598mumulivecontrols'and r['ui_driver_cleanup']is True
 assert len(r['original_tv'])==2 and {x['abi']for x in r['original_tv']}=={x['abi']for x in m['apks']}
 count=0
 for t in r['original_tv']:
  expected=next(x for x in m['apks']if x['abi']==t['abi']);assert all(t[k]==expected[k]for k in expected)and t['cleanup']is True
  assert t['state']=='PASS_ORIGINAL_OWNED_PROXY_ONLY'and t['entry']=='PASS_NORMAL_HOME_SETTINGS'
  for label,direct in [('live_proxy',False),('direct_key_control',True)]:
   suite=t[label];assert suite['state']=='PASS'and[c['engine']for c in suite['cases']]==['EXO','MPV']
   for c in suite['cases']:
    assert c['state']=='PASS'and c['normal_exit']=='PASS'and c['cleanup']is True
    assert [s['number']for s in c['stations']]==['0','1','2']and len(c['worker_checks'])==3
    for i,(s,w)in enumerate(zip(c['stations'],c['worker_checks'])):
     assert s['state']=='PASS_MEDIA_ROUTE_ONLY'and s['position_ms'][1]>s['position_ms'][0]+1000 and s['changed_sample_bytes']>500
     assert w['state']=='PASS'and w['station']==str(i)and w['owned_core_active']==(not direct and i!=2)
     assert s['route']==('owned-vless-node'if not direct and i!=2 else'direct-loopback')
    u=c['visible_control'];assert u['state']=='PASS';a,b=u['pause_samples'];x,y=u['resume_samples']
    assert a[:2]==b[:2]==['2',2]and abs(a[2]-b[2])<600
    assert x[:2]==y[:2]==['2',3]and y[2]>x[2]+700
    assert c['system_media_pause_key']['state']=='NOT_OBSERVED_PAUSED','DO_NOT_REWRITE_SEPARATE_VENDOR_KEY_FAILURE'
    assert [x['operation']for x in c['ordinary_ui_actions']]==['pause','play']
    assert len(c['captures'])==6 and all(re.fullmatch('[a-f0-9]{64}',x['sha256'])for x in c['captures'])
    count+=1
   if not direct:
    by_pid={}
    for o in suite['core_observations']:
     by_pid.setdefault(o['pid'],[]).append(o);assert all(x['suspended']==0 for x in o['managed_threads']['core_threads'])
     assert sum(x['status']!=0 for x in o['managed_threads']['core_threads'])in(0,1)
    assert by_pid
    for seq in by_pid.values():
     assert any(o['service']and len(o['workers'])==1 for o in seq)
     assert not seq[-1]['service']and not seq[-1]['workers']
 keys=['vbs','configured','running','antivirus','realtime','serviceEnabled','tamperProtected','mode'];security=h['security'];samples=[{k:security[name][k]for k in keys}for name in ['securityBefore','securityAfterInstall','securityAfterEngine','securityAfterCleanup']]
 assert all(x==samples[0]for x in samples)and security['cleanupRequested']is True
 assert count==8
 return count

def main():
 m=json.loads((R/'tv/current-candidate-regression.json').read_text())['apk_manifest'];h=json.loads((R/'tv/history/mumu-android12-native-seventeenth.json').read_text());assert validate(h,m)==8
 mutations=[lambda x:x['receipt']['original_tv'][0].update(sha256='0'*64),lambda x:x['receipt']['original_tv'][0]['live_proxy']['cases'].pop(),lambda x:x['receipt'].update(ui_driver_cleanup=False),lambda x:x['receipt']['original_tv'][0]['live_proxy']['cases'][0]['worker_checks'][2].update(owned_core_active=True),lambda x:x['receipt']['original_tv'][0]['live_proxy']['cases'][0]['visible_control']['pause_samples'][1].__setitem__(2,999999),lambda x:x['receipt']['original_tv'][0]['live_proxy']['cases'][0]['system_media_pause_key'].update(state='PAUSED')]
 for mutate in mutations:
  bad=copy.deepcopy(h);mutate(bad)
  try:validate(bad,m)
  except (AssertionError,KeyError,IndexError):pass
  else:raise AssertionError('MUTATED_NATIVE_RECEIPT_ACCEPTED')
 print('TV598_RECORDED_NATIVE_CURRENT 8 original-pair proxy/direct cases;6 wrong-identity/missing/cleanup/worker/pause/key-rewrite controls rejected; not new Android run')
if __name__=='__main__':main()
