#!/usr/bin/env python3
"""Check the user's exact 560 long-term release: bytes, public APK identity and certificates only."""
import json,subprocess,hashlib,base64,re,sys,os
from pathlib import Path
R='rileyaaa/FingMi-Xray';tag='v5.6.0-xray.5';out=Path(sys.argv[1]);out.mkdir(exist_ok=False);tools=Path(os.environ['ANDROID_HOME'])/'build-tools/37.0.0'
expected={'arm64-v8a':(145354377,'b5ac05193c1e19809fc7ffb3048f7d75aaa2124eace9953d669f4a81a477c21d'),'armeabi-v7a':(129871795,'cacc7a90ce082adf955fc80a444b54f8cc86d5b5c3ac7acb13d1392b59928bda')}
def run(*args):return subprocess.check_output(list(map(str,args)),text=True)
ref=json.loads(run('gh','api',f'repos/{R}/git/ref/tags/{tag}'));assert ref['object']['sha']=='f9db9a86e4373c78b3ed8e6aa13b598e826df5e1'
release=json.loads(run('gh','api',f'repos/{R}/releases/tags/{tag}'));assert release['id']==378882577 and not release['draft'];rows=[]
for abi,(size,pin)in expected.items():
 n=f'FongMi-Xray-TV-{tag}-{abi}.apk';a=next(a for a in release['assets']if a['name']==n);assert a['size']==size and a['digest']=='sha256:'+pin
 subprocess.run(['gh','release','download',tag,'--repo',R,'--pattern',n,'--dir',str(out)],check=True);p=out/n;assert p.stat().st_size==size and hashlib.file_digest(p.open('rb'),'sha256').hexdigest()==pin
 meta=run(tools/'aapt2','dump','badging',p);pkg=re.search(r"(?m)^package: name='([^']+)' versionCode='([^']+)' versionName='([^']+)'",meta);assert pkg
 raw=run(tools/'apksigner','verify','--print-certs-pem',p);certs=re.findall(r'-----BEGIN CERTIFICATE-----\s*([A-Za-z0-9+/=\s]+?)\s*-----END CERTIFICATE-----',raw);assert certs;fingerprints=sorted({hashlib.sha256(base64.b64decode(re.sub(r'\s+','',c),validate=True)).hexdigest()for c in certs});rows.append({'abi':abi,'file':n,'size':size,'sha256':pin,'package':pkg[1],'versionCode':pkg[2],'versionName':pkg[3],'certificate_sha256':fingerprints})
result={'state':'560_EXACT_PUBLIC_APKS_DOWNLOADED_AND_VERIFIED','tag':tag,'release_id':release['id'],'tag_commit':ref['object']['sha'],'apks':rows,'matches_563_signer':all(x['certificate_sha256']==['3cd86f4fdf6044e7e60307624bf0d8c892dfd83b81ce21748504fcbba28763c2']for x in rows),'matches_current_secrets_signer':all(x['certificate_sha256']==['ee334ac47b9c7cb99dddf5bab39afb051918769472f52a274b4f1883c262dd4a']for x in rows)};(out/'560-public-verification.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
