"""Normal child M3U HTTP response handling; only fixed synthetic localhost."""
import os
import hashlib
import runpy
from pathlib import Path
import subprocess
import sys
import tempfile
S=Path(__file__).resolve().parent
R=S.parents[1]
raw=(R/"app/src/main/java/com/fongmi/android/tv/api/parser/LiveParser.java").read_bytes()
assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()=="055a96b3367a24320053379fd00fed4f3cd47a8e"
recipe=runpy.run_path(str(S/"tv-source.py"))
t=recipe["tv_live_child_http_status"](raw.decode()) if "tv_live_child_http_status" in recipe else raw.decode()
def take(a,b):
    i=t.index(a)
    return t[i:t.index(b,i+len(a))].rstrip()
product="\n\n".join((
    take("    private static String extract(","    private static void json("),
    take("    private static void apply(Live live","    private static void txt("),
))
fixture=(S/"live-child-status/ChildHttp.java.in").read_text()
case=fixture.replace("/*PRODUCT*/",product)
assert "/*PRODUCT*/" not in case and case!=fixture
mode=sys.argv[1:]
assert mode in ([],["--expect-baseline-defect"])
with tempfile.TemporaryDirectory(prefix="tv-child-catalog-") as d:
    j=Path(d)/"ChildHttp.java"
    j.write_text(case)
    cp=runpy.run_path(str(S/"test-tv-epg-empty-day.py"))["locked_classpath"]()
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","--add-modules","jdk.httpserver",
       "-cp",cp,"-d",d,str(j)],check=True,timeout=35)
    subprocess.run(["java","--add-modules","jdk.httpserver","-cp",d+os.pathsep+cp,
       "ChildHttp","stock" if mode else "candidate"],check=True,timeout=25)
