#!/usr/bin/env python3
"""Restore the exact minimal project reference without needing any old branch/Release."""
from pathlib import Path
import json,hashlib,shutil,sys
R=Path(__file__).resolve().parents[2];src=R/'resources/tv598/reference593';dest=Path(sys.argv[1]);assert not dest.exists();m=json.loads((src/'REFERENCE.json').read_text());assert m['source_commit']=='8d50133253ad856672bff0b656a3a4b7ffdea421'
actual={p.relative_to(src).as_posix()for p in src.rglob('*')if p.is_file()};assert actual==set(m['files'])|{'REFERENCE.json'}
for name,row in m['files'].items():
 p=src/name;assert p.is_file()and not p.is_symlink()and '..'not in Path(name).parts and not Path(name).is_absolute();assert p.stat().st_size==row['size']and hashlib.file_digest(p.open('rb'),'sha256').hexdigest()==row['sha256']
shutil.copytree(src,dest);print('VERIFIED_RETAINED_REFERENCE',m['source_commit'],len(m['files']))
