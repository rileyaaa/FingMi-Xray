"""Hosted stock API30 ARM64 playlist import only. No player/staging helper."""
from contextlib import contextmanager
from pathlib import Path
import fcntl
import os
import re
import runpy
import socket
import stat
import subprocess
import time

HERE = Path(__file__).resolve().parent
ABI = "arm64-v8a"
PKG = "com.fongmi.android.tv"
CASES = ("L04_IMPORT", "L04_BLANK_UPDATE")
M3U_CASES = ("L04_M3U_IMPORT", "L04_BLANK_UPDATE")
RECOVERY_CASES = ("L04_SOURCE_RECOVERY", "L04_BLANK_UPDATE")
EDIT_CASES = ("L04_EXISTING_EDIT",)
BASIC_ACTIVE = 600.
BLANK_ACTIVE = 150.
REVERSE_CLEANUP = 17.
APP_CLEANUP = 43.
ENV_RESERVE = 15.
BASE_BUDGET = BASIC_ACTIVE + REVERSE_CLEANUP + APP_CLEANUP + ENV_RESERVE
FULL_BUDGET = BASE_BUDGET + BLANK_ACTIVE


def load(name):
    return runpy.run_path(str(HERE/name))


def need(ok, code):
    if not ok:
        raise ValueError(code)


@contextmanager
def exclusive(ci, root):
    # Same clean profile/catalogue for both settings journeys; no overlap with
    # another restore, provisioner, or proof owner in this isolated work root.
    ci["exact_dir"](root)
    file = root / ".live-import.lock"
    fd = os.open(file, os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW|os.O_CLOEXEC, 0o600)
    try:
        info = os.fstat(fd)
        need(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and info.st_uid==os.getuid(), "L04_IMPORT_LOCK_OWNER")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX|fcntl.LOCK_NB)
            yield
        finally:
            owned = file.lstat()
            need((owned.st_dev,owned.st_ino)==(info.st_dev,info.st_ino), "L04_IMPORT_LOCK_OWNER")
            file.unlink()
    finally:
        os.close(fd)


def attested(ci, report, abi, pin, *, installed):
    body=report.load()
    if (abi!=ABI or type(pin) is not str or not re.fullmatch(r"[a-f0-9]{64}",pin) or
            {name for _,name in socket.if_nameindex()}!={"lo"} or
            body["v"] not in (ci["LIVE_IMPORT_VERSION"],ci["LIVE_M3U_VERSION"],ci["LIVE_SOURCE_RECOVERY_VERSION"],ci["LIVE_EXISTING_EDIT_VERSION"]) or body["phase"]!="ANDROID_READY" or
            body["identity"]!=report.who or report.who["attempt"]!="1" or
            body["final"] is not None or set(body["tests"])!={ABI}):
        return False
    row=body["tests"][ABI]
    return (not row["cases"] and not row["proof"] and row["install"]==("VERIFIED" if installed else "NOT_RUN")
            and row["apk_sha256"]==(pin if installed else None))


def mode_scope(ci,report):
    version=report.load()["v"]
    if version==ci["LIVE_EXISTING_EDIT_VERSION"]:
        return EDIT_CASES,ci["LIVE_EXISTING_EDIT_STEPS"],"existing_edit"
    if version==ci["LIVE_SOURCE_RECOVERY_VERSION"]:
        return RECOVERY_CASES,ci["LIVE_SOURCE_RECOVERY_STEPS"],"recovery"
    if version==ci["LIVE_M3U_VERSION"]:
        return M3U_CASES,ci["LIVE_M3U_STEPS"],"m3u"
    need(version==ci["LIVE_IMPORT_VERSION"],"L04_IMPORT_RECEIPT_VERSION")
    return CASES,ci["LIVE_IMPORT_STEPS"],"basic"


def finish(report, case, state, code):
    report.case(ABI,case,state)
    print(ABI,case,state,code)


def drive(ci, runner, report, pin, hard, *, clock=time.monotonic, sleep=time.sleep):
    need(attested(ci,report,ABI,pin,installed=True), "L04_IMPORT_STOCK_ATTESTATION")
    need(type(hard) is float and 0<hard-clock()<=1120., "L04_IMPORT_DEADLINE")
    cases,steps_by_case,scope=mode_scope(ci,report)
    start=clock()
    whole=len(cases)>1 and hard-start>=FULL_BUDGET
    if hard-start<BASE_BUDGET:
        for case in cases:
            report.case(ABI,case,"STARTED")
            finish(report,case,"NOT_RUN","L04_IMPORT_BUDGET")
        return list(cases)
    imp=load("tv-ci-live-import.py")
    storage=load("tv-ci-source-storage.py")
    proof=load("tv-ci-media-proof.py")
    Bound=imp["Bound"]
    main=Bound(runner,start+BASIC_ACTIVE,clock,sleep)
    # Extra time never lengthens the basic journey, and is never allocated
    # after a basic failure. A late setup cannot eat the app/AVD reserves.
    overall=start+BASIC_ACTIVE+(BLANK_ACTIVE if whole else 0.)
    clean=Bound(runner,overall+REVERSE_CLEANUP,clock,sleep)
    require_scope=lambda prop: main.sh("getprop",prop,timeout=4)
    need(tuple(map(require_scope,("ro.build.version.sdk","ro.kernel.qemu","sys.boot_completed")))==("30","1","1"),
         "L04_IMPORT_NOT_RUN_GUEST")
    pid=main.sh("pidof",PKG,timeout=4)
    need(imp["PID"].fullmatch(pid) is not None,"L04_IMPORT_NOT_RUN_OWNER")
    started={}
    tested={}
    def phase_driver(case, active, work, d, fixture):
        written=[]
        def record(step):
            steps=steps_by_case[case]
            need(clock()<active.until and len(written)<len(steps) and step==steps[len(written)],
                 "L04_IMPORT_PHASE_SCOPE")
            report.local_phase(ABI,case,step)
            written.append(step)
        report.case(ABI,case,"STARTED")
        started[case]=True
        try:
            yes=work(d,fixture,record)
            tested[case]=(yes is True and tuple(written)==steps_by_case[case] and clock()<active.until,"L04_IMPORT_INCOMPLETE")
        except (runner["Stop"],ValueError,OSError,subprocess.SubprocessError) as exc:
            is_stop=isinstance(exc,runner["Stop"])
            code=str(exc) if isinstance(exc,ValueError) or is_stop else ""
            fixed=("ADB_SHELL_TIMEOUT","ADB_SHELL_EXEC","ADB_REVERSE_TIMEOUT","STORAGE_SURFACE_UNWITNESSED",
                               "STORAGE_UI_NOT_WITNESSED","STORAGE_FOCUS_UNWITNESSED","STORAGE_FOCUS_NO_PROGRESSION",
                               "STORAGE_FOCUS_CHANGED","STORAGE_FOCUS_CYCLE","STORAGE_FOCUS_OWNER_CHANGED")
            if code in fixed:code="L04_IMPORT_"+code
            tested[case]=(False,code if re.fullmatch(r"L04_IMPORT_[A-Z0-9_]{3,68}",code) else "L04_IMPORT_PROOF_REFUSED")
        return tested[case][0]

    nonce=imp["secrets"].token_hex(8)
    # Compute fixture bytes before opening an ADB reverse. The helper already
    # limits ffmpeg to 15 s; its output can never mint an Android observation.
    mp4=imp["clip"]()
    lock_to=lambda active: imp["driver"](storage,proof,active,clean,nonce,existing_edit=scope=="existing_edit")
    try:
        with imp["server"](main,clean,nonce,mp4) as f:
            d=lock_to(main)
            d.pid=pid
            def ordinary(device, fixture, emit):
                if scope=="existing_edit":return imp["exercise_existing_edit"](device,fixture,emit)
                if scope=="recovery":return imp["exercise_recovery"](device,fixture,emit)
                return imp["exercise"](device,fixture,emit,m3u_only=scope=="m3u")
            base_ok=phase_driver(cases[0],main,ordinary,d,f)
            if base_ok and whole and overall-clock()>=BLANK_ACTIVE:
                tail=Bound(runner,min(overall,clock()+BLANK_ACTIVE),clock,sleep)
                # Reuse the same fixture/nonce and same proven app; not a
                # force-stop, profile switch, app reinstall or second caller.
                need(tail.sh("pidof",PKG,timeout=4)==pid,"L04_IMPORT_OWNER_CHANGED_BEFORE_BLANK")
                after=lock_to(tail)
                after.serial=d.serial
                after.pid=pid
                phase_driver(cases[1],tail,imp["exercise_blank"],after,f)
        need(clock()<clean.until,"L04_IMPORT_CLEANUP_DEADLINE")
    except (runner["Stop"],ValueError,OSError,subprocess.SubprocessError):
        # Cleanup/setup ambiguity cannot leave VERIFIED facts even when all
        # journey steps were already individually witnessed.
        for key in started:
            tested[key]=(False,"L04_IMPORT_CLEANUP_OR_SCOPE_UNVERIFIED")

    failures=[]
    for case in cases:
        if case not in started:
            report.case(ABI,case,"STARTED")
            reason="L04_IMPORT_OPTIONAL_BUDGET" if len(cases)>1 and case==cases[1] and not whole else "L04_IMPORT_PHASE_NOT_ENTERED"
            finish(report,case,"NOT_RUN",reason)
            failures.append(case)
        else:
            ok,why=tested[case]
            finish(report,case,"VERIFIED" if ok else "ASSERTION_NOT_MET","NONE" if ok else why)
            if not ok:
                failures.append(case)
    return failures


def batch(ci, runner, report, apk, abi, pin, scratch, hard, *,clock=time.monotonic,sleep=time.sleep):
    need(attested(ci,report,abi,pin,installed=False), "L04_IMPORT_STOCK_ATTESTATION")
    need(type(hard) is float and 0<hard-clock()<=1120., "L04_IMPORT_DEADLINE")
    cases,_,_=mode_scope(ci,report)
    old=load("tv-ci-local-sources.py")
    helper="org.fingmi593.wholeproof"
    app_cut=hard-ENV_RESERVE
    start=lambda: old["limited"](runner,app_cut-APP_CLEANUP,clock,"shell")
    with exclusive(ci,scratch):
        sh=start()
        need(not sh("pm","list","packages",PKG,timeout=5).strip() and
             old["clean_handoff"](runner,helper,min(clock()+12,app_cut-APP_CLEANUP),clock),
             "L04_IMPORT_PREEXISTING_DEVICE_STATE")
        if hard-clock()<BASE_BUDGET:
            print(ABI,cases[0],"NOT_RUN","L04_IMPORT_BUDGET_BEFORE_INSTALL")
            return list(cases)
        report.install(abi,"STARTED")
        try:
            runner["package_info"](abi,apk,pin)
            report.install(abi,"VERIFIED",apk_sha256=pin)
            need(old["fresh"](runner,pin,min(app_cut-APP_CLEANUP,clock()+65),load("tv-ci-source-storage.py"),clock,sleep),
                 "L04_IMPORT_OWNED_HOME_NOT_RUN")
            return drive(ci,runner,report,pin,hard,clock=clock,sleep=sleep)
        finally:
            clean_sh=old["limited"](runner,app_cut,clock,"shell")
            if clean_sh("pm","list","packages",PKG,timeout=3).strip():
                cleanup=old["limited"](runner,app_cut,clock,"adb")
                need(old["same_install"](clean_sh,pin),"L04_IMPORT_STOCK_CLEANUP_IDENTITY")
                need("Success" in cleanup("uninstall",PKG,timeout=18).splitlines() and not clean_sh(
                    "pm","list","packages",PKG,timeout=2).strip(),"L04_IMPORT_STOCK_CLEANUP")
