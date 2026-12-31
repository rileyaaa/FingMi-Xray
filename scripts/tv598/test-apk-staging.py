#!/usr/bin/env python3
"""Artifact identity/path contracts with synthetic bytes, not APK/signature acceptance."""
import hashlib,json,subprocess,tempfile,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
checks=0
def case(mutator,expect):
    global checks
    with tempfile.TemporaryDirectory(prefix='tv598-stage-') as temp:
        d=Path(temp);source='a'*40;files={};rows=[]
        for abi in ['arm64-v8a','armeabi-v7a']:
            name='FingMi-Xray-598-test-'+abi+'.apk';body=b'NOT AN APK: '+abi.encode()
            files[name]=body;rows.append({'abi':abi,'file':name,'size':len(body),'sha256':hashlib.sha256(body).hexdigest(),'signer_sha256':'b'*64})
        receipt={'source_commit':source,'package':'com.fongmi.android.tv.tv598test','apks':rows}
        files['INSTALL.txt']=b'synthetic fixture only'
        mutator(files,receipt)
        files['APK_MANIFEST.json']=json.dumps(receipt).encode()
        archive=d/'input.zip'
        with zipfile.ZipFile(archive,'w') as z:
            for n,b in files.items():z.writestr(n,b)
        plan={'source_commit':source,'artifact_size':archive.stat().st_size,'artifact_sha256':hashlib.file_digest(archive.open('rb'),'sha256').hexdigest()}
        (d/'plan.json').write_text(json.dumps(plan))
        r=subprocess.run(['python3','-I','-B',str(ROOT/'scripts/tv598/stage-test-apks.py'),str(archive),str(d/'plan.json'),str(d/'output')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        assert (r.returncode==0)==expect
        if not expect:assert not (d/'output').exists()
        else:assert (d/'output/SOURCE_ARTIFACT.json').is_file()
        checks+=1
case(lambda f,r:None,True)
case(lambda f,r:r.update(source_commit='c'*40),False)
case(lambda f,r:r.update(package='com.fongmi.android.tv'),False)
case(lambda f,r:r['apks'][0].update(sha256='c'*64),False)
case(lambda f,r:r['apks'][0].update(signer_sha256='c'*64),False)
case(lambda f,r:r['apks'][0].update(file='../escape.apk'),False)
case(lambda f,r:f.update({'../escape.apk':b'x'}),False)
case(lambda f,r:r['apks'][0].update(size=1),False)
case(lambda f,r:f.update({x['file']+'.idsig':b'optional synthetic sidecar' for x in r['apks']}),True)
case(lambda f,r:f.update({r['apks'][0]['file']+'.idsig':b'incomplete pair'}),False)
case(lambda f,r:f.update({'unknown.apk.idsig':b'not permitted'}),False)
print('TV598_ARTIFACT_STAGING',checks,'synthetic archive checks; NOT APK/signature/runtime acceptance')
