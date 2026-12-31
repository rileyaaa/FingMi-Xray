"""Stock-only TV test boundary. Never evaluates external source data or credentials."""
import hashlib
import math
from pathlib import Path
import re
import runpy
import socket
import subprocess as sp
from tempfile import TemporaryDirectory
import time

HERE=Path(__file__).resolve().parent
D=runpy.run_path(str(HERE/"driver.py"))
# Use the same type definitions as the device actor.
J,R=D["J"],D["R"]
F=runpy.run_path(str(HERE/"fixture.py"))
SCOPE="tv-n02-tls-rejection"
ABI="arm64-v8a"
CASE="N02_STOCK_TLS_REJECTION"
STEPS=J["STEPS"]
PKG=J["PKG"]
HOME=PKG+"/.ui.activity.HomeActivity"
VERSION="N02_TLS_REJECTION_VERSION"
MINIMUM=535.
BOOT_AND_ACTION=430.
TOTAL_CLEAN=94.
ROUTE_CLEAN=25.
PINS={
    "tv-ci-local-sources.py":"5f9bb6618aa9a94084a3b9765cd073cd5c91bd93",
    "tv-ci-source-storage.py":"fcbdbf4e575af0855982fe841a5784f4425327c6",
    "v06-profile/session-release.py":"a80be362c5a7d1dbcc74dd4f7367c38614170362",
    "tv-ci-media-proof.py":"bc82f73cf90b7ae00e05805a3ece38f1eec51807",
    "p05-visual/hosted.py":"20803c3f4238858b3196035563709b4530a80c53",
}
SHA=re.compile(r"[0-9a-f]{64}\Z")
LABEL=re.compile(r"N02_[A-Z0-9_]{1,70}\Z")
def need(ok,code):
    if not ok:raise ValueError("N02_"+code)

def scripts(base):
    chosen=[]
    for name,expected in PINS.items():
        p=Path(base)/name
        need(p.is_file() and not p.is_symlink() and p.stat().st_size<100000,"STOCK_SUPPORT_BYTES")
        raw=p.read_bytes()
        need(hashlib.sha1(("blob %d\0"%len(raw)).encode()+raw).hexdigest()==expected,"STOCK_SUPPORT_PIN")
        chosen.append(runpy.run_path(str(p)))
    return chosen

def attested(ci,report,abi,pin,deadline,clock,ifaces,scope):
    s=report.load()
    row=s.get("tests",{}).get(ABI)
    return (scope==SCOPE and type(deadline) is float and math.isfinite(deadline) and 0<deadline-clock()<=1120
         and abi==ABI and type(pin) is str and SHA.fullmatch(pin)
         and report.who.get("job")=="android-test" and report.who.get("attempt")=="1" and report.who==s.get("identity")
         and s.get("phase")=="ANDROID_READY" and s.get("final") is None and s.get("v")==ci[VERSION]
         and tuple(ci["case_order"](ci[VERSION]))==(CASE,) and ci["N02_TLS_REJECTION_STEPS"]=={CASE:STEPS}
         and set(s.get("tests",{}))=={ABI}
         and row=={"install":"NOT_RUN","cases":{},"proof":{},"apk_sha256":None} and ifaces=={"lo"})

def batch(ci,media,runner,report,apk,abi,pin,base,deadline,*,scope=SCOPE,
          clock=time.monotonic,sleep=time.sleep,ifaces=socket.if_nameindex):
    need(attested(ci,report,abi,pin,deadline,clock,{n for _,n in ifaces()},scope),"HOSTED_SCOPE")
    if deadline-clock()<MINIMUM:
        print(ABI,CASE,"NOT_RUN","N02_TIME_OR_CLEANUP_BUDGET",flush=True)
        return [CASE]
    stock,storage,session,proof,platform=scripts(base)
    cap=platform["cap"]
    cut=min(deadline-TOTAL_CLEAN,clock()+BOOT_AND_ACTION)
    sh=cap(runner["shell"],cut,clock)
    adb=cap(runner["adb"],cut,clock)
    final_sh=cap(runner["shell"],deadline,clock)
    final_adb=cap(runner["adb"],deadline,clock)
    route=platform["Loopback"](adb,cap(runner["adb"],cut+ROUTE_CLEAN,clock))
    need(tuple(sh("getprop",x,timeout=3) for x in ("ro.build.version.sdk","ro.kernel.qemu",
             "ro.dalvik.vm.native.bridge","sys.boot_completed"))==("30","1","libndk_translation.so","1"),
         "API_ABI_READY")
    need(runner["HOME"]==HOME and not sh("pm","list","packages",PKG,timeout=4).strip() and
         platform["reverse_list"](adb)[1]==(),"STOCK_OR_ROUTE_ALREADY_PRESENT")
    apk=Path(apk)
    need(apk.name==ABI+".apk" and not apk.is_symlink(),"STOCK_APK_IDENTITY")
    who_open=owned=attempted=False
    accepted=False
    keys=[]
    reason="N02_INSTALL_NOT_COMPLETED"
    status="NOT_RUN"
    Stop=(runner["Stop"],ValueError,OSError,sp.SubprocessError)
    # Retain the stock package's existing exact verification and bounded child
    # commands even inside nested stock runner functions, no extra APK.
    bound=platform["capped_tv"](runner,sh,adb,cut,clock)
    try:
        report.install(ABI,"STARTED")
        attempted=True
        bound["package_info"](ABI,apk,pin,install_timeout=55)
        need(stock["same_install"](sh,pin),"STOCK_APK_IDENTITY")
        owned=True
        report.install(ABI,"VERIFIED",apk_sha256=pin)
        report.case(ABI,CASE,"STARTED")
        who_open=True
        need(stock["fresh"](bound,pin,min(cut-215,clock()+95),storage,clock,sleep),"STOCK_INITIAL_HOME")
        with TemporaryDirectory(prefix="n02-disposable-fixture-") as scratch:
            cert,key,asset,digest=F["create"](Path(scratch))
            need(cut-clock()>=135,"RUNTIME_MINIMUM")
            with R["serve"](cert,key,asset,size=len(asset),digest=digest) as (uri,audit):
                port=uri.split(":")[2].split("/")[0]
                forward="tcp:"+port
                route("reverse","--no-rebind",forward,forward,timeout=7)
                actor=D["Actor"](sh,uri,session,proof,cut-16,cut,now=clock,sleep=sleep)
                def emit(name):
                    need(clock()<cut-16 and len(keys)<len(STEPS) and name==STEPS[len(keys)],"PHASE_ORDER")
                    keys.append(name)
                    if name!=STEPS[-1]:
                        report.local_phase(ABI,CASE,name)
                        print(ABI,CASE,name,"VERIFIED",flush=True)
                result=J["run"](actor,audit,emit,cut-16,identical_stock=True)
                need(result is True and tuple(keys)==STEPS,"ORDERED_JOURNEY")
            route.retire()
            need(not platform["reverse_list"](final_adb)[1] and clock()<cut+ROUTE_CLEAN,"ROUTE_RESTORED")
        accepted=True
    except Stop as e:
        value=str(e)
        if LABEL.fullmatch(value):reason=value
        if not who_open:raise
        status="ASSERTION_NOT_MET"
    finally:
        # Remove only this run's verified stock install; uncertain scope is a
        # failure, never a reason to delete somebody else's package.
        if route.owned is not None:
            route.retire()
        need(platform["reverse_list"](final_adb)[1]==(),"REVERSE_CLEANUP")
        if attempted and final_sh("pm","list","packages",PKG,timeout=5).strip():
            need(owned and stock["same_install"](final_sh,pin),"STOCK_CLEAN_OWNER")
            result=final_adb("uninstall",PKG,check=False,timeout=18)
            need(result.returncode==0 and result.stdout.splitlines()==["Success"] and
                 not final_sh("pm","list","packages",PKG,timeout=5).strip(),"STOCK_CLEANUP")
    if accepted:
        report.local_phase(ABI,CASE,STEPS[-1])
        print(ABI,CASE,STEPS[-1],"VERIFIED",flush=True)
        status,reason="VERIFIED","N02_CERT_REJECTION_NORMAL_RELEASE"
    report.case(ABI,CASE,status)
    print(ABI,CASE,status,reason,flush=True)
    return [] if accepted else [CASE]
