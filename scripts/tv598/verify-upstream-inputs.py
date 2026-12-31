#!/usr/bin/env python3
"""Check the original upstream/Mobile tracked input bytes, even in an orphan branch."""
from pathlib import Path
import hashlib,json,subprocess
R=Path(__file__).resolve().parents[2]
m=json.loads((R/'resources/tv598/UPSTREAM_INPUTS.json').read_text());expected=m['blob_sha1'];paths=m['protected_paths']
actual=set(x.decode()for x in subprocess.check_output(['git','ls-files','-z','--',*paths],cwd=R).split(b'\0')if x);assert actual==set(expected),'UPSTREAM_TRACKED_FILE_SET_CHANGED'
for n,sha in expected.items():
 p=R/n;assert p.is_file()and not p.is_symlink();b=p.read_bytes();assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==sha,('UPSTREAM_INPUT_CHANGED',n)
print('TV598_ORIGINAL_UPSTREAM_AND_MOBILE_INPUTS_UNCHANGED',len(actual))
