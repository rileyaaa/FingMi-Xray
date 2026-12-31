#!/usr/bin/env python3
"""Install only the checksummed current-source bridge, retaining its matching source."""
import hashlib, io, json, re, sys
from pathlib import Path, PurePosixPath
from zipfile import ZipFile
archive,target=Path(sys.argv[1]),Path(sys.argv[2])
sha=lambda data:hashlib.sha256(data).hexdigest()
blob=archive.read_bytes()
if len(blob)!=25089311 or sha(blob)!="68dcc5eddc3ec250e83ff5fd3e8f500980268b3456b76677efdf9ce511347906":
 raise SystemExit("Different current-bridge input archive")
with ZipFile(io.BytesIO(blob)) as z:
 files={i.filename for i in z.infolist() if not i.is_dir()}
 expected={"bridge.aar","source-and-recipe.tar.gz","TV598_BRIDGE_SOURCE.json","SHA256SUMS","README.txt"}
 if files!=expected or len(z.infolist())!=len(expected): raise SystemExit("Unexpected bridge archive entries")
 data={name:z.read(name) for name in files}
pins={}
for line in data["SHA256SUMS"].decode().splitlines():
 match=re.fullmatch(r"([0-9a-f]{64})  (bridge\.aar|source-and-recipe\.tar\.gz|TV598_BRIDGE_SOURCE\.json)",line)
 if not match or match[2] in pins: raise SystemExit("Bad bridge checksum record")
 pins[match[2]]=match[1]
if set(pins)!=expected-{"SHA256SUMS","README.txt"}: raise SystemExit("Incomplete bridge checksums")
for name,pin in pins.items():
 if sha(data[name])!=pin: raise SystemExit("Bridge input corrupt: "+name)
receipt=json.loads(data["TV598_BRIDGE_SOURCE.json"])
if receipt["source_commit"]!="4d8fc50defb36e6a652696db18ad2a1a555f9b19":
 raise SystemExit("Unexpected bridge source commit")
for row in receipt["source_files"]:
 pin,name=row.split("  ",1)
 path=PurePosixPath(name)
 if path.is_absolute() or ".." in path.parts: raise SystemExit("Invalid bridge source path")
 source=target/"native-bridge"/path
 if sha(source.read_bytes())!=pin: raise SystemExit("Bridge binary no longer matches staged source: "+name)
with ZipFile(io.BytesIO(data["bridge.aar"])) as aar:
 for abi in ("arm64-v8a","armeabi-v7a"):
  names=[name for name in aar.namelist() if name.startswith("jni/"+abi+"/") and name.endswith(".so")]
  if len(names)!=1: raise SystemExit("Missing/ambiguous bridge ABI: "+abi)
  if aar.read(names[0])[:4]!=b"\x7fELF": raise SystemExit("Not an ELF bridge")
(target/"app/open/bridge.aar").write_bytes(data["bridge.aar"])
(target/"TV598_BRIDGE_SOURCE.json").write_bytes(data["TV598_BRIDGE_SOURCE.json"])
(target/"TV598_BRIDGE_SOURCE_PACKAGE.tar.gz").write_bytes(data["source-and-recipe.tar.gz"])
print("TV598_CURRENT_BRIDGE_INSTALLED",pins["bridge.aar"],"two ABIs; matching staged source; NOT Android runtime")
