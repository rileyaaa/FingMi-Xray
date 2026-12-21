"""One stock verified ARM64 Android 11 normal Background/Overview journey."""
import math
from pathlib import Path
import re
import runpy
import socket
import time

BASE=Path(__file__).resolve().parent.parent
PKG="com.fongmi.android.tv"
ABI="arm64-v8a"
VERSION="A03_HOME_TASK_VERSION"
CASE="A03_HOME_TASK"
STEPS=("A03_HOME_BACKGROUND_SAVED","A03_HOME_PROCESS_RECLAIMED_TASK_RETAINED",
       "A03_HOME_RECREATED_FROM_REAL_OVERVIEW")
MIN=555
INSTALL=155
FRESH=95
CLEANUP=86


def script(name):return runpy.run_path(str(BASE/name))
def need(ok,code):
    if not ok:raise ValueError("A03_"+code)


def attested(ci,report,abi,pin,deadline,clock,ifaces):
    s=report.load()
    return (abi==ABI and type(pin) is str and re.fullmatch("[a-f0-9]{64}",pin) and
            type(deadline) is float and math.isfinite(deadline) and 0<deadline-clock()<=1120 and
            s["identity"]==report.who and report.who.get("attempt")=="1" and
            report.who.get("job")=="android-test" and s["v"]==ci[VERSION] and
            s["phase"]=="ANDROID_READY" and s["final"] is None and set(s["tests"])=={ABI} and
            s["tests"][abi]["install"]=="NOT_RUN" and ifaces=={"lo"})


def batch(ci,runner,report,apk,abi,pin,deadline,*,clock=time.monotonic,sleep=time.sleep):
    ifaces={n for _,n in socket.if_nameindex()}
    need(attested(ci,report,abi,pin,deadline,clock,ifaces),"HOSTED_SCOPE")
    if deadline-clock()<MIN:
        print(abi,CASE,"NOT_RUN A03_CLOCK_BUDGET",flush=True)
        return [CASE]
    sh,adb=runner["shell"],runner["adb"]
    stock=script("tv-ci-local-sources.py")
    storage=script("tv-ci-source-storage.py")
    closure=script("l05-channel/release.py")
    sessions=script("v06-profile/session-release.py")
    adapter=script("a03-home-task/device_adapter.py")
    # This stock-only selector never installs another APK. The probe is
    # standard Android UI plus am kill for its already stopped own task.
    need(not sh("pm","list","packages",PKG,timeout=4).strip()
         and not adb("reverse","--list",timeout=4).strip(),"PRIOR_INSTALL_OR_ROUTE")
    active=deadline-CLEANUP
    clean=deadline-48
    opened=False;seen=[];status="NOT_RUN";reason="A03_INSTALL_NOT_COMPLETED"
    report.install(abi,"STARTED")
    try:
        runner["package_info"](abi,apk,pin,install_timeout=INSTALL)
        report.install(abi,"VERIFIED",apk_sha256=pin)
        report.case(abi,CASE,"STARTED");opened=True
        need(active-clock()>=230,"MINIMUM_FRESH_AND_ACTION_BUDGET")
        need(stock["fresh"](runner,pin,min(active-170,clock()+FRESH),storage,clock,sleep),"INITIAL_HOME")
        status="ASSERTION_NOT_MET";reason="A03_RESTORE_UNWITNESSED"
        def transport(gateway,*a,**kwargs):
            return runner[gateway](*a,**kwargs)
        device=adapter["Device"](transport,(sessions["complete_stack_absent"],closure["service_status"]),
                                 active,clean,abi=ABI,clock=clock,sleep=sleep,interfaces=ifaces)
        def phase(step):
            need(clock()<active and len(seen)<len(STEPS) and step==STEPS[len(seen)],"PHASE_ORDER")
            report.local_phase(abi,CASE,step)
            seen.append(step)
            print(abi,CASE,step,"VERIFIED",flush=True)
        ok=adapter["P"]["restore"](device,phase,confirmed_isolated=True,deadline=active,clock=clock)
        if ok is True and tuple(seen)==STEPS:
            status="VERIFIED";reason="A03_OWNED_TASK_RECREATED"
    except (runner["Stop"],ValueError,OSError) as error:
        code=str(error)
        if re.fullmatch(r"A03_[A-Z0-9_]{1,66}",code):reason=code
        if not opened:raise
    finally:
        if sh("pm","list","packages",PKG,timeout=6).strip():
            need(clock()+32<deadline and stock["same_install"](sh,pin),"STOCK_CLEAN_OWNER")
            need("Success" in adb("uninstall",PKG,timeout=18).splitlines() and
                 not sh("pm","list","packages",PKG,timeout=5).strip(),"STOCK_CLEANUP")
        need(not adb("reverse","--list",timeout=4).strip(),"ROUTE_HANDOFF")
    report.case(abi,CASE,status)
    print(abi,CASE,status,reason,flush=True)
    return [] if status=="VERIFIED" else [CASE]
