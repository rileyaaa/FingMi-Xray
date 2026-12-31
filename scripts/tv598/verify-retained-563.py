#!/usr/bin/env python3
"""Validate both user-protected releases, immutable tag refs and their complete published asset bytes."""
from pathlib import Path
import subprocess,json,hashlib,sys,os
R='rileyaaa/FingMi-Xray'
expected={'v5.6.3-xray.1':{'id':423776816,'sha':'4bea3a54ece68fbb439374e7d7944ec94fe28683','assets':{'arm64-v8a':(133283631,'004cd5e003a644a7e421a859cd7a7187e98e729bea94af157127dd3d20609bd5'),'armeabi-v7a':(117801063,'64fdc38928f96185e924444e9c4ca33c582021e732df4b7e041daa4321615424')}},'v5.6.3-xray.2':{'id':458382979,'sha':'b4de568a614db061602e60821b1827405844c81b','assets':{'arm64-v8a':(133304111,'132499ac2abc137345db19c8afd6a5c3ecc1edc7b73e1f2d57d97accb8d5140f'),'armeabi-v7a':(117821543,'e8879fcdcde7102776a23c7e5e3637c10d5060783575d9f8730977cb49af117a')}}}
def gh(*args):return subprocess.check_output(['gh',*args],text=True)
out=Path(sys.argv[1]);out.mkdir(exist_ok=False);rows=[]
for tag,e in expected.items():
 ref=json.loads(gh('api',f'repos/{R}/git/ref/tags/{tag}'));assert ref['object']['type']=='commit'and ref['object']['sha']==e['sha'],'RETAINED_TAG_CHANGED'
 release=json.loads(gh('api',f'repos/{R}/releases/tags/{tag}'));assert release['id']==e['id']and release['tag_name']==tag and not release['draft'],'RETAINED_RELEASE_CHANGED'
 d=out/tag;d.mkdir();assets=[]
 for abi,(size,pin)in e['assets'].items():
  n=f'FongMi-Xray-TV-{tag}-{abi}.apk';a=[x for x in release['assets']if x['name']==n];assert len(a)==1 and a[0]['size']==size and a[0].get('digest')=='sha256:'+pin
  subprocess.run(['gh','release','download',tag,'--repo',R,'--pattern',n,'--dir',str(d)],check=True)
  p=d/n;assert p.stat().st_size==size and hashlib.file_digest(p.open('rb'),'sha256').hexdigest()==pin,'RETAINED_ASSET_DOWNLOAD_MISMATCH';assets.append({'name':n,'id':a[0]['id'],'size':size,'sha256':pin})
 rows.append({'tag':tag,'commit':e['sha'],'release_id':e['id'],'assets':assets})
(out/'retained-563.json').write_text(json.dumps({'state':'BOTH_563_TAGS_RELEASES_ALL4_APKS_DOWNLOADED_AND_VERIFIED','retained':rows},indent=2)+'\n');print('RETAINED_563_DOWNLOADS_VERIFIED',len(rows),sum(len(x['assets'])for x in rows))
