"""Build an independent, self-targeted L05 helper, only via the existing scoped signer."""
from pathlib import Path
import re
import subprocess as sp
import zipfile

BASE=Path(__file__).resolve().parent
PKG="org.fingmi593.l05proof"
MAX_HELPER=128*1024


def need(ok,why):
    if not ok:raise ValueError(why)


def verify(tree, members):
    elements=re.findall(r"(?m)^\s*E: ([a-zA-Z0-9_-]+)\b",tree)
    manifest=re.findall(r'\bA: package="([^"\r\n]+)"',tree)
    target=re.findall(r'\bA: android:targetPackage(?:\(0x[0-9a-f]+\))?="([^"\r\n]+)"',tree)
    instrumentation=re.findall(r'\bA: android:name(?:\(0x[0-9a-f]+\))?="([^"\r\n]+)"',tree)
    need(manifest==[PKG] and target==[PKG] and instrumentation in ([PKG+".L05Probe"],[".L05Probe"]) and
         elements==["manifest","uses-sdk","application","instrumentation"] and
         re.search(r":testOnly\(0x[0-9a-f]+\)=true\b",tree) and
         re.search(r":allowBackup\(0x[0-9a-f]+\)=false\b",tree) and
         re.search(r":usesCleartextTraffic\(0x[0-9a-f]+\)=false\b",tree) and
         re.search(r":useEmbeddedDex\b",tree) is None and
         len(members)==len(set(members)) and set(members)<={"AndroidManifest.xml","classes.dex","resources.arsc"} and
         {"AndroidManifest.xml","classes.dex"}<=set(members),"L05_HELPER_MANIFEST_SCOPE")


def verify_code(code,expected):
    need(code==expected and code.startswith(b"dex\n") and b"org/fingmi593/l05proof/L05Probe" in code and
         b"L05_LONG_DISPATCHED" in code and b"L05_UNWITNESSED" in code and
         not any(x in code for x in (b"vless://",b"trojan://",b"https://",b"ACTION_SET_TEXT",b"/.WholeProof")),
         "L05_HELPER_DEX_SCOPE")


def build(gate,sdk,work):
    scratch=work/"l05-helper"
    scratch.mkdir(mode=0o700)
    jar=sdk/"platforms/android-37.0/android.jar"
    java, tools = gate.java, gate.tools
    clean={"PATH":str(java.parent)+":/usr/bin:/bin","JAVA_HOME":str(java.parents[1])}
    def run(*cmd):
        return sp.run(cmd,check=True,timeout=40,stdout=sp.PIPE,stderr=sp.PIPE,env=clean)
    obj=scratch/"classes";obj.mkdir()
    dex=scratch/"dex";dex.mkdir()
    raw=scratch/"unsigned.apk"
    aligned=scratch/"aligned.apk"
    run(java.with_name("javac"),"--release","17","-encoding","UTF-8","-proc:none","-cp",jar,
        "-d",obj,BASE/"L05Facts.java",BASE/"L05Probe.java")
    run(java.with_name("jar"),"--create","--file",scratch/"l05.jar","-C",obj,".")
    run(tools/"d8","--release","--min-api","30","--lib",jar,"--output",dex,scratch/"l05.jar")
    run(tools/"aapt2","link","-I",jar,"-o",raw,"--manifest",BASE/"AndroidManifest.xml")
    with zipfile.ZipFile(raw,"a") as z:
        names=z.namelist()
        need(len(set(names))==len(names) and "classes.dex" not in names,"L05_HELPER_ARCHIVE_SCOPE")
        z.write(dex/"classes.dex","classes.dex",compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    run(tools/"zipalign","-P","16","4",raw,aligned)
    tree=run(tools/"aapt2","dump","xmltree",aligned,"--file","AndroidManifest.xml").stdout.decode("utf-8")
    with zipfile.ZipFile(aligned) as z:
        verify(tree,z.namelist())
        verify_code(z.read("classes.dex"),(dex/"classes.dex").read_bytes())
    need(0<aligned.stat().st_size<=112*1024,"L05_UNSIGNED_HELPER_CAP")
    return aligned
