#!/usr/bin/env python3
"""Account for 124 exact custom-diff decisions; not 124 runtime tests."""
from pathlib import Path
import hashlib,json,re
R=Path(__file__).resolve().parents[2]
inv=json.loads((R/'migration/tv598/inventory.json').read_text())
expected={r['path']:r for r in inv['tv_candidate_rows'] if r['state']=='UPSTREAM_UNCHANGED'}
review=json.loads((R/'tv/history/unchanged-upstream-review.json').read_text())
features=set(re.findall(r'^\| (F-[A-Z][0-9]+) \|',(R/'docs/FEATURE_PARITY.md').read_text(),re.M))
assert len(expected)==124 and review['reviewed_count']==review['expected_count']==124
assert review['state']=='EXACT_CUSTOM_DIFF_SEMANTIC_REVIEW_COMPLETE_NOT_RUNTIME_ACCEPTANCE'
assert not review['remaining_paths'] and len(review['rows'])==124
assert {r['path']for r in review['rows']}==set(expected)
for row in review['rows']:
 path=row['path'];old=expected[path]
 assert row['official593_and_598_blob']==old['base']==old['upstream_598']
 assert row['custom593_blob']==old['previous_tv']
 current=R/'tv/overrides'/path
 if not current.exists():current=R/path
 assert hashlib.sha256(current.read_bytes()).hexdigest()==row['current_sha256'],path
 assert re.fullmatch('[a-f0-9]{64}',row['historical_diff_sha256'])
 assert row['features'] and set(row['features'])<=features and len(row['decision'])>50,path
 assert row['level'] in ('EXACT_CUSTOM_DIFF_REVIEWED_CURRENT_SOURCE_COMPILED_NOT_BLANKET_ANDROID_PASS','EXACT_CUSTOM_DIFF_REVIEWED_CURRENT_SOURCE_PENDING_BUILD_NOT_ANDROID_PASS')
print('TV598_UNCHANGED_REVIEW 124 EXACT_DIFF_DECISIONS_CURRENT_NOT_FUNCTIONAL_ASSERTIONS')
