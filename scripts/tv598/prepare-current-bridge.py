#!/usr/bin/env python3
"""Prepare a new, explicitly versioned source snapshot; never reuse a 593 output checksum."""
import argparse, hashlib, json, re, shutil, subprocess, tarfile
from datetime import datetime, timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
REFERENCE="8d50133253ad856672bff0b656a3a4b7ffdea421"
OLD="v0.0.0-20261210060408-7a27ae70f699"
p=argparse.ArgumentParser()
p.add_argument("reference",type=Path)
p.add_argument("target",type=Path)
a=p.parse_args()
def git(root,*args): return subprocess.check_output(["git",*args],cwd=root,text=True).strip()
def sha(data): return hashlib.sha256(data).hexdigest()
if git(a.reference,"rev-parse","HEAD")!=REFERENCE: raise SystemExit("Unexpected producer reference")
if a.target.exists() or a.target.is_symlink(): raise SystemExit("Use an absent isolated target")
head=git(ROOT,"rev-parse","HEAD")
stamp=datetime.fromtimestamp(int(git(ROOT,"show","-s","--format=%ct","HEAD")),timezone.utc).strftime("%Y%m%d%H%M%S")
version="v0.0.0-"+stamp+"-"+head[:12]
a.target.mkdir(parents=True)
recipe=a.target/"scripts/xray-android-repro"
recipe.mkdir(parents=True)
for name in ("check-tv.sh","replay.sh","binder.mod","modulezip.go"):
 shutil.copyfile(a.reference/"scripts/xray-android-repro"/name,recipe/name)
source=ROOT/"tv/overrides/native-bridge"
for name in ("go.mod","go.sum"):
 if (source/name).read_bytes()!=(a.reference/"native-bridge"/name).read_bytes(): raise SystemExit("Dependency graph changed")
dest=a.target/"native-bridge"
dest.mkdir()
pins=[]
for path in sorted(source.rglob("*")):
 if path.is_symlink(): raise SystemExit("Symlink source")
 if not path.is_file(): continue
 rel=path.relative_to(source)
 if any(part.startswith(".") for part in rel.parts): raise SystemExit("Hidden source")
 data=path.read_bytes()
 target=dest/rel;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
 pins.append(sha(data)+"  ./"+rel.as_posix())
(recipe/"native-source.sha256").write_text("\n".join(pins)+"\n")
for name in ("check-tv.sh","replay.sh","binder.mod","modulezip.go"):
 path=recipe/name;text=path.read_text()
 if OLD not in text: raise SystemExit("Missing fixed producer version")
 text=text.replace(OLD,version)
 if name=="replay.sh":
  text,n=re.subn(r"cat >\"\$stage/project\.sum\" <<'SUM'\n.*?\nSUM\n","",text,flags=re.S)
  if n!=1: raise SystemExit("Missing old source checksum block")
  text=text.replace('cmp "$stage/project.sum" "$stage/actual.sum" || die "Native module does not match its locked Go checksums"',
                    'cp "$stage/actual.sum" "$stage/project.sum"\n# New snapshot: record its fresh Go sums, never claim the old reproducibility receipt.')
  first=text.index('  printf \'%s\\n\' \\\n')
  last=text.index('\n)',first)
  block=text[first:last]
  if "5fb718ac5965513d7c275f4d1cb8be03f7ad2483fda8b6ad46d9ac1d88d116f6" not in block:
   raise SystemExit("Missing old output checksum")
  text=text[:first]+'  sha256sum bridge.aar bridge-sources.jar > SHA256SUMS\n  sha256sum -c SHA256SUMS'+text[last:]
  text=text.replace('aar="$work/rebuilt/bridge.aar"','aar="$work/rebuilt/bridge.aar"')
 path.write_text(text)
receipt={"state":"NEW_SOURCE_SNAPSHOT_NOT_593_REPRODUCTION_OR_ANDROID_VALIDATION",
         "source_commit":head,"reference_recipe":REFERENCE,"local_module_version":version,
         "source_files":pins,
         "recipe_files":{path.name:sha(path.read_bytes()) for path in sorted(recipe.iterdir())}}
(a.target/"TV598_BRIDGE_SOURCE.json").write_text(json.dumps(receipt,indent=2)+"\n")
shutil.copyfile(a.reference/"LICENSE.md",a.target/"LICENSE.md")
print("TV598_NEW_BRIDGE_SOURCE",head,version,len(pins),"files; unchanged public dependency graph")
