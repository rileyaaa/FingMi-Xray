#!/usr/bin/env python3
"""One-time owner-authorized cleanup, only after all three formal delivery gates."""
from pathlib import Path
import os,json,hashlib,time,urllib.request,urllib.error,subprocess,sys,re
repo='rileyaaa/FingMi-Xray';branch='release';keep_tags={'v5.6.0-xray.5','v5.9.8-xray.1'};keep_ids={378882577,505524896};old_branches={'FingMi-Xray_5.6.3-xray.2','FingMi-Xray_5.9.0-adapted','FingMi-Xray_5.9.3-clean','tv598-root-preparation','tv-598-clean'};old_tags={'v5.6.3-xray.1','v5.6.3-xray.2','v5.9.0-xray.1-test'};old_release_ids={423776816,458382979,471115539}
assert os.environ['GITHUB_REPOSITORY']==repo and os.environ['GITHUB_REF']=='refs/heads/release';root=Path(__file__).resolve().parents[2];out=Path(sys.argv[1]);out.mkdir(exist_ok=False);run_id=int(os.environ['GITHUB_RUN_ID']);token=os.environ['GH_TOKEN'];base='https://api.github.com/repos/'+repo;request=json.loads((root/'.github/cleanup-request.json').read_text());e=json.loads((root/'tv/release-evidence/9e219d2/release.json').read_text());p=e['publication'];m=e['formal_apk_manifest'];assert p['state']=='PUBLISHED_AND_BOTH_APKS_REDOWNLOADED_VERIFIED'and e['public_anonymous_download_both_verified'] and p['retained_560'] and p['release_id']==505524896 and e['source_commit']=='9e219d213efa134bcc976bec01043972a7e752cd';assert request['target_branch']==branch and set(request['keep_tags'])==keep_tags and set(request['keep_release_ids'])==keep_ids and request['formal_source']==e['source_commit']
receipt={'state':'GATES_NOT_YET_VERIFIED','protected':{'branch':branch,'tags':sorted(keep_tags),'release_ids':sorted(keep_ids),'new_apk_source':e['source_commit']},'deleted':{'branches':[],'releases':[],'tags':[],'actions_runs':[]},'already_absent_actions_runs':[],'active_runs_excluded':[],'rate_limit_wait_seconds':0,'cleanup_run':run_id}
def save():(out/'repository-cleanup-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
def api(path,method='GET',allow404=False):
 assert (path=='' or path.startswith('/')) and not path.startswith('//')
 for attempt in range(9):
  req=urllib.request.Request(base+path,method=method,headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','User-Agent':'FingMi-TV-owner-authorized-cleanup'})
  try:
   with urllib.request.urlopen(req,timeout=45) as r:
    b=r.read()
    if method=='DELETE':time.sleep(1)
    return json.loads(b) if b else None
  except urllib.error.HTTPError as err:
   if err.code==404 and allow404:return {'already_absent':True} if method=='DELETE'else None
   remaining=err.headers.get('X-RateLimit-Remaining');retry=err.headers.get('Retry-After')
   secondary=err.code in (403,429)and b'secondary rate limit' in err.read(4096).lower()
   if err.code in (403,429)and (remaining=='0' or retry or secondary):
    delay=int(retry)if retry else max(5,int(err.headers['X-RateLimit-Reset'])-int(time.time())+5) if remaining=='0'else 60;assert 0<delay<=3700,'RATE_LIMIT_DELAY_EXCESSIVE';receipt['rate_limit_wait_seconds']+=delay;save();print('GitHub requested rate-limit wait',delay,'seconds',flush=True);time.sleep(delay);continue
   if err.code>=500 and method=='GET':time.sleep(min(60,5*(attempt+1)));continue
   # No blind retry of potentially completed destructive requests.
   raise RuntimeError(method+' '+path+' HTTP '+str(err.code))from None
  except (TimeoutError,urllib.error.URLError):
   if method=='GET':time.sleep(min(60,5*(attempt+1)));continue
   # Uncertain DELETE outcome: check exact target, never assume or repeat.
   check_path=path.replace('/git/refs/','/git/ref/',1) if path.startswith('/git/refs/')else path
   if api(check_path,allow404=True)is None:return {'already_absent':True}
   raise RuntimeError('DELETE outcome uncertain, target still present: '+path)from None
 raise RuntimeError('GitHub request retries exhausted: '+method+' '+path)
def pages(path,array=None):
 rows=[]
 for page in range(1,1000):
  separator='&'if '?'in path else'?';data=api(path+separator+'per_page=100&page='+str(page));part=data[array]if array else data;assert isinstance(part,list);rows+=part
  if len(part)<100:return rows
 raise RuntimeError('Unexpected pagination size')
def sha(p):return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
def check_archive(release,tag,items):
 assert not release['draft']and release['tag_name']==tag
 d=out/tag;d.mkdir(exist_ok=True)
 for a in items:
  file=a['file'];assets=[x for x in release['assets']if x['name']==file];assert len(assets)==1 and assets[0]['size']==a['size']and assets[0]['digest']=='sha256:'+a['sha256']
  subprocess.run(['gh','release','download',tag,'--repo',repo,'--pattern',file,'--dir',str(d)],check=True);p=d/file;assert p.stat().st_size==a['size']and sha(p)==a['sha256'],'RELEASE_ASSET_DOWNLOAD_VERIFICATION'
def verify_keep_metadata():
 old=api('/releases/tags/v5.6.0-xray.5');new=api('/releases/tags/v5.9.8-xray.1');assert old['id']==378882577 and new['id']==505524896 and not old['draft']and not new['draft']
 refs={x['ref'].removeprefix('refs/tags/'):x['object']['sha']for x in api('/git/matching-refs/tags/')};assert refs['v5.6.0-xray.5']=='f9db9a86e4373c78b3ed8e6aa13b598e826df5e1'and refs['v5.9.8-xray.1']==e['source_commit'];return old,new
try:
 assert api('')['default_branch']==branch
 current=api('/git/ref/heads/release')['object']['sha'];assert current==os.environ['GITHUB_SHA'];cmp=api('/compare/'+e['source_commit']+'...'+current);assert cmp['status'] in ('ahead','identical')and cmp['merge_base_commit']['sha']==e['source_commit'],'FORMAL_SOURCE_NOT_ANCESTOR'
 validated=request['validated_commit'];assert re.fullmatch('[a-f0-9]{40}',validated);delta=api('/compare/'+validated+'...'+current);assert delta['status']=='ahead'and delta['merge_base_commit']['sha']==validated and {x['filename']for x in delta['files']}=={'.github/cleanup-request.json'},'CLEANUP_MARKER_CHANGED_OTHER_SOURCE'
 checks=pages('/actions/runs?head_sha='+validated,'workflow_runs');assert any(x['name']=='TV automated verification'and x['head_sha']==validated and x['status']=='completed'and x['conclusion']=='success'for x in checks),'CLEANED_TREE_CI_NOT_PASSED'
 assert not any(x.startswith('signing/') for x in subprocess.check_output(['git','-C',str(root),'ls-files'],text=True).splitlines()),'PRIVATE_SIGNING_DIRECTORY_PRESENT'
 old,new=verify_keep_metadata();check_archive(old,'v5.6.0-xray.5',e['retained_560']['apks']);check_archive(new,'v5.9.8-xray.1',m['apks'])
 branches={x['name']for x in pages('/branches')};assert branch in branches and branches-{branch}==old_branches,'BRANCH_SET_CHANGED_AFTER_APPROVAL'
 releases=pages('/releases');assert {x['id']for x in releases}==keep_ids|old_release_ids and {x['tag_name']for x in releases if x['id'] not in keep_ids}==old_tags,'RELEASE_SET_CHANGED_AFTER_APPROVAL'
 tags={x['ref'].removeprefix('refs/tags/') for x in api('/git/matching-refs/tags/')};assert tags==keep_tags|old_tags,'TAG_SET_CHANGED_AFTER_APPROVAL'
 receipt['state']='ALL_THREE_GATES_AND_CLEANED_TREE_CI_VERIFIED';receipt['validated_cleanup_commit']=validated;receipt['gates']={'formal_source_in_release':True,'new_formal_release_publicly_downloaded_and_rechecked':True,'560_release_tag_and_both_apks_rechecked':True,'default_branch_release':True};save()
 # Scope is the explicit verified snapshot, and no protected identifier can match the removal sets.
 from urllib.parse import quote
 for name in sorted(old_branches):
  assert name!=branch;api('/git/refs/heads/'+quote(name,safe=''),method='DELETE');receipt['deleted']['branches'].append(name);save()
 for rid in sorted(old_release_ids):
  assert rid not in keep_ids;api('/releases/'+str(rid),method='DELETE');receipt['deleted']['releases'].append(rid);save()
 for tag in sorted(old_tags):
  assert tag not in keep_tags
  if api('/git/ref/tags/'+quote(tag,safe=''),allow404=True)is not None:api('/git/refs/tags/'+quote(tag,safe=''),method='DELETE');receipt['deleted']['tags'].append(tag)
  else:receipt.setdefault('already_absent_tags',[]).append(tag)
  save()
 assert {x['name']for x in pages('/branches')}=={branch};assert {x['id']for x in pages('/releases')}==keep_ids;assert {x['ref'].removeprefix('refs/tags/')for x in api('/git/matching-refs/tags/')}==keep_tags;verify_keep_metadata()
 # Snapshot each pass before deleting; this avoids offset pagination skipping records.
 for _ in range(4):
  runs=pages('/actions/runs','workflow_runs');completed=sorted({x['id']for x in runs if x['id']!=run_id and x['status']=='completed'});receipt['active_runs_excluded']=[{'id':x['id'],'status':x['status']}for x in runs if x['id']==run_id or x['status']!='completed'];save()
  if not completed:break
  for i,rid in enumerate(completed):
   assert rid!=run_id;result=api('/actions/runs/'+str(rid),method='DELETE',allow404=True)
   (receipt['already_absent_actions_runs'] if result=={'already_absent':True}else receipt['deleted']['actions_runs']).append(rid)
   if i%20==0:save()
 else:raise RuntimeError('Unexpected new completed runs kept appearing')
 runs=pages('/actions/runs','workflow_runs');assert not any(x['status']=='completed'and x['id']!=run_id for x in runs),'COMPLETED_ACTIONS_RUNS_REMAIN';receipt['remaining_actions_runs']=[{'id':x['id'],'status':x['status']}for x in runs];receipt['state']='AUTHORIZED_CLEANUP_COMPLETE';receipt['actual_counts']={k:len(v)for k,v in receipt['deleted'].items()};receipt['final_branches']=[branch];receipt['final_release_ids']=sorted(keep_ids);receipt['final_tags']=sorted(keep_tags);save();print(json.dumps({k:receipt[k]for k in ['state','actual_counts','remaining_actions_runs','rate_limit_wait_seconds']},indent=2),flush=True)
except Exception as error:
 receipt['state']='BLOCKED_OR_PARTIAL_CLEANUP_NOT_ASSUMED_COMPLETE';receipt['failure']=str(error)[:300];save();raise
