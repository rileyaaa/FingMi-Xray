#!/usr/bin/env python3
"""Independent immutable baseline verification for retained legacy test/build helpers."""
from pathlib import Path
import hashlib,json,subprocess
R=Path(__file__).resolve().parents[2];Source='8d50133253ad856672bff0b656a3a4b7ffdea421'
def verify(reference):
 reference=Path(reference).resolve();p=reference/'REFERENCE.json'
 if not p.is_file():
  assert subprocess.check_output(['git','-C',str(reference),'rev-parse','HEAD'],text=True).strip()==Source
  return
 expected=R/'resources/tv598/reference593/REFERENCE.json';assert p.read_bytes()==expected.read_bytes(),'RETAINED_REFERENCE_MANIFEST_MISMATCH'
 m=json.loads(p.read_text());assert m['source_commit']==Source
 for name,row in m['files'].items():
  f=reference/name;assert f.is_file()and not f.is_symlink()and f.stat().st_size==row['size'];assert hashlib.file_digest(f.open('rb'),'sha256').hexdigest()==row['sha256'],('REFERENCE_BYTES_MISMATCH',name)
