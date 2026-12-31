#!/usr/bin/env python3
"""Typecheck owned real media Java separately so missing App extensions cannot hide its errors."""
import argparse, json, os, subprocess
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument("target",type=Path)
a=p.parse_args()
record=a.target/"TV598_COMPILE_CLASSPATH.json"
if not record.exists():
    raise SystemExit("Real Android compiler classpath was not reached")
paths=json.loads(record.read_text())
if not paths:
    raise SystemExit("Empty actual compiler classpath")
for path in paths:
    if not Path(path).exists():
        print("TV598_UNUSED_CLASSPATH_ENTRY",path,flush=True)
# Preserve javac's actual classpath, including nonexistent optional generated directories.
sources=sorted((a.target/"app/src/main/java/androidx/media3").rglob("*.java"))
out=a.target/"owned-media-typecheck"
out.mkdir()
cmd=["javac","-source","21","-target","21","-proc:none","-Xmaxerrs","2000","-cp",os.pathsep.join(paths),
     "-d",str(out),*[str(path) for path in sources]]
status=subprocess.run(cmd).returncode
print("TV598_OWNED_MEDIA_TYPECHECK",len(sources),"sources; exit",status,"; not APK/Android runtime",flush=True)
raise SystemExit(status)
