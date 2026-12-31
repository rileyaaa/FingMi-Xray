#!/usr/bin/env python3
"""Stage only the exact checksummed test-pair artifact for a pinned build commit."""
import argparse,hashlib,json,re,zipfile
from pathlib import Path

def main():
    p=argparse.ArgumentParser();p.add_argument('archive',type=Path);p.add_argument('plan',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    plan=json.loads(a.plan.read_text());assert re.fullmatch('[a-f0-9]{40}',plan['source_commit'])
    assert a.archive.stat().st_size==plan['artifact_size'] and hashlib.file_digest(a.archive.open('rb'),'sha256').hexdigest()==plan['artifact_sha256']
    expected={'APK_MANIFEST.json','INSTALL.txt','FingMi-Xray-598-test-arm64-v8a.apk','FingMi-Xray-598-test-armeabi-v7a.apk'}
    # apksigner may add public v4 sidecars. The exact outer ZIP is already pinned;
    # admit only this complete optional pair and do not extract/use it. ADB uses
    # --no-incremental and verifies the self-contained APK signatures at install.
    sidecars={n+'.idsig' for n in expected if n.endswith('.apk')}
    with zipfile.ZipFile(a.archive) as z:
        entries=z.infolist();names={x.filename for x in entries}
        assert len(entries)==len(names) and names in (expected,expected|sidecars)
        assert all(x.file_size<=2*1024*1024 for x in entries if x.filename in sidecars)
        assert all(0<x.file_size<=300*1024*1024 for x in entries)
        assert sum(x.file_size for x in entries)<600*1024*1024 and z.testzip() is None
        receipt=json.loads(z.read('APK_MANIFEST.json'))
        assert receipt['source_commit']==plan['source_commit'] and receipt['package']=='com.fongmi.android.tv.tv598test'
        assert len(receipt['apks'])==2 and {x['abi'] for x in receipt['apks']}=={'arm64-v8a','armeabi-v7a'}
        assert len({x['signer_sha256'] for x in receipt['apks']})==1
        for item in receipt['apks']:
            assert item['file']=='FingMi-Xray-598-test-'+item['abi']+'.apk'
            body=z.read(item['file']);assert len(body)==item['size'] and hashlib.sha256(body).hexdigest()==item['sha256']
        a.output.mkdir(exist_ok=False)
        for name in expected:(a.output/name).write_bytes(z.read(name))
        (a.output/'SOURCE_ARTIFACT.json').write_text(json.dumps(plan,indent=2)+'\n')
    print('TV598_TEST_PAIR_STAGE_VERIFIED',plan['source_commit'],flush=True)
if __name__=='__main__':main()
