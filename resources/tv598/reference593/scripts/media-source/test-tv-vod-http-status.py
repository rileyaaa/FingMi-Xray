from pathlib import Path
import re,os,subprocess,tempfile,sys,runpy,hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
D=HERE/"vod-http-status"
def pinned(name,wanted):
    raw=(ROOT/name).read_bytes()
    assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==wanted
    return raw.decode()
d=pinned("catvod/src/main/java/com/github/catvod/utils/Decoder.java","fb6fd9260d6dff5c01b70c39a9825a5a1d584284")
vod=pinned("app/src/main/java/com/fongmi/android/tv/api/config/VodConfig.java","fcd670205d27460de51823072a06244a8269b1bd")
args=tuple(sys.argv[1:])
assert args in ((),("--expect-pinned-original",))
gen=HERE/"tv-source.py"
old=bool(args)
if old: assert hashlib.sha1(b"blob "+str(len(gen.read_bytes())).encode()+b"\0"+gen.read_bytes()).hexdigest()=="38a1bccccc4fb86bfc07d7158576a5d381d5b3a9"
transform=runpy.run_path(str(gen))
s=transform["vod_selection"](vod)
if "tv_vod_ordinary_status" in transform:
    s=transform["tv_vod_ordinary_status"](s)
def take(s,a,b):
    i=s.index(a);return s[i:s.index(b,i+len(a))].rstrip()
decoder=take(d,"    public static String getJson(","    private static String verify(")
fixture=(D/"OrdinaryStatus.java.in").read_text().replace("/*DECODER*/",decoder)
methods=take(s,"    private ParsedNotice readConfig(","    @Override\n    protected boolean isLoaded()")
methods+="\n"+take(s,"    private ParsedNotice checkJson(","    private ParsedNotice parseConfig(")
methods=methods.rstrip()
a=methods.rfind("\n    }");assert a>0
methods=methods[:a+6].rstrip()
assets=HERE/"test-tv-epg-empty-day.py"
cp=runpy.run_path(str(assets))["locked_classpath"]()
with tempfile.TemporaryDirectory(prefix="normal-catalogue-http-") as t:
    out=Path(t); j=out/"OrdinaryStatus.java";j.write_text(fixture.replace("/*PRODUCT*/",methods))
    # This fixture does not consult the authentication marker. The constant
    # is the standard HTTP header name (library doubles remain unprivileged).
    h=out/"com/google/common/net/HttpHeaders.java";h.parent.mkdir(parents=True)
    h.write_text('package com.google.common.net; public final class HttpHeaders { public static final String AUTHORIZATION="Authorization"; }')
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","--add-modules","jdk.httpserver",
                    "-cp",cp,"-d",t,str(j),str(h)],check=True,timeout=30)
    subprocess.run(["java","--add-modules","jdk.httpserver","-cp",t+os.pathsep+cp,"OrdinaryStatus",
                    "stock" if old else "candidate"],check=True,timeout=25)
