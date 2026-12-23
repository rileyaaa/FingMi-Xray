"""Replay ordinary source changes during a real synthetic localhost options request."""
from pathlib import Path
import hashlib
import os
import runpy
import subprocess
import tempfile

D=Path(__file__).resolve().parent
ROOT=D.parents[1]
GSON_REL="com/google/code/gson/gson/2.15.0/gson-2.15.0.jar"
GSON_PIN="96d3dd843dc2911de01cdabcd50064cb9e860353102a0a78c96fd833d396fc7d"
JAVA="app/src/main/java/com/fongmi/android/tv/api/config"
BASELINE={
    "VodConfig.java":"fcd670205d27460de51823072a06244a8269b1bd",
    "BaseConfig.java":"ab4920797e41bc99b2ea5b9fe024631bbf5ea3bc",
}
def require(ok,reason):
    if not ok:raise ValueError(reason)
def take(v,a,b):
    i=v.index(a);return v[i:v.index(b,i+len(a))].rstrip()
def source(name):
    f=ROOT/JAVA/name
    raw=f.read_bytes()
    require(f.resolve(strict=True)==f and hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==BASELINE[name],"Source changed; revalidate the normal VOD contrast")
    return raw.decode("utf-8")
def locked_gson():
    jar=ROOT/"m2"/GSON_REL
    require(jar.is_file() and jar.resolve(strict=True)==jar and jar.stat().st_size==316396,"Missing regular pinned Gson")
    require(f"{GSON_PIN} 316396 central {GSON_REL}" in (D/"assemble-maven.lock").read_text().splitlines()
        and f"{GSON_PIN} {jar.name} https://repo.maven.apache.org/maven2/{GSON_REL}" in (D/"app-dlna.lock").read_text().splitlines()
        and hashlib.sha256(jar.read_bytes()).hexdigest()==GSON_PIN,"Wrong pinned Gson")
    return jar
def run():
    java=locked_gson()
    g=runpy.run_path(str(D/"tv-source.py"))
    src=g["vod_commit_base"](source("BaseConfig.java"))
    vanilla=g["tv_vod_live_handoff"](g["tv_vod_ordinary_status"](g["vod_selection"](source("VodConfig.java"))))
    candidate=g["tv_direct_vod_option_publication"](vanilla)
    base="\n".join((take(src,"    protected final BooleanSupplier loadOwner()", "    public void load(Callback callback)"),
                    take(src,"    protected JsonArray fetchArray(", "    /** Retire readiness when a source selection")))
    fixture=(D/"vod-options-publication"/"Exercise.java.in").read_text()
    require(fixture.count("/*BASE*/")==fixture.count("/*PRODUCTION*/")==1,"Fixture projection anchors")
    with tempfile.TemporaryDirectory(prefix="tv593-vod-options-") as fresh:
        for key,product in (("old",vanilla),("new",candidate)):
            folder=Path(fresh)/key;folder.mkdir()
            payload=take(product,"    private ParsedNotice parseConfig(", "    private void initLive(")
            f=folder/"Exercise.java"
            f.write_text(fixture.replace("/*BASE*/",base).replace("/*PRODUCTION*/",payload))
            opts=["java","--add-modules","jdk.httpserver"]
            subprocess.run([*opts,"-m","jdk.compiler/com.sun.tools.javac.Main","-cp",str(java),"-d",str(folder),str(f)],check=True,timeout=30)
            cmd=[*opts,"-cp",str(folder)+os.pathsep+str(java),"Exercise"]
            subprocess.run(cmd+[key],check=True,timeout=20)
            if key=="old":
                old=subprocess.run(cmd+["new"],capture_output=True,text=True,timeout=20)
                require(old.returncode==1 and "AssertionError: observed exact production return" in old.stderr,"Missing exact source-race negative")
                print("TV_VOD_PLAIN_OPTIONS exact original fails latest-selection contract",flush=True)
if __name__=="__main__":run()
