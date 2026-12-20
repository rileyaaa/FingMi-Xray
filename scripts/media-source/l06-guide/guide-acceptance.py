"""Scoped L06 stock Android acceptance adapter."""
from contextlib import ExitStack
from pathlib import Path
import hashlib
import math
import os
import re
import runpy
import socket
import stat
import time

HERE=Path(__file__).resolve().parent
APP="com.fongmi.android.tv"
ABI="arm64-v8a"
PID=re.compile(r"[1-9][0-9]{0,9}")
PIN=re.compile(r"[a-f0-9]{64}")
CASES=("L06_GUIDE_COLD","L06_GUIDE_LATE")
STEPS={
    CASES[0]:("MIDNIGHT_OWNED_XML_AND_NORMAL_BACK","COLD_GUIDE_VISIBLE_WITH_NO_XML_GET"),
    CASES[1]:("LATE_BODY_COMPLETED_B_STABLE_AND_NORMAL_EXIT",),
}
LATE_NOTES={"OLD_BODY_FINISHED_B_RETAINED","OLD_CONNECTION_CLOSED_B_RETAINED"}
FRESH=65
BOOTSTRAP=100
CLEAN=44
STOCK_CLEAN=42
HANDOFF=12
CASE_WORK={CASES[0]:350,CASES[1]:250}


def need(ok,code):
    if not ok:raise ValueError(code)


def late_phase(observation):
    need(observation in LATE_NOTES,"GUIDE_LATE_NOTE_SCOPE")
    # A closed peer is useful evidence, not delivery of a stale body.
    need(observation=="OLD_BODY_FINISHED_B_RETAINED","GUIDE_LATE_BODY_NOT_DELIVERED")
    return STEPS[CASES[1]][0]


def script(media_source,name):
    return runpy.run_path(str(Path(media_source)/name))


def authored_fixture(media_source,parents,name,size,digest,reason):
    """A fixed public Git fixture is not a chmod 0600 private receipt."""
    root=Path(media_source)
    need(root.is_absolute() and root.resolve()==root,"GUIDE_AUTHORED_ROOT")
    directory=os.O_DIRECTORY|os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW
    with ExitStack() as opened:
        parent=os.open(root,directory);opened.callback(os.close,parent)
        for directory_name in parents:
            parent=os.open(directory_name,directory,dir_fd=parent);opened.callback(os.close,parent)
        flags=os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW|os.O_NONBLOCK
        fd=os.open(name,flags,dir_fd=parent)
        with os.fdopen(fd,"rb") as fp:
            info=os.fstat(fp.fileno())
            need(stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode)==0o644
                 and info.st_nlink==1 and info.st_uid==os.getuid()
                 and info.st_size==size,"GUIDE_AUTHORED_FILE")
            data=fp.read(size+1)
    need(len(data)==size and hashlib.sha256(data).hexdigest()==digest,reason)
    return data


def authored_clip(media_source):
    return authored_fixture(media_source,("p10-external","res","raw"),"p10_control.mp4",131732,
        "e4783962a38e48275973b3826806e97cb4ecfab0b20802cbbe41bc28053e0f3f","GUIDE_AUTHORED_H264")


def compact_second_clip(media_source):
    # Independent B clip: 36 seconds of public synthetic H.264 rewrapped
    # without re-encoding into MP4. Less than an ordinary 32KiB first range,
    # but HEAD, gaps and duplicate complete responses still get no credit.
    return authored_fixture(media_source,("l06-guide",),"compact-b.mp4",16107,
        "023ff4796ee6a72891561106325f19a26bad28db2b09303d28b0642c36331158","GUIDE_COMPACT_B_H264")


def case_floor(case):
    return HANDOFF+FRESH+BOOTSTRAP+CASE_WORK[case]+CLEAN


def per_case_cut(deadline,now,case,next_case):
    if case not in CASES or type(deadline) is not float or not math.isfinite(deadline):
        return None
    at=deadline-STOCK_CLEAN
    time_left=at-now
    if time_left<case_floor(case):return None
    if next_case and time_left>=case_floor(case)+case_floor(next_case):
        at-=case_floor(next_case)
    # Give the active case a meaningful checked window, not unused time
    # that would let it stall through the untouched next-case reserve.
    return min(at,now+case_floor(case)+35)


def home_snapshot(tv,vod,pid,source=None):
    win=vod["current_window"](tv,"HomeActivity")
    if not win or tv["shell"]("pidof",APP,timeout=3)!=str(pid):return None
    try:nodes=tv["ui"]()
    except tv["Stop"]:return None
    title=vod["resource"](nodes,"title")
    label=None if title is None else title.get("text")
    if not isinstance(label,str) or not 0<len(label)<=80 or (source is not None and label!=source):
        return None
    view=vod["home_state"](nodes,source=label)
    if (view is None or "live" not in view.roles or view.focus is None or
        vod["current_window"](tv,"HomeActivity")!=win or tv["shell"]("pidof",APP,timeout=3)!=str(pid)):
        return None
    return win,label,view


def physical_live_card(tv,vod,live,pid,label,cut,*,clock=time.monotonic):
    def take():return home_snapshot(tv,vod,pid,label)
    before=tv["wait"](take,"GUIDE_HOME_NO_LIVE_CARD",11)
    for _ in range(7):
        if clock()>=cut-12 or take()!=before:return False
        win,_,view=before
        if view.focus=="live":
            vod["dpad_key"](tv,"DPAD_CENTER","GUIDE_HOME_LIVE_KEY_REFUSED")
            current=tv["wait"](lambda:live["live_owner"](tv),"GUIDE_HOME_START_LIVE_UNWITNESSED",10)
            return current is not None and current[0]==pid and clock()<cut
        if view.focus=="title":key,want="DPAD_DOWN",view.roles[0]
        elif view.focus in view.roles:
            at=view.roles.index(view.focus);dest=view.roles.index("live")
            step=1 if dest>at else -1
            key,want=("DPAD_RIGHT" if step==1 else "DPAD_LEFT"),view.roles[at+step]
        else:return False
        vod["dpad_key"](tv,key,"GUIDE_HOME_LIVE_NAV_KEY_REFUSED")
        def moved():
            current=take()
            # A normal Leanback focused card zooms. Order, scope and real
            # adjacent semantic focus are stable; compare current geometry
            # twice, not its exact size before the key.
            if current is None or current[0]!=win or current[2].roles!=view.roles:return None
            return current if current[2].focus==want and take()==current else None
        before=tv["wait"](moved,"GUIDE_HOME_LIVE_FOCUS_NOT_MOVED",8)
    return False


def cold_through_home(tv,vod,live,stock,pid,cut,*,clock=time.monotonic):
    sh=tv["shell"]
    warm=home_snapshot(tv,vod,pid)
    if warm is None or clock()>=cut-70 or home_snapshot(tv,vod,pid,warm[1])!=warm:
        return False
    # Ordinary cold start of this single, precisely attested disposable app.
    # Deliberately do not pm clear, reinstall, or touch its cache.
    if not stock["same_install"](sh,tv["l06_stock_sha"]):return False
    sh("am","force-stop",APP,timeout=7)
    if sh("pidof",APP,timeout=3,check=False).stdout.strip():return False
    home=tv["HOME"]
    if not isinstance(home,str) or not re.fullmatch(re.escape(APP)+r"/(?:com[.]fongmi[.]android[.]tv)?[.]ui[.]activity[.]HomeActivity",home):
        return False
    out=sh("am","start","-W","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER",
           "-f","0x10200000","-n",home,timeout=22)
    if out.splitlines().count("Status: ok")!=1:return False
    def booted():
        raw=sh("pidof",APP,timeout=3)
        if not PID.fullmatch(raw) or int(raw)==pid:return None
        state=home_snapshot(tv,vod,int(raw),warm[1])
        return int(raw) if state is not None else None
    new_pid=tv["wait"](booted,"GUIDE_COLD_NEW_HOME_UNWITNESSED",13)
    return bool(physical_live_card(tv,vod,live,new_pid,warm[1],cut,clock=clock))


def release_reader(tv,vod,session,*,clock=time.monotonic):
    last=None
    def released(pid):
        nonlocal last
        token=vod["current_window"](tv,"HomeActivity")
        if not token or tv["shell"]("pidof",APP,timeout=3)!=str(pid):
            last=None;return False
        raw=tv["shell"]("dumpsys","media_session",timeout=4)
        if not (session["complete_stack_absent"](raw,0) and
                vod["current_window"](tv,"HomeActivity")==token and tv["shell"]("pidof",APP,timeout=3)==str(pid)):
            last=None;return False
        now=clock()
        if last is not None and last[:2]==(pid,token):
            if .20<=now-last[2]<=3.5:return True
            if now-last[2]<.20:return False
        last=pid,token,now
        return False
    return released


def drive(ci,media,runner,report,apk,abi,expected,media_source,deadline,*,late_only=False,clock=time.monotonic,sleep=time.sleep):
    body=report.load()
    need(body["identity"]==report.who and report.who.get("attempt")=="1" and body["phase"]=="ANDROID_READY"
         and type(late_only) is bool and body["v"]==ci["GUIDE_LATE_ONLY_VERSION" if late_only else "GUIDE_LIFETIME_VERSION"] and set(body["tests"])=={abi} and abi==ABI
         and type(expected) is str and PIN.fullmatch(expected) and body["tests"][abi]["install"]=="VERIFIED"
         and body["tests"][abi]["apk_sha256"]==expected and type(deadline) is float and math.isfinite(deadline)
         and {n for _,n in socket.if_nameindex()}=={"lo"},"GUIDE_STOCK_OWNER")
    stock=script(media_source,"tv-ci-local-sources.py")
    storage=script(media_source,"tv-ci-source-storage.py")
    catalog=script(media_source,"tv-ci-vod.py")
    live=script(media_source,"tv-ci-live-guide.py")
    cross=None if late_only else script(media_source,"tv-ci-guide-cross-day.py")
    session=script(media_source,"v06-profile/session-release.py")
    warm=None if late_only else runpy.run_path(str(HERE/"guide-cold-cache.py"))
    late=runpy.run_path(str(HERE/"guide-late-live.py"))
    # On timed-only stock reports, normal Home release needs the same live
    # display reading, not a fresh global dump that may contain a stale focus.
    live_vod={**catalog,"current_window":late["live_scoped_window"]} if late_only else catalog
    # The older lifetime/cold profile retains the original fixture. The
    # narrow late profile alone makes the new B media distinct and compact.
    try:
        clip=authored_clip(media_source)
        sample_b=compact_second_clip(media_source) if late_only else None
    except (OSError,ValueError):
        raise runner["Stop"]("GUIDE_AUTHORED_H264_UNAVAILABLE") from None
    ensure_end=deadline-STOCK_CLEAN
    misses=[]
    cases=(CASES[1],) if late_only else CASES
    for i,case in enumerate(cases):
        report.case(abi,case,"STARTED")
        seen=[];why="GUIDE_NOT_RUN_TIME";status="NOT_RUN"
        end=per_case_cut(deadline,clock(),case,cases[i+1] if i+1<len(cases) else None)
        if end is not None:
            try:
                owned_helper=media["PACKAGE"]
                action=end-CLEAN
                clean=stock["clean_handoff"](runner,owned_helper,min(action,clock()+HANDOFF),clock)
                if not clean:raise ValueError("GUIDE_PRIOR_HANDOFF_NOT_CLEAN")
                if not stock["fresh"](runner,expected,min(action,clock()+FRESH),storage,clock,sleep):
                    raise ValueError("GUIDE_FRESH_HOME_UNWITNESSED")
                status="ASSERTION_NOT_MET";why="GUIDE_CASE_UNWITNESSED"
                def proof(phase):
                    need(clock()<action,"GUIDE_ACTIVE_CUTOFF")
                    if case==CASES[1]:
                        need(phase in LATE_NOTES,"GUIDE_LATE_NOTE_SCOPE")
                        print(abi,case,"OBSERVATION",phase)
                        phase=late_phase(phase)
                    need(len(seen)<len(STEPS[case]) and phase==STEPS[case][len(seen)],"GUIDE_PHASE_ORDER")
                    report.local_phase(abi,case,phase)
                    seen.append(phase);print(abi,case,phase,"VERIFIED")
                with stock["line_gateway"](runner,owned_helper,apk.parent/"media-helper.apk",lambda:action,end,clock) as timed:
                    tv={**timed,"l06_stock_sha":expected}
                    release=release_reader(tv,live_vod,session,clock=clock)
                    with media["helper"](timed,apk.parent,report.who) as controls:
                        need(callable(controls),"GUIDE_HELPER_UNAVAILABLE")
                        witness=(ABI,30,True,True)
                        if case==CASES[0]:
                            boot=lambda pid,until:cold_through_home(tv,catalog,live,stock,pid,until,clock=clock)
                            ok=warm["run"](tv,catalog,live,cross,clip,controls,boot,release,proof,
                                          stock=witness,deadline=action)
                        else:
                            ok=late["run"](tv,live_vod,live,clip,controls,release,proof,stock=witness,deadline=action,timed_witness=late_only,**({"sample_b":sample_b} if late_only else {}))
                if (ok is True and tuple(seen)==STEPS[case] and
                        stock["clean_handoff"](runner,owned_helper,min(ensure_end,clock()+HANDOFF),clock)):
                    status="VERIFIED";why="GUIDE_OWNED_COMPLETE"
            except (runner["Stop"],ValueError,OSError) as exc:
                code=str(exc)
                why=code if re.fullmatch(r"GUIDE_[A-Z0-9_]{1,65}",code) else "GUIDE_CASE_UNWITNESSED"
        report.case(abi,case,status)
        print(abi,case,status,why)
        if status!="VERIFIED":misses.append(case)
    return misses


def batch(ci,media,runner,report,apk,abi,expected,media_source,deadline,*,late_only=False):
    body=report.load()
    need(body["identity"]==report.who and report.who.get("attempt")=="1" and body["phase"]=="ANDROID_READY"
         and type(late_only) is bool and body["v"]==ci["GUIDE_LATE_ONLY_VERSION" if late_only else "GUIDE_LIFETIME_VERSION"] and set(body["tests"])=={ABI} and abi==ABI and
         type(expected) is str and PIN.fullmatch(expected) and type(deadline) is float and math.isfinite(deadline) and
         {n for _,n in socket.if_nameindex()}=={"lo"},"GUIDE_BATCH_SCOPE")
    stock=script(media_source,"tv-ci-local-sources.py")
    sh=runner["shell"];adb=runner["adb"]
    need("package:"+APP not in sh("pm","list","packages",APP,timeout=4).splitlines(),"GUIDE_PREEXISTING_STOCK")
    report.install(abi,"STARTED")
    try:
        runner["package_info"](abi,apk,expected)
        report.install(abi,"VERIFIED",apk_sha256=expected)
        if late_only:
            return drive(ci,media,runner,report,apk,abi,expected,media_source,deadline,late_only=True)
        return drive(ci,media,runner,report,apk,abi,expected,media_source,deadline)
    finally:
        if "package:"+APP in sh("pm","list","packages",APP,timeout=5).splitlines():
            need(stock["same_install"](sh,expected),"GUIDE_STOCK_UNINSTALL_OWNER")
            need("Success" in adb("uninstall",APP,timeout=18).splitlines() and
                 not sh("pm","list","packages",APP,timeout=5).strip(),"GUIDE_STOCK_UNINSTALL_FAILED")
