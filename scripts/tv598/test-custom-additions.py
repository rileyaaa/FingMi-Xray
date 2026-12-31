#!/usr/bin/env python3
"""Check the exact added-file feature crosswalk, not Android functionality."""
from pathlib import Path
import hashlib,json,re
R=Path(__file__).resolve().parents[2]
inv=json.loads((R/'migration/tv598/inventory.json').read_text())
expected={r['path']:r for r in inv['tv_candidate_rows'] if r['state']=='CUSTOM_ADDITION'}
review=json.loads((R/'tv/history/custom-addition-review.json').read_text())
features=set(re.findall(r'^\| (F-[A-Z][0-9]+) \|',(R/'docs/FEATURE_PARITY.md').read_text(),re.M))
assert len(expected)==review['count']==len(review['rows'])==87
assert review['state']=='ALL_87_ADDITIONS_FEATURE_MAPPED_SOURCE_FINGERPRINTED_NOT_FULL_RUNTIME_PARITY'
assert {r['path'] for r in review['rows']}==set(expected)
roles={}
for row in review['rows']:
 p=row['path'];old=expected[p]
 assert old['base'] is None and old['upstream_598'] is None,p
 assert row['custom593_blob']==old['previous_tv'],p
 current=R/'tv/overrides'/p
 if not current.exists():current=R/p
 assert hashlib.sha256(current.read_bytes()).hexdigest()==row['current_sha256'],p
 assert row['features'] and set(row['features'])<=features,p
 assert len(row['decision'])>50 and len(row['implementation'])>50,p
 assert row['level']=='EXPLICIT_FEATURE_MAPPING_AND_SOURCE_RETENTION_NOT_BLANKET_ANDROID_ACCEPTANCE'
 roles[row['role']]=roles.get(row['role'],0)+1
assert roles==review['role_counts']
print('TV598_CUSTOM_ADDITIONS 87 SOURCE_FEATURE_MAPPINGS_CURRENT_NOT_FUNCTIONAL_TESTS')
