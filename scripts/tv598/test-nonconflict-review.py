#!/usr/bin/env python3
"""Freshness/completeness of the 34 reviewed auto-merges, not functional tests."""
from pathlib import Path
import hashlib,json
R=Path(__file__).resolve().parents[2]
inv=json.loads((R/'migration/tv598/inventory.json').read_text())
expected={r['path']:r for r in inv['tv_candidate_rows'] if r['state']=='THREE_WAY_CLEAN_REQUIRES_REVIEW'}
review=json.loads((R/'tv/history/nonconflict-review.json').read_text())
port=json.loads((R/'tv/port-status.json').read_text())
assert len(expected)==34 and len(review['rows'])==34
assert {r['path']for r in review['rows']}==set(expected)
for row in review['rows']:
 path=row['path'];original=expected[path]
 assert row['official593_blob']==original['base'] and row['custom593_blob']==original['previous_tv'] and row['official598_blob']==original['upstream_598']
 current=R/'tv/overrides'/path
 if not current.exists():current=R/path
 assert hashlib.sha256(current.read_bytes()).hexdigest()==row['current_sha256'],path
 assert row['decision']==port['reviewed_resolutions'][path]['reason']
 assert row['level']=='SOURCE_REVIEWED_AND_COMPILED_NOT_BLANKET_ANDROID_PASS'
print('TV598_NONCONFLICT_REVIEW 34 SOURCE_FINGERPRINTS_CURRENT_NOT_FUNCTIONAL_ASSERTIONS')
