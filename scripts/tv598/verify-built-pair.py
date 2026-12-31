#!/usr/bin/env python3
from pathlib import Path
import hashlib,json,sys,re
root=Path(sys.argv[1]);source=sys.argv[2];m=json.loads((root/'APK_MANIFEST.json').read_text());assert re.fullmatch('[0-9a-f]{40}',source)and m['source_commit']==source
assert {x['abi']for x in m['apks']}=={'arm64-v8a','armeabi-v7a'}and len(m['apks'])==2
assert len({x['signer_sha256']for x in m['apks']})==1
for row in m['apks']:
 assert row['file']==Path(row['file']).name
 p=root/row['file'];assert p.stat().st_size==row['size']and hashlib.file_digest(p.open('rb'),'sha256').hexdigest()==row['sha256']
print('EXACT_CURRENT_BUILD_PAIR_VERIFIED',source,m['package'])
