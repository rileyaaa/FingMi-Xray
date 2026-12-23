"""Exercise ordinary inline TV live catalogues with original code and bounded localhost."""
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import hashlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "app/src/main/java/com/fongmi/android/tv/api/config/"
PINS = {
    BASE+"LiveConfig.java": "efadf7eb61b84bc6ea3995e144d33d1a617c821a",
    BASE+"BaseConfig.java": "ab4920797e41bc99b2ea5b9fe024631bbf5ea3bc",
    "catvod/src/main/java/com/github/catvod/utils/Decoder.java": "fb6fd9260d6dff5c01b70c39a9825a5a1d584284",
}

def content(name):
    data = (ROOT/name).read_bytes()
    objectid = hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
    if objectid != PINS[name]:
        raise ValueError("Exact source differs; review before reusing contrast")
    return data.decode()

def between(raw,start,end):
    begin=raw.index(start)
    return raw[begin:raw.index(end,begin+len(start))].rstrip()

def run(mode="candidate"):
    a=runpy.run_path(str(HERE/"tv-source.py"))["live_config"](content(BASE+"LiveConfig.java"))
    config=content(BASE+"BaseConfig.java")
    decoder=content("catvod/src/main/java/com/github/catvod/utils/Decoder.java")
    b=lambda start,end:between(a,start,end)
    product = "\n\n".join((
        b("    private Live home;", "    public static LiveConfig get()"),
        b("    public LiveConfig config(", "    @Override\n    protected String getTag()"),
        b("    protected void loadSynchronously(", "    @Override\n    protected boolean isLoaded()").replace("\n    @Override\n", "\n"),
        b("    private Live parseText(", "    public void setKeep("),
        b("    public List<Live> getLives()", "    private static class Loader"),
    ))
    for method in ("config", "clear"):
        product=product.replace("public LiveConfig "+method+"(", "public Catalogue "+method+"(")
    lock=between(config,"    protected final void changeLoadSelection(","    public final boolean hasCompletedAsyncLoad()").replace("protected final ", "")
    owner=between(config,"    public final BooleanSupplier currentLoad(","    public void load(Callback callback)")
    load=between(decoder,"    public static Content load(String url, String tag, Auth.Context auth)","    private static String verify(")
    fixture=(HERE/"live-json-ownership/Catalogue.java.in").read_text()
    for token,value in {"PRODUCT":product,"LOCK":lock,"OWNER":owner,"DECODER":load}.items():
        key="/*"+token+"*/"
        if fixture.count(key)!=1:
            raise ValueError("Fixture projection anchor differs")
        fixture=fixture.replace(key,value)
    with tempfile.TemporaryDirectory(prefix="tv-live-ordinary-catalogue-") as tmp:
        root=Path(tmp)
        j=root/"Catalogue.java"
        j.write_text(fixture)
        cp=runpy.run_path(str(HERE/"test-tv-epg-empty-day.py"))["locked_classpath"]()
        java=["java","--add-modules","jdk.httpserver","-cp",tmp+os.pathsep+cp,"Catalogue"]
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","--add-modules","jdk.httpserver",
                        "-cp",cp,"-d",tmp,str(j)],check=True,timeout=32)
        subprocess.run(java+[mode],check=True,timeout=35)

if __name__=="__main__":
    args=tuple(sys.argv[1:])
    modes={(): "candidate", ("--expect-baseline-defect",): "stock",
           ("--expect-empty-options-baseline",): "previous"}
    if args not in modes:raise SystemExit("unknown scope")
    run(modes[args])
