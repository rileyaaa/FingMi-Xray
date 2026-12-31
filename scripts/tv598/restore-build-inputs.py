#!/usr/bin/env python3
"""Reassemble only the exact source-backed build inputs, with two digest layers.
No network, archive extraction, or fallback to unsigned/other build inputs.
"""
from pathlib import Path
import hashlib,json,re,sys
EXPECTED={
 'tv598-component-materials.zip':(137161679,'b692f49079270ca290dc421d79435d481f876a339b46548c21eaa37bbc7cea3e'),
 'tv598-current-bridge.zip':(25089311,'68dcc5eddc3ec250e83ff5fd3e8f500980268b3456b76677efdf9ce511347906')}

def restore(row,source,target,expected):
 name=row['name'];size,pin=expected
 assert re.fullmatch('[a-z0-9-]+[.]zip',name) and row['size']==size and row['sha256']==pin,'INPUT_ARCHIVE_IDENTITY'
 assert re.fullmatch('[a-f0-9]{64}',pin) and type(size) is int and size>0,'INPUT_ARCHIVE_DIGEST'
 parts=row['parts'];assert type(parts) is list and 0<len(parts)<=8,'INPUT_PART_COUNT'
 assert not source.is_symlink() and source.is_dir(),'INPUT_PART_DIRECTORY'
 names=[p['file'] for p in parts];assert names==[name+'.part'+str(i+1).zfill(2) for i in range(len(parts))],'INPUT_PART_ORDER'
 assert sum(p['size'] for p in parts)==size,'INPUT_PART_TOTAL'
 output=target/name;h=hashlib.sha256();total=0;created=False
 try:
  with output.open('xb') as f:
   created=True
   for part in parts:
    p=source/part['file'];assert not p.is_symlink() and p.is_file(),'INPUT_PART_PATH'
    n=part['size'];assert type(n) is int and 0<n<=48*1024*1024 and p.stat().st_size==n,'INPUT_PART_SIZE'
    data=p.read_bytes();assert hashlib.sha256(data).hexdigest()==part['sha256'],'INPUT_PART_DIGEST'
    f.write(data);h.update(data);total+=len(data)
   assert total==size and h.hexdigest()==pin,'INPUT_ARCHIVE_DIGEST'
 except Exception:
  # Do not leave a partial archive for a later build to accidentally consume.
  if created and output.exists():output.unlink()
  raise
 return output

def main():
 root=Path(__file__).resolve().parents[2];out=Path(sys.argv[1]);out.mkdir(exist_ok=False)
 manifest=json.loads((root/'resources/tv598/BUILD_INPUTS.json').read_text())
 rows=manifest['archives'];assert len(rows)==2 and {r['name'] for r in rows}==set(EXPECTED),'INPUT_ARCHIVE_SET'
 for row in rows:restore(row,root/'resources/tv598/input-parts',out,EXPECTED[row['name']])
 print('TV598_DURABLE_INPUTS_RESTORED 2 exact archives; source and binary checks still run during preparation')
if __name__=='__main__':main()
