"""Same-install ordinary Android TV L04: independent Lines then local STRM."""
from contextlib import contextmanager
from pathlib import Path
import re
import runpy
import socket
import subprocess
import time

HERE = Path(__file__).resolve().parent
ABI = "arm64-v8a"
PKG = "com.fongmi.android.tv"
CASES = ("L04_LINES", "L04_LOCAL_STRM")
PORT = re.compile(r"tcp:[1-9][0-9]{3,4}")
BASE = re.compile(r"package:(/data/app/[\w+/~.=-]+/base\.apk)")
PID = re.compile(r"[1-9][0-9]{0,9}")
# Existing 1120 s work ceiling remains unchanged. Budget is evaluated on
# actual remaining time after boot/install, not on an assumed fast guest.
FRESH = 65
HANDOFF = 12
HELPER_SETUP = 100
LINES_ACTIVE = 185
LINES_CLEANUP = 48
APP_CLEANUP = 40
STRM_FLOOR = 380
STRM_RESERVE = FRESH + STRM_FLOOR + 2*HANDOFF
MIN_REMAINING = (FRESH + HELPER_SETUP + LINES_ACTIVE + LINES_CLEANUP + 2*HANDOFF
                 + STRM_RESERVE + APP_CLEANUP + 5)
MIN_LINES = FRESH + HELPER_SETUP + LINES_ACTIVE + LINES_CLEANUP + 2*HANDOFF + APP_CLEANUP + 5
FIXED_NOT_RUN = {"STRM_NOT_RUN_WRONG_CASE_OR_BUDGET", "STRM_NOT_RUN_WRONG_GUEST",
                 "STRM_NOT_RUN_NO_TV_OWNER", "STRM_NOT_RUN_NOT_PRISTINE_HOME",
                 "STORAGE_PERMISSION_SURFACE_NOT_RUN", "STORAGE_PERMISSION_TARGET_NOT_RUN",
                 "STORAGE_PERMISSION_SWITCH_NOT_RUN"}


def load(name):
    return runpy.run_path(str(HERE/name))


def need(ok, code):
    if not ok:
        raise ValueError(code)


def limited(runner, cut, clock, gateway):
    def call(*args, timeout=5, **kwargs):
        left = cut-clock()
        need(left >= .25, "L04_CASE_DEADLINE")
        out = runner[gateway](*args, timeout=min(timeout,left-.10), **kwargs)
        need(clock() < cut, "L04_CASE_DEADLINE")
        return out
    return call


def same_install(sh, expected):
    match=BASE.fullmatch(sh("pm","path",PKG,timeout=4))
    if match is None:
        return False
    actual=sh("sha256sum",match[1],timeout=15)
    return bool(re.fullmatch(expected+r"[ \t]+\*?"+re.escape(match[1]),actual))


def fresh(runner, expected, cut, storage, clock, sleep):
    sh=limited(runner,cut,clock,"shell")
    need(same_install(sh,expected),"L04_SAME_STOCK_APK_UNVERIFIED")
    old=sh("pidof",PKG,timeout=3,check=False).stdout.strip()
    need(not old or PID.fullmatch(old),"L04_PREVIOUS_PID_UNVERIFIED")
    need(sh("pm","clear",PKG,timeout=15)=="Success","L04_FRESH_PROFILE_UNVERIFIED")
    launched=sh("am","start","-W","-a","android.intent.action.MAIN","-c",
                "android.intent.category.LAUNCHER","-f","0x10200000","-n",runner["HOME"],timeout=22)
    need(launched.splitlines().count("Status: ok")==1,"L04_FRESH_HOME_UNVERIFIED")
    def foreground():
        rows=storage["WIN"].findall(sh("dumpsys","window",timeout=3))
        return rows[0] if len(rows)==1 and rows[0][1]==PKG and rows[0][2].endswith(".HomeActivity") else None
    while clock() < cut:
        first=foreground()
        if first is not None:
            pid=sh("pidof",PKG,timeout=3)
            if (PID.fullmatch(pid) and pid!=old and foreground()==first and
                    sh("pidof",PKG,timeout=3)==pid):
                return True
        sleep(.24)
    return False


def clean_handoff(runner, helper_pkg, cut, clock):
    adb=limited(runner,cut,clock,"adb"); sh=limited(runner,cut,clock,"shell")
    return not adb("reverse","--list",timeout=4).strip() and not sh(
        "pm","list","packages",helper_pkg,timeout=4).strip()


@contextmanager
def line_gateway(runner, helper, staged, action_cut, cleanup_cut, clock):
    # Shared legacy shell()/wait() call their original adb() global. Bound
    # the whole action path, but keep teardown of this helper/map possible.
    original=runner["adb"]; bindings=original.__globals__
    need(bindings.get("adb") is original,"L04_ADB_GATEWAY_IDENTITY")
    exact_install=("install","-t","--streaming","--no-incremental",str(staged))
    owned=set()
    helper_owned=False

    def adb(*args, timeout=20, check=True):
        nonlocal helper_owned
        reverse=args[:2]==("reverse","--no-rebind")
        remove=args[:2]==("reverse","--remove")
        drop=args==("uninstall",helper)
        install=args==exact_install
        if reverse:
            need(len(args)==4 and args[2]==args[3] and PORT.fullmatch(args[2]) and check,
                 "L04_LINE_REVERSE_ARGUMENT")
        if remove:
            need(len(args)==3 and args[2] in owned, "L04_LINE_REVERSE_OWNER")
        if drop:
            need(helper_owned,"L04_LINE_HELPER_OWNER")
        teardown=(remove or drop or args==("reverse","--list"))
        cut=cleanup_cut if teardown else action_cut()
        left=cut-clock()
        need(left>=.25,"L04_LINE_DEADLINE")
        out=original(*args,timeout=min(timeout,left-.10),check=check)
        if reverse:
            need(type(out) is str and out in ("",args[2][4:]),"L04_LINE_REVERSE_ACK")
            owned.add(args[2])
        if install and not check and out.returncode==0 and "Success" in out.stdout.splitlines():
            helper_owned=True
            # Let the existing helper context enter its finally before the
            # next operation rejects a crossed setup deadline.
            return out
        if remove:
            if check or out.returncode==0:
                owned.discard(args[2])
        if drop and check and "Success" in out.splitlines():
            helper_owned=False
        need(clock()<cut,"L04_LINE_DEADLINE")
        return out

    bindings["adb"]=adb
    try:
        yield {**runner,"adb":adb}
    finally:
        bindings["adb"]=original


def lines(runner, media, report, apk, record, stop, clock, *, isolated_lines=False):
    candidate=load("tv-ci-live-line.py")
    strm=load("tv-ci-local-strm.py")
    vod=load("tv-ci-vod.py")
    numeric=load("tv-ci-live-number.py")
    guide=load("tv-ci-live-guide.py")
    helper=media["PACKAGE"]
    # Clip generation is part of setup, not loose unbounded caller work.
    setup=clock()+HELPER_SETUP
    active=[setup]
    first, alternate = strm["make_clip"](), candidate["make_alternate"]()
    note=lambda value: print(ABI,CASES[0],"OBSERVATION",value) if value in {
        "LINE_EVIDENCE_INVALID","LINE_NEW_GET_MISSING","LINE_GET_PREDATES_ACTION",
        "LINE_NEW_BODY_INCOMPLETE","LINE_NEW_COMPLETE_BODY"} else None
    with line_gateway(runner,helper,apk.parent/"media-helper.apk",
                      lambda:active[0],stop,clock) as timed:
        with media["helper"](timed,apk.parent,report.who) as controls:
            if not callable(controls) or clock()>=setup or stop-clock()<125+LINES_CLEANUP:
                return False
            active[0]=min(stop-LINES_CLEANUP,clock()+LINES_ACTIVE)
            if active[0]-clock()<125:
                return False
            def timely(phase):
                need(clock()<active[0],"L04_LINE_DEADLINE")
                record(phase)
            result=candidate["run"](timed,vod,numeric,guide,first,alternate,controls,
                                    timely,note,deadline=active[0],version=40 if isolated_lines else 38,clock=clock,
                                    dpad=True,open_by_long_ok=True,focus_long_ok=isolated_lines)
            return result is True and clock()<active[0]


def attested(ci, report, abi, expected):
    body=report.load()
    row=body.get("tests",{}).get(abi,{})
    return (abi==ABI and re.fullmatch("[a-f0-9]{64}", expected) is not None
            and {n for _,n in socket.if_nameindex()}=={"lo"}
            and body.get("v") in (ci["LOCAL_SOURCES_VERSION"],ci["LOCAL_LINES_VERSION"])
            and body.get("identity")==report.who and report.who.get("attempt")=="1"
            and body.get("phase")=="ANDROID_READY" and set(body["tests"])=={ABI}
            and row.get("install")=="VERIFIED" and row.get("apk_sha256")==expected)


def drive(ci, media, runner, report, apk, abi, expected, scratch, deadline,
          *, clock=time.monotonic, sleep=time.sleep):
    need(attested(ci,report,abi,expected),"L04_STOCK_OWNER")
    cut=deadline-APP_CLEANUP
    helper=media["PACKAGE"]
    isolated_lines=report.load()["v"]==ci["LOCAL_LINES_VERSION"]
    store=load("tv-ci-source-storage.py")
    selection=ci["LOCAL_LINES_CASES"] if isolated_lines else CASES
    floors=(MIN_LINES-APP_CLEANUP,) if isolated_lines else (MIN_REMAINING-APP_CLEANUP,STRM_RESERVE)
    failed=[]
    for i, case in enumerate(selection):
        report.case(abi,case,"STARTED")
        phases=(ci["LOCAL_LINES_STEPS"] if isolated_lines else ci["LOCAL_SOURCES_STEPS"])[case]
        written=[]
        def record(phase):
            need(clock()<cut and len(written)<len(phases) and phase==phases[len(written)],"L04_PHASE_REFUSED")
            report.local_phase(abi,case,phase)
            written.append(phase)
            print(abi,case,phase,"VERIFIED")
        status="NOT_RUN"
        reason="L04_NOT_RUN_BUDGET"
        if cut-clock()>=floors[i]:
            entered=False
            try:
                if not clean_handoff(runner,helper,min(cut,clock()+HANDOFF),clock):
                    reason="L04_UNSAFE_HANDOFF"
                elif fresh(runner,expected,min(cut,clock()+FRESH),store,clock,sleep):
                    entered=True
                    if i==0:
                        edge=cut-HANDOFF-(0 if isolated_lines else STRM_RESERVE)
                        ok=lines(runner,media,report,apk,record,edge,clock,
                                 **({"isolated_lines":True} if isolated_lines else {}))
                    else:
                        strm=load("tv-ci-local-strm.py")
                        strm_cut=cut-HANDOFF
                        def timely(phase):
                            need(clock()<strm_cut,"L04_CASE_DEADLINE")
                            record(phase)
                        ok=strm["run"]({**runner,"REPORT":report},scratch,timely,
                                       version=38,deadline=strm_cut,clock=clock,sleep=sleep)
                        ok=ok is True and clock()<strm_cut
                    post_cut=min(cut,clock()+HANDOFF)
                    safe=clean_handoff(runner,helper,post_cut,clock)
                    complete=ok is True and tuple(written)==phases and clock()<cut and safe
                    status="VERIFIED" if complete else "ASSERTION_NOT_MET"
                    reason="NONE" if complete else "L04_INCOMPLETE_OR_UNCLEAN"
                else:
                    reason="L04_FRESH_HOME_NOT_RUN"
            except (runner["Stop"],OSError,ValueError,subprocess.SubprocessError) as error:
                why=str(error) if isinstance(error,(runner["Stop"],ValueError)) else ""
                status="NOT_RUN" if not entered or not written and why in FIXED_NOT_RUN else "ASSERTION_NOT_MET"
                reason=why if re.fullmatch(r"(?:L04|LINE|STRM|STORAGE|NUMERIC|MEDIA|LIVE|ADB)_[A-Z0-9_]{3,74}",why) else "L04_PROOF_REFUSED"
        report.case(abi,case,status)
        print(abi,case,status,reason)
        if status!="VERIFIED":
            failed.append(case)
    return failed


def batch(ci, media, runner, report, apk, abi, expected, scratch, deadline):
    body=report.load()
    need(abi==ABI and re.fullmatch("[a-f0-9]{64}",expected) is not None
         and type(deadline) is float and {n for _,n in socket.if_nameindex()}=={"lo"}
         and body["v"] in (ci["LOCAL_SOURCES_VERSION"],ci["LOCAL_LINES_VERSION"]) and body["phase"]=="ANDROID_READY"
         and body["identity"]==report.who and report.who.get("attempt")=="1"
         and set(body["tests"])=={ABI}, "L04_STOCK_SCOPE")
    sh=runner["shell"]; adb=runner["adb"]
    need("package:"+PKG not in sh("pm","list","packages",PKG,timeout=4).splitlines(),
         "L04_STOCK_PREEXISTING")
    report.install(abi,"STARTED")
    try:
        runner["package_info"](abi,apk,expected)
        report.install(abi,"VERIFIED",apk_sha256=expected)
        return drive(ci,media,runner,report,apk,abi,expected,scratch,deadline)
    finally:
        if "package:"+PKG in sh("pm","list","packages",PKG,timeout=5).splitlines():
            need(same_install(sh,expected),"L04_STOCK_CLEANUP_IDENTITY")
            need("Success" in adb("uninstall",PKG,timeout=18).splitlines()
                 and not sh("pm","list","packages",PKG,timeout=5).strip(),"L04_STOCK_CLEANUP")
