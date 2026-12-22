"""Inactive private composition with the existing normal L06 stock batch."""
from hashlib import sha1
from pathlib import Path
from runpy import run_path
import math,re,socket,time

D=Path(__file__).parent
M=run_path(str(D/"normal-dual-stock-guide.py"))
# run_path gives each invocation a new class. Share the existing verified
# scope and shape modules within this one actor; retain exact type checks.
OBS=run_path(str(D/"l06-scoped-observer.py"),init_globals={"T":M["T"]})
PNG=run_path(str(D/"logo-png-contract.py"),init_globals={"P":M["T"],"F":M["O"]})
CASE="L06_TWO_FOCUSED_LOGOS"
STEP=M["PHASE"]
ABI="arm64-v8a"
APP="com.fongmi.android.tv"
HELPER="org.fingmi593.wholeproof"
PIN=re.compile(r"[a-f0-9]{64}")
PINS={
 "l06-guide/guide-acceptance.py":"fdcb0c1d8f7775c8c38ef5554ad01cd97f50ffee",
 "tv-ci-local-sources.py":"5f9bb6618aa9a94084a3b9765cd073cd5c91bd93",
 "tv-ci-source-storage.py":"fcbdbf4e575af0855982fe841a5784f4425327c6",
 "tv-ci-vod.py":"b19c2649afbb11804241f8d5191d5e21d24626e8",
 "p05-visual/observe.py":"4a864bec3575c6c167cadc1332e22081e2cf8a7a",
 "v06-profile/session-release.py":"a80be362c5a7d1dbcc74dd4f7367c38614170362",
}
BUDGET=655.
CLEANUP=75.
TEMP_XML=18.

def need(ok,why):
    if not ok:raise ValueError(why)

def exact(base,name):
    p=Path(base)/name
    need(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=120000,"L06_LOGO_STAGE_SOURCE_PIN")
    raw=p.read_bytes()
    need(sha1(b"blob "+str(len(raw)).encode()+bytes(1)+raw).hexdigest()==PINS[name],"L06_LOGO_STAGE_SOURCE_PIN")
    return run_path(str(p))

def iface():
    return tuple(s for _,s in socket.if_nameindex())

def admit(ci,r,abi,apk,deadline,clock,net=iface):
    b=r.load()
    need(type(deadline) is float and math.isfinite(deadline)
         and 0<deadline-clock()<=1120 and abi==ABI and type(apk) is str and PIN.fullmatch(apk)
         and r.who.get("attempt")=="1" and b.get("identity")==r.who and b.get("phase")=="ANDROID_READY"
         and b.get("v")==ci.get("GUIDE_LOGO_RENDER_VERSION",object())
         and ci.get("GUIDE_LOGO_RENDER_STEPS")=={CASE:(STEP,)}
         and set(b.get("tests",{}))=={ABI} and set(net())=={"lo"},
         "L06_LOGO_STAGE_ADMISSION")
    need(b["tests"][ABI]==dict(install="NOT_RUN",apk_sha256=None,cases={},proof={}),
         "L06_LOGO_STAGE_OTHER_CASE")
    return deadline-clock()>=BUDGET

def release(tv,vod,parser,pid,until,*,clock,sleep):
    home=vod["current_window"](tv,"HomeActivity")
    if not home:return False
    last=None
    while clock()+.3<until:
        raw=tv["shell"]("dumpsys","media_session",timeout=min(4.,until-clock()))
        command=tv["shell"]("dumpsys","activity","services",APP+"/.service.PlaybackService",timeout=min(3.,until-clock()))
        valid=(tuple(l.strip() for l in command.splitlines() if l.strip())==
               ("ACTIVITY MANAGER SERVICES (dumpsys activity services)","(nothing)") and
               parser["complete_stack_absent"](raw,0)
               and vod["current_window"](tv,"HomeActivity")==home and
               tv["shell"]("pidof",APP,timeout=3)==str(pid))
        now=clock()
        if now>=until:return False
        if valid:
            if last is None:last=now
            elif .30<=now-last<=4.5:return True
            elif now-last>4.5:last=now
        else:last=None
        sleep(.34)
    return False

def driver(ci,media,runner,report,apk,abi,digest,base,sdk,clock=time.monotonic,sleep=time.sleep,*,deadline,
           logical_display):
    if not admit(ci,report,abi,digest,deadline,clock):
        return [CASE]
    need(OBS["T"] is M["T"] and PNG["P"] is M["T"] and PNG["F"] is M["O"],
         "L06_LOGO_STAGE_SHARED_IDENTITIES")
    need(Path(sdk).is_absolute() and runner.get("SERIAL")=="emulator-5554"
         and callable(logical_display),"L06_LOGO_STAGE_DEVICE")
    source=exact(base,"l06-guide/guide-acceptance.py")
    stock=exact(base,"tv-ci-local-sources.py")
    storage=exact(base,"tv-ci-source-storage.py")
    vod=exact(base,"tv-ci-vod.py")
    release_proof=exact(base,"v06-profile/session-release.py")
    observed=exact(base,"p05-visual/observe.py")
    sample=source["authored_clip"](base)
    sh=runner["shell"];adb=runner["adb"]
    need(tuple(sh("getprop",key,timeout=3) for key in
          ("ro.build.version.sdk","ro.kernel.qemu","ro.dalvik.vm.native.bridge","sys.boot_completed"))==M["O"]["PLATFORM"]
         and media["PACKAGE"]==HELPER and observed["user_uid"](sh,APP) is None
         and observed["user_uid"](sh,HELPER) is None,"L06_LOGO_STAGE_DEVICE_OWNER")
    report.install(ABI,"STARTED")
    started=False;installed=False;clean=False;seen=[]
    action=deadline-CLEANUP;reason="L06_LOGO_STAGE_NOT_READY"
    try:
        runner["package_info"](ABI,apk,digest,install_timeout=54)
        need(observed["installed"](sh,APP)==digest,"L06_LOGO_STAGE_INSTALLED_SCOPE")
        installed=True
        report.install(ABI,"VERIFIED",apk_sha256=digest)
        report.case(ABI,CASE,"STARTED");started=True
        need(stock["clean_handoff"](runner,HELPER,min(action,clock()+20.),clock) and
             stock["fresh"](runner,digest,min(action,clock()+45.),storage,clock,sleep)
             and observed["installed"](sh,APP)==digest,"L06_LOGO_STAGE_COLD_HOME")
        live_id=sh("pidof",APP,timeout=3);uid=observed["user_uid"](sh,APP)
        need(type(live_id) is str and re.fullmatch("[1-9][0-9]{0,8}",live_id)
             and type(uid) is int and vod["current_window"](runner,"HomeActivity"),"L06_LOGO_STAGE_PID")
        target=int(live_id)
        owner=M["O"]["Admission"](ABI,Path(sdk),digest,report.who["run"],
                report.who["attempt"],report.who["source"],report.who["job"],True)
        need(callable(logical_display) and 300<=action-clock(),"L06_LOGO_STAGE_TIME")
        with stock["line_gateway"](runner,HELPER,apk.parent/"media-helper.apk",
                                    lambda:action,deadline-45.,clock) as tv:
            with media["helper"](tv,apk.parent,report.who) as controls:
                need(callable(controls) and observed["user_uid"](sh,HELPER) not in (None,uid),
                     "L06_LOGO_STAGE_SELF_TARGET_HELPER")
                cap=PNG["camera"](owner,runner["SERIAL"],M["O"]["PLATFORM"],clock=clock,interfaces=iface)
                def display(until):
                    return logical_display(tv,until,bundled=True)
                detector=OBS["Observer"](tv,{"parse":media["MEDIA"]["parse_l06_live_fixture"]},
                                         target,uid,display,cap,action,
                                         action+TEMP_XML,clock=clock,bundled=True)
                def finish():
                    no_reverse=tv["adb"]("reverse","--list",timeout=5)==""
                    return no_reverse and release(tv,vod,release_proof,target,min(action,clock()+12.),
                                                  clock=clock,sleep=sleep)
                need(M["run"](Path(base)/"tv-ci-live-guide.py",tv,vod,sample,controls,seen.append,
                      scope=owner,serial=runner["SERIAL"],platform=M["O"]["PLATFORM"],
                      deadline=action,observer=detector,cleanup=finish,interfaces=iface,
                      clock=clock,sleep=sleep,raster_check=PNG["pixels"]) is True,
                     "L06_LOGO_STAGE_NORMAL_GUIDE_UNWITNESSED")
        need(clock()+35<deadline and stock["clean_handoff"](runner,HELPER,min(deadline-33.,clock()+20.),clock),
             "L06_LOGO_STAGE_HELPER_OR_REVERSE_REMAINING")
    except (runner["Stop"],ValueError,OSError) as ex:
        q=str(ex)
        reason=q if re.fullmatch(r"(?:L06|GUIDE)_[A-Z0-9_]{1,64}",q) else "L06_LOGO_STAGE_UNWITNESSED"
    finally:
        if observed["user_uid"](sh,APP) is not None:
            need(observed["installed"](sh,APP)==digest,"L06_LOGO_STAGE_UNINSTALL_OWNER")
            out=adb("uninstall",APP,timeout=15,check=False)
            clean=out.returncode==0 and out.stdout.splitlines()==["Success"] and observed["user_uid"](sh,APP) is None
        elif installed:
            clean=False
    if started:
        ok=seen==[STEP] and clean and reason=="L06_LOGO_STAGE_NOT_READY" and clock()<deadline
        if ok:
            report.local_phase(ABI,CASE,STEP)
            print(ABI,CASE,STEP,"VERIFIED",flush=True)
        report.case(ABI,CASE,"VERIFIED" if ok else "ASSERTION_NOT_MET")
        if ok:return []
        print(ABI,CASE,reason if clean else "L06_LOGO_STAGE_UNINSTALL_UNWITNESSED",flush=True)
    return [CASE]
