"""Build this self-contained unsigned P10 fixture APK with the existing pinned Android SDK."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile

HERE=Path(__file__).resolve().parent
SDK_SHA="bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177"
MOVIE=(131732,"e4783962a38e48275973b3826806e97cb4ecfab0b20802cbbe41bc28053e0f3f")
PACKAGE="org.fingmi593.p10atlas"
NS="{http://schemas.android.com/apk/res/android}"
SRC=tuple(HERE/n for n in ("Contract.java","PlayerActivity.java","UnusedActivity.java"))

def verify_inputs():
    body=(HERE/"res/raw/p10_control.mp4").read_bytes()
    if (len(body),hashlib.sha256(body).hexdigest())!=MOVIE:raise ValueError("P10_FILM_PIN")
    root=ET.parse(HERE/"AndroidManifest.xml").getroot()
    app=root.find("application")
    if root.attrib.get("package")!=PACKAGE or [x.tag for x in root]!=["uses-sdk","application"] or \
            {x.get(NS+"name") for x in app}!={".PlayerActivity",".UnusedActivity"} or \
            any(app.get(NS+k)!=v for k,v in {"testOnly":"true","allowBackup":"false","usesCleartextTraffic":"false"}.items()):
        raise ValueError("P10_MANIFEST")
    if root.find("uses-sdk").get(NS+"minSdkVersion")!="30":raise ValueError("P10_ANDROID_SCOPE")
    for a in app:
        if a.tag!="activity" or a.get(NS+"exported")!="true" or len(a)!=1:raise ValueError("P10_MANIFEST")
        guard=a.find("intent-filter")
        if guard is None or [x.tag for x in guard]!=["action","category","data"] or \
                guard.find("action").get(NS+"name")!="android.intent.action.VIEW" or \
                guard.find("category").get(NS+"name")!="android.intent.category.DEFAULT" or \
                guard.find("data").attrib!={NS+"scheme":"http",NS+"host":"127.0.0.1",
                                         NS+"path":"/atlas-ep01.mp4",NS+"mimeType":"video/*"}:
            raise ValueError("P10_MANIFEST_ROUTE")
    return body

def run(*cmd):
    return subprocess.check_output(tuple(map(str,cmd)),stdin=subprocess.DEVNULL,stderr=subprocess.STDOUT,timeout=40)

def compile_java(java,platform,classes):
    run(java,"-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-proc:none",
        "-Xlint:all,-classfile,-options","-Werror","-cp",platform,"-d",classes,*SRC)
    out={p.relative_to(classes).as_posix() for p in classes.rglob("*.class")}
    if not all((PACKAGE.replace(".","/")+"/"+v+".class") in out for v in ("Contract","PlayerActivity","UnusedActivity")):
        raise RuntimeError("P10_JAVA_CLASSES_MISSING")
    return out

def regular(p):
    if p.absolute()!=p.resolve(strict=True) or not p.is_file():raise ValueError("P10_LOCAL_SDK_INPUT")
    return p

def check_zip(path,movie):
    with zipfile.ZipFile(path) as zip:
        names=zip.namelist()
        if len(names)!=len(set(names)) or set(names)!={"AndroidManifest.xml","resources.arsc","classes.dex","res/raw/p10_control.mp4"}:
            raise ValueError("P10_PACKAGE_INVENTORY")
        if zip.read("res/raw/p10_control.mp4")!=movie or not zip.read("classes.dex").startswith(b"dex\n"):
            raise ValueError("P10_PACKAGE_VALUE")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--java",type=Path,required=True)
    p.add_argument("--android-jar",type=Path,required=True)
    p.add_argument("--build-tools",type=Path)
    p.add_argument("--output",type=Path)
    p.add_argument("--host-reference-only",action="store_true",
                   help="Java framework class compile only; never packages with a substitute SDK")
    a=p.parse_args()
    plat=regular(a.android_jar)
    java=regular(a.java)
    movie=verify_inputs()
    if a.host_reference_only:
        if a.output or a.build_tools:p.error("host reference cannot produce an APK")
        with tempfile.TemporaryDirectory(prefix="atlas-p10-host-") as tmp:
            out=compile_java(java,plat,Path(tmp))
            print("P10_JAVA_HOST_REFERENCE_COMPILED",len(out),"NOT_AN_APK")
        return
    if not a.output or not a.build_tools:p.error("missing normal pinned SDK options")
    with plat.open("rb") as fd:
        if hashlib.file_digest(fd,"sha256").hexdigest()!=SDK_SHA:raise ValueError("P10_PINNED_SDK_REQUIRED")
    out=a.output.absolute()
    if out.exists() or out.is_symlink() or out.suffix!=".apk" or out.parent!=out.parent.resolve(strict=True):
        raise ValueError("P10_OUTPUT_MUST_BE_NEW")
    aapt,d8,align=(regular(a.build_tools/tool) for tool in ("aapt2","d8","zipalign"))
    with tempfile.TemporaryDirectory(prefix="atlas-p10-apk-",dir=out.parent) as place:
        tmp=Path(place); c=tmp/"classes";c.mkdir(); dex=tmp/"dex";dex.mkdir()
        compile_java(java,plat,c)
        run(d8,"--release","--min-api","30","--lib",plat,"--output",dex,*sorted(c.rglob("*.class")))
        if {f.name for f in dex.iterdir()}!={"classes.dex"}:raise ValueError("P10_DEX_INVENTORY")
        resources=tmp/"res.zip"; raw=tmp/"raw.apk"; aligned=tmp/"aligned.apk"
        run(aapt,"compile","--dir",HERE/"res","-o",resources)
        run(aapt,"link","--no-resource-deduping","-I",plat,"--manifest",HERE/"AndroidManifest.xml","-R",resources,"-o",raw)
        with zipfile.ZipFile(raw,"a",compression=zipfile.ZIP_STORED) as apk:apk.write(dex/"classes.dex","classes.dex")
        run(align,"-P","16","4",raw,aligned);run(align,"-c","-P","16","4",aligned)
        check_zip(aligned,movie)
        manifest=run(aapt,"dump","xmltree",aligned,"--file","AndroidManifest.xml")
        if any(v not in manifest for v in (PACKAGE.encode(),b".PlayerActivity",b".UnusedActivity",b"testOnly")) or \
                re.search(rb"\bE: (uses-permission|service|provider|receiver)\b",manifest):
            raise ValueError("P10_BINARY_MANIFEST")
        with out.open("xb") as handle:handle.write(aligned.read_bytes())
    print("P10_UNSIGNED_READY; NO SIGNING OR INSTALL")

if __name__=="__main__":main()
