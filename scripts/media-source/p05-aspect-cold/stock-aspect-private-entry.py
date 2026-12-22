"""Inactive local entry for the sole synthetic aspect persistence candidate.
This module does not register a marker, edit a workflow, sign or install anything.
"""
from pathlib import Path
from contextlib import contextmanager
from hashlib import sha1,sha256
from runpy import run_path
from tempfile import TemporaryDirectory
import math,re,subprocess,time

D=Path(__file__).parent
J=run_path(str(D/"stock-aspect-journey-driver.py"))
C=run_path(str(D/"normal-fresh-source.py"))
B=run_path(str(D/"scale-raw-pipe.py"))
CASE=J["CASE"]["CASE"]
STEPS=J["CASE"]["STEPS"]
SCOPE=J["LEASE"]["E"]["SCOPE"]
ARM="arm64-v8a"
APK="com.fongmi.android.tv"
HELPER="org.fingmi593.wholeproof"
SHA=re.compile(r"[0-9a-f]{64}")
PINS={
 "tv-ci-vod-codec.py":"8e11f4196367c722e160023de85690cdd3ffdf71",
 "tv-ci-av1-engine-ab.py":"99907c4e03d37f52c6269643b101d0b1ac8ad439",
 "p05-visual/observe.py":"4a864bec3575c6c167cadc1332e22081e2cf8a7a",
 "v06-profile/session-release.py":"a80be362c5a7d1dbcc74dd4f7367c38614170362",
}
CLASS_BYTES={
 "RawScaleFrame.java":"4667d413867fcc0c8ded929a816d0c8c34938ef1ff1fd53513feec9c7f04c369",
 "ScalePixels.java":"725d7531011565ad77b3974ea2acf2a70710ccd08f31393e598546dd55375db6",
}

def need(ok,what):
    if not ok:raise ValueError(what)

def exact(base,name):
    p=Path(base)/name
    need(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=110000,
         "P05_COLD_STOCK_SOURCE_PIN")
    raw=p.read_bytes()
    need(sha1(b"blob "+str(len(raw)).encode()+bytes(1)+raw).hexdigest()==PINS[name],
         "P05_COLD_STOCK_SOURCE_PIN")
    return run_path(str(p))

@contextmanager
def host_decoder(java):
    java=Path(java)
    need(java.is_absolute() and java.is_file(),"P05_COLD_STOCK_HOST_JAVA_IDENTITY")
    with TemporaryDirectory(prefix="atlas-p05-raw-host-") as temp:
        owned=Path(temp)
        cases=[]
        for name,pin in CLASS_BYTES.items():
            source=(D.parent/"p05-tv-aspect" if name=="ScalePixels.java" else D)/name
            need(source.is_file() and not source.is_symlink() and source.stat().st_size<=5000,
                 "P05_COLD_STOCK_PIXEL_SOURCE")
            data=source.read_bytes()
            need(sha256(data).hexdigest()==pin,"P05_COLD_STOCK_PIXEL_SOURCE")
            target=owned/name
            target.write_bytes(data)
            cases.append(str(target))
        try:
            subprocess.run((str(java),"-m","jdk.compiler/com.sun.tools.javac.Main","-d",str(owned),*cases),check=True,timeout=12.,
                 stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except (subprocess.SubprocessError,OSError):raise ValueError("P05_COLD_STOCK_DECODER_BUILD") from None
        yield B["classifier"](java,owned)

def service_state(raw):
    if type(raw) is not str or len(raw)>25000:return "SERVICE_UNKNOWN"
    rows=tuple(l.strip() for l in raw.splitlines() if l.strip())
    return "SERVICE_NOT_LISTED" if rows==("ACTIVITY MANAGER SERVICES (dumpsys activity services)","(nothing)") else "SERVICE_NOT_ABSENT"

def admit(tv,scope,apk,helper,version,deadline,confirmed,*,clock=time.monotonic):
    ci=tv.get("REPORT")
    need(ci is not None and scope==SCOPE and J["LEASE"]["interfaces"]()=={"lo"}
         and confirmed is True and type(version) is int and type(deadline) is float
         and math.isfinite(deadline) and 805<=deadline-clock()<=1120
         and isinstance(apk,str) and SHA.fullmatch(apk)
         and isinstance(helper,str) and SHA.fullmatch(helper) and helper!=apk,"P05_COLD_ADMISSION_SCOPE")
    doc=ci.load()
    need(type(doc) is dict and doc.get("identity")==ci.who and ci.who.get("attempt")=="1"
         and doc.get("v")==version and doc.get("phase")=="ANDROID_READY"
         and set(doc.get("tests",{}))=={ARM},"P05_COLD_ADMISSION_RUN")
    lane=doc["tests"][ARM]
    need(lane.get("install")=="VERIFIED" and lane.get("apk_sha256")==apk and
         lane.get("cases",{}).get(CASE)=="STARTED","P05_COLD_ADMISSION_APK")
    sh=tv["shell"];need(tuple(sh("getprop",key,timeout=3) for key in
         ("ro.build.version.sdk","ro.kernel.qemu","ro.dalvik.vm.native.bridge","sys.boot_completed"))==
         ("30","1","libndk_translation.so","1"),"P05_COLD_ADMISSION_DEVICE")
    entry=sh("pm","list","instrumentation",HELPER,timeout=3)
    need(entry in (f"instrumentation:{HELPER}/.WholeProof (target={HELPER})",
                  f"instrumentation:{HELPER}/{HELPER}.WholeProof (target={HELPER})"),
         "P05_COLD_ADMISSION_EXISTING_HELPER_ONLY")

def run(tv,proof,controls,out,*,scope,apk,helper,version,deadline,confirmed_same_job_pair,
        base,movie,mp4,sdk,java,stock_runner_serial,clock=time.monotonic,sleep=time.sleep):
    admit(tv,scope,apk,helper,version,deadline,confirmed_same_job_pair,clock=clock)
    base=Path(base); observe=exact(base,"p05-visual/observe.py")
    sh=tv["shell"]
    uid,huid=observe["user_uid"](sh,APK),observe["user_uid"](sh,HELPER)
    need(type(uid) is type(huid) is int and uid!=huid and
         observe["installed"](sh,APK)==apk and observe["installed"](sh,HELPER)==helper,
         "P05_COLD_ADMISSION_INSTALLED_PAIR")
    old=sh("pidof",APK,timeout=2)
    need(type(old) is str and re.fullmatch("[1-9][0-9]{0,9}",old),"P05_COLD_ADMISSION_PID")
    vod,fmt,handler=J["LEASE"]["baseline"](base/"tv-ci-vod.py",base/"tv-ci-format-start.py")
    release=exact(base,"v06-profile/session-release.py")
    codec=exact(base,"tv-ci-vod-codec.py")
    engine=exact(base,"tv-ci-av1-engine-ab.py")
    way=C["attach"](base,clock=clock,sleep=sleep)
    launcher=base/"a04-short-delete/ordinary-owned-adapter.py"
    J["LEASE"]["C"]["pin"](launcher)
    active=deadline-30.
    approved=(apk,ARM,"1",confirmed_same_job_pair)
    capture=B["camera"](tv,sdk,observe["installed"],approved,host_serial=stock_runner_serial,now=clock)
    needed=(SCOPE,CASE,ARM,30,"1",apk)
    def lease():
        return J["LEASE"]["server"](tv,observe["installed"],needed,int(old),movie,mp4,vod,fmt,
                                   handler,active,deadline,clock=clock)
    with host_decoder(java) as pixels:
        driver=J["Driver"](tv,vod,proof,codec,engine,controls,observe,release,service_state,launcher,
                           way,apk,uid,capture,pixels,clock=clock,sleep=sleep)
        return J["CASE"]["run"](lease,driver,out,wall_cut=active,clock=clock)
