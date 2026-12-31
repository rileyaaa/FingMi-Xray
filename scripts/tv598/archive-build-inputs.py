#!/usr/bin/env python3
"""Preserve exact previously downloaded lawful build inputs, not an Android image.
Run by the dedicated branch-guarded CI job; no network or credentials here.
"""
from pathlib import Path
import hashlib,io,json,sys,zipfile
R=Path(__file__).resolve().parents[2];source=Path(sys.argv[1]);output=R/'resources/tv598/input-parts'
plan=json.loads((R/'.ac/tv598-archive-inputs.json').read_text())
# A later authorized replacement may change only this existing exact input set.
# Verify every existing part before preparing replacement bytes; never adopt
# arbitrary files or silently delete an older input.
if output.exists():
 assert output.is_dir() and not output.is_symlink(),'INPUT_PARTS_PATH'
 before=json.loads((output.parent/'BUILD_INPUTS.json').read_text())
 prior={part['file']:part for row in before['archives'] for part in row['parts']}
 assert {p.name for p in output.iterdir()}==set(prior),'EXISTING_INPUT_PART_SET'
 for name,row in prior.items():
  p=output/name;assert p.is_file() and not p.is_symlink() and p.stat().st_size==row['size'] and hashlib.sha256(p.read_bytes()).hexdigest()==row['sha256'],'EXISTING_INPUT_PART_CHANGED'
else:
 output.mkdir(parents=True)
pending={}

records=[]
for item in plan['archives']:
 p=source/item['name'];blob=p.read_bytes()
 assert len(blob)==item['size'] and hashlib.sha256(blob).hexdigest()==item['sha256'],'BUILD_INPUT_IDENTITY'
 with zipfile.ZipFile(io.BytesIO(blob)) as z:
  assert z.testzip() is None
  assert set(z.namelist())==set(item['entries']) and len(z.namelist())==len(item['entries']),'BUILD_INPUT_MEMBERS'
  for name in z.namelist():
   assert not any(x in name.lower() for x in ('system.img','userdata.img','sdk-license','.jks','.keystore'))
 chunks=[]
 for index,start in enumerate(range(0,len(blob),48*1024*1024)):
  data=blob[start:start+48*1024*1024];name=item['name']+'.part'+str(index+1).zfill(2)
  pending[name]=data;chunks.append({'file':name,'size':len(data),'sha256':hashlib.sha256(data).hexdigest()})
 records.append({**{k:v for k,v in item.items() if k!='entries'},'parts':chunks})
if 'prior' in globals():assert set(pending)==set(prior),'REPLACEMENT_PART_SET_CHANGED'
for name,data in pending.items():(output/name).write_bytes(data)
manifest={'scope':'Exact build inputs and corresponding source recipes, not the final APK or official upstream private components; no SDK/system images or signing keys','archives':records}
(output.parent/'BUILD_INPUTS.json').write_text(json.dumps(manifest,indent=2)+'\n')
print('TV598_INPUT_ARCHIVES_VERIFIED',len(records),sum(len(x['parts']) for x in records),'parts; no APK, system image or release')
