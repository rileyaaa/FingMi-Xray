#!/usr/bin/env python3
"""Identity/coverage checks for a reviewed source index, never feature acceptance."""
from pathlib import Path
import hashlib,json,re
R=Path(__file__).resolve().parents[2]
index=json.loads((R/'tv/history/older-module-crosswalk.json').read_text())
d=json.loads((R/'tv/history/older-projection-review.json').read_text())
expected={(p['path'],section,r['path'],r['row_sha256'])for p in index['projection_inputs']for section,rows in p['sections'].items()for r in rows}
actual={(r['projection'],r['section'],r['path'],r['row_sha256'])for r in d['rows']}
assert len(d['rows'])==len(actual)==len(expected)==103 and actual==expected
features=set(re.findall(r'F-[A-Z][0-9]{2}',(R/'docs/FEATURE_PARITY.md').read_text()))
for name,g in d['groups'].items():
 assert g['decision'] and g['state'] and set(g['features'])<=features,name
 assert bool(g['current'])==(name!='mobile')
 for s in g['current']:
  p=R/s['path'];assert p.is_file() and not p.is_symlink()
  assert hashlib.sha256(p.read_bytes()).hexdigest()==s['sha256'],s['path']
 for e in g['evidence']:assert (R/e).is_file()
for r in d['rows']:
 assert r['group'] in d['groups']
 assert ('/mobile/'in r['path'])==(r['group']=='mobile')
assert sum(r['group']=='mobile'for r in d['rows'])==3
# The remaining unresolved findings may only be closed by a separate evidence-bearing review.
assert {n for n,g in d['groups'].items()if g['state'].startswith('OPEN_')}=={'recovery_home','source_admission'}
assert sum(d['groups'][r['group']]['state'].startswith('OPEN_')for r in d['rows'])==17
print('TV598_OLDER_PROJECTIONS 103_SOURCE_ROWS 17_OPEN_ROWS 3_MOBILE_EXCLUDED NOT_FUNCTIONAL_PARITY')
