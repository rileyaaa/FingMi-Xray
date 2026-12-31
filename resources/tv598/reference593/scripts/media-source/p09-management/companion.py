"""Unsigned test actor and owner-only ephemeral install. Caller holds the existing single key."""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import os
import re
import runpy
import stat
import subprocess
import time
import zipfile

HERE=Path(__file__).resolve().parent
PKG="org.fingmi593.p09management"
CLS="org.fingmi593.wholeproof.P09Management"
COMPONENT=PKG+"/"+CLS
APK_LIMIT=64*1024
DEX_LIMIT=192*1024
NAMES=("P09Optics.java","P09Capture.java","P09ReadUi.java","P09Management.java")
HEX=re.compile(r"[a-f0-9]{64}")
MODES=("P09_MGMT_UI","P09_MGMT_PIXEL","P09_MGMT_PIXEL_PAIR")

def need(x,reason):
    if not x:raise ValueError(reason)

def bytes_at(p,limit):
    st=p.lstat()
    need(p.resolve()==p and stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_uid==os.getuid() and
         1<=st.st_size<=limit,"P09_MGMT_HELPER_FILE")
    with p.open("rb") as f:
        q=os.fstat(f.fileno());b=f.read(limit+1)
    need((q.st_dev,q.st_ino,q.st_mtime_ns,q.st_size)==(st.st_dev,st.st_ino,st.st_mtime_ns,st.st_size) and
         len(b)==st.st_size,"P09_MGMT_HELPER_FILE")
    return b

def manifest(tree):
    # Build Tools 37 actually emits the full namespace URI. Parse each
    # attribute on its own element; a prefix on a different URI is not Android.
    need(type(tree) is str and 0<len(tree)<=32768,"P09_MGMT_HELPER_MANIFEST")
    headers=list(re.finditer(r"(?m)^[ \t]*E: ([a-z-]+)(?: \(line=\d+\))?[ \t]*$",tree))
    need([m[1] for m in headers]==["manifest","uses-sdk","application","instrumentation"] and
         len(re.findall(r"(?m)^[ \t]*E:",tree))==4,"P09_MGMT_HELPER_COMPONENTS")
    ns="http://schemas.android.com/apk/res/android:"
    populated=[]
    for i,m in enumerate(headers):
        tail=tree[m.end():headers[i+1].start() if i+1<len(headers) else len(tree)]
        attrs={}
        for row in tail.splitlines():
            if not row.strip():continue
            a=re.fullmatch(r'[ \t]*A: ([^\s(=]+)(?:\(0x[0-9a-f]{8}\))?=([^\r\n]*?)(?: \(Raw: "([^"\r\n]*)"\))?',row)
            need(a is not None,"P09_MGMT_HELPER_ATTRIBUTES")
            name=a[1]
            if name.startswith(ns):name="android:"+name[len(ns):]
            # The legacy short namespace shape is not accepted. Using an
            # arbitrary XML prefix is not a valid runtime Android attribute.
            else:need(not name.startswith("android:"),"P09_MGMT_HELPER_ATTRIBUTE_NAMESPACE")
            need(name not in attrs,"P09_MGMT_HELPER_ATTRIBUTES")
            attrs[name]=(a[2],a[3])
        populated.append(attrs)
    plain=("package","platformBuildVersionCode","platformBuildVersionName","android:compileSdkVersion","android:compileSdkVersionCodename")
    expected=[{"package":{f'"{PKG}"'}},
      {"android:minSdkVersion":{"30","0x1e"},"android:targetSdkVersion":{"37","0x25"}},
      {"android:testOnly":{"true"},"android:allowBackup":{"false"}},
      {"android:name":{f'"{CLS}"'},"android:targetPackage":{f'"{PKG}"'}}]
    for i,(got,want) in enumerate(zip(populated,expected,strict=True)):
        need(set(got)<=set(plain if i==0 else want) and set(want)<=set(got),"P09_MGMT_HELPER_ATTRIBUTES")
        for field,values in want.items():
            item,raw=got[field]
            need(item in values and (raw is None or '"'+raw+'"' in values),"P09_MGMT_HELPER_MANIFEST")

def apk(path,expected_sha=None):
    content=bytes_at(path,APK_LIMIT)
    if expected_sha is not None:
        need(HEX.fullmatch(expected_sha) and sha256(content).hexdigest()==expected_sha,"P09_MGMT_HELPER_PIN")
    with zipfile.ZipFile(path) as z:
        members=z.namelist()
        required={"AndroidManifest.xml","classes.dex"}
        need(len(members)==len(set(members)) and required<=set(members)<=required|{"resources.arsc"} and
             all(0<i.file_size<=(DEX_LIMIT if i.filename=="classes.dex" else 16*1024) for i in z.infolist()),
             "P09_MGMT_HELPER_MEMBERS")
        data=z.read("classes.dex")
        payload={name:sha256(z.read(name)).hexdigest() for name in members}
        need(data[:4]==b"dex\n" and data[7:8]==b"\0" and all(x in data for x in
               (CLS.replace(".","/").encode(),b"P09_MGMT_PIXEL_PAIR",b"P09_MGMT_PAIR;",b"P09_MGMT_PIXEL",b"P09_MGMT_UI")) and
             all(x not in data for x in (b"vless://",b"https://",b"android.permission",b"injectInputEvent",b"ACTION_SET_TEXT")),
             "P09_MGMT_HELPER_DEX")
    return sha256(content).hexdigest(),tuple(sorted(payload.items()))

def build(gate,sdk,work,*,deadline,clock=time.monotonic):
    """Build only under same stock build owner and previously locked SDK/buildtools. No keys."""
    need(deadline-clock()>=82 and work.resolve()==work and work.is_dir(),"P09_MGMT_HELPER_BUILD_BUDGET")
    sdkjar=sdk/"platforms/android-37.0/android.jar"
    checks=(sdkjar,gate.tools/"d8",gate.tools/"aapt2",gate.tools/"zipalign",gate.java.with_name("javac"),gate.java.with_name("jar"))
    need(all(x.is_file() for x in checks),"P09_MGMT_HELPER_OFFICIAL_SDK_MISSING")
    d=work/"p09-controller";d.mkdir(mode=0o700)
    c=d/"classes";c.mkdir(mode=0o700);dex=d/"dex";dex.mkdir(mode=0o700)
    def call(name,*args,timeout=20):
        rem=deadline-clock()
        need(rem>2,"P09_MGMT_HELPER_BUILD_BUDGET")
        try:
            r=subprocess.run(args,check=True,capture_output=True,timeout=min(timeout,rem-1),
                env={"PATH":str(gate.java.parent)+":/usr/bin:/bin","JAVA_HOME":str(gate.java.parent.parent)})
        except (OSError,subprocess.SubprocessError):raise ValueError("P09_MGMT_HELPER_"+name) from None
        need(clock()<deadline,"P09_MGMT_HELPER_BUILD_BUDGET")
        return r.stdout
    call("JAVAC",checks[4],"--release","17","-proc:none","-encoding","UTF-8","-cp",sdkjar,"-d",c,*(HERE/n for n in NAMES))
    jar=d/"probe.jar";call("JAR",checks[5],"--create","--file",jar,"-C",c,".")
    call("D8",checks[1],"--release","--min-api","30","--lib",sdkjar,"--output",dex,jar)
    temp=d/"unsigned-unaligned.apk"
    call("AAPT2",checks[2],"link","-I",sdkjar,"-o",temp,"--manifest",HERE/"AndroidManifest.xml")
    payload=bytes_at(dex/"classes.dex",DEX_LIMIT)
    with zipfile.ZipFile(temp,"a") as out:
        members=out.namelist()
        need(members in (["AndroidManifest.xml"],["AndroidManifest.xml","resources.arsc"]),
             "P09_MGMT_HELPER_LINK_CONTENTS")
        out.writestr("classes.dex",payload,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    out=d/"unsigned.apk"
    call("ALIGN",checks[3],"-P","16","4",temp,out)
    manifest(call("MANIFEST_DUMP",checks[2],"dump","xmltree",out,"--file","AndroidManifest.xml").decode("utf-8","strict"))
    pin,payload_pin=apk(out)
    need(dict(payload_pin)["classes.dex"]==sha256(payload).hexdigest(),"P09_MGMT_HELPER_POST_ALIGN")
    return out,pin,payload_pin

def sealed(gate,signed,cert,payload_pin):
    # Separate from build. Caller signed with the one existing test key and
    # retains its original stock and WholeProof pair/caps. No signing here.
    gate.verify_signature(signed,cert)
    gate.verify_alignment(signed)
    pin,seen=apk(signed)
    need(type(payload_pin) is tuple and seen==payload_pin,"P09_MGMT_HELPER_SIGNED_CONTENT")
    return pin

def readback(tv,sha):
    sh=tv["shell"]
    uid=sh("pm","list","packages","-U","--user","0",PKG,timeout=4)
    path=sh("pm","path",PKG,timeout=4)
    m=re.fullmatch(r"package:(/data/app/[a-zA-Z0-9_./~+=-]{1,180}/base[.]apk)",path)
    if not m or ".." in m[1] or not re.fullmatch(r"package:"+re.escape(PKG)+r" uid:1[0-9]{4}",uid):return False
    h=sh("sha256sum",m[1],timeout=5)
    return h.split()==[sha,m[1]]

def present_uid(sh):
    raw=sh("pm","list","packages","-U","--user","0",PKG,timeout=4)
    if raw=="":return None
    m=re.fullmatch(r"package:"+re.escape(PKG)+r" uid:(1[0-9]{4})",raw)
    need(m is not None,"P09_MGMT_HELPER_PACKAGE_SCOPE")
    return int(m[1])

def installed(tv):
    return present_uid(tv["shell"]) is not None

@contextmanager
def with_helper(tv,path,sha,*,deadline,cleanup_deadline,cleanup_tv=None,clock=time.monotonic):
    """Only call after same-job signed companion and stock owner have been verified."""
    need(cleanup_deadline-deadline>=34 and deadline-clock()>=38 and not installed(tv),"P09_MGMT_HELPER_INSTALL_SCOPE")
    apk(path,sha)
    def command(mode,*,timeout=5,slot=None):
        need(mode in MODES and deadline-clock()>timeout+1,"P09_MGMT_PROBE_SCOPED")
        extras=()
        if slot is not None:
            need(mode=="P09_MGMT_PIXEL_PAIR" and type(slot) is tuple and len(slot)==2 and
                 all(type(n) is int and 0<n<10**12 for n in slot) and 250<=slot[1]-slot[0]<=600,
                 "P09_MGMT_PROBE_SLOT")
            extras=("-e","cueFrom",str(slot[0]),"-e","cueUntil",str(slot[1]))
        result=tv["shell"]("am","instrument","-w","-r","-e","mode",mode,*extras,COMPONENT,timeout=timeout,check=False)
        need(clock()<deadline,"P09_MGMT_PROBE_SCOPED")
        return result
    retirement=tv if cleanup_tv is None else cleanup_tv
    try:
        r=tv["adb"]("install","-t","--streaming","--no-incremental",str(path),timeout=25,check=False)
        need(r.returncode==0 and r.stdout.splitlines() in (["Success"],["Performing Streamed Install","Success"])
             and clock()<deadline and readback(tv,sha),"P09_MGMT_HELPER_INSTALLED_BYTES")
        sh=tv["shell"]
        components=sh("pm","list","instrumentation",PKG,timeout=5).splitlines()
        need(components==[f"instrumentation:{COMPONENT} (target={PKG})"],"P09_MGMT_HELPER_SELF_TARGET")
        yield command
    finally:
        need(clock()+23<cleanup_deadline,"P09_MGMT_HELPER_CLEAN_BUDGET")
        if installed(retirement):
            need(readback(retirement,sha),"P09_MGMT_HELPER_CLEAN_OWNER")
            status=retirement["adb"]("uninstall",PKG,timeout=12,check=False)
            need(status.returncode==0 and status.stdout.splitlines()==["Success"] and not installed(retirement),
                 "P09_MGMT_HELPER_NOT_REMOVED")
