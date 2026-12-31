"""Test manual recovery after freshly witnessing the already-covered zero-length rejection."""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import math
import re
import runpy
import secrets
import socket
import tempfile
import time

BASE=Path(__file__).resolve().parent.parent
J=runpy.run_path(str(BASE/"a07-local/journey.py"))
ABI="arm64-v8a"
PKG=J["PKG"]
CASE="A07_LOCAL_RECOVERY_TAIL"
VERSION="A07_RECOVERY_TAIL_VERSION"
STEPS=("A07_LOCAL_MEDIA_MANUAL_RECOVERY","A07_RECOVERY_RELEASED_AND_CLEANED")
DURATION=1120
APP_CLEAN=65
HELPER_CLEAN=42
FILE_CLEAN=125
MIN_REMAINING=900
MIN_ACTIVE=418
TITLE="AtlasEmpty593"
CODE="A07_LOCAL_EMPTY_FILE_ERROR"
READY="A07_LOCAL_EMPTY_EXIT_READY"


def need(ok,s):
    if not ok:raise ValueError("A07_RECOVERY_"+s)


def read(name):return runpy.run_path(str(BASE/name))


def inputs(nonce,movie):
    need(type(nonce) is str and re.fullmatch(r"[a-f0-9]{16}",nonce) is not None,"PATH_SCOPE")
    need(type(movie) is bytes and (len(movie),sha256(movie).hexdigest())==
         (J["F"]["SIZE"],J["F"]["PIN"]),"ASSET_SCOPE")
    directory="/storage/emulated/0/00-AtlasEmpty593-"+nonce
    locations=[];blobs={}
    for stem,label,data in (("empty",TITLE,b""),("recovery",J["TITLE"],movie)):
        m3u,mp4=directory+"/"+stem+".m3u",directory+"/"+stem+".mp4"
        content=(f"#EXTM3U\n#EXTINF:-1 group-title=\"AtlasLocal\",{label}\nfile://{mp4}\n").encode("ascii")
        blobs[m3u]=content;blobs[mp4]=data
        locations.append((directory,m3u,mp4,"file://"+m3u.removeprefix("/storage/emulated/0/"),
                          ((m3u,sha256(content).hexdigest()),(mp4,sha256(data).hexdigest()))))
    return directory,tuple(locations),blobs


@contextmanager
def files(bound,clean,nonce,scratch,enter_cleanup):
    directory,locs,blobs=inputs(nonce,J["F"]["pinned_bytes"]())
    absent=J["absent"];owned=False
    need(absent(bound,directory),"DIRECTORY_NOT_FRESH")
    try:
        def claim(response):
            nonlocal owned
            owned=type(response) is str and response==""
            need(owned,"DIRECTORY_NOT_CREATED")
        # An acknowledged mkdir is owned even if its response crossed the
        # active cut. It is never a pass and still needs bounded cleanup.
        bound.op("shell","mkdir",directory,timeout=5,ack=claim)
        for location in locs:
            for target,pin in location[-1]:
                src=scratch/target.rsplit("/",1)[1]
                need(absent(bound,target) and not src.exists(),"FILE_NOT_FRESH")
                src.write_bytes(blobs[target])
                bound.adb("push",str(src),target,timeout=19)
                need(J["F"]["match_hash"](bound.sh("sha256sum",target,timeout=8),target,pin),"GUEST_BYTES")
        yield locs
    finally:
        if owned:
            enter_cleanup()
            dirs=(directory,*blobs)
            for path in dirs:
                checked=clean.sh("test","-L",path,check=False,timeout=3)
                need(checked.returncode==1 and not checked.stdout.strip(),"CLEANUP_OWNER_CHANGED")
            for path in blobs:clean.sh("rm","-f",path,timeout=4)
            need(all(absent(clean,p) for p in blobs),"CLEANUP_FILES_REMAIN")
            clean.sh("rmdir",directory,timeout=4)
            need(absent(clean,directory),"CLEANUP_DIRECTORY_REMAINS")


def reject_empty(d,active,controls,home,pid,absent,service,clock,observe=lambda _:None):
    start=[]
    def anchor():
        need(not start and d.owns(PKG,"HomeActivity")==home and
             absent(active.sh("dumpsys","media_session",timeout=5),0),"EMPTY_ENTRY_OWNER")
        start.append(J["guest_ms"](active))
    d.home_function("live",anchor)
    need(len(start)==1,"EMPTY_ACTION_UNWITNESSED")
    try:live=d.screen("LiveActivity")
    except ValueError as error:
        if str(error)!="STORAGE_SURFACE_UNWITNESSED":raise
        raise ValueError("A07_RECOVERY_EMPTY_LIVE_WINDOW_UNWITNESSED") from None
    observe("EMPTY_LIVE_OPENED")
    need(live!=home and live[1]==PKG,"EMPTY_WINDOW_UNWITNESSED")
    def owned():
        need(d.owns(PKG,"LiveActivity")==live and
             active.sh("pidof",PKG,timeout=4)==pid and
             d.owns(PKG,"LiveActivity")==live,"EMPTY_WINDOW_CHANGED")
    first=None
    def observation():
        nonlocal first
        owned()
        if not controls(CODE,timeout=8):
            first=None
            return None
        owned()
        now=J["guest_ms"](active)
        need(now>start[0],"EMPTY_OBSERVATION_PREDATES_ACTION")
        if first is None or now-first>6000:first=now;return None
        return now if now-first>=250 else None
    at=active.wait(observation,"A07_RECOVERY_EMPTY_ERROR_NOT_WITNESSED",46)
    observe("EMPTY_ERROR_SURFACE_VERIFIED")
    def stable_exit():
        owned()
        ok=controls(READY,timeout=8)
        owned()
        return ok is True
    active.wait(stable_exit,"A07_RECOVERY_EMPTY_EXIT_BANNER_NOT_SETTLED",18)
    observe("EMPTY_BACK_READY")
    owned()
    d.key(live,"BACK")
    try:returned=d.screen("HomeActivity")
    except ValueError as error:
        if str(error)!="STORAGE_SURFACE_UNWITNESSED":raise
        raise ValueError("A07_RECOVERY_EMPTY_BACK_HOME_UNWITNESSED") from None
    need(returned==home,"EMPTY_BACK_OWNER")
    first_clear=None
    def clear():
        nonlocal first_clear
        if (d.owns(PKG,"HomeActivity")!=home or active.sh("pidof",PKG,timeout=4)!=pid or
            not absent(active.sh("dumpsys","media_session",timeout=5),0) or
            service(active.sh("dumpsys","activity","services",J["SERVICE"],timeout=5))!="RELEASED" or
            d.owns(PKG,"HomeActivity")!=home):
            first_clear=None;return False
        now=clock()
        if first_clear is None or now-first_clear>7:first_clear=now;return False
        return .30<=now-first_clear
    active.wait(clear,"A07_RECOVERY_EMPTY_RELEASE_NOT_WITNESSED",25)
    return live,at


def exercise(tv,media,report,apk,phase,active_cut,file_cut,enter_cleanup,clock,sleep):
    imp=read("tv-ci-live-import.py")
    storage=read("tv-ci-source-storage.py")
    active=imp["Bound"](tv,active_cut,clock,sleep)
    clean=imp["Bound"](tv,file_cut,clock,sleep)
    nonce=secrets.token_hex(8)
    d=imp["driver"](storage,{},active,clean,nonce,existing_edit=True)
    d.pid=pid=active.sh("pidof",PKG,timeout=4)
    need(J["PID"].fullmatch(pid) and tuple(active.sh("getprop",name,timeout=4) for name in
         ("ro.build.version.sdk","ro.kernel.qemu","sys.boot_completed"))==("30","1","1"),"GUEST_SCOPE")
    absent=read("v06-profile/session-release.py")["complete_stack_absent"]
    service=read("l05-channel/release.py")["service_status"]
    parse=J["scoped_parse"](read("tv-ci-media-proof.py"))
    with tempfile.TemporaryDirectory(prefix="atlas-a07-recovery-",dir=apk.parent) as work:
        with media["helper"](tv,apk.parent,report.who) as controls:
            need(callable(controls),"HELPER_UNAVAILABLE")
            with files(active,clean,nonce,Path(work),enter_cleanup) as (empty,good):
                try:
                    def observe(code):
                        need(code in {"EMPTY_SOURCE_SELECTED","EMPTY_LIVE_OPENED","EMPTY_ERROR_SURFACE_VERIFIED",
                                      "EMPTY_BACK_READY","EMPTY_BASELINE_REESTABLISHED_UNSCORED",
                                      "RECOVERY_SOURCE_SELECTED"},"OBSERVATION_SCOPE")
                        print(ABI,CASE,"OBSERVATION",code,flush=True)
                    try:home=J["choose"](d,storage,empty)
                    except ValueError as error:
                        if str(error)!="STORAGE_SURFACE_UNWITNESSED":raise
                        raise ValueError("A07_RECOVERY_EMPTY_SOURCE_UI_UNWITNESSED") from None
                    observe("EMPTY_SOURCE_SELECTED")
                    live,seen=reject_empty(d,active,controls,home,pid,absent,service,clock,observe)
                    for path,digest in empty[-1]:
                        need(J["F"]["match_hash"](active.sh("sha256sum",path,timeout=8),path,digest),"EMPTY_BYTES_CHANGED")
                    observe("EMPTY_BASELINE_REESTABLISHED_UNSCORED")
                    try:latest=J["choose"](d,storage,good,existing_grant=True,
                                           recovery_selector=read("a07-recovery/file-row-focus.py")["select"])
                    except ValueError as error:
                        if str(error)!="STORAGE_SURFACE_UNWITNESSED":raise
                        raise ValueError("A07_RECOVERY_GOOD_SOURCE_UI_UNWITNESSED") from None
                    observe("RECOVERY_SOURCE_SELECTED")
                    need(latest==home and active.sh("pidof",PKG,timeout=4)==pid,"RECOVERY_HOME_CHANGED")
                    def checked_controls(mode,*,timeout):
                        if mode==J["EARLY"]:
                            now=d.owns(PKG,"LiveActivity")
                            need(now is not None and now!=live and seen<J["guest_ms"](active),"RECOVERY_WINDOW_NOT_FRESH")
                        return controls(mode,timeout=timeout)
                    def checked_phase(code):
                        need(code==J["STEPS"][1],"RECOVERY_PHASE_SCOPE")
                        phase(STEPS[0])
                    need(J["watch"](d,active,(checked_controls,parse,absent,service),good,home,pid,
                                    checked_phase,active_cut,clock,short_recovery=True),"RECOVERY_RELEASE_UNWITNESSED")
                finally:
                    if d.grant_possible:
                        enter_cleanup()
                        ending=imp["driver"](storage,{},clean,clean,nonce+"-rev",existing_edit=True)
                        ending.pid=pid
                        need(ending.revoke(),"REVOCATION_UNWITNESSED")
            need(clock()<file_cut,"CLEANUP_DEADLINE")
    return True


def use_attestation(ci,report,abi,pin,deadline,clock,interfaces):
    state=report.load()
    return (abi==ABI and isinstance(pin,str) and re.fullmatch("[a-f0-9]{64}",pin)
            and type(deadline) is float and math.isfinite(deadline) and 0<deadline-clock()<=DURATION
            and state["identity"]==report.who and report.who.get("attempt")=="1"
            and report.who.get("job")=="android-test" and state["v"]==ci[VERSION]
            and state["phase"]=="ANDROID_READY" and state["final"] is None
            and set(state["tests"])=={ABI} and state["tests"][abi]["install"]=="NOT_RUN" and interfaces=={"lo"})


def batch(ci,media,runner,report,apk,abi,pin,base,deadline,*,clock=time.monotonic,sleep=time.sleep):
    need(base==BASE and use_attestation(ci,report,abi,pin,deadline,clock,{n for _,n in socket.if_nameindex()}),"SCOPE")
    if deadline-clock()<MIN_REMAINING:
        print(abi,CASE,"NOT_RUN A07_RECOVERY_CLOCK_BUDGET",flush=True)
        return [CASE]
    stock=read("tv-ci-local-sources.py")
    storage=read("tv-ci-source-storage.py")
    sh,adb=runner["shell"],runner["adb"]
    helper=media["PACKAGE"]
    uninstall=deadline-APP_CLEAN
    file_cut=uninstall-HELPER_CLEAN
    active=file_cut-FILE_CLEAN
    cut=[active]
    def enter_cleanup():cut[0]=file_cut
    need(not sh("pm","list","packages",PKG,timeout=4).strip(),"PRIOR_INSTALL")
    need(stock["clean_handoff"](runner,helper,min(active,clock()+10.),clock),"HANDOFF")
    report.install(abi,"STARTED")
    seen=[];status="NOT_RUN";why="A07_RECOVERY_INSTALL_DID_NOT_COMPLETE";opened=False
    try:
        runner["package_info"](abi,apk,pin,install_timeout=155)
        report.install(abi,"VERIFIED",apk_sha256=pin)
        report.case(abi,CASE,"STARTED");opened=True
        need(clock()+MIN_ACTIVE<active,"CLOCK_BUDGET")
        need(stock["fresh"](runner,pin,min(active,clock()+90.),storage,clock,sleep),"INITIAL_HOME")
        status="ASSERTION_NOT_MET";why="A07_RECOVERY_JOURNEY_UNWITNESSED"
        def phase(code,*,after_cleanup=False):
            need(clock()<(deadline if after_cleanup else active) and len(seen)<len(STEPS) and
                 code==STEPS[len(seen)] and after_cleanup==(len(seen)==1),"PHASE_ORDER")
            report.local_phase(abi,CASE,code)
            seen.append(code);print(abi,CASE,code,"VERIFIED",flush=True)
        with stock["line_gateway"](runner,helper,apk.parent/"media-helper.apk",lambda:cut[0],uninstall,clock) as tv:
            ok=exercise(tv,media,report,apk,phase,active,file_cut,enter_cleanup,clock,sleep)
        if ok is True and tuple(seen)==STEPS[:1] and stock["clean_handoff"](runner,helper,min(deadline-30.,clock()+15.),clock):
            status="VERIFIED";why="A07_RECOVERY_OWNED_COMPLETE"
    except (runner["Stop"],ValueError,OSError) as exc:
        text=str(exc)
        if re.fullmatch(r"(?:A07_LOCAL|A07_RECOVERY|L04_IMPORT|STORAGE|L04_LINE|MEDIA_HELPER)_[A-Z0-9_]{1,62}",text):why=text
        if not opened:raise
    finally:
        if sh("pm","list","packages",PKG,timeout=5).strip():
            need(clock()+28<deadline and stock["same_install"](sh,pin),"STOCK_CLEAN_OWNER")
            need("Success" in adb("uninstall",PKG,timeout=18).splitlines() and
                 not sh("pm","list","packages",PKG,timeout=5).strip(),"STOCK_CLEANUP")
    if status=="VERIFIED":phase(STEPS[-1],after_cleanup=True)
    report.case(abi,CASE,status)
    print(abi,CASE,status,why,flush=True)
    return [] if status=="VERIFIED" else [CASE]
