#!/usr/bin/env python3
"""Publish one new version only after exact formal APK and preservation receipts.
No cleanup or replacement of any pre-existing Release/tag is implemented here.
"""
import hashlib,json,os,subprocess,sys,time,re,shutil
from pathlib import Path
repo='rileyaaa/FingMi-Xray';tag='v5.9.8-xray.1';source=os.environ['GITHUB_SHA'];root=Path(sys.argv[1]);out=Path(sys.argv[2]);guard=Path(sys.argv[3]);docs=Path(sys.argv[4]);assert re.fullmatch('[0-9a-f]{40}',source)
def gh(*args):return subprocess.check_output(['gh',*args],text=True)
def hashfile(p):return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
m=json.loads((root/'APK_MANIFEST.json').read_text());assert m['source_commit']==source and m['versionName']==tag and m['versionCode']==598001 and m['package']=='com.fongmi.android.tv';assert m['state']=='SECRETS_SIGNED_PRODUCTION_PAIR_NOT_YET_ANDROID_SMOKE_OR_PUBLISHED'
assert json.loads((guard/'560-public-verification.json').read_text())['state']=='560_EXACT_PUBLIC_APKS_DOWNLOADED_AND_VERIFIED'
# Verify independent successful consolidated CI on this exact source; no historical or wrong-commit substitution.
for _ in range(120):
 runs=json.loads(gh('run','list','--repo',repo,'--branch','release','--commit',source,'--limit','10','--json','status,conclusion,databaseId,headSha,workflowName'))
 exact=[r for r in runs if r['headSha']==source and r['workflowName']=='TV automated verification']
 if any(r['status']=='completed'and r['conclusion']=='success'for r in exact):break
 if exact and all(r['status']=='completed'for r in exact):raise SystemExit('UNIFIED_CURRENT_CI_FAILED')
 time.sleep(30)
else:raise SystemExit('UNIFIED_CURRENT_CI_NOT_VERIFIED')
# Recheck branch head and refuse replacing an existing tag/Release.
ref=json.loads(gh('api',f'repos/{repo}/git/ref/heads/release'));assert ref['object']['sha']==source,'RELEASE_BRANCH_MOVED'
# Public GitHub source archives must never publish signing material. Metadata only.
tracked=subprocess.check_output(['git','-C',str(docs.parent),'ls-tree','-r','--name-only','HEAD'],text=True).splitlines()
for filename in tracked:
 if filename.startswith('signing/')and filename!='signing/release-certificate.sha256':raise SystemExit('PUBLIC_SOURCE_CONTAINS_PRIVATE_SIGNING_FILES')
 if re.search(r'(?i)\.(jks|keystore|p12|pfx|key)$',filename):raise SystemExit('PUBLIC_SOURCE_CONTAINS_KEY_FILE')

refs=json.loads(gh('api',f'repos/{repo}/git/matching-refs/tags/{tag}'));assert not refs,'NEW_TAG_ALREADY_EXISTS'
releases=json.loads(gh('api','--paginate','--slurp',f'repos/{repo}/releases?per_page=100'));assert not any(x['tag_name']==tag for page in releases for x in page),'NEW_RELEASE_ALREADY_EXISTS'
out.mkdir(exist_ok=False);files=[]
for row in m['apks']:
 p=root/row['file'];assert p.name==row['file']and p.stat().st_size==row['size']and hashfile(p)==row['sha256'];q=out/p.name;shutil.copyfile(p,q);files.append(q)
for n in ['FEATURE_PARITY.md','DEPENDENCY_VERSIONS.md','TESTING.md','HISENSE_TV_CHECKLIST.md']:
 p=out/n;shutil.copyfile(docs/n,p);files.append(p)
summary=out/'APK_MANIFEST.json';shutil.copyfile(root/'APK_MANIFEST.json',summary);files.append(summary)
receipt=out/'560-public-verification.json';shutil.copyfile(guard/'560-public-verification.json',receipt);files.append(receipt)
sums=out/'SHA256SUMS.txt';sums.write_text(''.join(hashfile(p)+'  '+p.name+'\n'for p in sorted(files)));files.append(sums)
notes=out/'RELEASE_NOTES.md';notes.write_text('''# FingMi-Xray 5.9.8 TV 正式版

- 仅电视版，32/64位各一份，使用本仓库现有 Secrets（用户已确认以此作为今后固定正式签名）；应用包名不变、版本号598001。无手机版发布。
- **与旧560/563签名不同：不能直接覆盖安装旧560/563。请先确认备份重要配置与数据，再自行卸载旧版后安装；后续采用这套相同Secrets签名的新版可正常覆盖升级。** 不要卸载没有备份的旧版。
- 全新官方5.9.8基线。保留563→590→593自定义去向，重写旧实现的具体差异见附件。Xray-core仍是26.11.9；未抢先升级。
- 之前验收的精确候选完成27条普通、四组光碟、双ABI原TV离线/代表分享格式，以及四组真实代理→直连→正常控件与停止验证；本次正式签名包另进行实际双版普通入口与媒体烟雾测试。不是海信实机已通过或所有来源/协议均通过。
- 已披露上游私有播放器替代、跨站认证资料防护、明确证书指纹确认、MPV不支持入口/音频能力回退及环境限制。详细见附件。

源码提交：'''+source+'\n')
# Draft is never public until full read-back succeeds.
subprocess.run(['gh','release','create',tag,*map(str,files),'--repo',repo,'--target',source,'--title','FingMi-Xray 5.9.8 TV 正式版','--notes-file',str(notes),'--draft'],check=True)
readback=out.parent/'draft-readback';readback.mkdir();subprocess.run(['gh','release','download',tag,'--repo',repo,'--dir',str(readback)],check=True)
assert sorted(p.name for p in readback.iterdir())==sorted(p.name for p in files)
for p in files:assert (readback/p.name).stat().st_size==p.stat().st_size and hashfile(readback/p.name)==hashfile(p),'DRAFT_DOWNLOAD_MISMATCH'
subprocess.run(['gh','release','edit',tag,'--repo',repo,'--draft=false','--latest'],check=True)
# Verify published metadata and retrieve both exact APK assets again (authenticated repository API).
view=json.loads(gh('api',f'repos/{repo}/releases/tags/{tag}'));assert not view['draft']and view['tag_name']==tag;ref=json.loads(gh('api',f'repos/{repo}/git/ref/tags/{tag}'));assert ref['object']['sha']==source
published=out.parent/'published-readback';published.mkdir();subprocess.run(['gh','release','download',tag,'--repo',repo,'--pattern','*.apk','--dir',str(published)],check=True)
for row in m['apks']:
 p=published/row['file'];assert p.stat().st_size==row['size']and hashfile(p)==row['sha256'];a=[x for x in view['assets']if x['name']==row['file']];assert len(a)==1 and a[0]['size']==row['size']and a[0].get('digest')=='sha256:'+row['sha256']
(out/'PUBLICATION.json').write_text(json.dumps({'state':'PUBLISHED_AND_BOTH_APKS_REDOWNLOADED_VERIFIED','release_id':view['id'],'tag':tag,'source_commit':source,'url':view['html_url'],'apks':m['apks'],'retained_560':True},indent=2)+'\n');print('NEW_RELEASE_PUBLISHED_DOWNLOADS_VERIFIED',view['html_url'])
