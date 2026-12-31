#!/usr/bin/env python3
"""Account for actual TV inputs, not semantic parity or Android validation."""
import hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def digest(raw):return hashlib.sha256(raw).hexdigest()
def blob(raw):return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw,usedforsecurity=False).hexdigest()
def inventory():
 source=ROOT/'migration/tv598/inventory.json';raw=source.read_bytes();data=json.loads(raw)
 deleted=set((ROOT/'tv/deletions.txt').read_text().splitlines())
 expected={'app/src/leanback/java/com/fongmi/android/tv/bean/Cache.java','app/src/main/java/com/fongmi/android/tv/player/mpv/MpvSabrSource.java'}
 assert deleted==expected,'DELETION_SCOPE_CHANGED'
 rows=[];counts={}
 for old in data['tv_candidate_rows']:
  path=old['path'];assert '/mobile/' not in path
  if path in deleted:
   assert old['previous_tv'] is None,'CUSTOM_INPUT_UNEXPLAINED_DELETION'
   row={'path':path,'handling':'INTENTIONAL_CUSTOM_DELETION_RETAINED','prior_tv_blob':None,'current_sha256':None}
  else:
   current=ROOT/'tv/overrides'/path
   if not current.exists():current=ROOT/path
   assert current.is_file() and not current.is_symlink(),('TV_INPUT_MISSING',path)
   body=current.read_bytes()
   handling='IDENTICAL_TO_593_CUSTOM_INPUT' if blob(body)==old['previous_tv'] else 'ADAPTED_INPUT_REQUIRES_SEMANTIC_EVIDENCE'
   row={'path':path,'handling':handling,'prior_tv_blob':old['previous_tv'],'current_sha256':digest(body)}
  counts[row['handling']]=counts.get(row['handling'],0)+1;rows.append(row)
 assert len(rows)==len({r['path'] for r in rows})==315
 return {'state':'ALL_593_CANDIDATE_INPUTS_ACCOUNTED_NOT_FULL_FUNCTIONAL_PARITY','inventory_sha256':digest(raw),'counts':counts,
         'limits':['315 source candidates only; not all 563/590 projections or media compatibility inputs','Identical code presence is not evidence of working behavior','Adapted rows need the separate semantic/host/Android evidence','No mobile edit, build result, source completeness or physical TV assertion'],
         'additional_upstream_only_deletion':{'path':'app/src/main/java/com/fongmi/android/tv/player/mpv/MpvSabrSource.java','reason':'Current source-built MPV backend lacks the private MpvTrackSource API. Current PlayerEngineFactory routes SABR explicitly to EXO; no direct MPV fallback. This upstream wrapper is not a 563/590/593 custom feature. SABR runtime is unverified and not claimed as equal private MPV capability.'},'rows':rows}
result=inventory();target=ROOT/'tv/history/source-retention-review.json'
if sys.argv[1:]==['--write']:
 target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
else:
 assert not sys.argv[1:]
 assert json.loads(target.read_text())==result,'TV_SOURCE_RETENTION_EVIDENCE_STALE'
print('TV598_SOURCE_INPUT_ACCOUNTING',result['counts'],'NOT_FUNCTIONAL_PARITY')
