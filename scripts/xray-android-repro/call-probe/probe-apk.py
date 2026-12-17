"""Build the optional test-only BridgeCallProbe. Signing stays with the existing disposable pair."""
from pathlib import Path
import re
import subprocess
import zipfile

SOURCE = Path(__file__).resolve().parent
PACKAGE = "org.fingmi593.bridgecallproof"
TARGET = "com.fongmi.android.tv"
MAX_APK = 65536


def verify(tree, names, dex, generated):
    if not (PACKAGE in tree and TARGET in tree and ".BridgeCallProbe" in tree and
            re.search(r":testOnly\(0x[0-9a-f]+\)=true\b",tree) and
            re.search(r":allowBackup\(0x[0-9a-f]+\)=false\b",tree) and
            re.search(r":usesCleartextTraffic\(0x[0-9a-f]+\)=false\b",tree) and
            not re.search(r"\bE: (activity|service|receiver|provider|uses-permission)\b",tree) and
            tree.count("E: instrumentation ")==1 and set(names) in ({"AndroidManifest.xml","classes.dex"}, {"AndroidManifest.xml","classes.dex","resources.arsc"}) and len(names)==len(set(names)) and
            dex==generated and all(b in dex for b in (b"com.fingmi593.bridge.Bridge",b"go.Seq",b"CHECK_ENTER",b"VERSION_ENTER")) and
            not any(b in dex for b in (b"vless://",b"https://",b"startXray",b"java/net/",b"java/lang/Runtime"))):
        raise ValueError("XRAY_CALL_PROBE_UNSIGNED")


def build(gate, sdk, work):
    scratch=work/"bridge-call-helper"
    scratch.mkdir(mode=0o700)
    classes,dex=scratch/"classes",scratch/"dex"
    classes.mkdir();dex.mkdir()
    sdkjar=sdk/"platforms/android-37.0/android.jar"
    def command(*args):
        return subprocess.run(args,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=40,
                              env={"PATH":str(gate.java.parent)+":/usr/bin:/bin","JAVA_HOME":str(gate.java.parents[1])}).stdout
    command(gate.java.with_name("javac"),"--release","17","-encoding","UTF-8","-proc:none",
            "-cp",sdkjar,"-d",classes,SOURCE/"BridgeCallProbe.java")
    code=scratch/"helper.jar"
    command(gate.java.with_name("jar"),"--create","--file",code,"-C",classes,".")
    command(gate.tools/"d8","--release","--min-api","24","--lib",sdkjar,"--output",dex,code)
    raw,aligned=scratch/"unsigned.apk",scratch/"aligned.apk"
    command(gate.tools/"aapt2","link","-I",sdkjar,"-o",raw,"--manifest",SOURCE/"AndroidManifest.xml")
    with zipfile.ZipFile(raw,"a") as z:z.write(dex/"classes.dex","classes.dex",compress_type=zipfile.ZIP_STORED)
    command(gate.tools/"zipalign","-P","16","4",raw,aligned)
    tree=command(gate.tools/"aapt2","dump","xmltree",aligned,"--file","AndroidManifest.xml").decode()
    with zipfile.ZipFile(aligned) as z:verify(tree,z.namelist(),z.read("classes.dex"),(dex/"classes.dex").read_bytes())
    return aligned
