#!/usr/bin/env python3
"""Check durable release receipts, not a new Android or signing operation."""
from pathlib import Path
import json
R=Path(__file__).resolve().parents[2]/'tv/release-evidence/9e219d2';m=json.loads((R/'release.json').read_text());p=m['publication'];f=m['formal_apk_manifest'];assert p['state']=='PUBLISHED_AND_BOTH_APKS_REDOWNLOADED_VERIFIED'and m['public_anonymous_download_both_verified']and p['release_id']==505524896 and p['retained_560'];assert p['apks']==f['apks'] and m['source_commit']==f['source_commit']==p['source_commit'];assert f['versionName']=='v5.9.8-xray.1'and f['versionCode']==598001 and f['package']=='com.fongmi.android.tv'
assert {x['abi']for x in f['apks']}=={'arm64-v8a','armeabi-v7a'}and all(x['signer_sha256']=='ee334ac47b9c7cb99dddf5bab39afb051918769472f52a274b4f1883c262dd4a'for x in f['apks'])
assert m['retained_560']['state']=='560_EXACT_PUBLIC_APKS_DOWNLOADED_AND_VERIFIED'and m['retained_560']['release_id']==378882577
for name in ('production-media','production-settings','candidate-optical','candidate-media','candidate-subtitle','candidate-live','candidate-settings'):
 d=json.loads((R/(name+'.json')).read_text());a=d['apk_manifest'];r=d['receipt'];assert a==(f if name.startswith('production')else m['unified_test_pair_manifest'])and r['source_commit']==m['source_commit']and r['package']==a['package'];assert {x['abi']for x in r['results']}=={'arm64-v8a','armeabi-v7a'}
 for x in r['results']:
  assert not x.get('failure')
  if 'settings'in name:assert x['entry']=='PASS'and x['settings_ui']=='PASS'and x['test_app_cleanup']is True and len(x['settings_ui_cases'])==5 and all(c['state']=='PASS'for c in x['settings_ui_cases'])
  else:assert x['cleanup']is True and len(x['cases'])==(6 if 'media'in name else 2)and all(c['state']=='PASS'for c in x['cases'])
print('TV598_FORMAL_RECORDED_EXACT_SIGNED_PAIR_PUBLIC_DOWNLOAD_AND_SEPARATE_TEST_PAIR verified; not a new Android run')
