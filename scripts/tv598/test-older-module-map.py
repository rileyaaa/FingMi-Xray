#!/usr/bin/env python3
"""Check exact source-map identities and store-process boundaries, not runtime."""
from pathlib import Path
import hashlib,json,re,subprocess,sys,xml.etree.ElementTree as ET
R=Path(__file__).resolve().parents[2]
d=json.loads((R/'tv/history/older-module-crosswalk.json').read_text())
sha=lambda b:hashlib.sha256(b).hexdigest()
rows=d['module_inputs'];assert len(rows)==d['historical_module_input_count']==70
assert len({(r['commit'],r['path'])for r in rows})==70
for generation in ('563','590'):
 part=[r for r in rows if r['generation']==generation]
 assert len(part)==(32 if generation=='563' else 38)
 for r in part:assert r['group'] in d['groups'] and re.fullmatch('[a-f0-9]{64}',r['sha256'])
for g in d['groups'].values():
 assert g['features'] and g['decision'] and g['current']
 for row in g['current']:assert sha((R/'tv/overrides'/row['path']).read_bytes())==row['sha256'],row['path']
callers=[]
for p in (R/'tv/overrides/app/src').rglob('*.java'):
 if 'new TvXrayStore(' in p.read_text():callers.append(p.name)
assert set(callers)=={'TvXraySettings.java','TvPlaybackPipe.java'},'SAVED_STORE_PROCESS_CALLERS_CHANGED'
A='{http://schemas.android.com/apk/res/android}'
tree=ET.fromstring((R/'tv/overrides/app/src/leanback/AndroidManifest.xml').read_bytes())
for name,process in [('TvXrayService','xray'),('TvDraftVerifier','draft'),('TvLatencyService','latency')]:
 services=[n for n in tree.iter('service')if n.get(A+'name')=='com.fingmi593.tv.'+name]
 assert len(services)==1 and services[0].get(A+'exported')=='false' and services[0].get(A+'process')==':fingmi_'+process
for p in d['projection_inputs']:
 for rows2 in p['sections'].values():
  assert len({r['path']for r in rows2})==len(rows2)
  for row in rows2:assert ('/mobile/'in row['path'])==(row['scope']=='MOBILE_READONLY_NOT_IMPORTED')
if sys.argv[1:]:
 assert sys.argv[1:]==['--historical']
 for ref in sorted({r['commit']for r in rows}):
  actual=set(subprocess.check_output(['git','ls-tree','-r','--name-only',ref,'xray','tv-recovery'],cwd=R,text=True).splitlines())
  actual={p for p in actual if '/src/main/'in p and p.endswith(('.java','.aidl','.xml'))}
  expected={r['path']for r in rows if r['commit']==ref};assert actual==expected
 for row in rows:
  assert sha(subprocess.check_output(['git','show',row['commit']+':'+row['path']],cwd=R))==row['sha256']
 ref=next(r['commit']for r in rows if r['generation']=='590')
 for row in d['projection_inputs']:assert sha(subprocess.check_output(['git','show',ref+':'+row['path']],cwd=R))==row['sha256']
print('TV598_OLDER_MODULE_MAP',len(rows),'INPUTS_9_CONTRACT_GROUPS_SOURCE_ONLY_NOT_RUNTIME')
