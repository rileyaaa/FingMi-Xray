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
    # Build Tools 37 uses XmlPrinter's full namespace URI, not the
    # source file's arbitrary XML prefix. Bind the facts to their element.
    need(type(tree) is str and 0<len(tree)<=32768, "L05_HELPER_MANIFEST_SCOPE")
    headers=list(re.finditer(r"(?m)^[ \t]*E: ([A-Za-z0-9_-]+)(?: \(line=\d+\))?[ \t]*$",tree))
    need([m[1] for m in headers]==["manifest","uses-sdk","application","instrumentation"] and
         len(re.findall(r"(?m)^[ \t]*E:",tree))==4, "L05_HELPER_MANIFEST_SCOPE")
    blocks=[tree[m.end():(headers[i+1].start() if i+1<len(headers) else len(tree))]
            for i,m in enumerate(headers)]
    ns="http://schemas.android.com/apk/res/android:"
    def exact(block, name, acceptable, *, quoted=False):
        rows=re.findall(r"(?m)^[ \t]*A: "+re.escape(name)+r"(?:\(0x[\da-f]{8}\))?=(.*)$",block)
        if len(rows)!=1:return False
        result=re.fullmatch(r'([^\r\n]*?)(?: \(Raw: "([^"\r\n]*)"\))?',rows[0])
        forms={f'"{value}"' if quoted else value for value in acceptable}
        return bool(result and result[1] in forms and (result[2] is None or result[2] in acceptable))
    scope="L05_HELPER_MANIFEST_SCOPE"
    need(exact(blocks[0],"package",{PKG},quoted=True) and
         exact(blocks[1],ns+"minSdkVersion",{"30"}) and exact(blocks[1],ns+"targetSdkVersion",{"30"}) and
         exact(blocks[2],ns+"testOnly",{"true"}) and exact(blocks[2],ns+"allowBackup",{"false"}) and
         exact(blocks[2],ns+"usesCleartextTraffic",{"false"}) and
         exact(blocks[3],ns+"name",{PKG+".L05Probe",".L05Probe"},quoted=True) and
         exact(blocks[3],ns+"targetPackage",{PKG},quoted=True) and
         re.search(r"(?m)^[ \t]*A: [^=\r\n]*:useEmbeddedDex\b",tree) is None and
         len(members)==len(set(members)) and set(members)<={"AndroidManifest.xml","classes.dex","resources.arsc"} and
         {"AndroidManifest.xml","classes.dex"}<=set(members),scope)


def verify_code(code,expected):
    need(code==expected and code.startswith(b"dex\n") and b"org/fingmi593/l05proof/L05Probe" in code and
         b"L05_LONG_DISPATCHED" in code and b"L05_SHORT_DISPATCHED" in code and b"L05_UNWITNESSED" in code
         and b"L05_ACTIVATION_SHAPE_INCOMPLETE" in code and
         not any(x in code for x in (b"vless://",b"trojan://",b"https://",b"ACTION_SET_TEXT",b"/.WholeProof")),
         "L05_HELPER_DEX_SCOPE")


def build(gate,sdk,work):
    scratch=work/"l05-helper"
    scratch.mkdir(mode=0o700)
    jar=sdk/"platforms/android-37.0/android.jar"
    java, tools = gate.java, gate.tools
    clean={"PATH":str(java.parent)+":/usr/bin:/bin","JAVA_HOME":str(java.parents[1])}
    def run(stage,*cmd):
        try:
            return sp.run(cmd,check=True,timeout=40,stdout=sp.PIPE,stderr=sp.PIPE,env=clean)
        except (OSError,sp.SubprocessError):
            # The command output stays private, and cannot suppress the failed stage.
            raise ValueError("L05_HELPER_"+stage) from None
    obj=scratch/"classes";obj.mkdir()
    dex=scratch/"dex";dex.mkdir()
    raw=scratch/"unsigned.apk"
    aligned=scratch/"aligned.apk"
    run("JAVAC",java.with_name("javac"),"--release","17","-encoding","UTF-8","-proc:none","-cp",jar,
        "-d",obj,BASE/"L05Facts.java",BASE/"L05Probe.java")
    run("JAR",java.with_name("jar"),"--create","--file",scratch/"l05.jar","-C",obj,".")
    run("D8",tools/"d8","--release","--min-api","30","--lib",jar,"--output",dex,scratch/"l05.jar")
    run("MANIFEST_LINK",tools/"aapt2","link","-I",jar,"-o",raw,"--manifest",BASE/"AndroidManifest.xml")
    try:
        with zipfile.ZipFile(raw,"a") as z:
            names=z.namelist()
            need(len(set(names))==len(names) and "classes.dex" not in names,"L05_HELPER_ARCHIVE_SCOPE")
            z.write(dex/"classes.dex","classes.dex",compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    except (OSError,zipfile.BadZipFile):
        raise ValueError("L05_HELPER_ARCHIVE_ASSEMBLY") from None
    run("ALIGN",tools/"zipalign","-P","16","4",raw,aligned)
    output=run("MANIFEST_DUMP",tools/"aapt2","dump","xmltree",aligned,"--file","AndroidManifest.xml").stdout
    try:
        tree=output.decode("utf-8")
        with zipfile.ZipFile(aligned) as z:
            verify(tree,z.namelist())
            verify_code(z.read("classes.dex"),(dex/"classes.dex").read_bytes())
    except (OSError,UnicodeError,zipfile.BadZipFile):
        raise ValueError("L05_HELPER_ARCHIVE_READBACK") from None
    need(0<aligned.stat().st_size<=112*1024,"L05_UNSIGNED_HELPER_CAP")
    return aligned
