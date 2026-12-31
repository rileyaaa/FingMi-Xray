"""One SDK/identity-attested ARM64 API30 attempt for an entirely local film."""
from pathlib import Path
import math
import re
import runpy
import secrets
import socket
import tempfile
import time

BASE=Path(__file__).resolve().parent.parent
ABI="arm64-v8a"
CASE="A07_LOCAL_PICKER"
PKG="com.fongmi.android.tv"
VERSION="A07_LOCAL_VERSION"
MIN_REMAINING=795
INSTALL=155
UNINSTALL=65
GATEWAY=42
FILE_AND_PERMISSION=115
FRESH=90
PIN=re.compile(r"[a-f0-9]{64}\Z")


def script(name):return runpy.run_path(str(BASE/name))


def need(ok,code):
    if not ok:raise ValueError("A07_LOCAL_"+code)


def attested(ci,report,abi,pin,deadline,clock,interfaces):
    state=report.load()
    return (abi==ABI and isinstance(pin,str) and PIN.fullmatch(pin) and type(deadline) is float
            and math.isfinite(deadline) and 0<deadline-clock()<=1120
            and state["identity"]==report.who and report.who.get("attempt")=="1"
            and report.who.get("job")=="android-test" and state["v"]==ci[VERSION]
            and state["phase"]=="ANDROID_READY" and state["final"] is None
            and set(state["tests"])=={ABI} and state["tests"][abi]["install"]=="NOT_RUN"
            and interfaces=={"lo"})


def exercise(tv,media,report,apk,phase,active_cut,file_cut,enter_cleanup,clock,sleep):
    impl=script("a07-local/journey.py")
    imp=script("tv-ci-live-import.py")
    storage=script("tv-ci-source-storage.py")
    active=imp["Bound"](tv,active_cut,clock,sleep)
    cleanup=imp["Bound"](tv,file_cut,clock,sleep)
    nonce=secrets.token_hex(8)
    d=imp["driver"](storage,{},active,cleanup,nonce,existing_edit=True)
    d.pid=pid=active.sh("pidof",PKG,timeout=4)
    need(impl["PID"].fullmatch(pid),"HOME_PID")
    need(tuple(active.sh("getprop",x,timeout=4) for x in
               ("ro.build.version.sdk","ro.kernel.qemu","sys.boot_completed"))==("30","1","1"),"GUEST_SCOPE")
    s=script("v06-profile/session-release.py")
    z=script("l05-channel/release.py")
    parse=impl["scoped_parse"](script("tv-ci-media-proof.py"))
    with tempfile.TemporaryDirectory(prefix="atlas-a07-",dir=apk.parent) as authored:
        movie=Path(authored)/impl["F"]["LEAVES"][1]
        movie.write_bytes(impl["F"]["pinned_bytes"]())
        movie_hash=impl["F"]["PIN"]
        with media["helper"](tv,apk.parent,report.who) as controls:
            need(callable(controls),"HELPER_UNWITNESSED")
            with impl["shelf"](active,cleanup,nonce,movie,movie_hash,enter_cleanup) as location:
                try:
                    home=impl["choose"](d,storage,location)
                    phase(impl["STEPS"][0])
                    need(impl["watch"](d,active,(controls,parse,s["complete_stack_absent"],z["service_status"]),
                         location,home,pid,phase,active_cut,clock),"WATCH_OR_EXIT_UNWITNESSED")
                finally:
                    if d.grant_possible:
                        enter_cleanup()
                        revoke=imp["driver"](storage,{},cleanup,cleanup,nonce+"-rev",existing_edit=True)
                        revoke.pid=pid
                        need(revoke.revoke(),"PERMISSION_REVOCATION_UNWITNESSED")
            need(clock()<file_cut,"FILE_CLEANUP_DEADLINE")
    phase(impl["STEPS"][2],after_cleanup=True)
    return True


def batch(ci,media,runner,report,apk,abi,pin,base,deadline,*,clock=time.monotonic,sleep=time.sleep):
    need(base==BASE and attested(ci,report,abi,pin,deadline,clock,{n for _,n in socket.if_nameindex()}),"SCOPE")
    if deadline-clock()<MIN_REMAINING:
        print(abi,CASE,"NOT_RUN A07_LOCAL_CLOCK_BUDGET",flush=True)
        return [CASE]
    stock=script("tv-ci-local-sources.py")
    storage=script("tv-ci-source-storage.py")
    impl=script("a07-local/journey.py")
    adb,sh=runner["adb"],runner["shell"]
    helper=media["PACKAGE"]
    uninstall=deadline-UNINSTALL
    file_cut=uninstall-GATEWAY
    active_cut=file_cut-FILE_AND_PERMISSION
    scope=[active_cut]
    def enter_cleanup():scope[0]=file_cut
    need(not sh("pm","list","packages",PKG,timeout=4).strip(),"PRIOR_INSTALL")
    need(stock["clean_handoff"](runner,helper,min(active_cut,clock()+10.),clock),"HANDOFF")
    report.install(abi,"STARTED")
    opened=False;why="A07_LOCAL_INSTALL_DID_NOT_COMPLETE";status="NOT_RUN";seen=[]
    try:
        runner["package_info"](abi,apk,pin,install_timeout=INSTALL)
        report.install(abi,"VERIFIED",apk_sha256=pin)
        report.case(abi,CASE,"STARTED");opened=True
        need(clock()+350<active_cut,"CLOCK_BUDGET")
        need(stock["fresh"](runner,pin,min(active_cut,clock()+FRESH),storage,clock,sleep),"INITIAL_HOME")
        status="ASSERTION_NOT_MET";why="A07_LOCAL_JOURNEY_UNWITNESSED"
        def phase(code,*,after_cleanup=False):
            need(clock()<(file_cut if after_cleanup else active_cut) and
                 len(seen)<len(impl["STEPS"]) and code==impl["STEPS"][len(seen)] and
                 after_cleanup==(len(seen)==len(impl["STEPS"])-1),"PHASE_ORDER")
            report.local_phase(abi,CASE,code)
            seen.append(code)
            print(abi,CASE,code,"VERIFIED",flush=True)
        with stock["line_gateway"](runner,helper,apk.parent/"media-helper.apk",lambda:scope[0],uninstall,clock) as tv:
            ok=exercise(tv,media,report,apk,phase,active_cut,file_cut,enter_cleanup,clock,sleep)
        if ok is True and tuple(seen)==impl["STEPS"] and stock["clean_handoff"](runner,helper,min(deadline-30.,clock()+15.),clock):
            status="VERIFIED";why="A07_LOCAL_OWNED_COMPLETE"
    except (runner["Stop"],ValueError,OSError) as exc:
        code=str(exc)
        if re.fullmatch(r"(?:A07_LOCAL|L04_IMPORT|STORAGE|L04_LINE|MEDIA_HELPER)_[A-Z0-9_]{1,62}",code):why=code
        if not opened:raise
    finally:
        if sh("pm","list","packages",PKG,timeout=5).strip():
            need(clock()+28<deadline and stock["same_install"](sh,pin),"STOCK_CLEAN_OWNER")
            need("Success" in adb("uninstall",PKG,timeout=18).splitlines() and
                 not sh("pm","list","packages",PKG,timeout=5).strip(),"STOCK_CLEANUP")
    report.case(abi,CASE,status)
    print(abi,CASE,status,why,flush=True)
    return [] if status=="VERIFIED" else [CASE]
